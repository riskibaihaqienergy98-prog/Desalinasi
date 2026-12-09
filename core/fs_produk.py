"""Katalog produk langkah 2 (kelompok A–D), penggabungan dengan produk Excel, dan matriks spesifikasi garam ringkas.

Harga & volume katalog adalah ILUSTRASI (mockup) — ganti dengan data pasar; spesifikasi standar dibaca dari sheet
PRODUK Excel pengguna saat diunggah (tidak disimpan di repo). Harga disimpan Rp per satuan (ton / m³); tampilan
memakai Rp/kg untuk produk bersatuan ton.
"""
from __future__ import annotations

import copy
import re

from core.fs_model import Produk

KELOMPOK = {  # kode → (judul, label filter, warna)
    "A": ("Garam existing", "Existing", "#1D4ED8"),
    "B": ("Garam trending", "Trending", "#0E9F6E"),
    "C": ("Mineral air laut berpotensi dual", "Mineral & Air Laut", "#D97706"),
    "D": ("Tabel custom", "Custom", "#7C3AED"),
}
BASIS = ["Lokal", "Impor", "Custom"]

# (kelompok, nama, kategori, satuan, segmen, spesifikasi kunci, lokal Rp/kg|m³, impor, harga dipakai, basis, volume, aktif)
_K = [
    ("A", "Garam Konsumsi Halus Beryodium", "Garam", "ton", "Konsumsi", "NaCl ≥94% · iodium", 6500, 5200, 6500, "Lokal", 55_000, True),
    ("A", "Garam Konsumsi Briket Beryodium", "Garam", "ton", "Konsumsi", "NaCl ≥94% · iodium", 4900, 4100, 4800, "Custom", 20_000, True),
    ("A", "Garam Konsumsi Curah Beryodium", "Garam", "ton", "Konsumsi", "NaCl ≥94% · iodium", 1900, 1500, 1900, "Lokal", 0, False),
    ("A", "Industri Iodium · Aneka Pangan", "Garam", "ton", "Ind. Iodium", "NaCl ≥97% · iodium", 2700, 2100, 2700, "Lokal", 40_000, True),
    ("A", "Industri Iodium · Pengasinan Ikan", "Garam", "ton", "Ind. Iodium", "NaCl ≥94% · iodium", 2300, 1800, 2300, "Lokal", 0, False),
    ("A", "Industri Non-Iodium · Aneka Pangan", "Garam", "ton", "Ind. Non-Iodium", "NaCl ≥97%", 2300, 1800, 2200, "Custom", 40_000, True),
    ("A", "Industri Non-Iodium · Penyamakan", "Garam", "ton", "Ind. Non-Iodium", "NaCl ≥95%", 1800, 1400, 1800, "Lokal", 0, False),
    ("A", "Industri Non-Iodium · Water Softener", "Garam", "ton", "Ind. Non-Iodium", "NaCl ≥97%", 2100, 1600, 2100, "Lokal", 0, False),
    ("B", "Garam Industri Pangan Premium", "Garam", "ton", "Ind. Pangan", "NaCl ≥97%", 2800, 2100, 2800, "Lokal", 60_000, True),
    ("B", "Garam CAP (Chlor-Alkali Plant)", "Garam", "ton", "CAP", "NaCl ≥99%", 1350, 1050, 1350, "Lokal", 45_000, True),
    ("B", "Garam Farmasi (infus, hemodialisa)", "Garam", "ton", "Farmasi", "NaCl ≥99,8%", 4500, 3800, 4500, "Lokal", 10_000, True),
    ("B", "Vacuum Salt (kristal vakum)", "Garam", "ton", "Ind. Khusus", "NaCl ≥99,7%", 2400, 1900, 2400, "Lokal", 0, False),
    ("B", "Garam Resin Regeneration", "Garam", "ton", "Ind. Khusus", "NaCl ≥99,5%", 2000, 1500, 2000, "Lokal", 0, False),
    ("C", "Magnesium Sulfat (MgSO4)", "Mineral", "ton", "Mineral", "MgSO4 ≥98%", 5500, 4200, 5500, "Lokal", 0, False),
    ("C", "Kalium Sulfat (K2SO4)", "Mineral", "ton", "Mineral", "K2O ≥50%", 13500, 10800, 13500, "Lokal", 0, False),
    ("C", "Kalium Klorida (KCl)", "Mineral", "ton", "Mineral", "K2O ≥60%", 8800, 7200, 8800, "Lokal", 0, False),
    ("C", "Magnesium Hidroksida (Mg(OH)2)", "Mineral", "ton", "Mineral", "Mg(OH)2 ≥95%", 7500, 6000, 7500, "Lokal", 0, False),
    ("C", "Magnesium Klorida (MgCl2)", "Mineral", "ton", "Mineral", "MgCl2 46% flake", 3800, 3000, 3800, "Lokal", 0, False),
    ("C", "Natrium Hidroksida (NaOH)", "Mineral", "ton", "Kimia dasar", "NaOH 99% flake", 8900, 7300, 8900, "Lokal", 0, False),
    ("C", "Klorin (Cl2)", "Mineral", "ton", "Kimia dasar", "Cl2 99,5% cair", 3500, 0, 3500, "Lokal", 0, False),
    ("C", "Bromin (Br2)", "Mineral", "ton", "Kimia dasar", "Br2 ≥99,5%", 52000, 45000, 52000, "Lokal", 0, False),
    ("C", "Air Minum (SWRO + remineral.)", "Air", "m3", "Air", "SNI / Permenkes", 15000, 0, 15000, "Lokal", 10_000_000, True),
    ("C", "Air Industri (air proses)", "Air", "m3", "Air", "< 50 µS/cm", 11500, 0, 11500, "Lokal", 0, False),
    ("D", "Garam Offtaker Acuan", "Garam", "ton", "Offtaker", "NaCl ≥99,4%", 0, 0, 1600, "Custom", 30_000, True),
    ("D", "Garam Offtaker (belum diisi)", "Garam", "ton", "Offtaker", "belum diisi", 0, 0, 0, "Custom", 0, False),
]

