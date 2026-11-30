"""Flowchart rantai proses (bahasa DOT Graphviz, dirender `st.graphviz_chart`).

Sumber topologi
---------------
* Model WaterTAP: simpul = blok unit (pompa, membran, PX, evaporator, ...) dan panah = Arc
  (pyomo.network) — persis sambungan yang dipakai dalam perhitungan. Nilai tiap panah dibaca dari
  blok state port asalnya setelah model ter-solve (basis 1 train, sudah × faktor skala).
* Unit yang tidak punya Arc umpan/keluaran (kristalisator WaterTAP berupa satu unit) dilengkapi
  simpul batas dari nama port-nya (inlet, outlet, solids, vapor).
* Model buatan sendiri (tambak surya, kristalisasi sederhana) tidak punya flowsheet: flowchart
  dibangkitkan dari logika neraca massanya (core/rantai.py).

Jumlah
------
Setiap tahap dipasang pada N train identik (N = ROUNDUP(F), F = kebutuhan plant ÷ kapasitas
basis). Nilai per train = basis × F/N. Jumlah pressure vessel (PV) dan unit pressure exchanger
memakai rumus & asumsi yang sama dengan Excel perhitungan: elemen 8" 37 m²; 7 elemen/PV untuk
SWRO & LSRRO, 6 elemen/PV untuk NF; PX 68 m³/jam per unit.
"""
from __future__ import annotations

import html
import math
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

LUAS_ELEMEN_M2 = 37.0
ELEMEN_PER_PV = {"nf": 6, "ro": 7}
KAPASITAS_PX_M3_JAM = 68.0

# (pola nama kelas unit, jenis) — dicocokkan berurutan pada nama kelas tanpa awalan _Scalar/akhiran Data
_KELAS = (
    ("Feed", "umpan"), ("Product", "keluar"), ("StateJunction", "lewat"), ("Translator", "lewat"),
    ("PressureExchanger", "px"), ("EnergyRecoveryDevice", "erd"), ("Compressor", "kompresor"), ("Pump", "pompa"),
    ("OsmoticallyAssisted", "oaro"), ("ReverseOsmosis", "ro"), ("Nanofiltration", "nf"), ("Electrodialysis", "ed"),
    ("MembraneDistillation", "md"), ("HeatExchanger", "hx"), ("Evaporator", "evaporator"), ("Condenser", "kondenser"),
    ("Heater", "pemanas"), ("Crystallization", "kristalisator"), ("Mixer", "mixer"), ("Separator", "splitter"),
    ("CoagulationFlocculationZO", "koagulasi"), ("ClarifierZO", "clarifier"), ("UltraFiltrationZO", "uf"),
    ("ChemicalAdditionZO", "kimia"), ("CartridgeFiltrationZO", "cartridge"),
)
_LABEL_JENIS = {
    "pompa": "Pompa", "kompresor": "Kompresor", "erd": "Energy recovery device", "px": "Pressure exchanger",
    "ro": "Membran RO", "nf": "Membran NF", "oaro": "Modul OARO", "ed": "Stack elektrodialisis", "md": "Modul MD",
    "hx": "Penukar panas", "evaporator": "Evaporator", "kondenser": "Kondenser", "pemanas": "Pemanas",
    "kristalisator": "Kristalisator", "mixer": "Mixer", "splitter": "Splitter", "koagulasi": "Koagulasi-flokulasi",
    "clarifier": "Clarifier", "uf": "Ultrafiltrasi", "kimia": "Dosing bahan kimia", "cartridge": "Cartridge filter",
    "tambak": "Tambak evaporasi", "lain": "Unit",
}
# nama blok WaterTAP (tanpa indeks) -> label Bahasa Indonesia; {i} = indeks tahap
_LABEL_BLOK = {
    "P1": "Pompa tekanan tinggi", "P2": "Pompa booster PX", "S1": "Splitter umpan", "M1": "Mixer",
    "PXR": "Pressure exchanger", "RO": "Membran RO", "ERD": "Pompa-turbin (ERD)",
    "PrimaryPumps": "Pompa primer {i}", "BoosterPumps": "Pompa booster {i}", "Mixers": "Mixer {i}",
    "ROUnits": "RO tahap {i}", "EnergyRecoveryDevices": "ERD {i}", "OAROUnits": "OARO tahap {i}",
    "RecyclePumps": "Pompa resirkulasi {i}", "Separators": "Splitter purge {i}", "ProductSeparator": "Splitter produk",
    "WasteMixer": "Mixer limbah", "pump": "Pompa NF", "nfUnit": "Membran NF",
    "sepa0": "Splitter umpan", "mix0": "Mixer konsentrat", "pump0": "Pompa konsentrat", "pump1": "Pompa diluat",
    "EDstack": "Stack elektrodialisis", "sepa1": "Splitter konsentrat",
    "pump_feed": "Pompa umpan", "mixer": "Mixer resirkulasi", "hx": "HX pemulihan panas", "pump_brine": "Pompa brine",
    "heater": "Pemanas listrik", "MD": "Modul membrane distillation", "separator_concentrate": "Splitter konsentrat",
    "separator_permeate": "Splitter permeat", "pump_permeate": "Pompa permeat", "chiller": "Pendingin",
    "separator_feed": "Splitter umpan", "hx_distillate": "HX distilat", "hx_brine": "HX brine",
    "mixer_feed": "Mixer umpan", "evaporator": "Evaporator", "compressor": "Kompresor uap", "condenser": "Kondenser",
    "pump_distillate": "Pompa distilat", "crystallizer": "Kristalisator NaCl",
    "koagulasi": "Koagulasi-flokulasi", "clarifier": "Clarifier", "uf": "Ultrafiltrasi (UF)",
    "antiskalan": "Dosing antiscalant", "cartridge": "Cartridge filter",
}
# nama simpul batas (blok Product / port unit tanpa Arc) -> peran aliran di HasilTahap
_PERAN = {"produk": "produk", "product": "produk", "prod": "produk", "permeate": "produk", "distillate": "produk",
          "vapor": "produk", "limbah": "konsentrat", "disposal": "konsentrat", "disp": "konsentrat",
          "reject": "konsentrat", "brine": "konsentrat", "outlet": "konsentrat", "solids": "kristal"}
# nama port asal -> keterangan singkat di panah
_PORT = {"permeate": "permeat", "retentate": "retentat", "treated": "air terolah", "byproduct": "lumpur / backwash",
         "outlet_vapor": "uap", "outlet_brine": "brine", "brine_outlet": "brine", "feed_outlet": "umpan bertekanan",
         "permeate_outlet": "permeat", "outlet_diluate": "diluat", "outlet_concentrate": "konsentrat",
         "hot_ch_outlet": "konsentrat panas", "cold_ch_outlet": "permeat + pendingin", "vapor": "uap",
         "solids": "kristal NaCl", "purge": "purge", "makeup2": "make-up", "makeup3": "make-up", "recycle": "resirkulasi",
         "reject": "buang", "to_disp": "buang", "upstream": "", "outlet": ""}

GAYA_ALIRAN = {"air_tawar": "Air tawar (produk)", "limbah": "Limbah / konsentrat dibuang", "brine": "Brine keluar plant",
               "bittern": "Bittern", "penguapan": "Penguapan ke atmosfer", "diluat": "Diluat (payau)",
               "proses": "Aliran keluar"}
WARNA_KELOMPOK = {"pretreatment": "#d1fae5", "softening": "#ede9fe", "desal": "#dbeafe", "pemekatan": "#e0e7ff",
                  "termal": "#ffedd5", "kristal": "#fef3c7", "lewati": "#f1f5f9"}
