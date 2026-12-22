"""Katalog produk langkah 2. Baris pertama garam & air = nilai kertas kerja Desember 26 (dicentang);
produk lain = ilustrasi (harga pasar perkiraan, tidak dicentang). Garam & air dicentang → harga basis tertimbang FS."""
from __future__ import annotations

import copy

# (kelompok, nama, segmen, spesifikasi, NaCl min %, lokal Rp/kg, impor Rp/kg, volume ilustrasi, satuan)
ILUSTRASI = [
    ("A · Garam existing", "Garam Konsumsi Halus Beryodium", "Konsumsi", "NaCl ≥94% · iodium", 94, 6500, 5200, 55000, "ton"),
    ("A · Garam existing", "Garam Konsumsi Briket Beryodium", "Konsumsi", "NaCl ≥94% · iodium", 94, 4900, 4100, 20000, "ton"),
    ("A · Garam existing", "Garam Konsumsi Curah Beryodium", "Konsumsi", "NaCl ≥94% · iodium", 94, 1900, 1500, 0, "ton"),
    ("A · Garam existing", "Industri Iodium · Aneka Pangan", "Ind. Iodium", "NaCl ≥97% · iodium", 97, 2700, 2100, 40000, "ton"),
    ("A · Garam existing", "Industri Iodium · Pengasinan Ikan", "Ind. Iodium", "NaCl ≥94% · iodium", 94, 2300, 1800, 0, "ton"),
    ("A · Garam existing", "Industri Non-Iodium · Aneka Pangan", "Ind. Non-Iodium", "NaCl ≥97%", 97, 2300, 1800, 40000, "ton"),
    ("A · Garam existing", "Industri Non-Iodium · Penyamakan", "Ind. Non-Iodium", "NaCl ≥95%", 95, 1800, 1400, 0, "ton"),
    ("A · Garam existing", "Industri Non-Iodium · Water Softener", "Ind. Non-Iodium", "NaCl ≥97%", 97, 2100, 1600, 0, "ton"),
    ("B · Garam trending", "Garam Industri Pangan Premium", "Ind. Pangan", "NaCl ≥97%", 97, 2800, 2100, 60000, "ton"),
    ("B · Garam trending", "Garam CAP (Chlor-Alkali Plant)", "CAP", "NaCl ≥99%", 99, 1350, 1050, 45000, "ton"),
    ("B · Garam trending", "Garam Farmasi (infus, hemodialisa)", "Farmasi", "NaCl ≥99,8%", 99.8, 4500, 3800, 10000, "ton"),
    ("B · Garam trending", "Vacuum Salt (kristal vakum)", "Ind. Khusus", "NaCl ≥99,7%", 99.7, 2400, 1900, 0, "ton"),
    ("B · Garam trending", "Garam Resin Regeneration", "Ind. Khusus", "NaCl ≥99,5%", 99.5, 2000, 1500, 0, "ton"),
    ("C · Mineral & air laut", "Magnesium Sulfat (MgSO4)", "Mineral", "MgSO4 ≥98%", None, 5500, 4200, 0, "ton"),
    ("C · Mineral & air laut", "Kalium Sulfat (K2SO4)", "Mineral", "K2O ≥50%", None, 13500, 10800, 0, "ton"),
    ("C · Mineral & air laut", "Kalium Klorida (KCl)", "Mineral", "K2O ≥60%", None, 8800, 7200, 0, "ton"),
    ("C · Mineral & air laut", "Magnesium Hidroksida (Mg(OH)2)", "Mineral", "Mg(OH)2 ≥95%", None, 7500, 6000, 0, "ton"),
    ("C · Mineral & air laut", "Magnesium Klorida (MgCl2)", "Mineral", "MgCl2 46% flake", None, 3800, 3000, 0, "ton"),
    ("C · Mineral & air laut", "Natrium Hidroksida (NaOH)", "Kimia dasar", "NaOH 99% flake", None, 8900, 7300, 0, "ton"),
    ("C · Mineral & air laut", "Klorin (Cl2)", "Kimia dasar", "Cl2 99,5% cair", None, 3500, None, 0, "ton"),
    ("C · Mineral & air laut", "Bromin (Br2)", "Kimia dasar", "Br2 ≥99,5%", None, 52000, 45000, 0, "ton"),
    ("C · Mineral & air laut", "Air Minum (SWRO + remineral.)", "Air", "SNI / Permenkes", None, 15000, None, 0, "m3"),
    ("C · Mineral & air laut", "Air Industri (air proses)", "Air", "< 50 µS/cm", None, 11500, None, 0, "m3"),
    ("D · Tabel custom", "Garam Offtaker Acuan", "Offtaker", "NaCl ≥99,4%", 99.4, None, None, 30000, "ton"),
    ("D · Tabel custom", "Garam Offtaker (belum diisi)", "Offtaker", "belum diisi", None, None, None, 0, "ton"),
]
HARGA_CUSTOM = {"Garam Offtaker Acuan": 1600.0, "Garam Offtaker (belum diisi)": 0.0}
GRUP = [("0", "0 · Kertas kerja Excel", "Desember 26 · harga & kapasitas sheet Panduan", "Kertas kerja"),
        ("A", "A · Garam existing", "Konsumsi · Ind. Iodium · Ind. Non-Iodium", "Existing"),
        ("B", "B · Garam trending", "Ind. Pangan · CAP · Farmasi · Ind. Khusus", "Trending"),
        ("C", "C · Mineral & air laut berpotensi dual", "Mineral · Kimia dasar · Air", "Mineral & Air Laut"),
        ("D", "D · Tabel custom", "Offtaker", "Custom")]
