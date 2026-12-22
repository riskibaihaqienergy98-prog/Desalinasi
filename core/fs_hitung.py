"""Perhitungan FS untuk halaman langkah 1–9 (tanpa Streamlit).

Semua isian halaman ditulis ke salinan data Desember 26 (`d`), lalu dihitung ulang dengan mesin yang sudah diuji
identik dengan Excel:
* Versi 1 · Referensi   = pil 1 (CAPEX pabrik referensi)          → fs_desember.input_pil1
* Versi 2 · WaterTAP BOM = pil 2 (BOM dari simulasi WaterTAP)      → bom_desember + fs_desember.input_pil2
Nilai yang tidak diubah = nilai Excel. Isian "Custom" aplikasi disimpan di d["custom"] dan diterapkan sesudahnya.
"""
from __future__ import annotations

import copy
import json
import pickle
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from core import bom_desember as bd
from core import fs_desember as fd
from core.fs_lini import HasilLini, InputLini, hitung_lini

DATA_FS = Path(__file__).resolve().parents[1] / "data" / "fs"
NAMA_ALUR = {1: "NF → SWRO → LSRRO → MVC → kristalisator", 2: "NF → SWRO → OARO → MVC → kristalisator"}
INDIKATOR = [("npv", "NPV", "Rp juta", "> 0"), ("irr", "IRR", "%", "> WACC"), ("pot", "Payback (EAT + D&A)", "tahun", "< umur"),
             ("payback", "Payback arus kas", "tahun", "< umur"), ("payback_diskonto", "Payback terdiskonto", "tahun", "< umur"),
             ("pi", "Profitability index", "×", "> 1"), ("bcr", "Benefit-cost ratio", "×", "> 1")]
POS_BOM = [("rp_mie", "Mechanical, Instrument, Electrical, Piping (engineering)", "Engineering"),
           ("rp_mech", "Mechanical Material", "Procurement"), ("rp_elec", "Electrical Material", "Procurement"),
           ("rp_inst", "Instrument Material", "Procurement"), ("rp_mech_inst", "Mechanical & Piping Installation", "Construction"),
           ("rp_ei_inst", "Electrical & Instrument Installation", "Construction")]
FAKTOR_SENS = [("f_harga_salt", "Harga garam"), ("f_harga_air", "Harga air"), ("f_pendapatan", "Pendapatan"),
               ("f_utilisasi", "Utilisasi"), ("f_listrik", "Tarif listrik"), ("f_investasi", "Total investasi")]


@lru_cache(maxsize=2)
def simulasi_acuan(alur: int):
    """Hasil simulasi WaterTAP yang dipakai kertas kerja Excel (alur 1 LSRRO, alur 2 OARO)."""
    return pickle.loads((DATA_FS / f"simulasi_alur{alur}.pkl").read_bytes())


@lru_cache(maxsize=1)
def koreksi_model() -> list[dict]:
    return json.loads((DATA_FS / "koreksi_model.json").read_text(encoding="utf-8"))


@dataclass
class HasilFS:
    d: dict
    v1_input: InputLini
    v1: HasilLini
    bom: bd.HasilBOMDesember
    p2: fd.Pil2
    v2_input: InputLini
    v2: HasilLini
    capex_v1_model: float          # Rp juta, sebelum custom
    pos_v2: list[tuple[str, str, float, float]]   # (nama, kelompok, Rp model, Rp dipakai)

    def versi(self, v: int) -> HasilLini:
        return self.v1 if v == 1 else self.v2

    def masukan(self, v: int) -> InputLini:
        return self.v1_input if v == 1 else self.v2_input


def _custom(d: dict) -> dict:
    return d.setdefault("custom", {})