WARNA_JENIS = {
    "pompa": "#fde68a", "kompresor": "#fde68a", "erd": "#fde68a", "px": "#fde68a",
    "ro": "#bfdbfe", "nf": "#ddd6fe", "oaro": "#c7d2fe", "ed": "#c7d2fe", "md": "#c7d2fe",
    "uf": "#bbf7d0", "cartridge": "#bbf7d0", "koagulasi": "#bbf7d0", "clarifier": "#bbf7d0", "kimia": "#d9f99d",
    "hx": "#fed7aa", "evaporator": "#fed7aa", "kondenser": "#fed7aa", "pemanas": "#fed7aa", "kristalisator": "#fde68a",
    "tambak": "#fef3c7", "mixer": "#e5e7eb", "splitter": "#e5e7eb", "lain": "#f1f5f9",
}
MEMBRAN = ("ro", "nf", "oaro", "ed", "md", "uf", "cartridge")
FONT = "Arial"
LEGENDA = ("**Panah:** biru = air tawar (< 2 g/L) · hijau tosca = larutan garam proses · merah = limbah/brine dibuang · "
           "oranye putus-putus = uap · cokelat tebal = kristal NaCl · abu-abu tipis = train paralel identik. "
           "**Kotak:** garis ganda = membran/filter · kuning = pompa/kompresor/ERD · jingga = unit termal · "
           "hijau = pretreatment zero-order · batang gelap = header (manifold) pembagi/pengumpul antartrain.")


# ======================================================================= pengambilan topologi
def _val(x):
    from pyomo.environ import value

    try:
        return float(value(x))
    except Exception:
        return None


def _skalar(x):
    """Elemen pertama komponen berindeks waktu (mis. Var[t]) atau komponen itu sendiri."""
    try:
        if x.is_indexed():
            return x[next(iter(x.keys()))]
    except Exception:
        pass
    return x


def _ke(x, satuan):
    from pyomo.environ import units as pyunits
    from pyomo.environ import value

    try:
        return float(value(pyunits.convert(_skalar(x), to_units=satuan)))
    except Exception:
        return None


def jenis_unit(u) -> str:
    nama = type(u).__name__.removeprefix("_Scalar").removesuffix("Data")
    for pola, jenis in _KELAS:
        if pola in nama:
            return jenis
    return "lain"


def label_blok(nama: str, jenis: str) -> str:
    lokal = nama.split(".")[-1]
    m = re.fullmatch(r"(\w+?)(?:\[(.+)\])?", lokal)
    dasar, idx = (m.group(1), m.group(2)) if m else (lokal, None)
    if dasar in _LABEL_BLOK:
        return _LABEL_BLOK[dasar].format(i=idx or "").strip()
    return f"{_LABEL_JENIS.get(jenis, 'Unit')} {lokal}"


def _unit_model(blok):
    """Semua blok unit model di bawah `blok` (masuk ke sub-flowsheet, tidak ke dalam unit)."""
    from idaes.core import UnitModelBlockData
    from pyomo.environ import Block

    for b in blok.component_data_objects(Block, descend_into=False):
        if isinstance(b, UnitModelBlockData):
            yield b
        elif b.local_name not in ("costing", "properties") and not b.local_name.endswith("_properties"):
            yield from _unit_model(b)


def _blok_port(port):
    """Blok state di balik sebuah Port (variabel port adalah Reference ke blok state)."""
    for v in port.vars.values():
        try:
            data = next(iter(v.values())) if v.is_indexed() else v
        except (StopIteration, AttributeError):
            continue
        b = data.parent_block()
        while b is not None and not hasattr(b, "define_state_vars"):
            b = b.parent_block()
        if b is not None:
            return b
    return None


def _massa(sb) -> tuple[dict[str, float], dict[str, float]]:
    """(kg/s per komponen, kg/s per fase) dari variabel state blok properti."""
    from pyomo.environ import value

    state = sb.define_state_vars()
    komp: dict[str, float] = {}
    fase: dict[str, float] = {}

    def tambah(p, j, kg):
        komp[j] = komp.get(j, 0.0) + kg
        fase[p] = fase.get(p, 0.0) + kg

    if "flow_mass_comp" in state:
        for j, v in state["flow_mass_comp"].items():
            tambah("Liq", j, value(v))
    elif "flow_mass_phase_comp" in state:
        for (p, j), v in state["flow_mass_phase_comp"].items():
            tambah(p, j, value(v))
    elif "flow_mol_phase_comp" in state:
        for (p, j), v in state["flow_mol_phase_comp"].items():
            tambah(p, j, value(v) * value(sb.params.mw_comp[j]))
    return komp, fase


def _debit_tersolve(sb) -> float | None:
    """Debit volume (m³/s) hanya bila properti itu memang bagian model yang di-solve."""
    for nama, idx in (("flow_vol_phase", "Liq"), ("flow_vol", None)):
        try:
            if sb.is_property_constructed(nama):
                c = getattr(sb, nama)
                return _val(c[idx] if idx else c)
        except Exception:
            continue
    return None


def _aliran_blok(sb, k: float) -> dict | None:
    """Ringkasan aliran (basis 1 train) dari blok state: t/jam, m³/jam, g/L, TSS, bar, °C, fase."""
    if sb is None:
        return None
    from core.rantai import densitas_nacl

    try:
        komp, fase = _massa(sb)
    except Exception:
        return None
    air, tss = komp.pop("H2O", 0.0), komp.pop("tss", 0.0)
    tds = sum(komp.values())
    total = air + tds + tss
    d: dict = {"t_jam": total * 3.6 * k, "fase": "cair"}
    if total > 0 and fase:
        d["fase"] = {"Vap": "uap", "Sol": "padat"}.get(max(fase, key=fase.get), "cair")
    if d["fase"] == "cair" and total > 0:
        q = _debit_tersolve(sb)
        if q is None or q <= 0:
            larutan = air + tds
            q = larutan / densitas_nacl(tds / larutan if larutan else 0.0)
        d["m3_jam"] = q * 3600 * k
        d["g_L"] = tds * 3600 * k / d["m3_jam"] if d["m3_jam"] else None
        if tss > 0:
            d["tss_mg_L"] = tss * 3600 * k / d["m3_jam"] * 1000
    state = sb.define_state_vars()
    if "pressure" in state:
        d["bar"] = _val(state["pressure"]) / 1e5 if _val(state["pressure"]) is not None else None
    if "temperature" in state and _val(state["temperature"]) is not None:
        d["C"] = _val(state["temperature"]) - 273.15
    return d