OFFTAKER_ACUAN_NACL = 99.4


def katalog_awal(d: dict, kap_salt: float, kap_air: float) -> list[dict]:
    pr = d["produksi"]
    rows = [dict(kelompok="0 · Kertas kerja Excel", nama="Garam industri NaCl (kertas kerja)", segmen="Kertas kerja",
                 spek="NaCl ≥99,4%", nacl=99.4, lokal=pr["harga_salt"] * 1000, impor=None, dipakai=pr["harga_salt"] * 1000,
                 volume=kap_salt, satuan="ton", cek=True, basis="Excel"),
            dict(kelompok="0 · Kertas kerja Excel", nama="Air tawar (kertas kerja)", segmen="Air", spek="produk SWRO",
                 nacl=None, lokal=pr["harga_air"] * 1e6, impor=None, dipakai=pr["harga_air"] * 1e6, volume=kap_air,
                 satuan="m3", cek=True, basis="Excel")]
    for kel, nama, seg, spek, nacl, lok, imp, vol, sat in ILUSTRASI:
        if nama in HARGA_CUSTOM:
            dip, basis = HARGA_CUSTOM[nama], "Custom"
        else:
            dip, basis = (lok, "Lokal") if lok is not None else (imp, "Impor")
        rows.append(dict(kelompok=kel, nama=nama, segmen=seg, spek=spek, nacl=nacl, lokal=lok, impor=imp,
                         dipakai=dip, volume=vol, satuan=sat, cek=False, basis=basis))
    return rows


def grup(row: dict) -> str:
    return (row.get("kelompok") or "D")[0]


def rupiah(row: dict) -> float:
    """Pendapatan tahun 1 (Rp): ton × Rp/kg × 1000, atau m³ × Rp/m³."""
    return (row.get("volume") or 0) * (row.get("dipakai") or 0) * (1 if row.get("satuan") == "m3" else 1000)


def basis_baru(lama: dict, baru: dict) -> dict:
    """Aturan kolom Basis: memilih Lokal/Impor menyalin harga kolomnya; mengetik Harga dipakai → Custom."""
    if baru.get("basis") != lama.get("basis") and baru.get("basis") in ("Lokal", "Impor"):
        h = baru.get("lokal" if baru["basis"] == "Lokal" else "impor")
        if h is not None:
            baru["dipakai"] = h
    elif baru.get("dipakai") != lama.get("dipakai"):
        if baru.get("dipakai") == baru.get("lokal"):
            baru["basis"] = "Lokal"
        elif baru.get("dipakai") == baru.get("impor"):
            baru["basis"] = "Impor"
        else:
            baru["basis"] = "Custom"
    return baru


def jenis(row: dict) -> str:
    if row["satuan"] == "m3" or row["segmen"] == "Air":
        return "air"
    return "mineral" if row["segmen"] in ("Mineral", "Kimia dasar") else "garam"


def ringkas(katalog: list[dict]) -> dict:
    hasil = {}
    for j in ("garam", "air", "mineral"):
        rows = [r for r in katalog if r["cek"] and jenis(r) == j and (r["volume"] or 0) > 0]
        vol = sum(r["volume"] for r in rows)
        tertimbang = sum(r["volume"] * (r["dipakai"] or 0) for r in rows)
        hasil[j] = dict(n=len(rows), volume=vol, pendapatan=sum(rupiah(r) for r in rows), harga=tertimbang / vol if vol else 0.0)
    return hasil


def terapkan(d: dict, katalog: list[dict], awal: list[dict], kap_excel: float) -> None:
    """Harga basis garam/air & volume garam (kapasitas pil 2) dari katalog. Katalog = bawaan → data Excel tidak disentuh."""
    if katalog == awal:                       # kembali ke bawaan → nilai Excel dipulihkan persis
        from core import fs_desember as fd
        d0 = fd.muat_data()
        d["produksi"]["harga_salt"] = d0["produksi"]["harga_salt"]
        d["produksi"]["harga_air"] = d0["produksi"]["harga_air"]
        d["pil2"]["kapasitas_salt"] = d0["pil2"]["kapasitas_salt"]
        return
    r = ringkas(katalog)
    if r["garam"]["volume"] > 0:
        d["produksi"]["harga_salt"] = r["garam"]["harga"] / 1000
        d["pil2"]["kapasitas_salt"] = None if abs(r["garam"]["volume"] - kap_excel) < 1e-6 else r["garam"]["volume"]
    if r["air"]["volume"] > 0:
        d["produksi"]["harga_air"] = r["air"]["harga"] / 1e6


def salin(x):
    return copy.deepcopy(x)
