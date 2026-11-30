"""Mesin Mode Rantai Proses: air laut -> tahap 1 -> tahap 2 -> ... -> tahap n -> NaCl.

Urutan tahap bebas: setiap posisi boleh diisi model apa pun (pretreatment zero-order, NF, SWRO,
LSRRO, MVC, kristalisator, ...). Aliran yang diteruskan ke tahap berikutnya ditentukan jenis
model (`ModelTahap.teruskan`): pretreatment & NF meneruskan air terolah/permeat, model lain
meneruskan konsentrat/brine karena garamnya yang dipekatkan.

Prinsip
-------
* Setiap tahap memakai FlowsheetInterface WaterTAP (definisi input `_ui.py`), sehingga
  input yang bisa diubah pengguna sama dengan aplikasi WaterTAP.
* Model dibangun pada kondisi bawaan WaterTAP (pasti konvergen), lalu umpan dan input
  pengguna digeser ke target lewat **kontinuasi** (langkah adaptif + snapshot).
* Setiap tahap di-solve pada debit acuan WaterTAP lalu besaran ekstensif dikalikan
  faktor skala (= modul identik dipasang paralel). Rantai menjadi linear terhadap debit.
* Antar tahap dibawa massa air & TDS (kg/jam) dan komposisi ion relatif dari NF.
  Model setelah NF hanya mengenal TDS/NaCl; komposisi ion dianggap tetap (asumsi).
"""
from __future__ import annotations

import contextlib
import io
import math
import time
from dataclasses import dataclass, field, replace
from typing import Any, Callable

from core import flowsheet_ui as fu

# ----------------------------------------------------------------- kimia
MW_ION = {"Na_+": 22.99, "K_+": 39.10, "Ca_2+": 40.08, "Mg_2+": 24.305,
          "SO4_2-": 96.06, "HCO3_-": 61.02, "Cl_-": 35.45}
MUATAN = {"Na_+": 1, "K_+": 1, "Ca_2+": 2, "Mg_2+": 2, "SO4_2-": -2, "HCO3_-": -1, "Cl_-": -1}
MW_NACL = 58.44
W_JENUH_NACL = 0.264  # fraksi massa NaCl jenuh ~25 °C


def cl_neraca_muatan(ion_mg_L: dict[str, float]) -> float:
    """Cl⁻ (mg/L) agar larutan netral, dari ion lain."""
    meq = sum(MUATAN[i] * c / MW_ION[i] for i, c in ion_mg_L.items() if i != "Cl_-")
    return max(0.0, meq * MW_ION["Cl_-"])


def densitas_nacl(w: float) -> float:
    """Densitas larutan NaCl (kg/m³) pendekatan linear, cukup untuk 0–26 %."""
    return 997.0 + 750.0 * w


# Jenis aliran: menentukan cara aliran dihitung bila meninggalkan plant.
JENIS_ALIRAN = {
    "proses": "Aliran proses",
    "air_tawar": "Air tawar (produk)",
    "limbah": "Limbah / konsentrat dibuang",
    "brine": "Brine",
    "bittern": "Bittern",
    "penguapan": "Penguapan ke atmosfer",
    "diluat": "Diluat (payau)",
}


@dataclass(frozen=True)
class Aliran:
    nama: str
    air_kg_jam: float
    tds_kg_jam: float
    komposisi: tuple[tuple[str, float], ...] = ()  # fraksi massa tiap ion dalam TDS
    debit_m3_jam: float | None = None
    tss_kg_jam: float = 0.0          # padatan tersuspensi (di luar TDS & massa larutan)
    jenis: str = "proses"            # kunci JENIS_ALIRAN

    @property
    def massa_kg_jam(self) -> float:
        return self.air_kg_jam + self.tds_kg_jam

    @property
    def fraksi_massa(self) -> float:
        return self.tds_kg_jam / self.massa_kg_jam if self.massa_kg_jam else 0.0

    @property
    def debit(self) -> float:
        if self.debit_m3_jam is not None:
            return self.debit_m3_jam
        return self.massa_kg_jam / densitas_nacl(self.fraksi_massa)

    @property
    def konsentrasi_g_L(self) -> float:
        return self.tds_kg_jam / self.debit if self.debit else 0.0

    @property
    def tss_mg_L(self) -> float:
        return self.tss_kg_jam / self.debit * 1000 if self.debit else 0.0

    def ion_mg_L(self) -> dict[str, float]:
        c = self.konsentrasi_g_L * 1000
        return {i: f * c for i, f in self.komposisi}

    def fraksi_nacl_tds(self) -> float:
        """Fraksi TDS yang bisa menjadi NaCl (dibatasi Na atau Cl)."""
        k = dict(self.komposisi)
        if not k:
            return 1.0
        mol_na = k.get("Na_+", 0) / MW_ION["Na_+"]
        mol_cl = k.get("Cl_-", 0) / MW_ION["Cl_-"]
        return min(mol_na, mol_cl) * MW_NACL

    def skala(self, k: float, nama: str | None = None) -> "Aliran":
        return replace(self, nama=nama or self.nama, air_kg_jam=self.air_kg_jam * k,
                       tds_kg_jam=self.tds_kg_jam * k, tss_kg_jam=self.tss_kg_jam * k,
                       debit_m3_jam=None if self.debit_m3_jam is None else self.debit_m3_jam * k)


def aliran_air_laut(debit_m3_jam: float, ion_mg_L: dict[str, float], densitas: float = 1023.0,
                    tss_mg_L: float = 0.0) -> Aliran:
    tds_g_L = sum(ion_mg_L.values()) / 1000
    tds = tds_g_L * debit_m3_jam
    air = densitas * debit_m3_jam - tds
    total = sum(ion_mg_L.values())
    komp = tuple((i, c / total) for i, c in ion_mg_L.items())
    return Aliran("Air laut", air, tds, komp, debit_m3_jam, tss_kg_jam=tss_mg_L * debit_m3_jam / 1000)


