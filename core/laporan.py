"""Laporan PDF "Desalination Plant Result" (Bahasa Indonesia) untuk skenario terpilih."""
from __future__ import annotations

import io
import math
import os
from dataclasses import dataclass
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from fpdf import FPDF  # noqa: E402
from fpdf.fonts import FontFace  # noqa: E402

from core import rantai as rn  # noqa: E402
from core.ekonomi import RingkasanPlant  # noqa: E402
from core.form_input import daftar_ringkas  # noqa: E402
from core.preset import Skenario  # noqa: E402
from core.sweep import LABEL_EKONOMI, METRIK  # noqa: E402
from core.tampilan import format_angka  # noqa: E402
from core.terjemahan import t  # noqa: E402

JUDUL = "Desalination Plant Result"
ION_LABEL = {"Na_+": "Na⁺", "K_+": "K⁺", "Ca_2+": "Ca²⁺", "Mg_2+": "Mg²⁺",
             "SO4_2-": "SO₄²⁻", "HCO3_-": "HCO₃⁻", "Cl_-": "Cl⁻"}
WARNA = "#0B6E99"
FONT_DIR = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf")


@dataclass
class DataLaporan:
    skenario: Skenario
    label: str
    hasil: rn.HasilRantai
    plant: RingkasanPlant
    versi_aplikasi: str
    versi_watertap: str
    disusun_oleh: str = ""
    judul_proyek: str = ""
    sweep: dict | None = None
    tornado: dict | None = None
    tanggal: datetime | None = None


def angka(x, d=2) -> str:
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    if x != 0 and abs(x) < 10 ** (-d):
        return f"{x:.2e}".replace(".", ",")
    return format_angka(x, d)


def rupiah(x: float) -> str:
    if x is None:
        return "–"
    for batas, akhiran in ((1e12, "triliun"), (1e9, "miliar"), (1e6, "juta")):
        if abs(x) >= batas:
            return f"Rp {format_angka(x / batas, 2)} {akhiran}"
    return f"Rp {format_angka(x, 0)}"


# --------------------------------------------------------------- dokumen
class _PDF(FPDF):
    def __init__(self, skenario: str, tanggal: str):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.skenario, self.tanggal = skenario, tanggal
        self.set_auto_page_break(True, margin=18)
        self.set_margins(18, 16, 18)
        self.add_font("DejaVu", "", os.path.join(FONT_DIR, "DejaVuSans.ttf"))
        self.add_font("DejaVu", "B", os.path.join(FONT_DIR, "DejaVuSans-Bold.ttf"))
        self.add_font("DejaVu", "I", os.path.join(FONT_DIR, "DejaVuSans-Oblique.ttf"))
        self.set_font("DejaVu", "", 10)

    def header(self):
        if self.page_no() == 1:
            return
        self.set_font("DejaVu", "", 8)
        self.set_text_color(110)
        self.cell(0, 5, f"{JUDUL} — {self.skenario}", align="L")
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
        self.cell(0, 8, f"Internal · Hasil simulasi untuk tahap screening, bukan desain detail · Hal. {self.page_no()} dari {{nb}}",
                  align="C")
        self.set_text_color(0)

    # ---- elemen
    def judul(self, teks: str, ukuran=15):
        if self.get_y() > self.h - 50:
            self.add_page()
        self.ln(2)
        self.set_font("DejaVu", "B", ukuran)
        self.set_text_color(11, 110, 153)
        self.multi_cell(0, 8, teks, new_x="LMARGIN", new_y="NEXT")
        self.set_text_color(0)
        self.set_font("DejaVu", "", 10)
        self.ln(1)

    def subjudul(self, teks: str):
        self.judul(teks, 12)

    def paragraf(self, teks: str, ukuran=10, miring=False):
        self.set_font("DejaVu", "I" if miring else "", ukuran)
        self.multi_cell(0, 5.2, teks, new_x="LMARGIN", new_y="NEXT")
        self.set_font("DejaVu", "", 10)
        self.ln(1.5)

    def butir(self, daftar: list[str], ukuran=9.5):
        self.set_font("DejaVu", "", ukuran)
        for teks in daftar:
            self.set_x(self.l_margin + 3)
            self.multi_cell(0, 5, f"•  {teks}", new_x="LMARGIN", new_y="NEXT")
        self.set_font("DejaVu", "", 10)
        self.ln(1.5)

    def tabel(self, kepala: list[str], baris: list[list], lebar: tuple | None = None, rata=None, ukuran=8.5):
        self.set_font("DejaVu", "", ukuran)
        rata = rata or tuple("LEFT" if i == 0 else "RIGHT" for i in range(len(kepala)))
        gaya = FontFace(emphasis="BOLD", fill_color=(226, 239, 246))
        with self.table(col_widths=lebar, text_align=rata, headings_style=gaya, line_height=5,
                        borders_layout="HORIZONTAL_LINES", cell_fill_color=(248, 250, 252),
                        cell_fill_mode="ROWS") as tb:
            r = tb.row()
            for k in kepala:
                r.cell(k)
            for b in baris:
                r = tb.row()
                for x in b:
                    r.cell("" if x is None else str(x))
        self.set_font("DejaVu", "", 10)
        self.ln(3)

    def gambar(self, fig, lebar_mm=174):
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=170, bbox_inches="tight")
        plt.close(fig)
        buf.seek(0)
        tinggi = lebar_mm * fig.get_figheight() / fig.get_figwidth()
        if self.get_y() + tinggi > self.h - 20:
            self.add_page()
        self.image(buf, x=(self.w - lebar_mm) / 2, w=lebar_mm)
        self.ln(3)


