"""Mesin BOM pil 2 sesuai kertas kerja "Desember 26" (sheet Detail BOM CAPEX / OPEX, alur 1 LSRRO & alur 2 OARO).

Rumus sel-per-sel sama dengan sheet Excel (hasil `isi_bom_excel_utama.py`), tetapi dihitung langsung di Python dari
hasil simulasi WaterTAP (`HasilRantai`). Keluaran: `ParamBOM` (dipakai `fs_desember.input_pil2`) + tabel rincian
untuk tampilan.

Perbedaan dengan BOM langkah 3 (`core.bom`) mengikuti Excel Desember:
* harga elemen, vessel & cartridge dicek ulang 19/20-12-2026 (`HARGA_DESEMBER`), elemen OARO 50 USD/m²;
* faktor instalasi equipment & vessel = pilihan Panduan W74 (6 opsi);
* pretreatment bersama satu sistem untuk seluruh plant (rumus zero-order WaterTAP, debit plant);
* rekap ke pos CAPEX Panduan (rasio Peters) + engineering 5 %;
* R&M BOM terinci (suku cadang, pelumas, jasa vendor) → % CAPEX.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from core import bom
from core import rantai as rn
from core.fs_desember import ParamBOM

# ------------------------------------------------------------------ konstanta Excel Desember (sheet Detail BOM)
IMPOR = 1.25
CEPCI25 = 812.0
TIC_WT = 2.0
TIC_SEP = 2.0
IEC_KR = 1.43
SW_SISA, SW_GUDANG, SW_PRE = 0, 0, 1
PT_INST, PT_PIPA, PT_IK, PT_EL = 47.0, 68.0, 36.0, 11.0
PT_TOT = PT_INST + PT_PIPA + PT_IK + PT_EL
M_IE = 0.6
ENG = 0.05
K_PEN = 0.25
PCS_PER_T = 20.0
UMUR_UF = 7.0
FAKTOR_INSTALASI = {1: ("WaterTAP (bawaan)", 2.0), 2: ("Peters et al. (konservatif)", 2.62), 3: ("Tengah (kompromi)", 1.8),
                    4: ("WaterTAP desalinasi air laut", 1.65), 5: ("Bartholomew et al. 2018", 1.6),
                    6: ("Manual (penawaran EPC)", None)}

_SW = 1110.98
HARGA_DESEMBER = {   # kode → nilai (mata uang katalog); dicek ulang ke sumber 19/20-12-2026
    "el_nf": 1110.97, "el_swro": _SW, "el_uhp": round(_SW * 75 / 30, 2), "el_lsr": round(_SW * 50 / 30, 2),
    "pv": 2730.0, "cartridge": round(392.99 / 6, 4), "el_oaro": 50.0 * 37,
}
KODE_CAPEX = ("el_nf", "el_swro", "el_uhp", "el_lsr", "el_oaro", "uf_modul", "pv", "pv_uhp", "cartridge", "bagging", "gudang")
KODE_OPEX = ("air_laut", "uap", "cng", "listrik", "listrik_i3", "listrik_i4", "air_makeup", "packing", "naocl", "tawas", "pam",
             "smbs", "dbnpa", "antiskalan", "sitrat", "naoh", "hcl", "defoamer", "angkut")
PRE_BERSAMA = {bom.LABEL_ZO[k] for k in ("CoagulationFlocculationZO", "ClarifierZO", "ChemicalAdditionZO", "CartridgeFiltrationZO")}
# R&M bagian A: (nama, persen per tahun)
PERSEN_RM = {"pompa": 0.04, "px": 0.02, "kompresor": 0.05, "evap": 0.025, "kristal": 0.04, "pretreatment": 0.02, "vessel": 0.01,
             "intake_outfall": 0.02, "tangki": 0.01, "bagging": 0.05, "instrumen": 0.03, "listrik": 0.02, "perpipaan": 0.015,
             "sipil": 0.0075}
RM_PELUMAS, RM_JASA = 0.10, 0.40


@dataclass
class KonteksBOM:
    """Nilai Panduan yang dibaca sheet Detail BOM."""

    kapasitas_salt: float          # M42 (t/tahun)
    jam_operasi: float             # E158
    kurs: float                    # M54 (Rp/USD)
    kurs_rmb: float                # M55 (Rp/RMB)
    konversi_gas: float            # P193
    faktor_instalasi: float        # W74
    sipil_rp: float                # M69 + M77:M82 (Rp, untuk R&M sipil)
    pos_tetap_rp: float            # semua pos CAPEX non-BOM (PMT + sipil, Rp) → M85 = pos tetap + BOM
    harga_na2so4: float            # F187 (Rp juta/kg)
    pilihan_rm: int = 1            # P241
    pola_membran: int = 1          # U246
    sumber_uap: str = "beli"       # beli | boiler
    sumber_listrik: str = "kawasan"  # kawasan | pln


@dataclass
class Baris:
    tahap: str
    item: str
    kode: str
    dasar: float                   # E
    faktor: float                  # F (instalasi)
    jumlah: float                  # G
    harga_beli: float              # H (USD₂₀₂₅ per satuan)
    masuk: float = 1.0             # L
    material: float = 0.0          # I (Rp)
    instalasi: float = 0.0         # J
    total: float = 0.0             # K

    def hitung(self, kurs: float) -> "Baris":
        self.material = self.harga_beli * self.jumlah * kurs * self.masuk
        self.instalasi = self.material * (self.faktor - 1)
        self.total = self.material + self.instalasi
        return self


@dataclass
class HasilBOMDesember:
    param: ParamBOM
    F: float
    N: int
    equipment: list[Baris]
    vessel: list[Baris]
    fasilitas: list[Baris]
    isi_awal: list[Baris]
    membran: list[dict]
    rekap: dict[str, float]
    opex: dict[str, float]
    kimia: list[dict]
    rm: dict[str, float]
    info: dict[str, float] = field(default_factory=dict)


def _ceil(x: float) -> int:
    return int(math.ceil(x))


def _sum(rows, attr, kode=None, pred=None):
    return sum(getattr(b, attr) for b in rows if (kode is None or b.kode == kode) and (pred is None or pred(b)))


# ------------------------------------------------------------------ OARO (detail per tahap dari detail_model)
def membran_desember(r: rn.HasilRantai) -> list[dict]:
    hasil = bom._membran(r)
    for h in bom._aktif(r):
        if h.model_id != "OARO" or not h.detail:
            continue
        d, k, lb = h.detail, h.faktor_skala, rn.label_tahap(h)
        for i, s in enumerate(d["stage"], start=1):
            akhir = s["jenis"] == "RO"
            uhp = (s.get("P") or 0) > 82.7
            hasil.append(dict(tahap=lb, nama=f"Elemen {'RO akhir' if akhir else 'OARO'} tahap {i}", luas=s["area"] * k, a_el=37.0,
                              n_pv=7, el="el_uhp" if uhp else ("el_swro" if akhir else "el_oaro"), pv="pv_uhp" if uhp else "pv",
                              frep=d.get("frep") or 0.15, tekanan=s.get("P")))
    return hasil


def equipment_desember(h: rn.HasilTahap) -> tuple[list[tuple[str, float, float, str]], float]:
    if h.model_id != "OARO":
        return bom._equipment_train(h)
    d, k = h.detail, h.faktor_skala
    if not d:
        return [], 0.0
    tic = d.get("TIC") or 2.0
    item, mem = [], 0.0
    for i, s in enumerate(d["stage"], start=1):
        nm = "RO akhir" if s["jenis"] == "RO" else "OARO"
        item.append((f"Pompa primer {nm} tahap {i}", (s.get("pp_C") or 0.0) * k, tic, "wt_pompa"))
        if s.get("rp_C"):
            item.append((f"Pompa recycle sweep tahap {i}", s["rp_C"] * k, tic, "wt_pompa"))
        if s.get("erd_C"):
            item.append((f"ERD turbin brine tahap {i}", s["erd_C"] * k, tic, "wt_px"))
        mem += (s.get("C_mem") or 0.0) * k
    return item, mem


def q_cartridge_basis(r: rn.HasilRantai) -> float:
    aktif = bom._aktif(r)
    for h in aktif:
        if h.model_id == "ANTISKALAN_ZO" and h.detail:
            qq = sum(u["Qin"] for u in h.detail["unit"] if u["kelas"] == "CartridgeFiltrationZO") * h.faktor_skala
            if qq > 0:
                return qq
            break
    mem = [h for h in aktif if h.kelompok in rn.KELOMPOK_MEMBRAN and h.model_id != "ED_PEM"]
    return mem[0].umpan.debit if mem else 0.0


# ------------------------------------------------------------------ harga
def harga_capex_usd(kode: str, kt: KonteksBOM) -> float:
    """Sheet CAPEX bagian D kolom H: nilai × impor × konversi ke USD."""
    hg = bom.HARGA_KODE.get(kode)
    nilai = HARGA_DESEMBER.get(kode, hg.nilai if hg else 0.0)
    impor = True if kode == "el_oaro" else hg.impor
    uang = "USD" if kode == "el_oaro" else hg.mata_uang
    konv = 1.0 if uang == "USD" else (kt.kurs_rmb / kt.kurs if uang == "CNY" else 1 / kt.kurs)
    return nilai * (IMPOR if impor else 1) * konv


def harga_opex_rp(kode: str, kt: KonteksBOM) -> float:
    """Sheet OPEX bagian B kolom H (Rp per satuan katalog)."""
    hg = bom.HARGA_KODE[kode]
    konv = kt.kurs if hg.mata_uang == "USD" else (kt.kurs_rmb if hg.mata_uang == "CNY" else 1.0)
    return hg.nilai * (IMPOR if hg.impor else 1) * konv


# ------------------------------------------------------------------ pretreatment bersama (bagian G)
def _pre_bersama(aktif, F: float) -> list[tuple[str, float, float, int]]:
    unit = {}
    for h in aktif:
        if h.kelompok == "pretreatment" and h.detail and "unit" in h.detail:
            for u in h.detail["unit"]:
                unit.setdefault(u["kelas"], (u, h.faktor_skala))
    rows = []
    if "CoagulationFlocculationZO" in unit:
        u, k = unit["CoagulationFlocculationZO"]
        Q = u["Qin"] * k * F
        gal = Q * u["trm"] / 3600 * 264.172
        mgal = Q * u["tfl"] / 60 * 264.172 / 1e6
        alum = u["mA"] * k * F * 2.20462
        poly = u["mP"] * k * F * 24 * 2.20462
        n = max(1, _ceil(gal / 145000), _ceil(mgal / 7.4), _ceil(alum / 5070), _ceil(poly / 220))
        c = ((u["kA"] * gal / n + u["kB"]) * u["prm"] + (u["kC"] * mgal / n + u["kD"]) * u["pfl"]
             + (u["kE"] * alum / n + u["kF"]) + (u["kG"] * poly / n + u["kH"])) * u["fx"] * u["fakt"]
        rows.append((bom.LABEL_ZO["CoagulationFlocculationZO"], c, u["fakt"], n))
    for kelas, cart in (("ClarifierZO", False), ("CartridgeFiltrationZO", True)):
        if kelas not in unit:
            continue
        u, k = unit[kelas]
        Q = u["Qin"] * k * F
        n = max(1, _ceil(Q / (30 * u["Qref"] if cart else u["Qref"])))
        c = u["kA"] * ((Q / n) / u["Qref"]) ** u["kB"] * u["fx"] * u["fakt"]
        rows.append((bom.LABEL_ZO[kelas], c, u["fakt"], n))
    if "ChemicalAdditionZO" in unit:
        u, k = unit["ChemicalAdditionZO"]
        gpd = u["QL"] * k * F * 24 / 3.78541
        n = max(1, _ceil(gpd / 5300))
        c = u["kA"] * (gpd / n) ** u["kB"] * u["fx"] * u["fakt"]
        rows.append((bom.LABEL_ZO["ChemicalAdditionZO"], c, u["fakt"], n))
    return rows


# ------------------------------------------------------------------ mesin
def hitung(r: rn.HasilRantai, kt: KonteksBOM) -> HasilBOMDesember:
    aktif = bom._aktif(r)
    kap, jam, kurs = kt.kapasitas_salt, kt.jam_operasi, kt.kurs
    nacl = rn.kristal_kg_jam(r)
    if nacl <= 0:
        raise ValueError("Rantai tidak menghasilkan NaCl — BOM tidak bisa dihitung.")
    F = (kap / jam) / (nacl / 1000)
    N = max(1, _ceil(F - 1e-9))
    esk = CEPCI25 / bom.CEPCI[2018]
    f_inst = kt.faktor_instalasi
    usd = {k: harga_capex_usd(k, kt) for k in KODE_CAPEX if k in bom.HARGA_KODE or k in HARGA_DESEMBER}

    # ---- E. equipment proses
    eq: list[Baris] = []
    for h in aktif:
        item, mem = equipment_desember(h)
        lb = rn.label_tahap(h)
        for nama, c, tic, kode in item:
            if c <= 0:
                continue
            if kode == "wt_zo" and nama in PRE_BERSAMA:
                eq.append(Baris(lb, nama, kode, c, tic, N, c / tic * esk, 1 - SW_PRE))
            elif kode == "wt_kristal":
                eq.append(Baris(lb, nama, kode, c, tic, N, c / tic / IEC_KR * esk))
            elif kode in ("wt_pompa", "wt_px", "wt_evap"):
                eq.append(Baris(lb, nama, kode, c, f_inst, N, c / TIC_WT * esk))
            else:
                eq.append(Baris(lb, nama, kode, c, tic, N, c / tic * esk))
        if not item:
            eq.append(Baris(lb, f"Paket {h.nama_model}", "wt_paket", h.capex_usd, f_inst, N, h.capex_usd / f_inst * esk))
        else:
            sisa = h.capex_usd - sum(c for _, c, _, _ in item) - mem
            if sisa > 0.005 * h.capex_usd:
                eq.append(Baris(lb, "Lahan & modal kerja (ZO costing WaterTAP)", "wt_zo", sisa, 1, N, sisa * esk, SW_SISA))
    for b in eq:
        b.hitung(kurs)

    # ---- F. membran & vessel
    mems = []
    for m in membran_desember(r):
        uf = m["el"] == "uf_modul"
        n_el = _ceil(m["luas"] * F / m["a_el"] - 1e-9)
        n_pv = 0 if uf else _ceil(n_el / m["n_pv"])
        mems.append(dict(m, uf=uf, n_el=n_el, n_pv=n_pv, h_el=usd[m["el"]], h_pv=0.0 if uf else usd[m["pv"]]))
    vs = [Baris(x["tahap"], f"Pressure vessel ({x['nama'].replace('Elemen ', '')})", x["pv"], x["h_pv"], f_inst, x["n_pv"],
                x["h_pv"]).hitung(kurs) for x in mems if not x["uf"]]
    n_el_tot = sum(x["n_el"] for x in mems if not x["uf"])
    n_el_basis = sum(x["luas"] / x["a_el"] for x in mems if not x["uf"])

    # ---- G. fasilitas plant
    q_umpan = r.umpan.debit
    q_in = q_umpan * F
    n_in = max(1, _ceil(q_in / (400_000 / 24)))
    usd_in = n_in * 3624 * (q_in / n_in) ** 0.888803 * CEPCI25 / bom.CEPCI[2018]
    q_out = rn.debit_keluar_m3_jam(r, "limbah", "brine", "bittern") * F * 24
    n_out = max(1, _ceil(q_out / 200_000)) if q_out > 0 else 0
    usd_out = n_out * 647.78 * (q_out / n_out) ** 0.8759 * CEPCI25 / bom.CEPCI[2020] if n_out else 0.0
    air_kgj = rn.air_tawar_kg_jam(r)
    q_air = air_kgj / 1000 * F
    v_t = max(q_air * 6, 191.2)
    n_t = max(1, _ceil(v_t / 30_000)) if q_air > 0 else 0
    usd_t = n_t * 3440 * (v_t / n_t) ** 0.72093 * CEPCI25 / bom.CEPCI[1998] if n_t else 0.0
    lini = max(1, _ceil(kap / jam / 40))
    luas_g = kap / 365 * 30 / (1.2 * 4) * 1.3
    kristal_K = _sum(eq, "total", "wt_kristal")
    fs: list[Baris] = []
    for nama, c, fk, n in _pre_bersama(aktif, F):
        fs.append(Baris("Plant (pretreatment bersama)", nama, "wt_zo", c, fk, n, c / fk * esk, SW_PRE))
    fs += [
        Baris("Plant", "Intake air laut onshore (pompa, screen, pipa)", "wt_intake", usd_in / n_in, TIC_SEP, n_in, usd_in / n_in / TIC_SEP),
        Baris("Plant", "Outfall brine, bittern & limbah pretreatment", "wt_outfall", usd_out / n_out if n_out else 0.0, TIC_SEP, n_out,
              (usd_out / n_out if n_out else 0.0) / TIC_SEP),
        Baris("Plant", "Tangki air produk (simpan 6 jam)", "wt_tangki", usd_t / n_t if n_t else 0.0, TIC_SEP, n_t,
              (usd_t / n_t if n_t else 0.0) / TIC_SEP),
        Baris("Plant", "Penanganan garam: sentrifus, pengering, konveyor", "wt_kristal", K_PEN * kristal_K / kurs, TIC_SEP, 1,
              K_PEN * kristal_K / kurs / TIC_SEP),
        Baris("Plant", "Lini pengantongan 50 kg (40 t/jam per lini)", "bagging", usd["bagging"], 1, lini, usd["bagging"]),
        Baris("Plant", "Gudang garam", "gudang", usd["gudang"], 1, luas_g, usd["gudang"], SW_GUDANG),
    ]
    for b in fs:
        b.hitung(kurs)

    # ---- H. isi awal
    q_cart = q_cartridge_basis(r)
    n_cart = _ceil(q_cart * F / 2.7) if q_cart > 0 else 0
    ia = [Baris(x["tahap"], f"Isi awal {x['nama'].lower()}", x["el"], x["h_el"], 1, x["n_el"], x["h_el"]).hitung(kurs)
          for x in mems if not x["uf"]]
    ia.append(Baris("Plant", "Isi awal cartridge filter 5 µm 40\"", "cartridge", usd["cartridge"], 1, n_cart,
                    usd["cartridge"]).hitung(kurs))

    # ---- I. rekap ke pos CAPEX Panduan
    sum_I = sum(_sum(x, "material") for x in (eq, vs, fs, ia))
    sum_J = sum(_sum(x, "instalasi") for x in (eq, vs, fs))
    cap_equip = sum(_sum(x, "total") for x in (eq, vs, fs))
    cap_fisik = cap_equip + _sum(ia, "total")
    rekap = dict(rp_mie=ENG * cap_equip, rp_mech=sum_I, rp_elec=sum_J * PT_EL / PT_TOT * M_IE,
                 rp_inst=sum_J * PT_IK / PT_TOT * M_IE, rp_mech_inst=sum_J * (PT_INST + PT_PIPA) / PT_TOT,
                 rp_ei_inst=sum_J * (PT_IK + PT_EL) / PT_TOT * (1 - M_IE), sum_I=sum_I, sum_J=sum_J, cap_equip=cap_equip,
                 cap_fisik=cap_fisik)
    cap_bom = sum(rekap[k] for k in ("rp_mie", "rp_mech", "rp_elec", "rp_inst", "rp_mech_inst", "rp_ei_inst"))
    capex_m85 = kt.pos_tetap_rp + cap_bom

    # ================================================================ OPEX
    p = bom.ParameterBOM()
    rp = {k: harga_opex_rp(k, kt) for k in KODE_OPEX}
    sat = {k: ("pcs" if k == "packing" else bom.HARGA_KODE[k].satuan) for k in KODE_OPEX}
    daya_tot = sum(h.daya_kw for h in aktif)
    panas_tot = sum(h.panas_kw for h in aktif)
    orang = 4 * (3 + _ceil(N / 2)) + p.staf_harian
    uap_prod = panas_tot * F * jam * 3600 / p.entalpi_uap / 1000
    if kt.sumber_listrik == "pln":
        tarif = rp["listrik_i4"] if daya_tot * F / 0.85 >= 30000 else rp["listrik_i3"]
    else:
        tarif = rp["listrik"]
    boiler = kt.sumber_uap == "boiler"
    u_air = q_umpan * F * jam
    u_uap = 0.0 if boiler else uap_prod
    u_cng = uap_prod * 1000 * p.entalpi_uap / 3600 / 293.071 / p.efisiensi_boiler if boiler else 0.0
    u_lis = daya_tot * F * jam
    u_mk = (n_el_tot * bom.DOSIS["cip_L_elemen"] * p.siklus_cip_thn * bom.BILAS_CIP / 1000
            + orang * bom.AIR_DOMESTIK * jam / 24 + (bom.MAKEUP_BOILER * uap_prod if boiler else 0.0))
    u_pack = kap * PCS_PER_T

    # ---- E. bahan kimia
    kim: list[dict] = []

    def tambah(kode, fungsi, titik, kg_jam, grup=None):
        t = kg_jam * F * jam / 1000
        harga_kg = rp[kode] / (1000 if sat[kode] == "t" else 1)
        grup = grup or ("NaOH" if kode == "naoh" else "HCl" if kode == "hcl" else "Lain")
        kim.append(dict(zat=bom.HARGA_KODE[kode].item, kode=kode, fungsi=fungsi, titik=titik, kg_jam=kg_jam, t_thn=t,
                        harga_kg=harga_kg, biaya=t * 1000 * harga_kg, grup=grup))

    model = {}
    for h in aktif:
        if not h.detail or "unit" not in h.detail:
            continue
        for u in h.detail["unit"]:
            for kunci, zat in (("mA", "tawas"), ("mP", "pam"), ("mC", "antiskalan")):
                if kunci in u and u["kelas"] in ("CoagulationFlocculationZO", "ChemicalAdditionZO"):
                    model[(h.posisi, zat)] = (u.get(kunci) or 0) * h.faktor_skala
    pre = [h for h in aktif if h.kelompok == "pretreatment"]
    mem = [h for h in aktif if h.kelompok in rn.KELOMPOK_MEMBRAN and h.model_id != "ED_PEM"]
    termal = [h for h in aktif if h.model_id in ("MVC", "KRISTAL_WT", "MD_PEM")]
    D = bom.DOSIS
    if pre or mem:
        tambah("naocl", "Klorinasi intake (anti-biofouling)", "Air laut masuk", q_umpan * D["naocl"] / 1000)
    for (pos, zat), kg in model.items():
        if zat in ("tawas", "pam"):
            h = next(x for x in aktif if x.posisi == pos)
            tambah(zat, "Koagulasi" if zat == "tawas" else "Flokulasi", rn.label_tahap(h), kg)
    if mem:
        q1 = mem[0].umpan.debit
        tambah("smbs", "Deklorinasi sebelum membran", rn.label_tahap(mem[0]), q1 * D["smbs"] / 1000)
        tambah("dbnpa", "Biosida kejut (1 jam, 2×/minggu)", rn.label_tahap(mem[0]), q1 * D["dbnpa"] * D["dbnpa_duty"] / 1000)
        anti = next(((pos, kg) for (pos, z), kg in model.items() if z == "antiskalan"), None)
        for i, h in enumerate(mem):
            if i == 0 and anti:
                hz = next(x for x in aktif if x.posisi == anti[0])
                tambah("antiskalan", "Anti-kerak membran", rn.label_tahap(hz), anti[1])
                continue
            tambah("antiskalan", "Anti-kerak membran", rn.label_tahap(h), h.umpan.debit * D["antiskalan_membran"] / 1000)
        lar = n_el_basis * D["cip_L_elemen"] * p.siklus_cip_thn / jam
        tambah("sitrat", "CIP asam (2 % b/v)", "Semua tahap membran", lar * D["cip_sitrat"])
        tambah("naoh", "CIP basa (0,1 %, pH 12)", "Semua tahap membran", lar * D["cip_naoh"])
        tambah("hcl", "CIP asam (HCl 0,2 %) & netralisasi", "Semua tahap membran", lar * D["cip_hcl"] / 0.32)
    for h in termal:
        q = h.umpan.debit
        tambah("antiskalan", "Anti-kerak evaporator", rn.label_tahap(h), q * D["antiskalan_termal"] / 1000)
        tambah("defoamer", "Pengendali busa", rn.label_tahap(h), q * D["defoamer"] / 1000)
        if h.model_id == "MVC":
            tambah("hcl", "Kontrol pH / dekarbonasi umpan", rn.label_tahap(h), q * D["hcl_termal"] / 1000)
            tambah("naoh", "Pembersihan evaporator", rn.label_tahap(h), q * D["naoh_termal"] / 1000)
    grup_t = {g: sum(k["t_thn"] for k in kim if k["grup"] == g) for g in ("NaOH", "HCl", "Lain")}
    grup_rp = {g: sum(k["biaya"] for k in kim if k["grup"] == g) for g in ("NaOH", "HCl", "Lain")}

    # ---- F. consumable membran
    masuk_mem = 1 if (kt.pilihan_rm == 2 and kt.pola_membran == 1) else 0
    masuk_cart = 1 if kt.pilihan_rm == 2 else 0
    set_grup = {"NF": 0.0, "SWRO": 0.0, "LSRRO/OARO": 0.0}
    rm_mem = 0.0
    for x in mems:
        nama = x["nama"].replace("Elemen", "Penggantian membran").replace("Modul UF", "Penggantian modul UF")
        harga_rp = x["h_el"] * kurs
        frac = 1 / UMUR_UF if x["uf"] else x["frep"]
        rm_mem += x["n_el"] * harga_rp * frac
        if not x["uf"]:
            grp = "NF" if nama.endswith(" NF") else ("SWRO" if nama.endswith(" SWRO") else "LSRRO/OARO")
            set_grup[grp] += x["n_el"] * harga_rp
    rm_cart = n_cart * usd["cartridge"] * kurs * p.ganti_cartridge_thn
    lab = cap_fisik * p.lab_lain
    cons_tot = rm_mem * masuk_mem + rm_cart * masuk_cart + lab

    # ---- G. ringkasan ke Panduan P181:Q190
    def per_t(x):
        return x / kap
    naoh_kg32 = grup_t["NaOH"] * 1000 / 0.32
    hcl_kg30 = grup_t["HCl"] * 1000 * 0.32 / 0.3
    konsumsi = [per_t(u_air), per_t(u_uap), per_t(u_cng), per_t(u_lis), per_t(u_mk), per_t(u_pack), 0.0,
                per_t(naoh_kg32), per_t(hcl_kg30), 1.0]
    harga = [rp["air_laut"] / 1e6, rp["uap"] / 1e6, rp["cng"] / 1e6, tarif / 1e6, rp["air_makeup"] / 1e6, rp["packing"] / 1e6,
             kt.harga_na2so4, grup_rp["NaOH"] / naoh_kg32 / 1e6 if grup_t["NaOH"] > 0 else 0.0,
             grup_rp["HCl"] / hcl_kg30 / 1e6 if grup_t["HCl"] > 0 else 0.0, (grup_rp["Lain"] + cons_tot) / kap / 1e6]
    laju = kap / jam
    gas = per_t(u_cng) * laju * kt.konversi_gas

    # ---- I. R&M BOM
    def se(kode):
        return _sum(eq, "material", kode)

    def sg(kode):
        return _sum(fs, "material", kode)
    komp = _sum(eq, "material", "wt_evap", lambda b: "ompresor" in b.item)
    a = {
        "pompa": se("wt_pompa"), "px": se("wt_px"), "kompresor": komp, "evap": se("wt_evap") - komp,
        "kristal": se("wt_kristal") + sg("wt_kristal"), "pretreatment": se("wt_zo") + sg("wt_zo"),
        "vessel": _sum(vs, "material"), "intake_outfall": sg("wt_intake") + sg("wt_outfall"), "tangki": sg("wt_tangki"),
        "bagging": sg("bagging"), "instrumen": rekap["rp_inst"], "listrik": rekap["rp_elec"],
        "perpipaan": sum_J * PT_PIPA / PT_TOT, "sipil": kt.sipil_rp,
    }
    biaya_a = {k: v * PERSEN_RM[k] for k, v in a.items()}
    sub_a = sum(biaya_a.values())
    rm_tanpa = sub_a * (1 + RM_PELUMAS + RM_JASA)
    rm_dengan = rm_tanpa + (rm_mem if kt.pola_membran == 1 else 0.0) + rm_cart

    param = ParamBOM(
        rp_mie=rekap["rp_mie"], rp_mech=rekap["rp_mech"], rp_elec=rekap["rp_elec"], rp_inst=rekap["rp_inst"],
        rp_mech_inst=rekap["rp_mech_inst"], rp_ei_inst=rekap["rp_ei_inst"], konsumsi=konsumsi, harga=harga,
        gas_m3_jam=gas, daya_kw=daya_tot * F, steam_t_thn=u_uap, harga_gas_usd=rp["cng"] / kurs,
        rm_pct_bom=rm_tanpa / capex_m85 if capex_m85 > 0 else 0.0,
        rm_pct_bom_mem=rm_dengan / capex_m85 if capex_m85 > 0 else 0.0,
        rm_mem_rp=rm_mem, rm_cart_rp=rm_cart, set_membran=[set_grup["NF"] / 1e6, set_grup["SWRO"] / 1e6, set_grup["LSRRO/OARO"] / 1e6],
        jumlah_train=float(N))
    opex = dict(u_air=u_air, u_uap=u_uap, u_cng=u_cng, u_lis=u_lis, u_mk=u_mk, u_pack=u_pack, tarif=tarif, orang=orang,
                cons_tot=cons_tot, lab=lab, **{f"kimia_{g}": v for g, v in grup_rp.items()})
    rm = dict(biaya_a, sub_a=sub_a, rm_tanpa=rm_tanpa, rm_dengan=rm_dengan, capex_m85=capex_m85)
    info = dict(n_el_tot=n_el_tot, n_el_basis=n_el_basis, n_cart=n_cart, air_tawar_m3_jam=q_air, q_umpan_plant=q_in)
    return HasilBOMDesember(param, F, N, eq, vs, fs, ia, mems, rekap, opex, kim, rm, info)


def konteks_dari_data(d: dict | None = None) -> KonteksBOM:
    """Konteks Panduan dari data Desember 26 (pilihan pil 2: kapasitas, kurs, instalasi, R&M, pola membran)."""
    from core.fs_desember import dasar, muat_data

    d = d or muat_data()
    ds, p2, iv = dasar(d), d["pil2"], d["investasi"]
    kap = p2["kapasitas_salt"] or ds.kapasitas_salt
    skala = kap / ds.kapasitas_salt if ds.kapasitas_salt > 0 else 1.0
    pos = {k: v * skala ** p2["eksponen_sipil"] for k, v in p2["pos_tetap"].items()}
    nama_f, f = FAKTOR_INSTALASI[p2["pilihan_instalasi"]]
    return KonteksBOM(
        kapasitas_salt=kap, jam_operasi=ds.jam_operasi, kurs=p2["kurs_usd"] or iv["kurs"], kurs_rmb=p2["kurs_rmb"] or iv["kurs_rmb"],
        konversi_gas=p2["konversi_gas"], faktor_instalasi=p2["faktor_instalasi_manual"] if f is None else f,
        sipil_rp=sum(v for k, v in pos.items() if k != "Project Management Team"), pos_tetap_rp=sum(pos.values()),
        harga_na2so4=d["bahan"][6]["harga"], pilihan_rm=p2["pilihan_rm"], pola_membran=p2["pola_membran"])