# ----------------------------------------------------------------- hasil
@dataclass
class HasilTahap:
    kelompok: str                         # kelompok model (KELOMPOK), bukan posisi
    model_id: str
    nama_model: str
    sukses: bool
    pesan: str
    waktu_detik: float = 0.0
    faktor_skala: float = 1.0
    umpan: Aliran | None = None
    produk: Aliran | None = None          # air tawar / permeat
    konsentrat: Aliran | None = None      # brine / retentat / bittern
    kristal_kg_jam: float = 0.0
    kemurnian_persen: float | None = None   # perkiraan kemurnian NaCl kristal (% berat kering)
    luas_tambak_ha: float | None = None
    # True: luas & CAPEX dihitung untuk volume tahunan pada operasi kontinu 8760 jam; hitung_plant
    # menyesuaikannya dengan jam operasi plant (tambak: volume yang diuapkan ∝ jam operasi).
    basis_8760_jam: bool = False
    panas_kw: float = 0.0                    # energi termal (kW termal)
    daya_kw: float = 0.0
    capex_usd: float = 0.0
    opex_lain_usd_thn: float = 0.0           # OPEX tetap & variabel unit (USD/tahun), tanpa biaya aliran
    opex_aliran_usd_jam: float = 0.0         # biaya aliran non-listrik (uap, bahan kimia) per jam operasi
    sec_kwh_m3: float | None = None
    lcow_usd_m3: float | None = None
    keluaran: list[dict] = field(default_factory=list)
    peringatan: list[str] = field(default_factory=list)
    asumsi: list[str] = field(default_factory=list)
    detail: dict | None = None               # nilai model WaterTAP untuk Excel perhitungan (core/detail_model.py)
    posisi: int = 0                          # nomor tahap dalam rantai (1 = setelah air laut)
    topologi: dict | None = None             # unit & sambungan model untuk flowchart (core/flowchart.py)


# ----------------------------------------------------------- kontinuasi
def _ke_satuan_model(e, angka: float) -> float:
    import pyomo.environ as pyo

    tmp = pyo.Var(initialize=angka, units=e.ui_units)
    tmp.construct()
    return pyo.value(pyo.units.convert(tmp, to_units=pyo.units.get_units(e.obj)))


def geser_ke_target(model, pasangan: list[tuple[Any, float]], langkah_awal=0.25,
                    langkah_min=0.004, batas_langkah=80) -> tuple[bool, float]:
    """Geser variabel fixed ke target bertahap; kembalikan (berhasil, fraksi tercapai)."""
    import pyomo.environ as pyo
    from idaes.core.util.model_serializer import from_json, to_json
    from watertap.core.solvers import get_solver

    pasangan = [(v, pyo.value(v), b) for v, b in pasangan if abs(pyo.value(v) - b) > 1e-12 * max(1, abs(b))]
    if not pasangan:
        return True, 1.0
    solver = get_solver()
    snap = to_json(model, return_dict=True)
    f, langkah, n = 0.0, langkah_awal, 0
    while f < 1 - 1e-12 and n < batas_langkah:
        n += 1
        fb = min(1.0, f + langkah)
        for var, a, b in pasangan:
            var.fix(a + fb * (b - a))
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                ok = pyo.check_optimal_termination(solver.solve(model))
        except Exception:
            ok = False
        if ok:
            f = fb
            snap = to_json(model, return_dict=True)
            langkah = min(langkah * 1.6, 0.5)
        else:
            from_json(model, sd=snap)
            langkah /= 2
            if langkah < langkah_min:
                break
    return f >= 1 - 1e-12, f


def terapkan_dengan_kontinuasi(fsi, pasangan_umpan: list[tuple[Any, float]],
                               input_pengguna: dict[str, dict]) -> list[str]:
    """Terapkan target umpan (pasangan variabel, satuan model) + input pengguna (per key).

    Urutan: batas -> lepas (unfix) -> kunci baru di nilai sekarang -> kontinuasi nilai.
    Melepas lebih dulu menjaga derajat kebebasan saat terjadi "tukar" variabel
    (mis. luas membran dilepas, recovery dikunci).
    """
    peringatan: list[str] = []
    ex = fsi.fs_exp.exports
    pasangan, akan_dikunci = [], []

    for key, baru in input_pengguna.items():
        e = ex.get(key)
        if e is None or not e.is_input or e.is_readonly or not e.obj.is_variable_type():
            peringatan.append(f"Input dilewati: {key}")
            continue
        for sisi, setter in (("lb", e.obj.setlb), ("ub", e.obj.setub)):
            if sisi in baru:
                setter(None if baru[sisi] is None else _ke_satuan_model(e, float(baru[sisi])))
        ingin_fixed = baru.get("fixed", e.obj.fixed)
        if not ingin_fixed:
            e.obj.unfix()
            continue
        akan_dikunci.append(e.obj)
        if baru.get("value") is not None:
            pasangan.append((e.obj, _ke_satuan_model(e, float(baru["value"]))))

    for v in akan_dikunci:
        if not v.fixed:
            v.fix()

    for var, nilai in pasangan_umpan:
        if not var.fixed:
            var.fix()
        pasangan.append((var, float(nilai)))

    ok, f = geser_ke_target(fsi.fs_exp.m, pasangan)
    if not ok:
        raise RuntimeError(
            f"Kontinuasi menuju kondisi target berhenti di {f:.0%}. Kombinasi input/umpan "
            "kemungkinan di luar jangkauan model (infeasible)."
        )
    return peringatan


# ------------------------------------------------------------ model tahap
@dataclass(frozen=True)
class ModelTahap:
    id: str
    fid: str               # id flowsheet untuk terjemahan & diagram
    nama: str
    kelompok: str          # kunci KELOMPOK
    katalog: str           # nama file katalog untuk form input
    opsi: tuple            # opsi build default (tuple of pairs)
    terkunci: tuple = ()   # nama export yang diisi otomatis dari tahap sebelumnya
    keterangan: str = ""
    teruskan: str = "konsentrat"   # aliran yang menjadi umpan tahap berikutnya: "produk" | "konsentrat"
    singkat: str = ""              # label pendek untuk nama skenario


KELOMPOK = [
    ("pretreatment", "Pretreatment (zero-order)"),
    ("softening", "Softening (NF)"),
    ("desal", "Desalinasi RO"),
    ("pemekatan", "Pemekatan brine"),
    ("termal", "Evaporasi termal"),
    ("kristal", "Kristalisasi NaCl"),
    ("lewati", "Lainnya"),
]
NAMA_KELOMPOK = dict(KELOMPOK)

ION_NF = ("Na_+", "K_+", "Ca_2+", "Mg_2+", "SO4_2-", "HCO3_-", "Cl_-")
UMPAN_ZO = ("Feed water mass flowrate", "Feed TDS mass flowrate", "Feed TSS mass flowrate")
UMPAN_RO = ("Feed water mass flowrate", "Feed NaCl mass flowrate")
KELOMPOK_MEMBRAN = ("softening", "desal", "pemekatan")
BATAS_TSS_MEMBRAN_MG_L = 1.0