# Parameter ringkas matriks spesifikasi: (label, pola parameter Excel)
PARAM_RINGKAS = [
    ("NaCl, adbk (min %)", r"natrium klorida.*adbk"),
    ("Kadar air (maks %)", r"kadar air"),
    ("Tak larut (maks %)", r"tak larut"),
    ("Iodium (min mg/kg)", r"iodium"),
    ("Ca (maks %)", r"kalsium"),
    ("Mg (maks %)", r"magnesium"),
    ("Ca + Mg (maks %)", None),
    ("SO4 (maks %)", r"sulfat"),
]


def konversi(p: Produk) -> float:
    """Pembagi harga tampilan: Rp/ton → Rp/kg (1000); satuan lain 1."""
    return 1000.0 if p.satuan.lower() in ("ton", "t") else 1.0


def katalog() -> list[Produk]:
    """Katalog produk bawaan (ILUSTRASI) — harga Rp per satuan."""
    out = []
    for kel, nama, kat, sat, seg, spek, lok, imp, pakai, basis, vol, aktif in _K:
        f = 1000.0 if sat == "ton" else 1.0
        out.append(Produk(nama, kat, sat, float(vol), pakai * f, 0.0, 0.0, aktif, "", "ILUSTRASI katalog aplikasi",
                          harga_referensi=lok * f, harga_impor=imp * f, basis=basis, kelompok=kel, segmen=seg,
                          spek_kunci=spek))
    return out


def _norm(nama: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\(.*?\)", "", nama)).strip().lower()


def spek_kunci(standar: str, spesifikasi: list[dict]) -> str:
    """Ringkasan 'NaCl ≥96%' dari kolom standar di tabel spesifikasi Excel."""
    for b in spesifikasi or []:
        if re.search(PARAM_RINGKAS[0][1], b.get("Parameter", ""), re.I):
            v = b.get(standar)
            if isinstance(v, (int, float)):
                return f"NaCl ≥{v:g}%".replace(".", ",")
    return ""


def gabung(produk_excel: list[Produk], spesifikasi: list[dict] | None = None) -> list[Produk]:
    """Katalog + produk Excel. Produk Excel bernama sama (tanpa keterangan dalam kurung) menggantikan baris katalog di
    kelompoknya; lainnya masuk C (air/mineral) atau D (garam). Baris katalog lain tidak dicentang & volume 0."""
    kat = katalog()
    for p in kat:
        p.aktif, p.volume = False, 0.0
    sisa = []
    for e in produk_excel:
        x = copy.deepcopy(e)
        x.basis = x.basis if x.basis in BASIS else "Lokal"
        if x.harga_referensi and abs(x.harga - x.harga_referensi) > 1e-9:
            x.basis = "Custom"
        if not x.harga_referensi:
            x.basis = "Custom"
        x.spek_kunci = x.spek_kunci or spek_kunci(x.standar, spesifikasi) or x.standar
        cocok = next((i for i, p in enumerate(kat) if _norm(p.nama) == _norm(x.nama)), None)
        if cocok is not None:
            k = kat[cocok]
            x.kelompok, x.segmen = k.kelompok, k.segmen
            x.harga_impor = x.harga_impor or k.harga_impor
            kat[cocok] = x
        else:
            x.kelompok = x.kelompok or ("D" if x.kategori == "Garam" else "C")
            x.segmen = x.segmen or "Excel PRODUK"
            sisa.append(x)
    urut = {k: i for i, k in enumerate(KELOMPOK)}
    semua = kat + sisa
    return sorted(semua, key=lambda p: urut.get(p.kelompok, 9))  # sorted stabil: urutan katalog dipertahankan


def nilai_matriks(spesifikasi: list[dict], kolom: str, pola: str | None):
    """Nilai parameter ringkas untuk satu kolom standar Excel ('' bila tidak ada)."""
    if pola is None:
        return "–"
    for b in spesifikasi or []:
        if re.search(pola, b.get("Parameter", ""), re.I):
            v = b.get(kolom, "")
            return "–" if v in (None, "") else v
    return ""


def kelompok_pita(grup: str) -> str:
    """Pita header matriks dari kelompok sumber Excel."""
    g = (grup or "").lower()
    if "trending" in g:
        return "Trending"
    if "pelanggan" in g or "offtaker" in g:
        return "Offtaker"
    if any(k in g for k in ("sni", "permenperin", "codex", "standar")):
        return "Eksisting · Standar"
    return "Internal / lainnya"
