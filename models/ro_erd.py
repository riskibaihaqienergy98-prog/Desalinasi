"""Adapter flowsheet WaterTAP "RO with energy recovery" (NaCl, RO 0D).

Tahap 1 memakai model ini untuk menguji bahwa WaterTAP + IPOPT berjalan,
baik di laptop maupun di Streamlit Cloud.

Pendekatan skala (modul paralel)
--------------------------------
Flowsheet WaterTAP ini dikalibrasi untuk debit 3,6 m³/jam (lebar stage 5 m).
Pada debit lain solver sering gagal karena masalah numerik, padahal secara
fisika debit yang lebih besar = lebih banyak modul identik yang dipasang
paralel. Karena itu model selalu di-solve pada debit acuan, lalu besaran
ekstensif (debit, luas, daya) dikalikan faktor skala. Sudah diverifikasi:
SEC, LCOW, luas/debit, dan daya/debit identik (6 desimal) untuk debit
0,36 / 3,6 / 36 m³/jam yang di-solve langsung.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

TIPE_ERD = {
    "pressure_exchanger": "Pressure exchanger (PX)",
    "pump_as_turbine": "Pompa sebagai turbin (PAT)",
    "no_ERD": "Tanpa ERD",
}

# Debit acuan set_operating_conditions WaterTAP (1e-3 m³/s).
DEBIT_ACUAN_M3_JAM = 3.6

# Batas input yang aman untuk model ini (di luar batas, solver sering gagal).
BATAS = {
    "debit_umpan_m3_jam": (0.1, 100_000.0),
    "salinitas_g_kg": (1.0, 70.0),
    "recovery_persen": (10.0, 70.0),
    "faktor_tekanan_lebih": (1.05, 2.0),
}


@dataclass
class InputRO:
    tipe_erd: str = "pressure_exchanger"
    debit_umpan_m3_jam: float = 3.6
    salinitas_g_kg: float = 35.0
    recovery_persen: float = 50.0
    faktor_tekanan_lebih: float = 1.3

    def validasi(self) -> list[str]:
        galat = []
        if self.tipe_erd not in TIPE_ERD:
            galat.append(f"Tipe ERD tidak dikenal: {self.tipe_erd}")
        for nama, (bawah, atas) in BATAS.items():
            nilai = getattr(self, nama)
            if not bawah <= nilai <= atas:
                galat.append(f"{nama} = {nilai} di luar rentang {bawah}–{atas}")
        return galat


@dataclass
class Keluaran:
    kategori: str
    parameter: str
    nilai: float
    satuan: str


@dataclass
class HasilRO:
    sukses: bool
    pesan: str
    waktu_detik: float = 0.0
    status_solver: str = ""
    faktor_skala: float = 1.0
    keluaran: list[Keluaran] = field(default_factory=list)

    def nilai(self, parameter: str) -> float | None:
        for k in self.keluaran:
            if k.parameter == parameter:
                return k.nilai
        return None


def jalankan_ro(inp: InputRO) -> HasilRO:
    """Bangun, inisialisasi, dan solve flowsheet RO. Tidak pernah melempar exception."""
    galat = inp.validasi()
    if galat:
        return HasilRO(False, "Input tidak valid: " + "; ".join(galat))

    t0 = time.perf_counter()
    from pyomo.environ import check_optimal_termination, value
    from pyomo.environ import units as pyunits
    from watertap.core.solvers import get_solver
    from watertap.flowsheets.RO_with_energy_recovery import (
        RO_with_energy_recovery as ro,
    )

    from core.solver import senyapkan_log

    senyapkan_log()
    skala = inp.debit_umpan_m3_jam / DEBIT_ACUAN_M3_JAM

    try:
        solver = get_solver()
        m = ro.build(erd_type=ro.ERDtype[inp.tipe_erd])
        fs = m.fs
        # Properti "on-demand" harus dibuat SEBELUM inisialisasi agar ikut di-solve.
        for sb in (fs.feed.properties[0], fs.product.properties[0], fs.disposal.properties[0]):
            sb.flow_vol_phase["Liq"]
            sb.conc_mass_phase_comp["Liq", "NaCl"]
        ro.set_operating_conditions(
            m,
            water_recovery=inp.recovery_persen / 100,
            over_pressure_factor=inp.faktor_tekanan_lebih,
            flow_vol=DEBIT_ACUAN_M3_JAM / 3600,
            salt_mass_conc=inp.salinitas_g_kg / 1000,
            solver=solver,
        )
        ro.initialize_system(m, solver=solver)
        hasil = ro.solve(m, solver=solver, check_termination=False)
    except Exception as exc:  # model WaterTAP bisa gagal di banyak titik
        return HasilRO(
            False,
            f"Model gagal dibangun/diinisialisasi: {type(exc).__name__}: {exc}",
            waktu_detik=time.perf_counter() - t0,
            faktor_skala=skala,
        )

    kondisi = str(hasil.solver.termination_condition)
    if not check_optimal_termination(hasil):
        return HasilRO(
            False,
            f"Solver tidak konvergen (status: {kondisi}). Coba ubah input.",
            waktu_detik=time.perf_counter() - t0,
            status_solver=kondisi,
            faktor_skala=skala,
        )

    def ubah(ekspresi, satuan):
        return value(pyunits.convert(ekspresi, to_units=satuan))

    m3_jam = pyunits.m**3 / pyunits.hr
    umpan, produk, brine = fs.feed.properties[0], fs.product.properties[0], fs.disposal.properties[0]
    c_umpan = ubah(umpan.conc_mass_phase_comp["Liq", "NaCl"], pyunits.g / pyunits.L)
    c_produk = ubah(produk.conc_mass_phase_comp["Liq", "NaCl"], pyunits.mg / pyunits.L)

    # (kategori, parameter, nilai, satuan, ekstensif?)
    baris = [
        ("Kinerja sistem", "Konsumsi energi spesifik (SEC)",
         value(fs.costing.specific_energy_consumption), "kWh/m³ produk", False),
        ("Kinerja sistem", "Biaya air terlevelisasi (LCOW)",
         value(fs.costing.LCOW), "USD/m³ produk", False),
        ("Kinerja sistem", "Recovery air (massa)",
         100 * value(fs.RO.recovery_mass_phase_comp[0, "Liq", "H2O"]), "%", False),
        ("Kinerja sistem", "Rejeksi garam", 100 * (1 - c_produk / 1000 / c_umpan), "%", False),
        ("Pompa tekanan tinggi", "Tekanan operasi",
         ubah(fs.P1.control_volume.properties_out[0].pressure, pyunits.bar), "bar", False),
        ("Pompa tekanan tinggi", "Daya pompa", ubah(fs.P1.work_mechanical[0], pyunits.kW), "kW", True),
        ("Membran RO", "Luas membran", value(fs.RO.area), "m²", True),
        ("Umpan", "Debit umpan", ubah(umpan.flow_vol_phase["Liq"], m3_jam), "m³/jam", True),
        ("Umpan", "Konsentrasi NaCl umpan", c_umpan, "g/L", False),
        ("Produk (permeat)", "Debit produk", ubah(produk.flow_vol_phase["Liq"], m3_jam), "m³/jam", True),
        ("Produk (permeat)", "Konsentrasi NaCl produk", c_produk, "mg/L", False),
        ("Brine (konsentrat)", "Debit brine", ubah(brine.flow_vol_phase["Liq"], m3_jam), "m³/jam", True),
        ("Brine (konsentrat)", "Konsentrasi NaCl brine",
         ubah(brine.conc_mass_phase_comp["Liq", "NaCl"], pyunits.g / pyunits.L), "g/L", False),
    ]
    if inp.tipe_erd == "pressure_exchanger":
        baris.append(("Energy recovery", "Daya pompa booster",
                      ubah(fs.P2.work_mechanical[0], pyunits.kW), "kW", True))
    elif inp.tipe_erd == "pump_as_turbine":
        baris.append(("Energy recovery", "Daya yang dipulihkan turbin",
                      -ubah(fs.ERD.work_mechanical[0], pyunits.kW), "kW", True))

    keluaran = [
        Keluaran(kat, par, nil * skala if ekstensif else nil, sat)
        for kat, par, nil, sat, ekstensif in baris
    ]
    return HasilRO(
        True,
        "Solusi optimal ditemukan.",
        waktu_detik=time.perf_counter() - t0,
        status_solver=kondisi,
        faktor_skala=skala,
        keluaran=keluaran,
    )