def _info_unit(u, jenis: str, k: float) -> dict:
    """Ukuran equipment basis 1 train (ekstensif sudah × k)."""
    from pyomo.environ import units as pu

    d: dict = {}

    def isi(kunci, fungsi):
        try:
            nilai = fungsi()
        except Exception:
            nilai = None
        if nilai is not None:
            d[kunci] = nilai

    if jenis in ("pompa", "kompresor", "erd"):
        isi("kw", lambda: _ke(u.work_mechanical, pu.kW) * k)
        if "kw" not in d:                     # kompresor MVC WaterTAP: kerja di control volume
            isi("kw", lambda: _ke(u.control_volume.work, pu.kW) * k)
    if jenis == "kompresor":
        isi("rasio", lambda: _val(u.pressure_ratio))
    if jenis in ("ro", "nf", "oaro", "md", "hx", "evaporator") and hasattr(u, "area"):
        isi("luas_m2", lambda: _val(u.area) * k)
    if jenis == "px":
        isi("eta", lambda: _val(_skalar(u.efficiency_pressure_exchanger)))
        isi("q_m3_jam", lambda: _aliran_blok(_blok_port(u.brine_inlet), k)["m3_jam"])
    if jenis in ("hx", "pemanas"):
        isi("kw_panas", lambda: _ke(u.heat_duty, pu.kW) * k)
    if jenis == "evaporator":
        isi("kw_panas", lambda: _ke(u.heat_transfer, pu.kW) * k)
    if jenis == "kondenser":
        isi("kw_panas", lambda: _ke(u.control_volume.heat, pu.kW) * k)
    if jenis == "kristalisator":
        isi("kw_panas", lambda: _ke(u.work_mechanical, pu.kW) * k)
        isi("D_m", lambda: _val(u.diameter_crystallizer))
        isi("H_m", lambda: _val(u.height_crystallizer))
    if jenis in ("koagulasi", "clarifier", "uf", "kimia", "cartridge"):
        isi("kw", lambda: _ke(u.electricity, pu.kW) * k)
    if jenis in ("clarifier", "uf", "cartridge"):
        isi("recovery", lambda: _val(u.recovery_frac_mass_H2O[0]))
        isi("rem_tss", lambda: _val(u.removal_frac_mass_comp[0, "tss"]))
    if jenis == "koagulasi":
        isi("dosis", lambda: [("Alum", _ke(u.alum_dose, pu.mg / pu.L), _ke(u.alum_flow_mass, pu.kg / pu.hr) * k),
                              ("Polimer", _ke(u.polymer_dose, pu.mg / pu.L), _ke(u.polymer_flow_mass, pu.kg / pu.hr) * k)])
        isi("bak", lambda: [("rapid mix", _val(u.rapid_mix_basin_vol) * k, _val(u.num_rapid_mixers)),
                            ("flokulator", _val(u.floc_basin_vol) * k, _val(u.num_floc_mixers))])
    if jenis == "kimia":
        isi("dosis", lambda: [(str(u.config.process_subtype or "bahan kimia").replace("anti-scalant", "Antiscalant"),
                               _ke(u.chemical_dosage, pu.mg / pu.L), _ke(u.chemical_flow_mass, pu.kg / pu.hr) * k)])
    return d


def topologi(fs, k: float = 1.0) -> dict:
    """Topologi flowsheet WaterTAP yang sudah ter-solve: {"unit": [...], "panah": [...], "k": k}.

    unit : {"id", "label", "jenis", "peran", ...ukuran}; jenis "umpan"/"keluar" = simpul batas.
    panah: {"dari", "ke", "port_dari", "port_ke", "aliran"} dengan aliran basis 1 train.
    """
    from pyomo.network import Arc, Port

    awalan = fs.name + "."
    nama = {}            # id(blok) -> nama
    unit: dict[str, dict] = {}

    def daftar(u) -> str:
        if id(u) not in nama:
            n = u.name[len(awalan):] if u.name.startswith(awalan) else u.name
            nama[id(u)] = n
            j = jenis_unit(u)
            lokal = n.split(".")[-1]
            unit[n] = {"id": n, "label": label_blok(n, j), "jenis": j,
                       "peran": "umpan" if j == "umpan" else (_PERAN.get(lokal) if j == "keluar" else None),
                       **_info_unit(u, j, k)}
        return nama[id(u)]

    for u in _unit_model(fs):
        daftar(u)
    panah, terpakai = [], set()
    for a in fs.component_data_objects(Arc, descend_into=True):
        s, d = a.source, a.destination
        us, ud = s.parent_block(), d.parent_block()
        terpakai |= {(id(us), s.local_name), (id(ud), d.local_name)}
        panah.append({"dari": daftar(us), "ke": daftar(ud), "port_dari": s.local_name, "port_ke": d.local_name,
                      "aliran": _aliran_blok(_blok_port(s), k)})

    # simpul penghubung tanpa proses (StateJunction, Translator) dilewati
    for n in [n for n, u in unit.items() if u["jenis"] == "lewat"]:
        masuk = [p for p in panah if p["ke"] == n]
        keluar = [p for p in panah if p["dari"] == n]
        panah = [p for p in panah if n not in (p["dari"], p["ke"])]
        panah += [{"dari": i["dari"], "ke": o["ke"], "port_dari": i["port_dari"], "port_ke": o["port_ke"],
                   "aliran": o["aliran"] or i["aliran"]} for i in masuk for o in keluar]
        del unit[n]

    # flowsheet satu unit (tanpa blok Feed/Product): simpul batas dari port yang tidak tersambung
    if not any(u["jenis"] == "umpan" for u in unit.values()):
        for ub in _unit_model(fs):
            for port in ub.component_objects(Port, descend_into=False):
                if (id(ub), port.local_name) in terpakai or nama.get(id(ub)) not in unit:
                    continue
                pn = port.local_name
                masuk = "inlet" in pn
                bid = f"{nama[id(ub)]}:{pn}"
                unit[bid] = {"id": bid, "label": pn, "jenis": "umpan" if masuk else "keluar",
                             "peran": "umpan" if masuk else _PERAN.get(pn)}
                al = _aliran_blok(_blok_port(port), k)
                panah.append({"dari": bid, "ke": nama[id(ub)], "port_dari": "", "port_ke": pn, "aliran": al} if masuk
                             else {"dari": nama[id(ub)], "ke": bid, "port_dari": pn, "port_ke": "inlet", "aliran": al})
    return {"unit": list(unit.values()), "panah": panah, "k": k}


# ------------------------------------------------- model tanpa flowsheet (logika perhitungan)
def _aliran_dari(a, fase: str = "cair") -> dict | None:
    if a is None:
        return None
    if fase != "cair":
        return {"t_jam": a.massa_kg_jam / 1000, "fase": fase}
    d = {"t_jam": a.massa_kg_jam / 1000, "fase": "cair", "m3_jam": a.debit, "g_L": a.konsentrasi_g_L}
    if a.tss_kg_jam > 0:
        d["tss_mg_L"] = a.tss_mg_L
    return d


def topologi_logika(h) -> dict | None:
    """Topologi tahap tanpa flowsheet WaterTAP, dari logika neraca massa di core/rantai.py."""
    if h.model_id not in ("TAMBAK_SURYA", "KRISTAL_SEDERHANA") or not h.sukses:
        return None
    kristal = {"t_jam": h.kristal_kg_jam / 1000, "fase": "padat"}
    batas = [{"id": "umpan", "label": "umpan", "jenis": "umpan", "peran": "umpan"},
             {"id": "uap", "label": "uap", "jenis": "keluar", "peran": "produk"},
             {"id": "kristal", "label": "kristal", "jenis": "keluar", "peran": "kristal"},
             {"id": "bittern", "label": "bittern", "jenis": "keluar", "peran": "konsentrat"}]
    if h.model_id == "TAMBAK_SURYA":
        proses = [{"id": "pompa", "label": "Pompa brine ke tambak", "jenis": "pompa", "kw": h.daya_kw},
                  {"id": "tambak", "label": "Tambak evaporasi surya", "jenis": "tambak"}]
        panah = [("umpan", "pompa", "", _aliran_dari(h.umpan)), ("pompa", "tambak", "", _aliran_dari(h.umpan)),
                 ("tambak", "uap", "penguapan (evaporasi bersih × efisiensi)", _aliran_dari(h.produk, "uap"))]
    else:
        proses = [{"id": "kristal_sd", "label": "Kristalisator (neraca massa)", "jenis": "kristalisator",
                   "kw": h.daya_kw}]
        panah = [("umpan", "kristal_sd", "", _aliran_dari(h.umpan)),
                 ("kristal_sd", "uap", "kondensat", _aliran_dari(h.produk))]
    asal = proses[-1]["id"]
    panah += [(asal, "kristal", "kristal NaCl (yield)", kristal), (asal, "bittern", "bittern", _aliran_dari(h.konsentrat))]
    return {"unit": batas + proses, "k": 1.0, "logika": True,
            "panah": [{"dari": a, "ke": b, "port_dari": ket, "port_ke": "", "aliran": al} for a, b, ket, al in panah]}