def produksi_startup(d: dict, versi: int, kap_v2: float | None = None) -> list[float]:
    """Produksi dasar biaya start-up per baris bahan (meniru Excel: pil 2 baris terakhir memakai M42)."""
    ds = fd.dasar(d)
    if versi == 1:
        return [ds.kapasitas_salt] * len(ds.bahan)
    return [ds.kapasitas_salt] * len(ds.bahan) + [kap_v2 or ds.kapasitas_salt]


def rincian_pra(d: dict, versi: int, bahan: list, kap_v2: float | None = None) -> dict:
    """Rincian biaya start-up / pra-proyek (Rp juta): model, custom, dan nilai dipakai per baris."""
    c = d.get("custom", {})
    kons = d["investasi"]["konsultan"] if versi == 1 else d["pil2"]["konsultan"]
    gk = c.get(f"konsultan_v{versi}") or {}
    gs = c.get(f"startup_v{versi}") or {}
    f = d["investasi"]["hari_startup"] / d["produksi"]["hari_operasi"]
    k_rows = [(k["nama"], k["nilai"], None if gk.get(str(i)) is None else float(gk[str(i)])) for i, k in enumerate(kons)]
    b_rows = []
    for i, (b, q) in enumerate(zip(bahan, produksi_startup(d, versi, kap_v2))):
        hc = None if gs.get(str(i)) is None else float(gs[str(i)])           # Rp per satuan
        harga = b.harga if hc is None else hc / 1e6
        b_rows.append((b, q, hc, b.konsumsi * harga * q * f, b.konsumsi * b.harga * q * f))
    iv = d["investasi"]
    occ = (sum(o["orang"] * o["honor"] * o["bulan"] * o["masuk"] for o in iv["occ"]) + iv["biaya_dinas"] * iv["biaya_dinas_masuk"]) / 1e6
    occ_penuh = (sum(o["orang"] * o["honor"] * o["bulan"] for o in iv["occ"]) + iv["biaya_dinas"]) / 1e6
    konsultan = sum(m if cu is None else cu for _, m, cu in k_rows)
    startup = sum(x[3] for x in b_rows)
    return dict(konsultan=k_rows, bahan=b_rows, total_konsultan=konsultan, total_startup=startup, occ=occ, occ_penuh=occ_penuh,
                total=konsultan + startup + occ,
                delta=konsultan - sum(m for _, m, _ in k_rows) + startup - sum(x[4] for x in b_rows))


def hitung(d: dict, sim=None) -> HasilFS:
    """Versi 1 dan Versi 2 dari data `d`. `sim` = HasilRantai (None → simulasi acuan sesuai alur pil 2)."""
    c = d.get("custom", {})
    v1_in = fd.input_pil1(d)
    capex_v1_model = v1_in.capex
    if c.get("capex_v1") is not None:
        v1_in = replace(v1_in, capex=float(c["capex_v1"]) * d["umum"]["f_investasi"])
    if c.get("konsultan_v1") or c.get("startup_v1"):
        v1_in = replace(v1_in, pra_proyek=v1_in.pra_proyek + rincian_pra(d, 1, v1_in.bahan)["delta"])
    sim = sim if sim is not None else simulasi_acuan(d["pil2"]["alur"])
    bom = bd.hitung(sim, bd.konteks_dari_data(d))
    p2 = fd.input_pil2(bom.param, d)
    # rincian CAPEX pil 2: pos tetap (diskalakan six-tenths) + pos BOM; custom per pos menggantikan nilai model
    skala = p2.faktor_skala ** d["pil2"]["eksponen_sipil"]
    pos = [(k, "Non-BOM (diskalakan)", v * skala) for k, v in d["pil2"]["pos_tetap"].items()]
    pos += [(nama, kel, getattr(bom.param, attr)) for attr, nama, kel in POS_BOM]
    ganti = c.get("pos_v2", {})
    pos_v2 = [(n, k, v, float(ganti[n]) if ganti.get(n) is not None else v) for n, k, v in pos]
    v2_in = p2.input
    harga_v2 = {int(k): float(v) for k, v in (c.get("harga_v2") or {}).items() if v is not None}
    if harga_v2:                                       # harga custom bahan Versi 2 (Rp/satuan) menggantikan harga BOM
        v2_in = replace(v2_in, bahan=[replace(x, harga=harga_v2[i] / 1e6) if i in harga_v2 else x for i, x in enumerate(v2_in.bahan)])
    if ganti:
        v2_in = replace(v2_in, capex=sum(x[3] for x in pos_v2) / 1e6 * d["umum"]["f_investasi"])
    if c.get("konsultan_v2") or c.get("startup_v2"):
        v2_in = replace(v2_in, pra_proyek=v2_in.pra_proyek + rincian_pra(d, 2, p2.input.bahan, p2.kapasitas_salt)["delta"])
    return HasilFS(d, v1_in, hitung_lini(v1_in), bom, p2, v2_in, hitung_lini(v2_in), capex_v1_model, pos_v2)


