"""Laporan studi kelayakan (langkah 8) & daftar asumsi (langkah 9).

Laporan disusun sebagai daftar `Bagian` (judul, paragraf, butir, tabel DataFrame) agar dapat ditampilkan di Streamlit,
diunduh sebagai Markdown, dan dicetak ke PDF (kelas FPDF yang sama dengan laporan simulasi, tanpa logo).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd

from core import fs_bom
from core import fs_model as fm
from core.tampilan import format_angka

STRUKTUR = [
    "Ringkasan eksekutif", "Produk & pasar", "Teknologi & kapasitas", "Investasi (CAPEX)", "Biaya operasi (OPEX)",
    "Pendanaan & modal kerja", "Proyeksi keuangan", "Analisis kelayakan", "Analisis sensitivitas",
    "Kesimpulan & rekomendasi", "Lampiran – asumsi utama",
]

# (atribut AsumsiFS, label, satuan, kali tampilan, tahap)
PARAMETER = [
    ("hari_operasi", "Hari operasi per tahun", "hari", 1, "Teknologi & kapasitas"),
    ("jam_operasi", "Jam operasi per tahun", "jam", 1, "Teknologi & kapasitas"),
    ("umur_proyek", "Umur proyek (horizon NPV)", "tahun", 1, "Teknologi & kapasitas"),
    ("epc", "EPC + PMC pabrik + sipil + gudang", "Rp juta", 1, "CAPEX"),
    ("lahan", "Lahan", "Rp juta", 1, "CAPEX"),
    ("ppn", "PPN investasi", "Rp juta", 1, "CAPEX"),
    ("pra_proyek", "Pra proyek di luar start-up bahan", "Rp juta", 1, "CAPEX"),
    ("hari_startup", "Start-up: bahan & utilitas", "hari", 1, "CAPEX"),
    ("aktif_idc", "IDC dihitung", "ya/tidak", None, "CAPEX"),
    ("eskalasi_gaji", "Eskalasi gaji", "%/tahun", 100, "OPEX"),
    ("overhead_tk", "Overhead tenaga kerja", "% gaji", 100, "OPEX"),
    ("rm_pct", "Repair & maintenance", "% EPC", 100, "OPEX"),
    ("asuransi_pct", "Asuransi", "% EPC", 100, "OPEX"),
    ("pemasaran_pct", "Biaya pemasaran", "% penjualan garam", 100, "OPEX"),
    ("admin_pct", "Biaya administrasi & umum", "% gaji", 100, "OPEX"),
    ("handling_efektif", "Biaya handling produk", "Rp/ton", 1, "OPEX"),
    ("kemasan_efektif", "Biaya kemasan", "Rp/ton", 1, "OPEX"),
    ("transport_rp_ton", "Tarif transport rute", "Rp/ton", 1, "OPEX"),
    ("eskalasi_transport", "Eskalasi transport", "%/tahun", 100, "OPEX"),
    ("porsi_equity", "Porsi ekuitas", "%", 100, "Pendanaan"),
    ("cost_of_equity", "Cost of equity", "%", 100, "Pendanaan"),
    ("cost_of_debt", "Cost of debt", "%", 100, "Pendanaan"),
    ("bunga_ki", "Bunga kredit investasi", "%/tahun", 100, "Pendanaan"),
    ("tenor_ki", "Tenor kredit investasi", "tahun", 1, "Pendanaan"),
    ("bunga_kmk", "Bunga KMK", "%/tahun", 100, "Pendanaan"),
    ("tenor_kmk", "Tenor KMK", "tahun", 1, "Pendanaan"),
    ("bunga_idc", "Bunga pinjaman IDC", "%/tahun", 100, "Pendanaan"),
    ("pajak", "Pajak penghasilan badan", "%", 100, "Pendanaan"),
    ("umur_depresiasi", "Umur depresiasi aset fisik", "tahun", 1, "Pendanaan"),
    ("umur_amortisasi", "Umur amortisasi pra proyek & IDC", "tahun", 1, "Pendanaan"),
    ("hari_min_cash", "Kas minimum", "hari", 1, "Modal kerja"),
    ("hari_uang_muka", "Uang muka pembelian", "hari", 1, "Modal kerja"),
    ("hari_hutang", "Hutang dagang", "hari", 1, "Modal kerja"),
    ("hari_persediaan_bb", "Persediaan bahan baku", "hari", 1, "Modal kerja"),
    ("hari_piutang", "Piutang dagang", "hari", 1, "Modal kerja"),
    ("hari_persediaan_produk", "Persediaan produk", "hari", 1, "Modal kerja"),
]

CATATAN_EXCEL = [
    "Harga beberapa bahan (mis. steam, Na2SO4, NaOH, HCl) hanya naik sekali di tahun 2 lalu datar — diikuti apa adanya.",
    "Biaya pemasaran & administrasi memakai harga/gaji 2 tahun sebelumnya (lag) — diikuti apa adanya.",
    "IDC diasumsikan 0 (non aktif) sesuai keputusan pengguna; dapat dinyalakan di langkah CAPEX.",
    "Jumlah pegawai hanya menghitung jabatan aktif (Excel: Direksi & Kadiv tidak dihitung); gaji semua jabatan tetap "
    "masuk biaya.",
    "Versi 2 dengan simulasi: harga & konsumsi steam, listrik, air, dan bahan kimia dari BOM; packing bag dari Excel; "
    "biaya operator dari struktur organisasi (bukan BOM).",
    "Angsuran KMK memakai pecahan 0,166667 (dibulatkan) sehingga ada selisih sangat kecil terhadap aplikasi.",
    "Versi 2 Excel memuat asuransi dua kali (Lampiran C 'Insurance' + persen EPC) — diperbaiki: hanya persen × EPC.",
    "Harga kantong kemasan di BOM per ton, sedangkan Excel per pcs × 25 pcs/ton; Versi 2-BOM memakai kemasan dari Excel.",
]


@dataclass
class Bagian:
    judul: str
    paragraf: list[str] = field(default_factory=list)
    butir: list[str] = field(default_factory=list)
    tabel: list[tuple[str, pd.DataFrame]] = field(default_factory=list)
    catatan: str = ""


# ---------------------------------------------------------------- format
def rp(x_juta: float | None) -> str:
    if x_juta is None:
        return "–"
    a, t = abs(x_juta), "−" if x_juta < 0 else ""
    if a >= 1e6:
        return f"{t}Rp {format_angka(a / 1e6, 2)} triliun"
    if a >= 1e3:
        return f"{t}Rp {format_angka(a / 1e3, 1)} miliar"
    return f"{t}Rp {format_angka(a, 1)} juta"


def pct(x: float | None, d: int = 2) -> str:
    return "–" if x is None else f"{format_angka(x * 100, d)} %"


def teks_sel(x, d: int = 0) -> str:
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return "–"
    if isinstance(x, bool):
        return "ya" if x else "tidak"
    if isinstance(x, (int, float)):
        return format_angka(x, d if abs(x) >= 100 or x == 0 or isinstance(x, int) else 2)
    return str(x)


def nilai_parameter(a: fm.AsumsiFS, attr: str, kali) -> str:
    v = getattr(a, attr)
    if kali is None:
        return "ya" if v else "tidak"
    return format_angka(v * kali, 2 if v and (kali == 100 or (isinstance(v, float) and abs(v) < 100)) else 0)


def tabel_parameter(a1: fm.AsumsiFS, a2: fm.AsumsiFS | None, tahap: str | None = None) -> pd.DataFrame:
    baris = []
    for attr, label, sat, kali, th in PARAMETER:
        if tahap and th != tahap:
            continue
        baris.append({"Tahap": th, "Parameter": label, "Satuan": sat, "Versi 1": nilai_parameter(a1, attr, kali),
                      "Versi 2": nilai_parameter(a2, attr, kali) if a2 is not None else "–"})
    return pd.DataFrame(baris)


# ---------------------------------------------------------------- isi laporan
TAHUN_RINGKAS = (1, 2, 3, 5, 10, 15)


def _tahun(a: fm.AsumsiFS) -> list[int]:
    return [t for t in TAHUN_RINGKAS if t <= a.umur_proyek] or [1]


def _tabel_tahun(h: fm.HasilFS, baris: list[str]) -> pd.DataFrame:
    th = _tahun(h.asumsi)
    return pd.DataFrame([{"Uraian (Rp juta)": b, **{f"Th {t}": h.baris[b][t] for t in th}} for b in baris])


def _sensitivitas(a: fm.AsumsiFS, h: fm.HasilFS) -> tuple[pd.DataFrame, str]:
    faktor = {"Harga garam": "harga_garam", "Pendapatan produk lain": "harga_air", "Investasi (EPC)": "investasi",
              "Pendapatan total": "pendapatan", "Utilisasi / produksi": "utilisasi", "Harga listrik": "listrik"}
    baris, ayun = [], {}
    for label, k in faktor.items():
        r = {"Faktor": label}
        for d in (0.8, 0.9, 1.1, 1.2):
            hx = fm.hitung_fs(fm.dengan_pengali(a, **{k: d}))
            r[f"NPV {d * 100:g} %"] = hx.npv
            if d in (0.8, 1.2):
                r[f"IRR {d * 100:g} %"] = (hx.irr or 0) * 100
        ayun[label] = abs(r["NPV 120 %"] - r["NPV 80 %"])
        baris.append(r)
    paling = max(ayun, key=ayun.get) if ayun else "–"
    return pd.DataFrame(baris), paling


def susun(hs: dict, versi: int, nama_skenario: str, info_teknis: dict | None = None,
          banding: dict | None = None) -> list[Bagian]:
    """Susun laporan dari hasil `sesi_fs.hasil()` untuk versi terpilih."""
    h: fm.HasilFS = hs[versi]
    a = h.asumsi
    inv, B = h.investasi, h.baris
    lain = hs.get(2 if versi == 1 else 1)
    aktif = [p for p in a.produk if p.aktif]
    df_sens, paling = _sensitivitas(a, h)
    info_teknis = info_teknis or {}
    out: list[Bagian] = []

    # 1. Ringkasan eksekutif
    b = Bagian(STRUKTUR[0])
    b.paragraf.append(
        f"Studi kelayakan skenario '{nama_skenario}' (Versi {versi}) untuk pabrik desalinasi air laut terintegrasi "
        f"penghasil garam NaCl berkapasitas {format_angka(a.volume_garam, 0)} ton/tahun. Dengan total investasi "
        f"{rp(inv['total'])} dan WACC {pct(h.wacc)}, proyek menghasilkan NPV {rp(h.npv)}, IRR {pct(h.irr)}, dan payback "
        f"{format_angka(h.payback, 2) + ' tahun' if h.payback else 'melebihi umur proyek'}. Kesimpulan: proyek "
        f"{h.status}.")
    b.tabel.append(("Indikator utama", pd.DataFrame([
        {"Indikator": "Kapasitas garam", "Nilai": f"{format_angka(a.volume_garam, 0)} t/tahun"},
        {"Indikator": "Total investasi", "Nilai": rp(inv["total"])},
        {"Indikator": "Penjualan tahun 2", "Nilai": rp(B["Jumlah penjualan"][2] if a.umur_proyek >= 2 else B["Jumlah penjualan"][1])},
        {"Indikator": "EBITDA tahun 2", "Nilai": rp(B["EBITDA"][2] if a.umur_proyek >= 2 else B["EBITDA"][1])},
        {"Indikator": "NPV", "Nilai": rp(h.npv)},
        {"Indikator": "IRR / WACC", "Nilai": f"{pct(h.irr)} / {pct(h.wacc)}"},
        {"Indikator": "Payback period", "Nilai": f"{format_angka(h.payback, 2)} tahun" if h.payback else "> umur proyek"},
        {"Indikator": "Status", "Nilai": h.status},
    ])))
    out.append(b)

    # 2. Produk & pasar
    b = Bagian(STRUKTUR[1])
    b.paragraf.append("Analisis pasar (langkah 1) belum diisi. Bagian ini memuat daftar produk, harga jual dasar, dan volume "
                      "yang dipakai dalam proyeksi pendapatan.")
    b.tabel.append(("Produk aktif", pd.DataFrame([{
        "Produk": p.nama, "Kategori": p.kategori, "Volume/tahun": p.volume, "Satuan": p.satuan, "Harga (Rp/satuan)": p.harga,
        "Eskalasi (%/th)": p.eskalasi * 100, "Pendapatan th-1 (Rp juta)": p.volume * p.harga / 1e6,
        "Standar": p.standar or "–"} for p in aktif])))
    out.append(b)

    # 3. Teknologi & kapasitas
    b = Bagian(STRUKTUR[2])
    b.paragraf.append(
        "Rantai proses: air laut → pretreatment → nanofiltrasi (NF) → SWRO → LSRRO → evaporasi MVC → kristalisasi NaCl, "
        "dimodelkan dengan WaterTAP. Versi 2 memakai CAPEX fisik dan konsumsi utilitas dari BOM hasil simulasi.")
    b.butir += [f"Kapasitas produk garam: {format_angka(a.volume_garam, 0)} ton/tahun; {format_angka(a.hari_operasi, 0)} "
                f"hari operasi/tahun.",
                f"Tenaga kerja: {format_angka(a.jumlah_pegawai, 0)} orang dalam {len(a.organisasi)} jabatan."]
    for k, v in info_teknis.items():
        b.butir.append(f"{k}: {v}")
    out.append(b)

    # 4. Investasi
    b = Bagian(STRUKTUR[3])
    kel = fs_bom.ringkas_kelompok(a.rincian_capex) if a.rincian_capex else {}
    b.tabel.append(("Ringkasan investasi", pd.DataFrame([
        {"Pos investasi": "EPC + PMC pabrik + sipil + gudang", "Rp juta": inv["epc"]},
        {"Pos investasi": "Pra proyek (start-up + konsultan)", "Rp juta": inv["pra_proyek"]},
        {"Pos investasi": "Lahan", "Rp juta": inv["lahan"]},
        {"Pos investasi": "PPN", "Rp juta": inv["ppn"]},
        {"Pos investasi": "IDC", "Rp juta": inv["idc"]},
        {"Pos investasi": "Total investasi", "Rp juta": inv["total"]},
    ])))
    if kel:
        tot = sum(kel.values()) or 1
        b.tabel.append(("Rincian EPC per kelompok", pd.DataFrame([
            {"Kelompok": k, "Rp juta": v * a.pengali.investasi, "Porsi (%)": 100 * v / tot} for k, v in kel.items()])))
    b.butir.append(f"Dibiayai ekuitas {pct(a.porsi_equity, 0)} ({rp(inv['equity'])}) dan kredit investasi "
                   f"{pct(a.porsi_debt, 0)} ({rp(inv['kredit'])}); IDC {'dihitung' if a.aktif_idc else 'tidak dihitung'}.")
    out.append(b)

    # 5. OPEX
    b = Bagian(STRUKTUR[4])
    pos = ["Bahan baku & utilitas", "Biaya variabel per ton (HPP)", "Biaya handling produk", "Biaya kemasan",
           "Tenaga kerja langsung", "Overhead tenaga kerja", "Repair & maintenance", "Biaya tetap (lampiran)",
           "Biaya proses tambahan produk", "Asuransi", "Biaya produksi", "Biaya pemasaran", "Biaya transport & distribusi",
           "Biaya administrasi & umum"]
    pos = [p for p in pos if p in B]
    b.tabel.append(("Biaya operasi (Rp juta)", _tabel_tahun(h, pos)))
    t2 = 2 if a.umur_proyek >= 2 else 1
    prod = B["Produksi garam (ton)"][t2] or 1
    b.butir.append(f"Biaya produksi tahun {t2}: {rp(B['Biaya produksi'][t2])} "
                   f"(≈ Rp {format_angka(B['Biaya produksi'][t2] * 1e6 / prod, 0)} per ton garam).")
    b.butir.append(f"Tenaga kerja {format_angka(a.jumlah_pegawai, 0)} orang, gaji {rp(a.total_gaji)}/tahun "
                   f"(eskalasi {pct(a.eskalasi_gaji, 1)}/tahun).")
    if a.rute_transport:
        b.butir.append(f"Transport: {a.rute_transport} — Rp {format_angka(a.transport_rp_ton, 0)}/ton.")
    out.append(b)

    # 6. Pendanaan & modal kerja
    b = Bagian(STRUKTUR[5])
    b.tabel.append(("Struktur pendanaan", pd.DataFrame([
        {"Uraian": "Ekuitas", "Nilai": rp(inv["equity"]), "Keterangan": f"{pct(a.porsi_equity, 0)}; CoE {pct(a.cost_of_equity)}"},
        {"Uraian": "Kredit investasi", "Nilai": rp(h.kredit["pokok_ki"]),
         "Keterangan": f"bunga {pct(a.bunga_ki)}, tenor {a.tenor_ki} th, angsuran rata triwulanan"},
        {"Uraian": "Kredit modal kerja (KMK)", "Nilai": rp(h.kredit["pokok_kmk"]),
         "Keterangan": f"bunga {pct(a.bunga_kmk)}, tenor {a.tenor_kmk} th"},
        {"Uraian": "Modal kerja tahun 1", "Nilai": rp(inv["modal_kerja_th1"]), "Keterangan": "kas, persediaan, piutang − hutang"},
        {"Uraian": "WACC", "Nilai": pct(h.wacc), "Keterangan": f"pajak {pct(a.pajak, 0)}"},
    ])))
    out.append(b)

    # 7. Proyeksi
    b = Bagian(STRUKTUR[6])
    b.tabel.append(("Laba rugi ringkas (Rp juta)", _tabel_tahun(h, [
        "Jumlah penjualan", "Beban pokok penjualan (HPP)", "Laba kotor", "EBITDA", "Depresiasi", "Amortisasi", "EBIT",
        "Bunga kredit investasi", "Bunga KMK", "EBT", "Pajak", "EAT"])))
    b.tabel.append(("Arus kas ringkas (Rp juta)", _tabel_tahun(h, [
        "Arus kas operasi", "Perubahan modal kerja", "Arus kas bersih (FCF)", "Akumulasi FCF"])))
    out.append(b)

    # 8. Kelayakan
    b = Bagian(STRUKTUR[7])
    b.paragraf.append("Kriteria kelayakan: NPV > 0 pada tingkat diskonto WACC dan IRR > WACC. Payback dihitung dari akumulasi "
                      "depresiasi + amortisasi + EAT terhadap investasi.")
    kol = {f"Versi {versi}": h}
    if lain is not None:
        kol[f"Versi {2 if versi == 1 else 1}"] = lain
    b.tabel.append(("Indikator kelayakan", pd.DataFrame([
        {"Indikator": "Total investasi", **{k: rp(x.total_investasi) for k, x in kol.items()}},
        {"Indikator": "NPV", **{k: rp(x.npv) for k, x in kol.items()}},
        {"Indikator": "IRR", **{k: pct(x.irr) for k, x in kol.items()}},
        {"Indikator": "WACC", **{k: pct(x.wacc) for k, x in kol.items()}},
        {"Indikator": "Payback (tahun)", **{k: format_angka(x.payback, 2) if x.payback else "–" for k, x in kol.items()}},
        {"Indikator": "Status", **{k: x.status for k, x in kol.items()}},
    ])))
    if banding:
        b.tabel.append(("Perbandingan skenario", pd.DataFrame([
            {"Skenario · versi": k, "Total investasi": rp(x.total_investasi), "NPV": rp(x.npv), "IRR": pct(x.irr),
             "Payback": format_angka(x.payback, 2) if x.payback else "–", "Status": x.status} for k, x in banding.items()])))
    out.append(b)

    # 9. Sensitivitas
    b = Bagian(STRUKTUR[8])
    b.paragraf.append(f"Setiap faktor diubah sendiri-sendiri. Faktor paling berpengaruh terhadap NPV (rentang ±20 %): "
                      f"{paling}.")
    b.tabel.append(("NPV (Rp juta) & IRR (%) terhadap deviasi faktor", df_sens))
    out.append(b)

    # 10. Kesimpulan
    b = Bagian(STRUKTUR[9])
    if h.layak:
        b.paragraf.append(f"Proyek LAYAK secara finansial: NPV positif {rp(h.npv)} dan IRR {pct(h.irr)} di atas WACC "
                          f"{pct(h.wacc)}.")
    else:
        b.paragraf.append(f"Proyek TIDAK LAYAK pada asumsi dasar: NPV {rp(h.npv)} dan IRR {pct(h.irr)} dibanding WACC "
                          f"{pct(h.wacc)}.")
    rek = [f"Kendalikan faktor paling sensitif ({paling}) melalui kontrak jangka panjang / lindung nilai."]
    if h.payback and h.payback > a.tenor_ki:
        rek.append(f"Payback {format_angka(h.payback, 1)} tahun melebihi tenor kredit {a.tenor_ki} tahun — pertimbangkan "
                   "tenor lebih panjang atau masa tenggang.")
    if lain is not None and lain.npv > h.npv:
        rek.append(f"Versi {2 if versi == 1 else 1} memberi NPV lebih tinggi ({rp(lain.npv)}); tinjau asumsi CAPEX/OPEX-nya.")
    if not h.layak:
        rek.append("Uji kombinasi harga jual & investasi pada pivot sensitivitas (langkah 7) untuk menemukan titik impas.")
    rek.append("Validasi harga BOM dengan penawaran vendor dan lengkapi analisis pasar sebelum keputusan investasi.")
    b.butir += rek
    out.append(b)

    # 11. Lampiran
    b = Bagian(STRUKTUR[10])
    a_lain = lain.asumsi if lain is not None else None
    a1, a2 = (a, a_lain) if versi == 1 else (a_lain or a, a)
    b.tabel.append(("Parameter utama", tabel_parameter(a1, a2)))
    b.butir += h.catatan
    b.catatan = f"Sumber data: {a.sumber_data}. Disusun {datetime.now().strftime('%d-%m-%Y %H:%M')}."
    out.append(b)
    return out


# ---------------------------------------------------------------- ekspor
def _sel_md(x) -> str:
    return teks_sel(x).replace("|", "/")


def ke_markdown(bagian: list[Bagian], judul: str) -> str:
    baris = [f"# {judul}", ""]
    for i, b in enumerate(bagian, 1):
        baris += [f"## {i}. {b.judul}", ""]
        baris += [p + "\n" for p in b.paragraf]
        baris += [f"- {x}" for x in b.butir] + ([""] if b.butir else [])
        for jdl, df in b.tabel:
            baris += [f"**{jdl}**", "", "| " + " | ".join(map(str, df.columns)) + " |",
                      "|" + "|".join("---" for _ in df.columns) + "|"]
            baris += ["| " + " | ".join(_sel_md(x) for x in r) + " |" for r in df.itertuples(index=False)]
            baris.append("")
        if b.catatan:
            baris += [f"_{b.catatan}_", ""]
    return "\n".join(baris)


_ANGKA = re.compile(r"^(−|-)?(Rp )?[\d.,]+( (%|tahun|juta|miliar|triliun))?$|^–$")


def _rata(df: pd.DataFrame) -> tuple:
    out = []
    for c in df.columns:
        nilai = df[c]
        kanan = pd.api.types.is_numeric_dtype(nilai) or all(_ANGKA.match(teks_sel(x)) for x in nilai)
        out.append("RIGHT" if kanan else "LEFT")
    return tuple(out)


def ke_pdf(bagian: list[Bagian], judul: str, sub: str) -> bytes:
    from core.laporan import _PDF

    class _PDFFS(_PDF):
        def header(self):
            if self.page_no() == 1:
                return
            self.set_font("DejaVu", "", 8)
            self.set_text_color(110)
            self.cell(0, 5, judul, align="L")
            self.set_x(self.l_margin)
            self.cell(0, 5, self.tanggal, align="R", new_x="LMARGIN", new_y="NEXT")
            self.set_draw_color(200)
            self.line(self.l_margin, self.get_y() + 1, self.w - self.r_margin, self.get_y() + 1)
            self.ln(5)
            self.set_text_color(0)

        def footer(self):
            self.set_y(-13)
            self.set_font("DejaVu", "", 8)
            self.set_text_color(110)
            self.cell(0, 8, f"Studi kelayakan – tahap pra-FS · Hal. {self.page_no()} dari {{nb}}", align="C")
            self.set_text_color(0)

    pdf = _PDFFS(judul, datetime.now().strftime("%d-%m-%Y"))
    pdf.add_page()
    pdf.judul(judul, 18)
    pdf.paragraf(sub, 10, miring=True)
    for i, b in enumerate(bagian, 1):
        pdf.judul(f"{i}. {b.judul}", 13)
        for p in b.paragraf:
            pdf.paragraf(p)
        if b.butir:
            pdf.butir(b.butir)
        for jdl, df in b.tabel:
            if df.empty:
                continue
            pdf.paragraf(jdl, 9.5, miring=True)
            n = len(df.columns)
            ukuran = 8.5 if n <= 5 else 7.5 if n <= 7 else 6.5
            lebar = tuple(min(3.0, max(1.0, max(len(teks_sel(x)) for x in [c, *df[c]]) / 10)) for c in df.columns)
            pdf.tabel([str(c) for c in df.columns], [[teks_sel(x) for x in r] for r in df.itertuples(index=False)],
                      lebar=lebar, rata=_rata(df), ukuran=ukuran)
        if b.catatan:
            pdf.paragraf(b.catatan, 8.5, miring=True)
    return bytes(pdf.output())