# ---------------------------------------------------------------- grafik
def _gaya(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.3)


def grafik_diagram_alir(r: rn.HasilRantai, faktor: float):
    tahap = [h for h in r.tahap if not rn.lewati(h.model_id)]
    n = len(tahap) + 2
    fig, ax = plt.subplots(figsize=(max(10.0, 0.95 * n), 3.2))
    ax.set_xlim(0, n)
    ax.set_ylim(0, 3)
    ax.axis("off")
    kotak = [("Air laut", f"{format_angka(r.umpan.debit * faktor, 0)} m³/jam")] + [
        (f"{h.posisi}. {h.nama_model.split(' (')[0]}", "") for h in tahap] + [("NaCl", f"{format_angka(rn.kristal_kg_jam(r) * faktor / 1000, 1)} t/jam")]
    for i, (nama, ket) in enumerate(kotak):
        x = i + 0.5
        warna = "#e2eff6" if 0 < i < n - 1 else "#fff3c4"
        ax.add_patch(plt.Rectangle((x - 0.43, 1.6), 0.86, 0.9, facecolor=warna, edgecolor=WARNA, lw=1.2))
        ax.text(x, 2.05, "\n".join(_bungkus(nama, 13)), ha="center", va="center", fontsize=7.5, weight="bold")
        if ket:
            ax.text(x, 1.35, ket, ha="center", va="center", fontsize=7)
        if i < n - 1:
            ax.annotate("", xy=(x + 0.57, 2.05), xytext=(x + 0.43, 2.05),
                        arrowprops={"arrowstyle": "->", "color": WARNA, "lw": 1.3})
    for i, h in enumerate(tahap, start=1):
        # aliran yang meninggalkan plant di tahap ini (bukan yang diteruskan)
        keluar = h.konsentrat if rn.MODEL[h.model_id].teruskan == "produk" else h.produk
        if keluar is None:
            continue
        x = i + 0.5
        ax.annotate("", xy=(x, 0.75), xytext=(x, 1.6), arrowprops={"arrowstyle": "->", "color": "#888", "lw": 1})
        teks = keluar.nama.replace(" (dibuang)", "")
        ax.text(x, 0.45, "\n".join(_bungkus(teks, 15)) + f"\n{format_angka(keluar.debit * faktor, 0)} m³/jam",
                ha="center", va="center", fontsize=6.3, color="#444")
    fig.tight_layout()
    return fig


def _bungkus(teks: str, n: int) -> list[str]:
    kata, baris, kini = teks.split(), [], ""
    for k in kata:
        if len(kini) + len(k) + 1 > n and kini:
            baris.append(kini)
            kini = k
        else:
            kini = f"{kini} {k}".strip()
    return baris + [kini] if kini else baris