def topologi_tahap(h) -> dict | None:
    return h.topologi if getattr(h, "topologi", None) else topologi_logika(h)


# ======================================================================= jumlah & format
@dataclass(frozen=True)
class Konteks:
    """F = pengali basis -> plant; N = jumlah train (ROUNDUP(F))."""
    F: float = 1.0
    N: int = 1
    luas_tambak_ha: float | None = None     # total plant (sudah dikoreksi jam operasi)
    ada_plant: bool = False

    @property
    def beban(self) -> float:
        return self.F / self.N if self.N else 1.0


def konteks_plant(p=None) -> Konteks:
    if p is None:
        return Konteks()
    return Konteks(F=p.faktor, N=p.jumlah_train, luas_tambak_ha=p.luas_tambak_ha, ada_plant=True)


def jumlah_pv(luas_basis_m2: float, jenis: str, ktx: Konteks) -> tuple[int, int]:
    """(PV per train, elemen per PV) — rumus Excel: ROUNDUP(ROUNDUP(ROUNDUP(A·F/A_el)/n_el)/N)."""
    n_el = ELEMEN_PER_PV["nf" if jenis == "nf" else "ro"]
    el_plant = math.ceil(luas_basis_m2 * ktx.F / LUAS_ELEMEN_M2 - 1e-9)
    pv_plant = math.ceil(el_plant / n_el - 1e-9)
    return max(1, math.ceil(pv_plant / ktx.N - 1e-9)), n_el


def jumlah_px(q_basis_m3_jam: float, ktx: Konteks) -> int:
    return max(1, math.ceil(q_basis_m3_jam * ktx.beban / KAPASITAS_PX_M3_JAM - 1e-9))


def angka(x: float | None, desimal: int | None = None) -> str:
    """Format Indonesia (1.234,5) dengan jumlah desimal adaptif."""
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "–"
    if desimal is None and abs(x) < 5e-4:
        return "0"
    if desimal is None:
        b = abs(x)
        desimal = 0 if b >= 100 else 1 if b >= 10 else 2 if b >= 0.1 else 3
    teks = f"{x:,.{desimal}f}"
    return teks.replace(",", "_").replace(".", ",").replace("_", ".")


_JUMLAH_JENIS = {"pompa": "pompa", "kompresor": "kompresor", "erd": "ERD", "oaro": "modul OARO", "md": "modul MD",
                 "ed": "stack ED", "uf": "unit UF", "cartridge": "housing cartridge", "hx": "penukar panas",
                 "kondenser": "kondenser", "pemanas": "pemanas/pendingin", "evaporator": "evaporator",
                 "kristalisator": "kristalisator", "koagulasi": "unit koagulasi-flokulasi", "clarifier": "clarifier",
                 "kimia": "dosing kimia", "tambak": "tambak"}


def jumlah_equipment(topo: dict | None, ktx: Konteks) -> list[tuple[str, int]]:
    """Jumlah equipment utama per train (mixer/splitter = perpipaan, tidak dihitung)."""
    if not topo:
        return []
    c: Counter = Counter()
    for u in topo["unit"]:
        j = u["jenis"]
        if j in ("ro", "nf") and u.get("luas_m2"):
            pv, n_el = jumlah_pv(u["luas_m2"], j, ktx)
            c[f"PV {'NF' if j == 'nf' else 'RO'}"] += pv
            c["elemen membran 8″"] += pv * n_el
        elif j == "px":
            c["unit PX"] += jumlah_px(u["q_m3_jam"], ktx) if u.get("q_m3_jam") else 1
        elif j in _JUMLAH_JENIS:
            c[_JUMLAH_JENIS[j]] += 1
    return list(c.items())


def teks_jumlah(daftar: list[tuple[str, int]], kali: int = 1) -> str:
    return " · ".join(f"{angka(n * kali, 0)} {nama}" for nama, n in daftar)


def _teks_aliran(a: dict | None, beban: float = 1.0, ringkas: bool = False) -> list[str]:
    if not a:
        return []
    if a["fase"] == "uap":
        baris = [f"uap {angka(a['t_jam'] * beban)} t/jam"]
    elif a["fase"] == "padat":
        baris = [f"{angka(a['t_jam'] * beban)} t/jam kristal"]
    else:
        baris = [f"{angka(a.get('m3_jam', 0) * beban)} m³/jam"]
        if a.get("g_L") is not None:
            baris[0] += f" · {angka(a['g_L'])} g/L"
        if a.get("tss_mg_L") and a["tss_mg_L"] >= 0.005:
            baris.append(f"TSS {angka(a['tss_mg_L'])} mg/L")
    if not ringkas:
        lain = []
        if a.get("bar") is not None and a["bar"] > 1.6:
            lain.append(f"{angka(a['bar'])} bar")
        if a.get("C") is not None and a["C"] > 40:
            lain.append(f"{angka(a['C'], 0)} °C")
        if lain:
            baris.append(" · ".join(lain))
    return baris


def _warna(a: dict | None, buang: bool = False) -> tuple[str, str, float]:
    """(warna, style, tebal) panah menurut jenis fluida."""
    if a and a.get("fase") == "uap":
        return "#ea580c", "dashed", 1.4
    if a and a.get("fase") == "padat":
        return "#78350f", "bold", 2.4
    if buang:
        return "#dc2626", "solid", 1.4
    if a and a.get("g_L") is not None and a["g_L"] < 2:
        return "#2563eb", "solid", 1.4
    return "#0f766e", "solid", 1.4


def info_unit(u: dict, ktx: Konteks) -> list[str]:
    """Baris keterangan ukuran & jumlah equipment per train."""
    b, j, t = ktx.beban, u["jenis"], []
    if j in ("ro", "nf") and u.get("luas_m2"):
        pv, n_el = jumlah_pv(u["luas_m2"], j, ktx)
        t += [f"A {angka(u['luas_m2'] * b)} m²", f"{angka(pv, 0)} PV × {n_el} elemen 8″"]
    elif u.get("luas_m2"):
        t.append(f"A {angka(u['luas_m2'] * b)} m²")
    if j == "px":
        if u.get("q_m3_jam"):
            t.append(f"{jumlah_px(u['q_m3_jam'], ktx)} unit × {angka(KAPASITAS_PX_M3_JAM, 0)} m³/jam")
        if u.get("eta"):
            t.append(f"η {angka(100 * u['eta'], 0)} %")
    if u.get("kw") is not None:
        kw = u["kw"] * b
        t.append(f"{angka(-kw)} kW dipulihkan" if j == "erd" and kw < 0 else f"{angka(kw)} kW listrik")
    if u.get("kw_panas"):
        t.append(f"{angka(abs(u['kw_panas']) * b)} kW termal")
    if u.get("rasio"):
        t.append(f"rasio tekanan {angka(u['rasio'], 2)}")
    if u.get("D_m") and u.get("H_m"):
        t.append(f"Ø {angka(u['D_m'], 1)} m × tinggi {angka(u['H_m'], 1)} m")
    if u.get("recovery") is not None:
        t.append(f"recovery air {angka(100 * u['recovery'], 1)} %")
    if u.get("rem_tss") is not None:
        t.append(f"TSS tersisih {angka(100 * u['rem_tss'], 0)} %")
    for nama, mg_l, kg_jam in u.get("dosis") or []:
        if mg_l is not None and kg_jam is not None:
            t.append(f"{nama} {angka(mg_l)} mg/L · {angka(kg_jam * b)} kg/jam")
    for nama, vol, n in u.get("bak") or []:
        if vol is not None:
            t.append(f"bak {nama} {angka(vol * b)} m³" + (f" · {angka(n, 0)} pengaduk" if n else ""))
    if j == "tambak" and ktx.luas_tambak_ha:
        t.append(f"luas {angka(ktx.luas_tambak_ha / ktx.N)} ha per train")
    return t