MODEL: dict[str, ModelTahap] = {
    m.id: m
    for m in [
        ModelTahap("KOAG_ZO", "", "Koagulasi-flokulasi (zero-order)", "pretreatment", "KOAG_ZO", (), UMPAN_ZO,
                   "Unit zero-order WaterTAP CoagulationFlocculationZO: dosis alum & polimer, rapid mix dan bak "
                   "flokulasi (volume & daya dari waktu tinggal dan gradien kecepatan G). Aliran diteruskan utuh; "
                   "flok dipisahkan di clarifier.", "produk", "Koag-flok"),
        ModelTahap("CLARIFIER_ZO", "", "Clarifier (zero-order)", "pretreatment", "CLARIFIER_ZO", (), UMPAN_ZO,
                   "Unit zero-order WaterTAP ClarifierZO: penyisihan TSS ±99 %, lumpur 0,1 % air umpan. "
                   "Garam terlarut (TDS) lolos.", "produk", "Clarifier"),
        ModelTahap("UF_ZO", "", "Ultrafiltrasi UF (zero-order)", "pretreatment", "UF_ZO", (), UMPAN_ZO,
                   "Unit zero-order WaterTAP UltraFiltrationZO: recovery air 95 % (backwash 5 %), penyisihan TSS 97 %, "
                   "energi 0,23 kWh/m³. Garam terlarut (TDS) lolos.", "produk", "UF"),
        ModelTahap("ANTISKALAN_ZO", "", "Antiscalant + cartridge filter (zero-order)", "pretreatment", "ANTISKALAN_ZO",
                   (), UMPAN_ZO,
                   "Unit zero-order WaterTAP ChemicalAdditionZO (antiscalant) lalu CartridgeFiltrationZO (penyisihan "
                   "TSS 90 %). Dosis bawaan WaterTAP 10 mg/L; praktik SWRO umumnya 1–5 mg/L.", "produk", "Antiscalant+CF"),
        ModelTahap("NF_LAUT", "NF", "Nanofiltrasi NF-DSPM-DE (mode air laut)", "softening", "NF_LAUT", (),
                   tuple(f"{i} concentration" for i in ION_NF) + ("Feed volumetric flow rate",),
                   "Simulasi NF multi-ion (tekanan & recovery di-fix). Parameter membran default "
                   "dikalibrasi agar rejeksi sesuai rentang literatur NF air laut (ASUMSI). Batas kesadahan "
                   "produk dinonaktifkan (100.000 mg/L) karena tidak dipakai pada mode simulasi. Permeat diteruskan, "
                   "konsentrat dibuang.", "produk", "NF"),
        ModelTahap("RO_PX", "RO", "SWRO + pressure exchanger", "desal", "RO_PX",
                   (("ERD_type", "pressure_exchanger"),), UMPAN_RO,
                   "RO 0D (NaCl) dengan pressure exchanger dan pompa booster (flowsheet RO with Energy Recovery).",
                   "konsentrat", "RO-PX"),
        ModelTahap("RO_PAT", "RO", "SWRO + pompa sebagai turbin", "desal", "RO",
                   (("ERD_type", "pump_as_turbine"),), UMPAN_RO,
                   "RO 0D (NaCl) dengan energy recovery berupa pompa yang dijalankan sebagai turbin.",
                   "konsentrat", "RO-PAT"),
        ModelTahap("RO_NOERD", "RO", "SWRO tanpa energy recovery", "desal", "RO_NOERD",
                   (("ERD_type", "no_ERD"),), UMPAN_RO,
                   "RO 0D (NaCl) tanpa perangkat pemulihan energi (pembanding).", "konsentrat", "RO"),
        ModelTahap("LSRRO", "LSRRO", "Low-Salt-Rejection RO", "pemekatan", "LSRRO", (), (),
                   "RO bertingkat dengan optimasi LCOW. Konsentrasi & debit umpan diisi otomatis.",
                   "konsentrat", "LSRRO"),
        ModelTahap("OARO", "OARO", "Osmotically Assisted RO", "pemekatan", "OARO", (), UMPAN_RO,
                   "RO berbantuan osmotik bertingkat dengan optimasi LCOW. Recovery sistem diatur lewat opsi.",
                   "konsentrat", "OARO"),
        ModelTahap("ED_PEM", "ED", "Elektrodialisis (pemekatan brine)", "pemekatan", "ED", (),
                   ("Feed solution volume flowrate", "Feed Na_+ molar concentration", "feed Cl_- molar concentration"),
                   "Elektrodialisis satu stack dengan resirkulasi konsentrat. Konsentrat diteruskan ke tahap "
                   "berikutnya; diluat (masih payau) tidak dihitung sebagai air tawar.", "konsentrat", "ED"),
        ModelTahap("MD_PEM", "", "Membrane distillation (pemanas listrik)", "pemekatan", "MD_PEM", (),
                   ("Feed water mass flowrate", "Feed TDS mass flowrate"),
                   "MD dengan resirkulasi, pemanas LISTRIK tanpa pemulihan panas: konsumsi energi sangat tinggi. "
                   "Hanya layak bila tersedia panas buangan; dipakai sebagai pembanding.", "konsentrat", "MD"),
        ModelTahap("MVC", "MVC", "Mechanical Vapor Compression", "termal", "MVC", (),
                   ("Feed mass flow", "Feed TDS mass fraction", "Volumetric recovery"),
                   "Evaporator MVC satu tahap dengan optimasi LCOW. Recovery diatur dari target salinitas brine.",
                   "konsentrat", "MVC"),
        ModelTahap("KRISTAL_WT", "", "Crystallizer NaCl (WaterTAP)", "kristal", "KRISTAL_WT", (),
                   ("Crystallizer feed water mass flowrate", "Crystallizer feed NaCl mass flowrate", "Crystallization yield"),
                   "Model Crystallization WaterTAP (yield di-fix, pemanas uap). Disolve langsung pada debit per "
                   "train karena biaya kapitalnya memiliki skala ekonomi.", "konsentrat", "Kristalisator"),
        ModelTahap("TAMBAK_SURYA", "", "Tambak evaporasi tenaga surya (bukan WaterTAP)", "kristal", "", (), (),
                   "Model sederhana buatan sendiri: luas tambak dari laju evaporasi bersih; energi hanya pemompaan. "
                   "BUKAN model WaterTAP — semua parameter ASUMSI.", "konsentrat", "Tambak"),
        ModelTahap("KRISTAL_SEDERHANA", "", "Kristalisasi (neraca massa sederhana)", "kristal", "", (), (),
                   "Neraca massa dengan yield dan energi spesifik ASUMSI (pembanding cepat).", "konsentrat", "Kristal"),
        ModelTahap("LEWATI", "", "Lewati tahap (tanpa proses)", "lewati", "", (), (),
                   "Aliran diteruskan tanpa perubahan. Berguna sebagai pembanding (dengan vs tanpa suatu tahap).",
                   "konsentrat", "–"),
    ]
}
# Id lama (konfigurasi sebelum v1.3.0) -> id sekarang; None = tahap dihapus dari urutan.
ID_LAMA = {"LEWATI_PRE": None, "LEWATI_PEM": None}