def grafik_energi_biaya(p: RingkasanPlant):
    nama = [_bungkus(r["Tahap"].split(" (")[0], 14) for r in p.rincian]
    label = ["\n".join(x) for x in nama]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.6))
    x = range(len(label))
    a1.bar([i - 0.2 for i in x], [r["Energi (kWh/t NaCl)"] for r in p.rincian], 0.4, label="Listrik", color=WARNA)
    a1.bar([i + 0.2 for i in x], [r["Panas (kWh_th/t NaCl)"] for r in p.rincian], 0.4, label="Panas (termal)", color="#f4a259")
    a1.set_title("Energi per ton NaCl (kWh/t)", fontsize=9)
    a2.bar(x, [r["Modal tahunan (Rp/t NaCl)"] / 1e3 for r in p.rincian], label="Modal tahunan", color=WARNA)
    bawah = [r["Modal tahunan (Rp/t NaCl)"] / 1e3 for r in p.rincian]
    a2.bar(x, [r["Listrik (Rp/t NaCl)"] / 1e3 for r in p.rincian], bottom=bawah, label="Listrik", color="#8ecae6")
    bawah = [b + r["Listrik (Rp/t NaCl)"] / 1e3 for b, r in zip(bawah, p.rincian)]
    a2.bar(x, [r["OPEX lain (Rp/t NaCl)"] / 1e3 for r in p.rincian], bottom=bawah, label="OPEX lain", color="#f4a259")
    a2.set_title("Biaya per ton NaCl (ribu Rp/t)", fontsize=9)
    for a in (a1, a2):
        a.set_xticks(list(x))
        a.set_xticklabels(label, fontsize=6.5)
        a.tick_params(axis="y", labelsize=7)
        a.legend(fontsize=7, frameon=False)
        _gaya(a)
    fig.tight_layout()
    return fig


def grafik_sweep(sweep: dict):
    baris = [b for b in sweep["baris"]]
    s1, s2, metrik = sweep["s1"], sweep["s2"], sweep.get("metrik", "biaya_bersih_per_t_rp")
    nama_m, satuan_m = METRIK[metrik]
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    skala = 1e6 if satuan_m.startswith("Rp") else 1.0
    if skala != 1.0:
        satuan_m = f"juta {satuan_m}"
    if s2 is None:
        xs = [b["x"] for b in baris]
        ys = [b.get(metrik, math.nan) / skala if b["sukses"] else math.nan for b in baris]
        ax.plot(xs, ys, "o-", color=WARNA)
        ax.set_xlabel(f"{s1.label} ({s1.satuan})", fontsize=8)
        ax.set_ylabel(f"{nama_m} ({satuan_m})", fontsize=8)
        _gaya(ax)
    else:
        nx, ny = len(s1.nilai), len(s2.nilai)
        z = [[math.nan] * nx for _ in range(ny)]
        for b in baris:
            if b["sukses"]:
                z[b["j"]][b["i"]] = b.get(metrik, math.nan) / skala
        im = ax.imshow(z, origin="lower", aspect="auto", cmap="viridis",
                       extent=(min(s1.nilai), max(s1.nilai), min(s2.nilai), max(s2.nilai)))
        fig.colorbar(im, ax=ax, label=satuan_m)
        ax.set_xlabel(f"{s1.label} ({s1.satuan})", fontsize=8)
        ax.set_ylabel(f"{s2.label} ({s2.satuan})", fontsize=8)
    ax.set_title(nama_m, fontsize=9)
    ax.tick_params(labelsize=7)
    fig.tight_layout()
    return fig


def grafik_tornado(tor: dict):
    nama_m, satuan_m = METRIK[tor["metrik"]]
    baris = list(reversed(tor["baris"]))
    fig, ax = plt.subplots(figsize=(7.5, 0.9 + 0.38 * len(baris)))
    skala = 1e6 if abs(tor["dasar"]) >= 1e5 else 1.0
    if skala != 1.0:
        satuan_m = f"juta {satuan_m}"
    dasar = tor["dasar"] / skala
    for i, b in enumerate(baris):
        for nilai, warna in ((b["Hasil rendah"], "#3a86ff"), (b["Hasil tinggi"], "#ff006e")):
            if nilai is not None and not math.isnan(nilai):
                ax.barh(i, nilai / skala - dasar, left=dasar, color=warna, height=0.6)
    ax.axvline(dasar, color="gray", ls="--", lw=1)
    ax.set_yticks(range(len(baris)))
    ax.set_yticklabels([b["Parameter"] for b in baris], fontsize=7)
    ax.set_xlabel(f"{nama_m} ({satuan_m}) — biru: −{tor['persen']:.0%}, merah: +{tor['persen']:.0%}", fontsize=7.5)
    ax.tick_params(axis="x", labelsize=7)
    _gaya(ax)
    fig.tight_layout()
    return fig