# ======================================================================= penulis DOT
def _esc(x) -> str:
    return html.escape(str(x), quote=False)


class _Html(str):
    """Label HTML-like Graphviz (ditulis di antara < >)."""


def _html(judul: str, baris: list[str] = (), ukuran_judul: int = 10, miring: str | None = None) -> _Html:
    isi = f'<TR><TD><FONT POINT-SIZE="{ukuran_judul}"><B>{_esc(judul)}</B></FONT></TD></TR>'
    if miring:
        isi += f'<TR><TD><FONT POINT-SIZE="8" COLOR="#475569"><I>{_esc(miring)}</I></FONT></TD></TR>'
    isi += "".join(f'<TR><TD><FONT POINT-SIZE="8.5" COLOR="#1f2937">{_esc(b)}</FONT></TD></TR>' for b in baris)
    return _Html(f'<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="0" CELLPADDING="1">{isi}</TABLE>')


def _label_panah(baris: list[str], judul: str | None = None) -> _Html | str:
    if not baris and not judul:
        return ""
    isi = []
    if judul:
        isi.append(f'<I>{_esc(judul)}</I>')
    isi += [_esc(b) for b in baris]
    return _Html("<BR/>".join(isi))


class _Dot:
    def __init__(self, **graf):
        self.baris: list[str] = []
        self.graf = {"rankdir": "LR", "bgcolor": "white", "fontname": FONT, "fontsize": "11", "nodesep": "0.28",
                     "ranksep": "0.42", "pad": "0.25", "newrank": "true", **graf}

    @staticmethod
    def _atr(d: dict) -> str:
        out = []
        for k, v in d.items():
            if v is None:
                continue
            if isinstance(v, _Html):
                out.append(f"{k}=<{v}>")
            else:
                s = str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
                out.append(f'{k}="{s}"')
        return ", ".join(out)

    def simpul(self, nid: str, **atr):
        self.baris.append(f'"{nid}" [{self._atr(atr)}];')

    def panah(self, a: str, b: str, **atr):
        self.baris.append(f'"{a}" -> "{b}" [{self._atr(atr)}];')

    def mentah(self, teks: str):
        self.baris.append(teks)

    def teks(self) -> str:
        kepala = [f"graph [{self._atr(self.graf)}];",
                  f'node [fontname="{FONT}", fontsize="10", color="#334155", penwidth="1.1"];',
                  f'edge [fontname="{FONT}", fontsize="8.5", color="#0f766e", penwidth="1.4", arrowsize="0.7"];']
        return "digraph G {\n" + "\n".join(kepala + self.baris) + "\n}"


def _gaya_unit(jenis: str) -> dict:
    warna = WARNA_JENIS.get(jenis, "#f1f5f9")
    if jenis in ("mixer", "splitter"):
        return {"shape": "ellipse", "style": "filled", "fillcolor": warna, "margin": "0.03,0.02"}
    atr = {"shape": "box", "style": "filled" if jenis in MEMBRAN else "rounded,filled", "fillcolor": warna,
           "margin": "0.12,0.06"}
    if jenis in MEMBRAN:
        atr["peripheries"] = "2"
    return atr


def _header(g: _Dot, nid: str, teks: str, mendatar: bool = True):
    """Header (manifold) pembagi/pengumpul antartrain: batang tegak (alur kiri→kanan) atau mendatar (atas→bawah)."""
    lebar, tinggi = ("1.3", "0.09") if mendatar else ("0.1", "1.0")
    g.simpul(nid, shape="box", label="", xlabel=teks, width=lebar, height=tinggi, fixedsize="true", style="filled",
             fillcolor="#475569", color="#475569", fontsize="8", fontcolor="#334155")


def _train_tampil(n: int | None) -> list[int | str | None]:
    """Train yang digambar (None = ⋮). n None = jumlah belum dihitung."""
    if n is None:
        return [1, 2, None, "N"]
    return list(range(1, n + 1)) if n <= 4 else [1, 2, 3, None, n]


def _baris_train(daftar: list, warna: str, lebar: int = 96) -> list[str]:
    """Baris tabel HTML: satu kotak per train, ditumpuk vertikal (None = ⋮)."""
    baris = []
    for t in daftar:
        if t is None:
            baris.append('<TR><TD><FONT POINT-SIZE="14">⋮</FONT></TD></TR>')
        else:
            baris.append(f'<TR><TD><TABLE BORDER="1" STYLE="rounded" COLOR="#64748b" BGCOLOR="{warna}" CELLPADDING="3" '
                         f'CELLSPACING="0"><TR><TD WIDTH="{lebar}"><FONT POINT-SIZE="9">Train {t}</FONT></TD></TR>'
                         '</TABLE></TD></TR>')
    return baris


def _kedalaman(topo: dict) -> int:
    """Jumlah langkah terpanjang (tanpa siklus) dari simpul umpan ke simpul keluar."""
    anak: dict[str, list[str]] = {}
    for p in topo["panah"]:
        anak.setdefault(p["dari"], []).append(p["ke"])
    jarak = {u["id"]: 0 for u in topo["unit"] if u["jenis"] == "umpan"}
    antre = list(jarak)
    while antre:
        n = antre.pop(0)
        for c in anak.get(n, []):
            if c not in jarak:
                jarak[c] = jarak[n] + 1
                antre.append(c)
    return max(jarak.values(), default=1)


# ------------------------------------------------------------------- flowchart satu tahap
def _nama_tahap(h) -> str:
    from core.rantai import MODEL

    m = MODEL.get(h.model_id)
    return f"Tahap {h.posisi} · {m.singkat if m else h.nama_model}"


def unit_pertama(topo: dict | None) -> str | None:
    """Label equipment pertama yang menerima umpan tahap (untuk panah antartahap)."""
    if not topo:
        return None
    umpan = {u["id"] for u in topo["unit"] if u["jenis"] == "umpan"}
    label = {u["id"]: u["label"] for u in topo["unit"]}
    return next((label[p["ke"]] for p in topo["panah"] if p["dari"] in umpan), None)


def unit_asal(topo: dict | None, peran: str) -> str | None:
    """Label equipment yang menghasilkan aliran berperan `peran` (produk/konsentrat/kristal)."""
    if not topo:
        return None
    keluar = {u["id"] for u in topo["unit"] if u["jenis"] == "keluar" and u.get("peran") == peran}
    label = {u["id"]: u["label"] for u in topo["unit"]}
    return next((label[p["dari"]] for p in topo["panah"] if p["ke"] in keluar), None)


def _aliran_peran(h, peran: str):
    return {"produk": h.produk, "konsentrat": h.konsentrat}.get(peran)