def model_untuk_kelompok(kelompok: str) -> list[ModelTahap]:
    return [m for m in MODEL.values() if m.kelompok == kelompok]


def lewati(model_id: str) -> bool:
    """True bila tahap tidak memproses aliran (pass-through)."""
    m = MODEL.get(model_id)
    return m.kelompok == "lewati" if m else model_id.startswith("LEWATI")


# Parameter rantai (bukan input WaterTAP) — nilai default bertanda ASUMSI di preset.
@dataclass(frozen=True)
class ParameterRantai:
    target_brine_mvc: float = 0.26          # fraksi massa TDS brine keluar MVC
    yield_nacl: float = 0.80                # fraksi NaCl yang mengkristal
    energi_kristal_kwh_t: float = 200.0     # kWh per ton NaCl (ASUMSI)
    capex_kristal_usd_per_t_thn: float = 0.0  # USD per (t/tahun) kapasitas (ASUMSI)
    fraksi_bittern: float = 0.30            # fraksi massa TDS bittern
    cairan_terbawa: float = 0.05            # massa cairan induk yang menempel per massa kristal (ASUMSI)
    evaporasi_bersih_m_thn: float = 1.0     # evaporasi - hujan, tambak surya (ASUMSI)
    efisiensi_tambak: float = 0.7           # fraksi evaporasi bersih yang efektif (ASUMSI)
    capex_tambak_usd_m2: float = 10.0       # biaya konstruksi tambak (ASUMSI)
    energi_tambak_kwh_m3: float = 0.5       # pemompaan brine ke tambak (ASUMSI)


# ------------------------------------------------------- pembangun model
def _diam():
    return contextlib.redirect_stdout(io.StringIO())


def _bangun_nf_laut(build_options=None, **kw):
    from watertap.core.solvers import get_solver
    from watertap.flowsheets.nf_dspmde import nf

    solver = get_solver()
    m = nf.build()
    nf.initialize(m, solver)                       # box problem air payau (DOF = 0)
    fp = m.fs.feed.properties[0]
    fp.flow_vol_phase["Liq"].fix()
    for (_, ion), v in fp.conc_mass_phase_comp.items():
        if ion != "H2O":
            v.fix()
            fp.flow_mol_phase_comp["Liq", ion].unfix()
    fp.flow_mol_phase_comp["Liq", "H2O"].unfix()
    m.fs.product.max_hardness.fix(1e5)             # batas kesadahan tidak dipakai di mode simulasi
    m.fs.feed.properties[0].total_hardness
    m.fs.disposal.properties[0].total_hardness
    return m


def _solve_sim(flowsheet=None):
    from watertap.core.solvers import get_solver

    return get_solver().solve(flowsheet)


def buat_fsi(model: ModelTahap):
    fu.senyapkan_log()
    if model.kelompok == "pretreatment":
        from core import model_zo

        return model_zo.buat_interface(model.id)
    if model.id == "KRISTAL_WT":
        from core import model_kristal

        return model_kristal.buat_interface()
    if model.id == "MD_PEM":
        from core import model_md

        return model_md.buat_interface()
    if model.id == "NF_LAUT":
        from idaes_flowsheet_processor.api import FlowsheetInterface
        from watertap.flowsheets.nf_dspmde import nf_ui

        return FlowsheetInterface(
            name="NF air laut", do_export=nf_ui.export_variables, do_build=_bangun_nf_laut,
            do_solve=_solve_sim,
            build_options={"Bypass": {"name": "Bypass", "values_allowed": ["false"], "value": "false"},
                           "ConcentrationPolarization": {"name": "ConcentrationPolarization",
                                                         "values_allowed": ["calculated"], "value": "calculated"}},
        )
    return fu.buat_interface(model.fid)


def _opsi_build(model: ModelTahap, umpan: Aliran, opsi_pengguna: dict) -> dict:
    opsi = dict(model.opsi)
    opsi.update(opsi_pengguna or {})
    if model.id == "LSRRO":
        if not 1 <= umpan.konsentrasi_g_L <= 100:
            raise ValueError(
                f"Konsentrasi umpan LSRRO {umpan.konsentrasi_g_L:.1f} g/L di luar rentang model "
                "WaterTAP (1–100 g/L). Ubah recovery SWRO."
            )
        opsi["FeedNaClConcentration"] = umpan.konsentrasi_g_L   # kg/m³
        opsi["FeedFlowRate"] = 1e-3                              # debit acuan m³/s
    return opsi