# --------------------------------------------------------------- isi
def buat_pdf(d: DataLaporan) -> bytes:
    tgl = (d.tanggal or datetime.now()).strftime("%d-%m-%Y %H:%M")
    sk, r, p = d.skenario, d.hasil, d.plant
    k = sk.konfig
    pdf = _PDF(d.label, tgl)

    # ---- sampul
    pdf.add_page()
    pdf.ln(55)
    pdf.set_font("DejaVu", "B", 26)
    pdf.set_text_color(11, 110, 153)
    pdf.cell(0, 14, JUDUL, align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0)
    pdf.set_font("DejaVu", "", 12)
    pdf.ln(4)
    if d.judul_proyek:
        pdf.multi_cell(0, 7, d.judul_proyek, align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.multi_cell(0, 7, f"Skenario: {d.label}", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(18)
    pdf.set_font("DejaVu", "", 10)
    for kiri, kanan in [("Tanggal dibuat", tgl), ("Disusun oleh", d.disusun_oleh or "–"),
                        ("Aplikasi", f"Desalination Plant Simulator v{d.versi_aplikasi}"),
                        ("Model proses", f"WaterTAP {d.versi_watertap} (IDAES / Pyomo, solver IPOPT)"),
                        ("Preset dasar", sk.nama)]:
        pdf.set_x(45)
        pdf.cell(45, 7, kiri, new_x="RIGHT")
        pdf.cell(0, 7, f": {kanan}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(30)
    pdf.paragraf("Dokumen ini dihasilkan otomatis dari simulasi. Angka bertanda ASUMSI adalah nilai contoh yang "
                 "harus diganti dengan data lokasi/vendor sebelum dipakai untuk keputusan investasi.", 8.5, miring=True)

    # ---- 1. ringkasan
    pdf.add_page()
    pdf.judul("1. Ringkasan")
    pdf.paragraf(
        f"Plant dirancang menghasilkan {format_angka(p.garam_t_thn, 0)} ton NaCl per tahun dari air laut melalui rantai "
        f"{d.label}. Kebutuhan air laut {format_angka(p.debit_air_laut_m3_jam, 0)} m³/jam yang dibagi ke "
        f"{p.jumlah_train} train paralel. Selain garam, plant menghasilkan air tawar "
        f"{format_angka(p.air_tawar_m3_thn / 365, 0)} m³/hari. Biaya produksi garam diperkirakan "
        f"{rupiah(p.biaya_per_t_rp)} per ton, atau {rupiah(p.biaya_bersih_per_t_rp)} per ton setelah dikurangi "
        f"pendapatan penjualan air tawar."
    )
    pdf.tabel(["Indikator", "Nilai", "Satuan"], [
        ["Produksi NaCl", angka(p.garam_t_thn, 0), "ton/tahun"],
        ["Air tawar (produk samping)", angka(p.air_tawar_m3_thn / 365, 0), "m³/hari"],
        ["Kebutuhan air laut", angka(p.debit_air_laut_m3_jam, 0), "m³/jam"],
        ["Jumlah train (kapasitas " + angka(k.debit_basis_m3_jam, 0) + " m³/jam)", str(p.jumlah_train), "train"],
        ["Energi listrik spesifik", angka(p.energi_kwh_per_t, 0), "kWh/t NaCl"],
        ["Energi termal spesifik", angka(p.energi_panas_kwh_per_t, 0), "kWh_th/t NaCl"],
        ["Daya listrik / panas terpasang", f"{angka(p.daya_mw, 1)} / {angka(p.panas_mw, 1)}", "MW / MW_th"],
        ["Biaya produksi", angka(p.biaya_per_t_rp, 0), "Rp/t NaCl"],
        ["Biaya bersih (setelah pendapatan air)", angka(p.biaya_bersih_per_t_rp, 0), "Rp/t NaCl"],
        ["CAPEX", angka(p.capex_rp / 1e9, 2), "Rp miliar"],
        ["Payback sederhana", angka(p.payback_thn, 1) if p.payback_thn else "–", "tahun"],
        ["Emisi CO₂ (listrik + panas)", angka(p.co2_t_thn, 0), "t/tahun"],
        ["Kemurnian NaCl (perkiraan)", angka(p.kemurnian_persen, 1), "% berat kering"],
        ["Bittern", angka(p.bittern_m3_thn / 365, 0), "m³/hari"],
        ["Konsentrat NF dibuang", angka(p.konsentrat_nf_m3_thn / 365, 0), "m³/hari"],
    ] + ([["Limbah pretreatment (lumpur/backwash)", angka(p.limbah_pretreatment_m3_thn / 365, 1), "m³/hari"]]
         if p.limbah_pretreatment_m3_thn else [])
      + ([["Brine keluar plant", angka(p.brine_buang_m3_thn / 365, 0), "m³/hari"]] if p.brine_buang_m3_thn else []) + ([["Luas tambak surya", angka(p.luas_tambak_ha, 0), "ha"]] if p.luas_tambak_ha else []),
        lebar=(80, 50, 44), rata=("LEFT", "RIGHT", "LEFT"))

    # ---- 2. data umpan & parameter
    pdf.judul("2. Data umpan dan parameter")
    ion = k.ion_mg_L
    pdf.tabel(["Ion", "Konsentrasi (mg/L)"], [[ION_LABEL.get(i, i), angka(c, 0)] for i, c in ion.items()] +
              [["Total ion (TDS model)", angka(sum(ion.values()), 0)]] +
              ([["TDS terukur", angka(sk.tds_terukur_mg_L, 0)]] if sk.tds_terukur_mg_L else []) +
              ([["TSS (padatan tersuspensi)", angka(k.tss_mg_L, 1)]] if k.tss_mg_L else []), lebar=(90, 84))
    pdf.subjudul("Susunan tahap")
    pdf.tabel(["Tahap", "Model", "Kelompok", "Diteruskan"],
              [[str(h.posisi), h.nama_model, rn.NAMA_KELOMPOK.get(h.kelompok, h.kelompok),
                "–" if rn.lewati(h.model_id) else
                ("air terolah/permeat" if rn.MODEL[h.model_id].teruskan == "produk" else "konsentrat/brine")]
               for h in r.tahap], lebar=(14, 80, 44, 36), rata=("CENTER", "LEFT", "LEFT", "LEFT"), ukuran=8)
    e = sk.ekonomi
    pdf.subjudul("Parameter ekonomi dan lingkungan (ASUMSI bila tidak diganti)")
    pdf.tabel(["Parameter", "Nilai", "Satuan"], [
        [LABEL_EKONOMI["kurs_rp_per_usd"][0], angka(e.kurs_rp_per_usd, 0), "Rp/USD"],
        [LABEL_EKONOMI["tarif_listrik_rp_kwh"][0], angka(e.tarif_listrik_rp_kwh, 0), "Rp/kWh"],
        [LABEL_EKONOMI["harga_garam_rp_t"][0], angka(e.harga_garam_rp_t, 0), "Rp/t"],
        [LABEL_EKONOMI["harga_air_rp_m3"][0], angka(e.harga_air_rp_m3, 0), "Rp/m³"],
        ["Suku bunga / umur plant", f"{angka(100 * e.suku_bunga, 1)} % / {e.umur_tahun}", "– / tahun"],
        ["Jam operasi", angka(e.jam_operasi, 0), "jam/tahun"],
        ["Faktor emisi listrik / panas", f"{angka(e.faktor_emisi_kg_kwh, 2)} / {angka(e.faktor_emisi_panas_kg_kwh, 2)}",
         "kg CO₂/kWh"],
    ], lebar=(80, 50, 44), rata=("LEFT", "RIGHT", "LEFT"))

    # ---- 3. diagram alir & aliran
    pdf.judul("3. Diagram alir dan neraca massa")
    pdf.gambar(grafik_diagram_alir(r, p.faktor))
    f = p.faktor
    baris = []
    for h in r.tahap:
        for a in (h.produk, h.konsentrat):
            if a is None or rn.lewati(h.model_id):
                continue
            baris.append([a.nama, angka(a.debit * f, 1), angka(a.air_kg_jam * f / 1000, 1),
                          angka(a.tds_kg_jam * f / 1000, 2), angka(a.konsentrasi_g_L, 2), angka(100 * a.fraksi_massa, 2)])
    pdf.tabel(["Aliran", "Debit (m³/jam)", "Air (t/jam)", "TDS (t/jam)", "Kons. (g/L)", "TDS (%)"], baris,
              lebar=(58, 24, 22, 22, 22, 22))
    neraca = rn.neraca_massa(r)
    maks = max(max(abs(b["Galat air (%)"]), abs(b["Galat TDS (%)"])) for b in neraca)
    pdf.paragraf(f"Pemeriksaan neraca massa: galat maksimum {angka(maks, 3)} % "
                 f"({'tertutup, < 1 %' if maks <= 1 else 'MELEBIHI 1 % — periksa tahap terkait'}).")
    pdf.tabel(["Tahap", "Galat air (%)", "Galat TDS (%)"],
              [[b["Tahap"], angka(b["Galat air (%)"], 3), angka(b["Galat TDS (%)"], 3)] for b in neraca], lebar=(110, 32, 32))

    # ---- 4. energi & biaya
    pdf.judul("4. Energi dan biaya per tahap")
    pdf.gambar(grafik_energi_biaya(p))
    pdf.tabel(["Tahap", "Daya (MW)", "Listrik (kWh/t)", "Panas (kWh/t)", "CAPEX (Rp M)", "Total (Rp/t)"],
              [[x["Tahap"], angka(x["Daya (MW)"], 2), angka(x["Energi (kWh/t NaCl)"], 0), angka(x["Panas (kWh_th/t NaCl)"], 0),
                angka(x["CAPEX (Rp miliar)"], 1), angka(x["Total (Rp/t NaCl)"], 0)] for x in p.rincian],
              lebar=(58, 20, 24, 24, 24, 24))

    # ---- 5. hasil per tahap
    pdf.judul("5. Hasil model per tahap")
    for h in r.tahap:
        pdf.subjudul(f"Tahap {h.posisi} · {rn.NAMA_KELOMPOK.get(h.kelompok, h.kelompok)}: {h.nama_model}")
        m = rn.MODEL[h.model_id]
        if m.keterangan:
            pdf.paragraf(m.keterangan, 8.5, miring=True)
        if rn.lewati(h.model_id):
            continue
        ringkas = [
            ["Modul paralel per train (faktor skala)", angka(h.faktor_skala, 2), ""],
            ["SEC (WaterTAP)", angka(h.sec_kwh_m3, 2), "kWh/m³"],
            ["LCOW (WaterTAP, harga listrik bawaan model)", angka(h.lcow_usd_m3, 3), "USD/m³"],
        ]
        if h.kristal_kg_jam:
            ringkas.append(["Kristal NaCl per train", angka(h.kristal_kg_jam / 1000, 3), "t/jam"])
        if h.kemurnian_persen:
            ringkas.append(["Kemurnian NaCl (perkiraan)", angka(h.kemurnian_persen, 1), "%"])
        pdf.tabel(["Besaran", "Nilai", "Satuan"], ringkas, lebar=(100, 40, 34), rata=("LEFT", "RIGHT", "LEFT"))
        if h.keluaran:
            utama = set(daftar_ringkas(m.katalog))
            masuk = [e for e in h.keluaran if e["is_input"] and not e["is_readonly"] and e["name"] in utama]
            if masuk:
                pdf.tabel(["Input utama", "Nilai", "Satuan"],
                          [[t(e["name"]) + (" (otomatis)" if e["name"] in m.terkunci else ""),
                            angka(e["value"], max(2, int(e["rounding"] or 0))), t(e["display_units"])] for e in masuk],
                          lebar=(100, 40, 34), rata=("LEFT", "RIGHT", "LEFT"))
            keluar = [e for e in h.keluaran if e["is_output"]][:24]
            pdf.tabel(["Output utama", "Nilai", "Satuan"],
                      [[t(e["name"]), angka(e["value"], max(2, int(e["rounding"] or 0))), t(e["display_units"])] for e in keluar],
                      lebar=(100, 40, 34), rata=("LEFT", "RIGHT", "LEFT"))
        for teks in h.peringatan:
            pdf.paragraf(f"Peringatan: {teks}", 8.5)

    # ---- 6. analisis sensitivitas (opsional)
    if d.sweep or d.tornado:
        pdf.judul("6. Analisis sensitivitas")
        if d.sweep:
            s1, s2 = d.sweep["s1"], d.sweep["s2"]
            pdf.paragraf(f"Parameter sweep: {s1.label}" + (f" × {s2.label}" if s2 else "") +
                         f" ({len(d.sweep['baris'])} titik, {sum(1 for b in d.sweep['baris'] if not b['sukses'])} gagal).")
            pdf.gambar(grafik_sweep(d.sweep), 150)
        if d.tornado:
            pdf.paragraf(f"Grafik tornado: perubahan ±{d.tornado['persen']:.0%} tiap parameter terhadap "
                         f"{METRIK[d.tornado['metrik']][0].lower()} (nilai dasar {angka(d.tornado['dasar'], 0)} "
                         f"{METRIK[d.tornado['metrik']][1]}).")
            pdf.gambar(grafik_tornado(d.tornado), 150)

    # ---- 7. asumsi & batasan
    pdf.judul(f"{7 if (d.sweep or d.tornado) else 6}. Asumsi dan batasan")
    umum = [
        "Setiap tahap dimodelkan dengan flowsheet WaterTAP pada debit acuannya lalu dikalikan jumlah modul paralel "
        "(kecuali unit pretreatment zero-order dan kristalisator yang disolve pada debit per train karena biayanya "
        "memiliki skala ekonomi). Biaya = jumlah modul × biaya satu modul.",
        "Urutan tahap disusun pengguna. Unit pretreatment dan NF meneruskan air terolah/permeat; tahap lain meneruskan "
        "konsentrat/brine. Unit zero-order memakai parameter database WaterTAP (koefisien recovery/penyisihan dan kurva "
        "biaya), bukan desain detail.",
        "Tahap dirangkai berurutan (sequential): keluaran satu tahap menjadi umpan tahap berikutnya; daur ulang antar "
        "tahap tidak dimodelkan dan rantai tidak dioptimasi secara bersamaan.",
        "Setelah NF, model hanya mengenal TDS/NaCl; komposisi ion relatif dianggap tetap untuk perhitungan NaCl dan kemurnian.",
        "Biaya WaterTAP dalam USD (tahun dasar model) dikonversi dengan kurs pada parameter ekonomi tanpa penyesuaian inflasi.",
        "Hasil ini untuk tahap screening/studi kelayakan awal, bukan desain detail.",
    ]
    pdf.butir(umum + list(sk.asumsi))
    asumsi_tahap = [f"{rn.label_tahap(h)}: {'; '.join(h.asumsi)}" for h in r.tahap if h.asumsi]
    if asumsi_tahap:
        pdf.subjudul("Asumsi per tahap")
        pdf.butir(asumsi_tahap)

    # ---- lampiran
    pdf.add_page()
    pdf.judul("Lampiran A. Daftar input lengkap per tahap")
    for h in r.tahap:
        masuk = [e for e in h.keluaran if e["is_input"] and not e["is_readonly"]]
        if not masuk:
            continue
        pdf.subjudul(rn.label_tahap(h))
        pdf.tabel(["Input", "Nilai", "Satuan", "Status"],
                  [[t(e["name"]), angka(e["value"], max(2, int(e["rounding"] or 0))), t(e["display_units"]),
                    "fixed" if e["fixed"] else "dihitung/dioptimasi"] for e in masuk],
                  lebar=(84, 32, 30, 28), rata=("LEFT", "RIGHT", "LEFT", "LEFT"), ukuran=7.5)
    pdf.judul("Lampiran B. Referensi")
    pdf.butir([
        "WaterTAP — Water Treatment Technoeconomic Assessment Platform, National Alliance for Water Innovation (NAWI), "
        "https://github.com/watertap-org/watertap (lisensi BSD-3-Clause).",
        "IDAES Process Modeling Framework, https://idaes.org.",
        "Pyomo — Python Optimization Modeling Objects, https://www.pyomo.org; solver IPOPT.",
    ])
    return bytes(pdf.output())