def dot_tahap(r, i: int, ktx: Konteks) -> str | None:
    """Flowchart rinci tahap ke-i (indeks r.tahap): 1 train digambar rinci, train lain ditumpuk vertikal."""
    from core.rantai import MODEL, lewati

    h = r.tahap[i]
    topo = topologi_tahap(h)
    if topo is None:
        return None
    m = MODEL[h.model_id]
    aktif = [x for x in r.tahap if not lewati(x.model_id)]
    j = aktif.index(h)
    sebelum = aktif[j - 1] if j > 0 else None
    sesudah = aktif[j + 1] if j + 1 < len(aktif) and h is not r.tahap[-1] else None
    N, F = ktx.N, ktx.F
    judul_train = f"{N} train identik" if ktx.ada_plant else "1 train basis"
    # Atas → bawah agar flowchart rinci tidak terlalu lebar (huruf tetap terbaca di lebar halaman).
    g = _Dot(label=_html(f"{_nama_tahap(h)} — {h.nama_model}",
                         [f"{judul_train}; angka di dalam train = per train (beban {angka(100 * ktx.beban, 1)} % kapasitas "
                          f"basis), angka setelah header = total plant"], 12),
             labelloc="t", labeljust="l", rankdir="TB", ranksep="0.38", nodesep="0.45")
    unit = {u["id"]: u for u in topo["unit"]}
    nid = {u["id"]: f"u{n}" for n, u in enumerate(topo["unit"])}

    # ---- sumber umpan tahap
    if sebelum is None:
        sumber = _html("Air laut (intake)", miring="umpan plant")
    else:
        peran_lalu = MODEL[sebelum.model_id].teruskan
        sumber = _html(f"Dari {_nama_tahap(sebelum)}",
                       [f"{unit_asal(topologi_tahap(sebelum), peran_lalu) or sebelum.nama_model} → {h.umpan.nama}"])
    g.simpul("src", label=sumber, shape="box", style="rounded,dashed,filled", fillcolor="#f8fafc")
    _header(g, "hin", "header umpan")
    a_umpan = _aliran_dari(h.umpan)
    g.panah("src", "hin", label=_label_panah(_teks_aliran(a_umpan, F, True), "total plant"),
            **dict(zip(("color", "style", "penwidth"), _warna(a_umpan))))

    # ---- train 1 rinci
    g.mentah('subgraph "cluster_t1" {')
    g.mentah(f'label=<<B>Train 1</B> (rinci){" — identik untuk " + str(N) + " train" if N > 1 else ""}>; '
             'style="rounded,filled"; fillcolor="#f8fafc"; color="#94a3b8"; fontsize="10"; labeljust="l";')
    for u in topo["unit"]:
        if u["jenis"] in ("umpan", "keluar"):
            continue
        g.simpul(nid[u["id"]], label=_html(u["label"], info_unit(u, ktx)), **_gaya_unit(u["jenis"]))
        # input utilitas sesuai logika perhitungan model: bahan kimia (dosis × debit) dan uap pemanas kristalisator
        utilitas = [(nama, f"{angka(kg * ktx.beban)} kg/jam") for nama, mg_l, kg in u.get("dosis") or [] if kg]
        if u["jenis"] == "kristalisator" and u.get("kw_panas") and not topo.get("logika"):
            utilitas.append(("Uap pemanas (steam)", f"{angka(u['kw_panas'] * ktx.beban)} kW termal"))
        for n, (nama, teks) in enumerate(utilitas):
            uid = f"{nid[u['id']]}_util{n}"
            g.simpul(uid, label=_html(nama, [teks]), shape="note", style="filled", fillcolor="#f7fee7",
                     color="#65a30d", fontsize="9")
            g.panah(uid, nid[u["id"]], color="#65a30d", style="dashed", penwidth="1.0", arrowsize="0.6")
    g.mentah("}")

    teruskan = m.teruskan
    peran_ada = []
    for p in topo["panah"]:
        a, b = unit.get(p["dari"]), unit.get(p["ke"])
        if a is None or b is None:
            continue
        asal = "hin" if a["jenis"] == "umpan" else nid[a["id"]]
        if b["jenis"] == "keluar":
            peran = b.get("peran") or "konsentrat"
            tujuan = f"hout_{peran}"
            if peran not in peran_ada:
                peran_ada.append(peran)
        else:
            tujuan = nid[b["id"]]
        ket = _PORT.get(p["port_dari"], p["port_dari"] if topo.get("logika") else "")
        buang = False
        if b["jenis"] == "keluar":
            al = _aliran_peran(h, b.get("peran"))
            buang = al is not None and al.jenis in ("limbah", "brine", "bittern") and (
                b.get("peran") != teruskan or sesudah is None)
        warna, gaya, tebal = _warna(p["aliran"], buang)
        g.panah(asal, tujuan, label=_label_panah(_teks_aliran(p["aliran"], ktx.beban), ket or None),
                color=warna, style=gaya, penwidth=tebal)

    # ---- header keluaran & tujuan
    for peran in peran_ada:
        al = _aliran_peran(h, peran)
        hid, did = f"hout_{peran}", f"dst_{peran}"
        if peran == "kristal":
            _header(g, hid, "header kristal")
            akl = {"t_jam": h.kristal_kg_jam / 1000, "fase": "padat"}
            g.simpul(did, label=_html("NaCl kristal", ["produk utama (ke pengering & gudang)"]), shape="box",
                     style="rounded,filled", fillcolor="#fef3c7")
            g.panah(hid, did, label=_label_panah(_teks_aliran(akl, F), "total plant"),
                    **dict(zip(("color", "style", "penwidth"), _warna(akl))))
            continue
        nama_aliran = al.nama if al is not None else peran
        _header(g, hid, f"header {nama_aliran.split(' (')[0]}")
        a = _aliran_dari(al, "uap" if al is not None and al.jenis == "penguapan" else "cair")
        if peran == teruskan and sesudah is not None:
            masuk = unit_pertama(topologi_tahap(sesudah))
            g.simpul(did, label=_html(f"Ke {_nama_tahap(sesudah)}", [f"input: umpan → {masuk}" if masuk else "input: umpan"]),
                     shape="box", style="rounded,dashed,filled", fillcolor="#eff6ff")
            buang = False
        else:
            jenis = al.jenis if al is not None else "proses"
            judul = GAYA_ALIRAN.get(jenis, nama_aliran)
            ket = ([] if nama_aliran.lower() in judul.lower() else [nama_aliran]) + ["keluar plant"]
            g.simpul(did, label=_html(judul, ket), shape="box",
                     style="rounded,filled", fillcolor="#fee2e2" if jenis in ("limbah", "brine", "bittern") else
                     "#dbeafe" if jenis == "air_tawar" else "#f1f5f9")
            buang = jenis in ("limbah", "brine", "bittern")
        warna, gaya, tebal = _warna(a, buang)
        g.panah(hid, did, label=_label_panah(_teks_aliran(a, F, True), "total plant"), color=warna, style=gaya,
                penwidth=tebal)

    # ---- train 2..N: satu simpul berisi tumpukan vertikal train identik
    if N > 1:
        isi = [f'<TR><TD><FONT POINT-SIZE="9"><B>Train 2 – {N}</B></FONT></TD></TR>',
               '<TR><TD><FONT POINT-SIZE="8" COLOR="#475569">identik dengan Train 1</FONT></TD></TR>']
        isi += _baris_train(_train_tampil(N)[1:], "#f1f5f9", 80)
        g.simpul("tlain", label=_Html(f'<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="2" CELLPADDING="1">{"".join(isi)}'
                                      '</TABLE>'), shape="box", style="rounded,dashed", color="#94a3b8")
        dalam = max(1, (_kedalaman(topo) - 1) // 2)
        g.panah("hin", "tlain", color="#94a3b8", penwidth="0.9", arrowsize="0.5", minlen=str(dalam))
        for peran in peran_ada:
            g.panah("tlain", f"hout_{peran}", color="#94a3b8", penwidth="0.9", arrowsize="0.5")
    return g.teks()


# ------------------------------------------------------------------- ikhtisar plant
@dataclass
class TahapIkhtisar:
    posisi: int
    model_id: str
    hasil: object = None          # HasilTahap atau None (belum dijalankan)


_KELUAR_STATIS = {"pretreatment": ("air terolah", "lumpur / backwash"), "softening": ("permeat", "konsentrat NF"),
                  "desal": ("air tawar", "brine"), "pemekatan": ("air tawar / diluat", "brine"),
                  "termal": ("distilat", "brine"), "kristal": ("kondensat / uap", "bittern"), "lewati": ("", "")}


def _label_tumpuk(judul: str, sub: str, n: int | None, warna: str, info: list[str]) -> _Html:
    baris = [f'<TR><TD><FONT POINT-SIZE="10.5"><B>{_esc(judul)}</B></FONT></TD></TR>',
             f'<TR><TD><FONT POINT-SIZE="8" COLOR="#475569">{_esc(sub)}</FONT></TD></TR>']
    baris += _baris_train(_train_tampil(n), warna)
    baris.append(f'<TR><TD><FONT POINT-SIZE="9.5"><B>{"× " + angka(n, 0) + " train" if n else "× N train"}</B></FONT></TD></TR>')
    baris += [f'<TR><TD><FONT POINT-SIZE="8" COLOR="#1f2937">{_esc(x)}</FONT></TD></TR>' for x in info]
    return _Html(f'<TABLE BORDER="0" CELLBORDER="0" CELLSPACING="2" CELLPADDING="1">{"".join(baris)}</TABLE>')


def _bungkus(teks: str, n: int = 34) -> list[str]:
    kata, baris, kini = teks.split(" "), [], ""
    for k in kata:
        if kini and len(kini) + len(k) + 1 > n:
            baris.append(kini)
            kini = k
        else:
            kini = f"{kini} {k}".strip()
    return baris + [kini] if kini else baris


def baris_ikhtisar(n: int, maks: int = 4) -> list[int]:
    """Jumlah tahap per baris alur plant (seimbang, maks. `maks` per baris) agar huruf tetap terbaca."""
    if n <= 0:
        return []
    nb = math.ceil(n / maks)
    dasar, sisa = divmod(n, nb)
    return [dasar + (1 if i < sisa else 0) for i in range(nb)]


def dot_ikhtisar(tahap: list[TahapIkhtisar], umpan=None, ktx: Konteks | None = None, maks_per_baris: int = 4) -> list[str]:
    """Alur plant air laut → tahap 1 … n → NaCl, dipecah per baris (DOT per baris).

    Tiap tahap digambar sebagai tumpukan train vertikal; aliran keluar plant sejajar di bawahnya.
    """
    from core.rantai import MODEL, NAMA_KELOMPOK, aliran_ke_tahap_berikut, lewati

    ktx = ktx or Konteks()
    n_train = ktx.N if ktx.ada_plant else None
    aktif = [t for t in tahap if not lewati(t.model_id)]
    a_laut = _aliran_dari(umpan) if umpan is not None else None
    a_masuk = a_laut
    hasil_dot: list[str] = []
    mulai = 0
    for b, jumlah in enumerate(baris_ikhtisar(len(aktif), maks_per_baris)):
        grup = aktif[mulai:mulai + jumlah]
        g = _Dot(ranksep="0.55", nodesep="0.35")
        if b == 0:
            g.simpul("sw", label=_html("Air laut", _teks_aliran(a_laut, ktx.F, True) if a_laut else ["intake"]),
                     shape="box", style="rounded,filled", fillcolor="#e0f2fe")
            asal = "sw"
        else:
            lalu = aktif[mulai - 1]
            g.simpul("dari", label=_html(f"dari Tahap {lalu.posisi}", [MODEL[lalu.model_id].singkat]), shape="cds",
                     style="filled", fillcolor="#f1f5f9", color="#94a3b8")
            asal = "dari"
        gagal, kristal = _gambar_grup(g, grup, aktif, asal, a_masuk, n_train, ktx, MODEL, NAMA_KELOMPOK,
                                      aliran_ke_tahap_berikut)
        a_masuk = kristal["a_masuk"]
        if kristal["sumber"]:
            ak = {"t_jam": kristal["kg_jam"] / 1000, "fase": "padat"} if kristal["kg_jam"] else None
            g.simpul("nacl", label=_html("NaCl", _teks_aliran(ak, ktx.F) if ak else ["produk garam"]), shape="box",
                     style="rounded,filled", fillcolor="#fef3c7", penwidth="1.6")
            w, gy, tb = _warna({"fase": "padat"})
            for sid in kristal["sumber"]:
                g.panah(sid, "nacl", color=w, style=gy, penwidth=tb)
        mulai += jumlah
        if mulai < len(aktif) and not gagal:
            g.simpul("ke", label=_html(f"ke Tahap {aktif[mulai].posisi}", ["baris berikut"]), shape="cds",
                     style="filled", fillcolor="#f1f5f9", color="#94a3b8")
            warna, gaya, tebal = _warna(a_masuk)
            g.panah(kristal["asal"], "ke", color=warna, style=gaya, penwidth=tebal + 0.6)
        hasil_dot.append(g.teks())
        if gagal:
            break
    return hasil_dot


def _gambar_grup(g, grup, aktif, asal, a_masuk, n_train, ktx, MODEL, NAMA_KELOMPOK, aliran_ke_tahap_berikut):
    """Gambar sekelompok tahap berurutan; kembalikan (gagal, info kristal & aliran terakhir)."""
    sumber_kristal, kg_kristal, gagal = [], 0.0, False
    for t in grup:
        m, h = MODEL[t.model_id], t.hasil
        n = next(i for i, x in enumerate(aktif) if x is t)
        sid = f"s{t.posisi}"
        topo = topologi_tahap(h) if h is not None else None
        info = []
        jml = jumlah_equipment(topo, ktx)
        if jml:
            info += _bungkus("per train: " + teks_jumlah(jml))
            if ktx.ada_plant and ktx.N > 1:
                info += _bungkus("plant: " + teks_jumlah(jml, ktx.N))
        gagal = h is not None and not h.sukses
        if gagal:
            info.append("GAGAL — lihat pesan galat")
        g.simpul(sid, label=_label_tumpuk(f"{t.posisi} · {m.singkat}", NAMA_KELOMPOK[m.kelompok], n_train,
                                          "#fecaca" if gagal else WARNA_KELOMPOK.get(m.kelompok, "#f1f5f9"), info),
                 shape="box", style="rounded,filled", fillcolor="white", color="#94a3b8", margin="0.06")
        # panah masuk = aliran yang diteruskan tahap sebelumnya = umpan tahap ini
        a_in = _aliran_dari(h.umpan) if h is not None and h.umpan is not None else a_masuk
        masuk = unit_pertama(topo)
        judul = f"→ {masuk}" if masuk else None
        warna, gaya, tebal = _warna(a_in)
        g.panah(asal, sid, label=_label_panah(_teks_aliran(a_in, ktx.F, True) if a_in else [], judul),
                color=warna, style=gaya, penwidth=tebal + 0.6)
        # aliran yang keluar plant di tahap ini (diletakkan sejajar vertikal dengan tahap)
        terakhir = n == len(aktif) - 1
        keluar = []
        if h is not None and h.sukses:
            lanjut = aliran_ke_tahap_berikut(h) if not terakhir else None
            for peran, al in (("produk", h.produk), ("konsentrat", h.konsentrat)):
                if al is not None and al is not lanjut:
                    keluar.append((peran, al.nama, al.jenis, _aliran_dari(al, "uap" if al.jenis == "penguapan" else "cair")))
            if h.kristal_kg_jam > 0:
                sumber_kristal.append(sid)
                kg_kristal += h.kristal_kg_jam
        elif h is None:
            prod, kons = _KELUAR_STATIS.get(m.kelompok, ("", ""))
            if t.model_id == "KOAG_ZO":                 # aliran diteruskan utuh; flok dipisah di clarifier
                kons = ""
            if m.teruskan == "produk" or terakhir:
                keluar.append(("konsentrat", kons, "limbah" if m.teruskan == "produk" else "bittern", None))
            if m.teruskan == "konsentrat":
                keluar.append(("produk", prod, "air_tawar" if m.kelompok in ("desal", "termal", "pemekatan") else "proses",
                               None))
            if m.kelompok == "kristal":
                sumber_kristal.append(sid)
        for peran, nama, jenis, a in keluar:
            if not nama:
                continue
            oid = f"o{t.posisi}_{peran}"
            buang = jenis in ("limbah", "brine", "bittern")
            g.simpul(oid, label=_html(nama, _teks_aliran(a, ktx.F, True) if a else []), shape="box",
                     style="rounded,filled", fontsize="9",
                     fillcolor="#fee2e2" if buang else "#dbeafe" if jenis == "air_tawar" else "#f1f5f9")
            w, gy, tb = _warna(a, buang) if a else (("#dc2626" if buang else "#2563eb"), "solid", 1.2)
            g.panah(sid, oid, color=w, style=gy, penwidth=tb, minlen="1")
            g.mentah(f'{{rank=same; "{sid}"; "{oid}";}}')
        asal = sid
        if h is not None and h.sukses:
            a_masuk = _aliran_dari(aliran_ke_tahap_berikut(h))
        if gagal:
            break
    return gagal, {"sumber": sumber_kristal, "kg_jam": kg_kristal, "a_masuk": a_masuk, "asal": asal}


# ======================================================================= tampilan Streamlit
def diagram_resmi(model_id: str) -> str | None:
    """Gambar diagram resmi WaterTAP untuk model (referensi), atau None bila WaterTAP tidak menyediakannya."""
    return _diagram_resmi(model_id)


@lru_cache(maxsize=None)
def _diagram_resmi(model_id: str) -> str | None:
    from pathlib import Path

    from core.rantai import MODEL

    m = MODEL.get(model_id)
    if m is None:
        return None
    try:
        if m.kelompok == "pretreatment":
            import watertap

            p = Path(watertap.__file__).parent / "flowsheets" / "seawater_RO_desalination" / "seawater_RO_desalination_ui.png"
            return str(p) if p.exists() else None
        if m.fid:
            from core import flowsheet_ui as fu

            p = fu.path_diagram(m.fid, fu.buat_interface(m.fid))
            return str(p) if p else None
    except Exception:
        return None
    return None


def sumber_flowchart(h) -> str:
    topo = topologi_tahap(h)
    if topo is None:
        return ""
    if topo.get("logika"):
        return ("Model buatan sendiri (bukan WaterTAP): flowchart dibangkitkan dari logika neraca massanya "
                "(core/rantai.py).")
    teks = "Dibangkitkan dari sambungan unit (Arc) flowsheet WaterTAP yang dipakai menghitung tahap ini"
    if not any(u["jenis"] == "umpan" and ":" not in u["id"] for u in topo["unit"]):
        teks += "; simpul umpan/keluaran dilengkapi dari port unit (model satu unit)"
    teks += "."
    k = topo.get("k", 1.0)
    if k and abs(k - 1) > 1e-3:
        teks += (f" Model disolve pada debit acuan WaterTAP lalu dikalikan k = {angka(k, 1)} (modul identik paralel); "
                 "ukuran di gambar sudah per train.")
    return teks


TAMPILAN = ("Gambar proses (PFD)", "Diagram blok (v1.4)")


def tampilkan(hasil, plant, model_ids, label: str | None = None) -> None:
    """Isi tab Flowchart. `hasil` = HasilRantai skenario terpilih, atau None bila belum dijalankan.

    Dua tampilan: gambar proses bergaya drawing (core/gambar_proses.py, bawaan) dan diagram blok Graphviz (v1.4).
    """
    import streamlit as st

    from core.rantai import MODEL, lewati

    versi = st.radio("Tampilan flowchart", TAMPILAN, horizontal=True, key="fc_tampilan",
                     help="Gambar proses: simbol equipment, rangkaian sistem plant & PFD per tahap (baru). "
                          "Diagram blok: flowchart kotak-panah versi 1.4.")
    if versi == TAMPILAN[0]:
        from core import gambar_proses

        gambar_proses.tampilkan(hasil, plant, model_ids, label)
        return
    st.caption("Flowchart dibangkitkan otomatis dari model yang dipakai menghitung tiap tahap: sambungan unit (Arc) "
               "flowsheet WaterTAP, termasuk model yang tidak punya diagram resmi (zero-order, MVC, kristalisator, ED, MD); "
               "model buatan sendiri dari logika neraca massanya. Panah keluar tiap tahap menuju equipment input tahap "
               "berikutnya. Train paralel digambar bertumpuk vertikal.")
    if hasil is None:
        for dot in dot_ikhtisar([TahapIkhtisar(i + 1, mid) for i, mid in enumerate(model_ids)]):
            st.graphviz_chart(dot, width="stretch")
        st.info("Klik **Jalankan** untuk melengkapi flowchart dengan debit, jumlah train, dan flowchart rinci tiap tahap "
                "(equipment, ukuran, jumlah PV/PX).", icon=":material/account_tree:")
        return
    ktx = konteks_plant(plant)
    if ktx.ada_plant:
        st.markdown(f"**Alur plant{' — ' + label if label else ''}:** {angka(ktx.N, 0)} train paralel "
                    f"(F = {angka(ktx.F, 2)} train-basis; beban tiap train {angka(100 * ktx.beban, 1)} % kapasitas basis).")
    else:
        st.warning("Jumlah train tidak dapat dihitung (rantai tidak menghasilkan NaCl). Flowchart memakai 1 train basis.")
    for dot in dot_ikhtisar([TahapIkhtisar(h.posisi, h.model_id, h) for h in hasil.tahap], hasil.umpan, ktx):
        st.graphviz_chart(dot, width="stretch")
    st.caption(LEGENDA)

    aktif = [i for i, h in enumerate(hasil.tahap) if not lewati(h.model_id)]
    if not aktif:
        return
    st.markdown("#### Flowchart rinci per tahap")
    sub = st.tabs([f"{hasil.tahap[i].posisi} · {MODEL[hasil.tahap[i].model_id].singkat}" for i in aktif])
    for tb, i in zip(sub, aktif):
        h = hasil.tahap[i]
        with tb:
            if not h.sukses:
                st.error(f"Tahap gagal, flowchart tidak dibuat: {h.pesan}")
                continue
            dot = dot_tahap(hasil, i, ktx)
            if dot is None:
                st.info("Flowchart tidak tersedia untuk tahap ini.")
                continue
            jml = jumlah_equipment(topologi_tahap(h), ktx)
            if jml:
                teks = f"**Jumlah equipment utama** — per train: {teks_jumlah(jml)}"
                if ktx.ada_plant and ktx.N > 1:
                    teks += f" · plant ({angka(ktx.N, 0)} train): {teks_jumlah(jml, ktx.N)}"
                st.markdown(teks)
            st.graphviz_chart(dot, width="content")      # ukuran asli: huruf sama besar di semua tahap
            catatan = sumber_flowchart(h)
            if any(u["jenis"] in ("ro", "nf", "px") for u in (topologi_tahap(h) or {}).get("unit", [])):
                catatan += (f" Jumlah PV & PX memakai asumsi Excel perhitungan: elemen 8″ {angka(LUAS_ELEMEN_M2, 0)} m², "
                            f"{ELEMEN_PER_PV['ro']} elemen/PV (RO), {ELEMEN_PER_PV['nf']} elemen/PV (NF), PX "
                            f"{angka(KAPASITAS_PX_M3_JAM, 0)} m³/jam per unit.")
            st.caption(catatan)
            gambar = diagram_resmi(h.model_id)
            if gambar:
                with st.expander("Diagram resmi WaterTAP (referensi, tanpa jumlah & debit)"):
                    st.image(gambar, caption="Sumber: WaterTAP 1.8.0 (" + gambar.replace("\\", "/").split("/flowsheets/")[-1]
                             + ")" + (" — blok pretreatment" if MODEL[h.model_id].kelompok == "pretreatment" else ""))