def _pasangan_umpan(model: ModelTahap, fsi, umpan: Aliran, param: ParameterRantai) -> list[tuple[Any, float]]:
    """Variabel umpan model (yang di-fix) dan targetnya dalam SATUAN MODEL.

    Debit air model tetap di nilai acuannya; hanya komposisi yang digeser. Faktor skala
    (jumlah modul paralel) dihitung kemudian dari rasio debit air.
    """
    from pyomo.environ import value

    fs = fsi.fs_exp.obj
    if model.kelompok == "pretreatment":
        # Zero-order: disolve langsung pada debit per train (biaya mengikuti hukum pangkat debit).
        from core.model_zo import setel_densitas

        setel_densitas(fsi.fs_exp.m, umpan.massa_kg_jam / umpan.debit)
        f = fs.feed
        return [(f.flow_mass_comp[0, "H2O"], umpan.air_kg_jam / 3600),
                (f.flow_mass_comp[0, "tds"], umpan.tds_kg_jam / 3600),
                (f.flow_mass_comp[0, "tss"], max(umpan.tss_kg_jam / 3600, 1e-10))]
    if model.id == "KRISTAL_WT":
        # Disolve langsung pada debit sebenarnya (skala 1) karena biaya kapital tidak linear.
        c = fs.crystallizer
        return [(c.inlet.flow_mass_phase_comp[0, "Liq", "H2O"], umpan.air_kg_jam / 3600),
                (c.inlet.flow_mass_phase_comp[0, "Liq", "NaCl"], umpan.tds_kg_jam / 3600),
                (c.crystallization_yield["NaCl"], param.yield_nacl * umpan.fraksi_nacl_tds())]
    fp = fs.feed.properties[0]
    if model.id == "NF_LAUT":
        komp = dict(umpan.komposisi)
        if not komp:
            raise ValueError("NF membutuhkan komposisi ion umpan.")
        # Model NF memakai densitas konstan 1000 kg/m³: air = 1000 - ΣC. Pilih ΣC agar
        # rasio TDS/air di model sama persis dengan aliran umpan (neraca massa tertutup).
        r = umpan.tds_kg_jam / umpan.air_kg_jam
        total_kg_m3 = 1000.0 * r / (1 + r)
        return [(fp.conc_mass_phase_comp["Liq", i], max(komp.get(i, 0.0) * total_kg_m3, 1e-6)) for i in ION_NF]
    if model.fid in ("RO", "LSRRO", "OARO"):
        air = value(fp.flow_mass_phase_comp["Liq", "H2O"])
        return [(fp.flow_mass_phase_comp["Liq", "NaCl"], air * umpan.tds_kg_jam / umpan.air_kg_jam)]
    if model.id == "MD_PEM":
        air = value(fp.flow_mass_phase_comp["Liq", "H2O"])
        return [(fp.flow_mass_phase_comp["Liq", "TDS"], air * umpan.tds_kg_jam / umpan.air_kg_jam)]
    if model.id == "ED_PEM":
        # MCAS Na⁺/Cl⁻: TDS dianggap NaCl; debit air model tetap (acuan), mol NaCl mengikuti rasio TDS/air.
        air = value(fp.flow_mol_phase_comp["Liq", "H2O"]) * value(fp.params.mw_comp["H2O"])
        mol_nacl = air * umpan.tds_kg_jam / umpan.air_kg_jam / (MW_NACL / 1000)
        return [(fp.flow_mol_phase_comp["Liq", "Na_+"], mol_nacl), (fp.flow_mol_phase_comp["Liq", "Cl_-"], mol_nacl)]
    if model.id == "MVC":
        w = umpan.fraksi_massa
        if w >= param.target_brine_mvc:
            raise ValueError(f"Salinitas umpan MVC ({w:.3f}) sudah ≥ target brine ({param.target_brine_mvc}).")
        return [(fp.mass_frac_phase_comp["Liq", "TDS"], w), (fs.recovery[0], 1 - w / param.target_brine_mvc)]
    return []


def _massa_komponen(sb) -> dict[str, float]:
    """Laju massa tiap komponen (kg/s) dari VARIABEL STATE blok properti.

    Properti seperti flow_mass_phase_comp pada paket MCAS bersifat on-demand: jika
    baru diakses setelah solve, nilainya hanya tebakan awal. Variabel state selalu ter-solve.
    """
    from pyomo.environ import value

    state = sb.define_state_vars()
    hasil: dict[str, float] = {}
    if "flow_mass_comp" in state:                                  # paket properti zero-order
        return {j: value(v) for j, v in state["flow_mass_comp"].items()}
    if "flow_mass_phase_comp" in state:
        for (_, j), v in state["flow_mass_phase_comp"].items():   # dijumlah lintas fase (cair/padat/uap)
            hasil[j] = hasil.get(j, 0.0) + value(v)
        return hasil
    if "flow_mol_phase_comp" in state:
        for (_, j), v in state["flow_mol_phase_comp"].items():
            hasil[j] = hasil.get(j, 0.0) + value(v) * value(sb.params.mw_comp[j])
        return hasil
    raise ValueError(f"Variabel state aliran tidak dikenali: {list(state)}")


def _aliran_dari_blok(nama: str, sb, komposisi, skala: float, jenis: str = "proses") -> Aliran:
    m = _massa_komponen(sb)
    air = m.pop("H2O", 0.0)
    tss = m.pop("tss", 0.0)
    return Aliran(nama, air * 3600 * skala, sum(m.values()) * 3600 * skala, komposisi,
                  tss_kg_jam=tss * 3600 * skala, jenis=jenis)


def _komposisi_dari_blok(sb) -> tuple:
    massa = _massa_komponen(sb)
    massa.pop("H2O", None)
    total = sum(massa.values())
    return tuple((j, m / total) for j, m in massa.items()) if total else ()


def _baca_hasil(model: ModelTahap, fsi, umpan: Aliran, hasil: HasilTahap) -> None:
    from pyomo.environ import value

    fs = fsi.fs_exp.obj
    c = fs.costing
    blok_umpan = fs.crystallizer.properties_in[0] if model.id == "KRISTAL_WT" else fs.feed.properties[0]
    air_model_kg_jam = _massa_komponen(blok_umpan)["H2O"] * 3600
    k = umpan.air_kg_jam / air_model_kg_jam
    hasil.faktor_skala = k

    komp = umpan.komposisi
    if model.kelompok == "pretreatment":
        hasil.produk = _aliran_dari_blok(f"Air terolah {model.singkat}", fs.produk.properties[0], komp, k)
        if hasattr(fs, "limbah"):
            hasil.konsentrat = _aliran_dari_blok(f"Limbah {model.singkat} (lumpur/backwash)", fs.limbah.properties[0],
                                                 komp, k, "limbah")
    elif model.id == "KRISTAL_WT":
        kr = fs.crystallizer
        hasil.kristal_kg_jam = value(kr.solids.flow_mass_phase_comp[0, "Sol", "NaCl"]) * 3600 * k
        hasil.produk = _aliran_dari_blok("Kondensat kristalisator", kr.properties_vapor[0], komp, k, "air_tawar")
        hasil.konsentrat = _aliran_dari_blok("Bittern", kr.properties_out[0], komp, k, "bittern")
        hasil.panas_kw = value(kr.work_mechanical[0]) * k
    elif model.id == "NF_LAUT":
        prod_b, kons_b = fs.product.properties[0], fs.disposal.properties[0]
        hasil.produk = _aliran_dari_blok("Permeat NF", prod_b, _komposisi_dari_blok(prod_b), k)
        hasil.konsentrat = _aliran_dari_blok("Konsentrat NF (dibuang)", kons_b, _komposisi_dari_blok(kons_b), k, "limbah")
    elif model.id == "ED_PEM":
        hasil.produk = _aliran_dari_blok("Diluat ED (payau)", fs.prod.properties[0], komp, k, "diluat")
        hasil.konsentrat = _aliran_dari_blok("Konsentrat ED", fs.disp.properties[0], komp, k, "brine")
    elif model.id == "MD_PEM":
        hasil.produk = _aliran_dari_blok("Air tawar MD", fs.permeate.properties[0], komp, k, "air_tawar")
        hasil.konsentrat = _aliran_dari_blok("Brine MD", fs.reject.properties[0], komp, k, "brine")
    elif model.fid in ("RO", "LSRRO", "OARO"):
        label = {"RO": "SWRO", "LSRRO": "LSRRO", "OARO": "OARO"}[model.fid]
        hasil.produk = _aliran_dari_blok(f"Air tawar {label}", fs.product.properties[0], komp, k, "air_tawar")
        hasil.konsentrat = _aliran_dari_blok(f"Brine {label}", fs.disposal.properties[0], komp, k, "brine")
    elif model.id == "MVC":
        hasil.produk = _aliran_dari_blok("Distilat MVC", fs.distillate.properties[0], komp, k, "air_tawar")
        hasil.konsentrat = _aliran_dari_blok("Brine MVC", fs.brine.properties[0], komp, k, "brine")

    hasil.daya_kw = value(c.aggregate_flow_electricity) * k
    hasil.capex_usd = value(c.total_capital_cost) * k
    # WaterTAP: OPEX = tetap + variabel unit + Σ biaya aliran (pada operasi 100 %) × faktor utilisasi.
    # Listrik dihitung terpisah dalam Rupiah (daya × jam operasi); biaya aliran lain (uap, bahan kimia)
    # disimpan per jam operasi agar ikut jam operasi plant, bukan faktor utilisasi bawaan WaterTAP.
    aliran = {f: value(v) for f, v in c.aggregate_flow_costs.items()}
    hasil.opex_lain_usd_thn = (value(c.total_operating_cost) - sum(aliran.values()) * value(c.utilization_factor)) * k
    hasil.opex_aliran_usd_jam = sum(v for f, v in aliran.items() if f != "electricity") / 8760 * k
    hasil.sec_kwh_m3 = value(c.specific_energy_consumption) if hasattr(c, "specific_energy_consumption") else None
    hasil.lcow_usd_m3 = value(c.LCOW) if hasattr(c, "LCOW") else None
    hasil.keluaran = fu.daftar_export(fsi)
    try:                                      # detail tidak boleh menggagalkan rantai
        from core.detail_model import detail_tahap

        hasil.detail = detail_tahap(model.id, fs)
    except Exception:
        hasil.detail = None
    try:                                      # flowchart juga tidak boleh menggagalkan rantai
        from core.flowchart import topologi

        hasil.topologi = topologi(fs, k)
    except Exception:
        hasil.topologi = None


