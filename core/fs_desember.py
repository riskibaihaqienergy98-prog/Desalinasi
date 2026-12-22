"""Input studi kelayakan dari kertas kerja "Desember 26" (data/fs/desember26.json) → parameter lini masa.

Langkah 1–6 sheet "Panduan NPV-IRR-PP" diterjemahkan ke Python:
* pil 1 (investasi referensi EPC) — semua dari tabel input Excel;
* pil 2 (packager BOM) — CAPEX, bahan baku & utilitas, dan R&M dari BOM hasil simulasi WaterTAP
  (`ParamBOM`); pos non-BOM (PMT, sipil, bangunan) diskalakan dengan aturan six-tenths.

Keanehan Excel yang ditiru agar hasil identik ditandai "(meniru Excel)".
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from core.fs_lini import KOLOM, Bahan, InputLini

DATA = Path(__file__).resolve().parents[1] / "data" / "fs" / "desember26.json"
IDX_CNG, IDX_LISTRIK, IDX_STEAM = 2, 3, 1   # urutan baris bahan 181..190


@lru_cache(maxsize=1)
def _baca() -> str:
    return DATA.read_text(encoding="utf-8")


def muat_data() -> dict:
    """Salinan baru data Desember 26 (aman diubah pemanggil)."""
    return json.loads(_baca())


def round_excel(x: float, n: int = 0) -> float:
    """ROUND Excel: setengah dibulatkan menjauhi nol."""
    k = 10 ** n
    return math.floor(abs(x) * k + 0.5) / k * (1 if x >= 0 else -1)


# ---------------------------------------------------------------- turunan bersama (langkah 3, 5, 6)
@dataclass
class Dasar:
    jam_operasi: float           # E158
    kapasitas_salt: float        # E167
    kapasitas_air: float         # E168
    jumlah_tk: float             # E234
    gaji_per_orang: float        # E235
    total_gaji: float            # H217
    handling: float              # E232 + E233
    wacc: float                  # E260
    bahan: list[Bahan]           # tabel pil 1 dengan rumus E183/E184/F183 sudah dihitung


def dasar(d: dict) -> Dasar:
    pr, en, bl, pw = d["produksi"], d["energi"], d["biaya_lain"], d["pajak_wacc"]
    jam = pr["jam_per_hari"] * pr["hari_operasi"] + pr["tambahan_jam"]
    oee = pr["oee"][0] * pr["oee"][1] * pr["oee"][2]
    kap_salt = pr["laju_salt"] * jam * oee
    kap_air = pr["laju_air"] * jam
    org = bl["organisasi"]
    total_gaji = sum(o["orang"] * o["gaji"] * o["kali"] / 1e6 for o in org)
    tk = sum(o["orang"] * o["dihitung"] for o in org)
    handling = sum(h["harga"] * h["liter_jam"] / (h["liter_jam"] * pr["laju_salt"]) * h["dipakai"]
                   for h in bl["handling"] if h["liter_jam"]) / 1e6
    kemasan = sum(k["jumlah"] * k["harga"] for k in bl["kemasan"]) * bl["kemasan_dipakai"] / 1e6
    if d["umum"]["metode_wacc"] == 2:
        ev = 1 - pw["porsi_utang"]
        ke = pw["rf"] + pw["beta"] * pw["mrp"]          # beta relevered = beta benchmark (unlever lalu relever)
        wacc = ev * ke + pw["porsi_utang"] * pw["kd"] * (1 - pw["pajak"])
    else:
        wacc = pw["wacc_ketik"]
    bahan = []
    for i, b in enumerate(d["bahan"]):
        konsumsi, harga = b["konsumsi"], b["harga"]
        if i == IDX_LISTRIK and b.get("rumus_konsumsi"):
            konsumsi = en["daya_kw"] / pr["laju_salt"]                               # E184 = E197
        if i == IDX_CNG and b.get("rumus_harga"):
            harga = en["harga_gas_usd"] * d["investasi"]["kurs"] / 1e6                 # F183 = E203
        bahan.append(Bahan(b["nama"], b["satuan"], konsumsi, harga, b["eskalasi"], b["eskalasi_sd"],
                           b["hari_persediaan"], b["hari_uang_muka"], b["hari_utang"], i == IDX_LISTRIK))
    return Dasar(jam, kap_salt, kap_air, tk, total_gaji / tk if tk else 0.0, total_gaji, handling + kemasan, wacc, bahan)


def _umum(d: dict, ds: Dasar) -> dict:
    u, iv, pr, bl, pw = d["umum"], d["investasi"], d["produksi"], d["biaya_lain"], d["pajak_wacc"]
    return dict(
        umur=u["umur"], f_harga_salt=u["f_harga_salt"], f_harga_air=u["f_harga_air"], f_pendapatan=u["f_pendapatan"],
        f_utilisasi=u["f_utilisasi"], f_listrik=u["f_listrik"],
        lahan=iv["lahan"], ppn=iv["ppn"], idc=iv["idc"], porsi_ki=iv["porsi_ki"], bunga_ki=iv["bunga_ki"],
        tenor_ki=iv["tenor_ki"], porsi_kmk=iv["porsi_kmk"], bunga_kmk=iv["bunga_kmk"], tenor_kmk=iv["tenor_kmk"],
        hari_operasi=pr["hari_operasi"], utilisasi=pr["utilisasi"], harga_salt=pr["harga_salt"],
        eskalasi_salt=pr["eskalasi_salt"], harga_air=pr["harga_air"], eskalasi_air=pr["eskalasi_air"],
        hari_persediaan_produk=pr["hari_persediaan_produk"], hari_piutang_salt=pr["hari_piutang_salt"],
        hari_piutang_air=pr["hari_piutang_air"], hari_kas_minimum=pr["hari_kas_minimum"],
        handling=ds.handling, gaji_per_orang=ds.gaji_per_orang, eskalasi_gaji=bl["eskalasi_gaji"],
        overhead_tk=bl["overhead_tk"], asuransi_pct=bl["asuransi_pct"], pemasaran_pct=bl["pemasaran_pct"],
        admin_pct=bl["admin_pct"], pajak=pw["pajak"], umur_depresiasi=pw["umur_depresiasi"],
        umur_amortisasi=pw["umur_amortisasi"], wacc=ds.wacc,
    )


def _occ(d: dict) -> float:
    iv = d["investasi"]
    return (sum(o["orang"] * o["honor"] * o["bulan"] * o["masuk"] for o in iv["occ"])
            + iv["biaya_dinas"] * iv["biaya_dinas_masuk"]) / 1e6                    # J130


def _startup(bahan: list[Bahan], produksi: list[float], d: dict) -> float:
    pr = d["produksi"]
    return sum(b.konsumsi * b.harga * q * d["investasi"]["hari_startup"] / pr["hari_operasi"]
               for b, q in zip(bahan, produksi))                                     # J118 / T118


# ---------------------------------------------------------------- pil 1
def input_pil1(d: dict | None = None) -> InputLini:
    d = d or muat_data()
    ds, iv = dasar(d), d["investasi"]
    epc = sum((e["konstruksi"] + e["peralatan"] + e["instalasi"]) * e["masuk"] * iv["kurs_rmb"] / 1e6 for e in iv["epc"])
    capex = (iv["referensi_usd"] * iv["kurs"] / 1e6 + epc) * d["umum"]["f_investasi"]   # E87
    pra = sum(k["nilai"] for k in iv["konsultan"]) + _startup(ds.bahan, [ds.kapasitas_salt] * len(ds.bahan), d) + _occ(d)
    return InputLini(**_umum(d, ds), capex=capex, pra_proyek=pra, kapasitas_salt=ds.kapasitas_salt,
                     kapasitas_air=ds.kapasitas_air, bahan=ds.bahan, jumlah_tk=ds.jumlah_tk,
                     rm_pct=d["biaya_lain"]["rm_pct"])


# ---------------------------------------------------------------- pil 2
@dataclass
class ParamBOM:
    """Keluaran BOM (satu alur) yang dipakai Panduan pil 2. Uang dalam Rupiah kecuali disebut lain."""

    rp_mie: float                 # R67 Mechanical, Instrument, Electrical, Piping (engineering)
    rp_mech: float                # R69 Mechanical material
    rp_elec: float                # R71 Electrical material
    rp_inst: float                # R73 Instrument material
    rp_mech_inst: float           # R76 Mechanical & piping installation
    rp_ei_inst: float             # R77 Electrical & instrument installation
    konsumsi: list[float]         # P181..P190 (indeks 1–3 dihitung ulang dari gas/daya/steam)
    harga: list[float]            # Q181..Q190 (indeks 2 dihitung ulang dari harga gas USD)
    gas_m3_jam: float             # P192
    daya_kw: float                # P195
    steam_t_thn: float            # P197
    harga_gas_usd: float          # P200
    rm_pct_bom: float             # P239 (R&M BOM tanpa membran, % CAPEX)
    rm_pct_bom_mem: float         # P240 (R&M BOM dengan membran & cartridge)
    rm_mem_rp: float              # ganti membran rata-rata per tahun
    rm_cart_rp: float             # ganti cartridge per tahun
    set_membran: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])  # Rp juta: NF, SWRO, LSRRO/OARO
    jumlah_train: float = 0.0


@dataclass
class Pil2:
    input: InputLini
    capex_rp: float               # M85
    kapasitas_salt: float         # M42
    faktor_skala: float           # M43


def input_pil2(bom: ParamBOM, d: dict | None = None) -> Pil2:
    d = d or muat_data()
    ds, p2, iv = dasar(d), d["pil2"], d["investasi"]
    kap = p2["kapasitas_salt"] or ds.kapasitas_salt                                  # M42
    skala = kap / ds.kapasitas_salt if ds.kapasitas_salt > 0 else 1.0               # M43
    laju = kap / ds.jam_operasi                                                      # M44
    kurs = p2["kurs_usd"] or iv["kurs"]                                              # M54
    capex_rp = (sum(p2["pos_tetap"].values()) * skala ** p2["eksponen_sipil"]
                + bom.rp_mie + bom.rp_mech + bom.rp_elec + bom.rp_inst + bom.rp_mech_inst + bom.rp_ei_inst)  # M85
    capex = capex_rp / 1e6 * d["umum"]["f_investasi"]                                # M87
    konsumsi, harga = list(bom.konsumsi), list(bom.harga)
    konsumsi[IDX_STEAM] = bom.steam_t_thn / kap                                      # P182 = P199
    konsumsi[IDX_CNG] = bom.gas_m3_jam / laju / p2["konversi_gas"]                   # P183 = P194
    konsumsi[IDX_LISTRIK] = bom.daya_kw / laju                                       # P184 = P196
    harga[IDX_CNG] = bom.harga_gas_usd * kurs / 1e6                                  # Q183 = P202
    bb = p2["bahan_bom"]
    sifat = ds.bahan + [Bahan("Bahan kimia lain & consumable membran (BOM)", "t garam", 0, 0, bb["eskalasi"],
                              bb["eskalasi_sd"], bb["hari_persediaan"], bb["hari_uang_muka"], bb["hari_utang"])]
    bahan = [Bahan(s.nama, s.satuan, k, h, s.eskalasi, s.eskalasi_sd, s.hari_persediaan, s.hari_uang_muka, s.hari_utang,
                   s.ikut_tarif_listrik) for s, k, h in zip(sifat, konsumsi, harga)]
    # bahan start-up: baris 108–116 memakai produksi pil 1 (Q108 = G108 = E167), baris 117 memakai M42 (meniru Excel)
    prod_startup = [ds.kapasitas_salt] * (len(bahan) - 1) + [kap]
    pra = sum(k["nilai"] for k in p2["konsultan"]) + _startup(bahan, prod_startup, d) + _occ(d)  # O131
    # R&M (P238–P242) dan ganti membran per umur (pola U246 = 2)
    pola = p2["pola_membran"]
    manual = p2["rm_manual"] + ((bom.rm_mem_rp if pola == 1 else 0.0) + bom.rm_cart_rp) / 1e6 / capex if capex > 0 else p2["rm_manual"]
    rm_pct = {1: manual, 2: bom.rm_pct_bom, 3: bom.rm_pct_bom_mem}[p2["pilihan_rm"]]
    umur = d["umum"]["umur"]
    tambahan = [0.0] * KOLOM
    if pola == 2:
        for t in range(1, min(umur, KOLOM - 1) + 1):
            if t < umur:
                tambahan[t] = sum(s for s, u in zip(bom.set_membran, p2["umur_membran"]) if t % u == 0)
    inp = InputLini(**_umum(d, ds), capex=capex, pra_proyek=pra, kapasitas_salt=kap,
                    kapasitas_air=ds.kapasitas_air * skala, bahan=bahan,
                    jumlah_tk=round_excel(ds.jumlah_tk * skala ** p2["eksponen_tk"]),
                    rm_pct=rm_pct, rm_tambahan=tambahan)
    return Pil2(inp, capex_rp, kap, skala)