def hitung_json(teks: str, sim=None) -> HasilFS:
    return hitung(json.loads(teks), sim)


# ---------------------------------------------------------------- sensitivitas (dihitung ulang dengan mesin, bukan estimasi)
def ubah_faktor(d: dict, faktor: str, nilai: float) -> dict:
    d2 = copy.deepcopy(d)
    d2["umum"][faktor] = nilai
    return d2


def indikator_versi(d: dict, versi: int, sim=None) -> HasilLini:
    return hitung(d, sim).versi(versi)


def tornado(d: dict, versi: int, delta: float = 0.10, sim=None) -> list[tuple[str, float, float]]:
    """NPV bila tiap faktor sensitivitas diubah −delta / +delta (relatif terhadap nilai faktor saat ini)."""
    hasil = []
    for f, nama in FAKTOR_SENS:
        dasar = d["umum"][f]
        lo = indikator_versi(ubah_faktor(d, f, dasar * (1 - delta)), versi, sim).npv
        hi = indikator_versi(ubah_faktor(d, f, dasar * (1 + delta)), versi, sim).npv
        hasil.append((nama, lo, hi))
    return sorted(hasil, key=lambda x: abs(x[2] - x[1]), reverse=True)


def titik_impas_harga(d: dict, versi: int, sim=None) -> float | None:
    """Faktor harga garam yang membuat NPV = 0 (bisection pada mesin)."""
    def npv(f):
        return indikator_versi(ubah_faktor(d, "f_harga_salt", f), versi, sim).npv
    lo, hi = 0.0, 3.0
    if npv(lo) > 0 or npv(hi) < 0:
        return None
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if npv(mid) < 0 else (lo, mid)
    return (lo + hi) / 2


def dua_arah(d: dict, versi: int, f_x: str, f_y: str, langkah=(-0.3, -0.2, -0.1, 0.0, 0.1, 0.2, 0.3), ukuran="irr", sim=None):
    tabel = []
    for dy in langkah:
        baris = []
        for dx in langkah:
            d2 = ubah_faktor(ubah_faktor(d, f_x, d["umum"][f_x] * (1 + dx)), f_y, d["umum"][f_y] * (1 + dy))
            h = indikator_versi(d2, versi, sim)
            baris.append(getattr(h, ukuran))
        tabel.append(baris)
    return tabel


def npv_pada_wacc(h: HasilLini, wacc: float) -> float:
    return sum(x / (1 + wacc) ** i for i, x in enumerate(h.baris["arus_kas"]))


def dscr(h: HasilLini, umur: int) -> list[float | None]:
    """Arus kas bersih ÷ (angsuran KI + angsuran KMK + bunga) per tahun operasi (indikator usulan)."""
    b = h.baris
    hasil = []
    for t in range(1, umur + 1):
        kewajiban = b["angsuran_ki"][t] + b["angsuran_kmk"][t] + b["bunga"][t]
        hasil.append(b["arus_kas"][t] / kewajiban if kewajiban > 0 else None)
    return hasil