def _pesan_galat(exc: Exception) -> str:
    return f"{type(exc).__name__}: {str(exc).splitlines()[0] if str(exc) else ''}"[:400]


def jalankan_tahap(model_id: str, umpan: Aliran, input_pengguna: dict | None = None,
                   opsi_pengguna: dict | None = None, param: ParameterRantai | None = None,
                   wadah_fsi: dict | None = None) -> HasilTahap:
    """Jalankan satu tahap rantai dari awal (bangun model). Tidak pernah melempar exception.

    Jika `wadah_fsi` diberikan, model yang sudah ter-solve disimpan di sana
    (wadah_fsi[model_id]) agar bisa dipakai ulang secara hangat (lihat jalankan_tahap_hangat).
    """
    param = param or ParameterRantai()
    model = MODEL[model_id]
    t0 = time.perf_counter()
    hasil = HasilTahap(model.kelompok, model_id, model.nama, False, "", umpan=umpan)

    if lewati(model_id):
        hasil.sukses, hasil.pesan = True, "Tahap dilewati."
        hasil.konsentrat = replace(umpan, nama=f"{umpan.nama} (diteruskan)")
        return hasil
    if model_id == "KRISTAL_SEDERHANA":
        return _kristalisasi_sederhana(umpan, param, hasil, t0)
    if model_id == "TAMBAK_SURYA":
        return _tambak_surya(umpan, param, hasil, t0)

    try:
        fsi = buat_fsi(model)
        opsi = _opsi_build(model, umpan, opsi_pengguna or {})
        with _diam():
            b = fu.bangun(fsi, opsi)
        if not b.sukses:
            raise RuntimeError(b.pesan)
        _terapkan_selesaikan_baca(model, fsi, umpan, input_pengguna or {}, param, hasil)
        if wadah_fsi is not None:
            wadah_fsi[model_id] = fsi
    except Exception as exc:
        hasil.pesan = _pesan_galat(exc)
    hasil.waktu_detik = time.perf_counter() - t0
    return hasil


def _terapkan_selesaikan_baca(model, fsi, umpan, input_pengguna, param, hasil) -> None:
    pasangan = _pasangan_umpan(model, fsi, umpan, param)
    with _diam():
        hasil.peringatan += terapkan_dengan_kontinuasi(fsi, pasangan, input_pengguna)
        s = fu.selesaikan(fsi)
    if not s.sukses:
        raise RuntimeError(s.pesan)
    _baca_hasil(model, fsi, umpan, hasil)
    if model.kelompok in KELOMPOK_MEMBRAN and umpan.tss_mg_L > BATAS_TSS_MEMBRAN_MG_L:
        hasil.peringatan.append(
            f"TSS umpan {umpan.tss_mg_L:.1f} mg/L. Model membran WaterTAP tidak menghitung fouling; umpan membran "
            "umumnya perlu TSS < ±1 mg/L (SDI < 3–5). Tambahkan pretreatment (clarifier/UF/cartridge) sebelum tahap ini.")
    if hasil.kristal_kg_jam > 0:
        hasil.kemurnian_persen = perkiraan_kemurnian(umpan, hasil.kristal_kg_jam, hasil.konsentrat, param.cairan_terbawa)
        hasil.asumsi.append(f"Kemurnian: gipsum ikut mengendap, cairan induk terbawa {param.cairan_terbawa:.0%} massa kristal")
    hasil.sukses, hasil.pesan = True, "Solusi optimal ditemukan."


def jalankan_tahap_hangat(fsi, model_id: str, umpan: Aliran, input_pengguna: dict | None = None,
                          param: ParameterRantai | None = None) -> HasilTahap:
    """Hitung ulang tahap memakai model yang SUDAH ter-solve (warm start, tanpa bangun ulang).

    Dipakai parameter sweep: titik baru dicapai dengan kontinuasi dari titik sebelumnya.
    Jika gagal, keadaan model dikembalikan seperti sebelum pemanggilan.
    """
    from idaes.core.util.model_serializer import from_json, to_json

    param = param or ParameterRantai()
    model = MODEL[model_id]
    t0 = time.perf_counter()
    hasil = HasilTahap(model.kelompok, model_id, model.nama, False, "", umpan=umpan)
    snap = to_json(fsi.fs_exp.m, return_dict=True)
    try:
        _terapkan_selesaikan_baca(model, fsi, umpan, input_pengguna or {}, param, hasil)
    except Exception as exc:
        from_json(fsi.fs_exp.m, sd=snap)
        hasil.sukses, hasil.pesan = False, _pesan_galat(exc)
    hasil.waktu_detik = time.perf_counter() - t0
    return hasil


MW_GIPSUM = 172.17   # CaSO4·2H2O
MW_CASO4 = 136.14


def perkiraan_kemurnian(umpan: Aliran, kristal_kg_jam: float, bittern: Aliran | None, cairan_terbawa: float) -> float | None:
    """Perkiraan kasar kemurnian NaCl kristal (% berat kering).

    Pengotor = gipsum (CaSO4·2H2O) yang dianggap seluruhnya ikut mengendap bersama garam
    + garam non-NaCl dari cairan induk (bittern) yang menempel pada kristal.
    Komposisi ion setelah NF dianggap tetap sepanjang rantai (asumsi).
    """
    komp = dict(umpan.komposisi)
    if kristal_kg_jam <= 0 or not komp:
        return None
    tds = umpan.tds_kg_jam
    mol_ca = tds * komp.get("Ca_2+", 0) / MW_ION["Ca_2+"]
    mol_so4 = tds * komp.get("SO4_2-", 0) / MW_ION["SO4_2-"]
    gipsum = min(mol_ca, mol_so4) * MW_GIPSUM
    pengotor_terbawa = 0.0
    if bittern is not None and bittern.massa_kg_jam > 0:
        non_nacl = max(0.0, tds * (1 - umpan.fraksi_nacl_tds()) - min(mol_ca, mol_so4) * MW_CASO4)
        pengotor_terbawa = cairan_terbawa * kristal_kg_jam * non_nacl / bittern.massa_kg_jam
    return 100 * kristal_kg_jam / (kristal_kg_jam + gipsum + pengotor_terbawa)


def _tambak_surya(umpan: Aliran, p: ParameterRantai, hasil: HasilTahap, t0: float) -> HasilTahap:
    """Tambak evaporasi tenaga surya — model sederhana buatan sendiri (bukan WaterTAP)."""
    nacl_masuk = umpan.tds_kg_jam * umpan.fraksi_nacl_tds()
    kristal = p.yield_nacl * nacl_masuk
    tds_bittern = umpan.tds_kg_jam - kristal
    air_bittern = min(umpan.air_kg_jam, tds_bittern * (1 - p.fraksi_bittern) / p.fraksi_bittern)
    uap = umpan.air_kg_jam - air_bittern
    # Volume tahunan untuk operasi kontinu (8760 jam); hitung_plant mengoreksi ke jam operasi plant.
    uap_m3_thn = uap * 8760 / 1000
    luas_m2 = uap_m3_thn / (p.evaporasi_bersih_m_thn * p.efisiensi_tambak)
    hasil.basis_8760_jam = True
    hasil.kristal_kg_jam = kristal
    hasil.produk = Aliran("Penguapan ke atmosfer", uap, 0.0, umpan.komposisi, jenis="penguapan")
    hasil.konsentrat = Aliran("Bittern", air_bittern, tds_bittern, umpan.komposisi, jenis="bittern")
    hasil.luas_tambak_ha = luas_m2 / 1e4
    hasil.daya_kw = p.energi_tambak_kwh_m3 * umpan.debit
    hasil.capex_usd = luas_m2 * p.capex_tambak_usd_m2
    hasil.kemurnian_persen = perkiraan_kemurnian(umpan, kristal, hasil.konsentrat, p.cairan_terbawa)
    hasil.asumsi += [f"Evaporasi bersih {p.evaporasi_bersih_m_thn:g} m/tahun × efisiensi {p.efisiensi_tambak:.0%}",
                     f"Biaya tambak {p.capex_tambak_usd_m2:g} USD/m²", f"Yield NaCl {p.yield_nacl:.0%}",
                     "Air yang menguap hilang ke atmosfer (bukan produk air tawar)"]
    hasil.sukses, hasil.pesan = True, "Neraca tambak surya dihitung (model sederhana, bukan WaterTAP)."
    hasil.waktu_detik = time.perf_counter() - t0
    return hasil


def _kristalisasi_sederhana(umpan: Aliran, p: ParameterRantai, hasil: HasilTahap, t0: float) -> HasilTahap:
    nacl_masuk = umpan.tds_kg_jam * umpan.fraksi_nacl_tds()
    kristal = p.yield_nacl * nacl_masuk
    tds_bittern = umpan.tds_kg_jam - kristal
    air_bittern = tds_bittern * (1 - p.fraksi_bittern) / p.fraksi_bittern
    if air_bittern > umpan.air_kg_jam:
        air_bittern = umpan.air_kg_jam
        hasil.peringatan.append("Air umpan tidak cukup untuk bittern pada fraksi target; bittern lebih pekat.")
    uap = umpan.air_kg_jam - air_bittern
    hasil.kristal_kg_jam = kristal
    hasil.produk = Aliran("Kondensat kristalisator", uap, 0.0, umpan.komposisi, jenis="air_tawar")
    hasil.konsentrat = Aliran("Bittern", air_bittern, tds_bittern, umpan.komposisi, jenis="bittern")
    hasil.daya_kw = p.energi_kristal_kwh_t * kristal / 1000
    hasil.capex_usd = p.capex_kristal_usd_per_t_thn * kristal / 1000 * 8760
    hasil.kemurnian_persen = perkiraan_kemurnian(umpan, kristal, hasil.konsentrat, p.cairan_terbawa)
    hasil.sec_kwh_m3 = None
    hasil.asumsi += [f"Yield NaCl {p.yield_nacl:.0%}", f"Energi {p.energi_kristal_kwh_t:g} kWh/t NaCl",
                     f"Bittern {p.fraksi_bittern:.0%} TDS"]
    hasil.sukses, hasil.pesan = True, "Neraca massa kristalisasi dihitung."
    hasil.waktu_detik = time.perf_counter() - t0
    return hasil


# ------------------------------------------------------------------ rantai
@dataclass
class SpesifikasiTahap:
    """Satu posisi dalam urutan rantai: model + input/opsi khusus posisi ini."""
    model: str
    input: dict[str, dict] = field(default_factory=dict)     # key export -> {value, fixed, lb, ub}
    opsi: dict = field(default_factory=dict)                 # opsi build -> nilai


@dataclass
class KonfigurasiRantai:
    ion_mg_L: dict[str, float]
    debit_basis_m3_jam: float = 500.0          # kapasitas satu train
    tahap: list[SpesifikasiTahap] = field(default_factory=list)   # urutan tahap (posisi 1..n)
    param: ParameterRantai = field(default_factory=ParameterRantai)
    tss_mg_L: float = 0.0                      # padatan tersuspensi air laut

    @property
    def model(self) -> tuple[str, ...]:
        """Id model per posisi (untuk label skenario)."""
        return tuple(t.model for t in self.tahap)


@dataclass
class HasilRantai:
    tahap: list[HasilTahap]
    sukses: bool
    pesan: str
    umpan: Aliran


def aliran_ke_tahap_berikut(h: HasilTahap) -> Aliran | None:
    """Aliran yang menjadi umpan tahap berikutnya (lihat ModelTahap.teruskan)."""
    m = MODEL.get(h.model_id)
    return h.produk if m is not None and m.teruskan == "produk" else h.konsentrat


def label_tahap(h: HasilTahap) -> str:
    return f"{h.posisi} · {h.nama_model}" if h.posisi else h.nama_model


def jalankan_rantai(konfig: KonfigurasiRantai, kemajuan: Callable[[str, float], None] | None = None,
                    jalankan: Callable[..., HasilTahap] = jalankan_tahap) -> HasilRantai:
    umpan = aliran_air_laut(konfig.debit_basis_m3_jam, konfig.ion_mg_L, tss_mg_L=konfig.tss_mg_L)
    if not konfig.tahap:
        return HasilRantai([], False, "Belum ada tahap dalam rantai.", umpan)
    aliran, hasil, n = umpan, [], len(konfig.tahap)
    for i, t in enumerate(konfig.tahap, start=1):
        if t.model not in MODEL:
            return HasilRantai(hasil, False, f"Tahap {i}: model {t.model} tidak dikenal.", umpan)
        if kemajuan:
            kemajuan(f"Tahap {i}/{n}: {MODEL[t.model].nama}", (i - 1) / n)
        h = replace(jalankan(t.model, aliran, t.input, t.opsi, konfig.param), posisi=i)
        hasil.append(h)
        if not h.sukses:
            return HasilRantai(hasil, False, f"Tahap {i} ({h.nama_model}) gagal: {h.pesan}", umpan)
        aliran = aliran_ke_tahap_berikut(h)
        if aliran is None and i < n:
            return HasilRantai(hasil, False, f"Tahap {i} ({h.nama_model}) tidak menghasilkan aliran untuk tahap "
                                             "berikutnya.", umpan)
    if kemajuan:
        kemajuan("Selesai", 1.0)
    return HasilRantai(hasil, True, "Rantai berhasil dihitung.", umpan)


def periksa_urutan(model: tuple[str, ...] | list[str]) -> list[tuple[str, str]]:
    """Catatan susunan tahap sebelum dijalankan: [(tingkat "error"|"warning"|"info", pesan)]."""
    catatan: list[tuple[str, str]] = []
    if not model:
        return [("error", "Belum ada tahap. Tambahkan minimal satu tahap.")]
    kel = [MODEL[m].kelompok for m in model]
    if "kristal" not in kel:
        catatan.append(("warning", "Tidak ada tahap kristalisasi: rantai tidak menghasilkan NaCl, sehingga jumlah train, "
                                   "biaya per ton, dan payback tidak bisa dihitung."))
    elif kel.index("kristal") < len(kel) - 1:
        catatan.append(("info", f"Tahap setelah kristalisasi (posisi {kel.index('kristal') + 2} dst.) menerima bittern."))
    pemekat = [i for i, k in enumerate(kel) if k in ("desal", "pemekatan", "termal", "kristal")]
    for i, k in enumerate(kel):
        if k == "softening" and pemekat and pemekat[0] < i:
            catatan.append(("warning", f"Tahap {i + 1} (NF) menerima brine yang sudah dipekatkan. Model NF dikalibrasi untuk "
                                       "air laut; konvergensi pada salinitas tinggi tidak dijamin."))
        if k == "pretreatment" and any(j < i for j, kk in enumerate(kel) if kk in KELOMPOK_MEMBRAN + ("termal",)):
            catatan.append(("info", f"Tahap {i + 1} ({MODEL[model[i]].nama}) berada setelah membran/evaporator; unit "
                                    "pretreatment biasanya ditempatkan sebelum membran."))
    return catatan


# --------------------------------------------------------------- neraca
def neraca_massa(r: HasilRantai) -> list[dict]:
    """Cek neraca air & TDS per tahap dan keseluruhan (galat relatif, %)."""
    baris = []

    def galat(masuk, keluar):
        return 0.0 if masuk == 0 else 100 * (keluar - masuk) / masuk

    for h in r.tahap:
        if not h.sukses or h.umpan is None or lewati(h.model_id):
            continue
        keluar = [a for a in (h.produk, h.konsentrat) if a is not None]
        air_out = sum(a.air_kg_jam for a in keluar)
        tds_out = sum(a.tds_kg_jam for a in keluar) + h.kristal_kg_jam
        baris.append({"Tahap": label_tahap(h),
                      "Galat air (%)": galat(h.umpan.air_kg_jam, air_out),
                      "Galat TDS (%)": galat(h.umpan.tds_kg_jam, tds_out)})
    keluar_akhir = keluaran_akhir(r)
    air_out = sum(a.air_kg_jam for a in keluar_akhir)
    tds_out = sum(a.tds_kg_jam for a in keluar_akhir) + sum(h.kristal_kg_jam for h in r.tahap)
    baris.append({"Tahap": "Keseluruhan plant",
                  "Galat air (%)": galat(r.umpan.air_kg_jam, air_out),
                  "Galat TDS (%)": galat(r.umpan.tds_kg_jam, tds_out)})
    return baris


def keluaran_akhir(r: HasilRantai) -> list[Aliran]:
    """Semua aliran yang meninggalkan plant (tidak diteruskan ke tahap berikutnya)."""
    hasil = []
    for i, h in enumerate(r.tahap):
        if not h.sukses:
            continue
        diteruskan = aliran_ke_tahap_berikut(h) if i < len(r.tahap) - 1 else None
        for a in (h.produk, h.konsentrat):
            if a is not None and a is not diteruskan:
                hasil.append(a)
    return hasil


def air_tawar_kg_jam(r: HasilRantai) -> float:
    """Air tawar produk: semua aliran berjenis air_tawar yang meninggalkan plant."""
    return sum(a.massa_kg_jam for a in keluaran_akhir(r) if a.jenis == "air_tawar")


def debit_keluar_m3_jam(r: HasilRantai, *jenis: str) -> float:
    """Total debit aliran keluar plant (basis) untuk jenis tertentu."""
    return sum(a.debit for a in keluaran_akhir(r) if a.jenis in jenis)


def kristal_kg_jam(r: HasilRantai) -> float:
    return sum(h.kristal_kg_jam for h in r.tahap)
