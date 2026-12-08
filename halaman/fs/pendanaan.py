"""Langkah 6 · Modal kerja & Pendanaan — pendanaan, pajak & penyusutan, hari modal kerja (struktur Excel)."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import fs_ui as fu
from core import sesi_fs as sf
from core import ui
from core.tampilan import format_angka

fu.kepala(6, "Modal Kerja & Pendanaan", "Struktur pendanaan (ekuitas, kredit investasi, KMK, IDC), pajak, depresiasi & "
          "amortisasi, serta hari modal kerja. Amortisasi memakai pra proyek & konsultan dari langkah CAPEX; depresiasi dan "
          "bunga mengikuti rumus Excel (angsuran rata per triwulan).")
s = sf.keadaan()
versi = fu.bar_skenario()
fu.wajib_skenario()
t = sf.target()
a0 = t["v1"]
kunci = sf.kunci_widget()

PARAM = {  # nama: (label, satuan tampilan, kali, min, max, langkah)
    "Pendanaan": [
        ("porsi_equity", "Porsi ekuitas", "%", 100, 0.0, 100.0, 1.0),
        ("cost_of_equity", "Cost of equity", "%", 100, 0.0, 100.0, 0.25),
        ("cost_of_debt", "Cost of debt (WACC)", "%", 100, 0.0, 100.0, 0.25),
        ("bunga_ki", "Bunga kredit investasi", "%/th", 100, 0.0, 100.0, 0.25),
        ("tenor_ki", "Tenor kredit investasi", "tahun", 1, 1, 30, 1),
        ("bunga_kmk", "Bunga KMK", "%/th", 100, 0.0, 100.0, 0.25),
        ("tenor_kmk", "Tenor KMK", "tahun", 1, 1, 30, 1),
        ("bunga_idc", "Bunga pinjaman IDC", "%/th", 100, 0.0, 100.0, 0.25),
    ],
    "Pajak & penyusutan": [
        ("pajak", "Pajak penghasilan badan", "%", 100, 0.0, 100.0, 0.5),
        ("umur_depresiasi", "Umur depresiasi aset fisik", "tahun", 1, 1, 50, 1),
        ("umur_amortisasi", "Umur amortisasi pra proyek & IDC", "tahun", 1, 1, 50, 1),
        ("umur_proyek", "Umur proyek (horizon NPV)", "tahun", 1, 1, 20, 1),
    ],
    "Modal kerja (hari)": [
        ("hari_operasi", "Hari operasi per tahun", "hari", 1, 1.0, 366.0, 1.0),
        ("hari_min_cash", "Kas minimum", "hari", 1, 0.0, 365.0, 1.0),
        ("hari_uang_muka", "Uang muka pembelian bahan", "hari", 1, 0.0, 365.0, 1.0),
        ("hari_hutang", "Hutang dagang", "hari", 1, 0.0, 365.0, 1.0),
        ("hari_persediaan_bb", "Persediaan bahan baku", "hari", 1, 0.0, 365.0, 1.0),
        ("hari_piutang", "Piutang dagang", "hari", 1, 0.0, 365.0, 1.0),
        ("hari_persediaan_produk", "Persediaan produk", "hari", 1, 0.0, 365.0, 1.0),
    ],
}

kiri, kanan = st.columns([1, 1.6], gap="large")
with kiri:
    for judul, daftar in PARAM.items():
        with ui.kartu(f"dana-{judul[:5]}"):
            ui.judul_kartu(judul, "berlaku V1 & V2")
            kol = st.columns(2)
            for i, (nama, label, sat, kali, lo, hi, step) in enumerate(daftar):
                nilai = getattr(a0, nama)
                if isinstance(step, int):
                    x = kol[i % 2].number_input(f"{label} ({sat})", lo, hi, int(nilai), step, key=f"fs_{nama}_{kunci}")
                else:
                    x = kol[i % 2].number_input(f"{label} ({sat})", lo, hi, float(nilai) * kali, step,
                                                key=f"fs_{nama}_{kunci}") / kali
                if abs(x - nilai) > 1e-12:
                    sf.ubah(lambda a, nama=nama, x=x: setattr(a, nama, int(x) if isinstance(step, int) else x))

h, ket = sf.hitung_langsung(versi)
with kanan:
    st.caption(ket)
    if h is None:
        st.warning(ket, icon=":material/warning:")
        st.stop()
    a = h.asumsi
    inv = h.investasi
    B = h.baris
    ui.baris_kpi([
        ui.kpi("WACC", fu.pct(a.wacc), "", f"{fu.pct(a.porsi_debt, 0)} × CoD × (1−pajak) + {fu.pct(a.porsi_equity, 0)} × CoE", "sim"),
        ui.kpi("Ekuitas", *fu.tile(inv["equity"]), f"{fu.pct(a.porsi_equity, 0)} investasi"),
        ui.kpi("Kredit investasi", *fu.tile(h.kredit["pokok_ki"]), f"bunga th-1 {fu.rp(h.kredit['bunga_ki_th1'])}"),
        ui.kpi("KMK", *fu.tile(h.kredit["pokok_kmk"]), f"{fu.pct(a.porsi_debt, 0)} × modal kerja th-1"),
    ])
    with ui.kartu("dana-mk"):
        ui.judul_kartu("Kebutuhan modal kerja", f"tahun 1 {fu.rp(inv['modal_kerja_th1'])}",
                       "Saldo = biaya terkait × hari ÷ hari operasi. Perubahan saldo tiap tahun mengurangi arus kas.")
        komp = ["Kas minimum", "Uang muka pembelian", "Persediaan bahan baku", "Piutang dagang", "Persediaan produk", "Hutang dagang"]
        df = pd.DataFrame([{"Komponen": k, "Saldo th-1 (Rp juta)": B[f"MK – {k}"][1], "Saldo th-2 (Rp juta)": B[f"MK – {k}"][2],
                            "Perubahan th-1 (Rp juta)": B[f"ΔMK – {k}"][1]} for k in komp])
        fu.tabel(df, {"Saldo th-1 (Rp juta)": 0, "Saldo th-2 (Rp juta)": 0, "Perubahan th-1 (Rp juta)": 0})
    with ui.kartu("dana-jadwal"):
        n = a.umur_proyek
        ui.judul_kartu("Jadwal pinjaman, depresiasi & DSCR", "Rp juta per tahun",
                       "Angsuran pokok rata per triwulan; bunga KI atas saldo awal triwulan, bunga KMK atas saldo setelah "
                       "angsuran (mengikuti Excel). DSCR = (EBITDA − pajak) ÷ (angsuran + bunga).")
        baris = ["Angsuran KI", "Bunga kredit investasi", "Angsuran KMK", "Bunga KMK", "Depresiasi", "Amortisasi"]
        df = fu.tabel_tahunan(h, baris, min(n, max(a.tenor_ki, a.tenor_kmk) + 2))
        layanan = [B["Angsuran KI"][t_] + B["Bunga kredit investasi"][t_] + B["Angsuran KMK"][t_] + B["Bunga KMK"][t_]
                   for t_ in range(n + 1)]
        dscr = [(B["EBITDA"][t_] - B["Pajak"][t_]) / layanan[t_] if layanan[t_] > 0 else None for t_ in range(n + 1)]
        fu.tabel(df, {c: 0 for c in df.columns if c.startswith("Th")})
        fig = go.Figure()
        fig.add_bar(x=list(range(1, n + 1)), y=[(B["Angsuran KI"][t_] + B["Angsuran KMK"][t_]) / 1e3 for t_ in range(1, n + 1)],
                    name="Angsuran pokok")
        fig.add_bar(x=list(range(1, n + 1)), y=[(B["Bunga kredit investasi"][t_] + B["Bunga KMK"][t_]) / 1e3
                                                for t_ in range(1, n + 1)], name="Bunga")
        fig.add_scatter(x=list(range(1, n + 1)), y=dscr[1:], name="DSCR (sumbu kanan)", yaxis="y2", mode="lines+markers")
        fig.update_layout(barmode="stack", xaxis_title="Tahun operasi", yaxis_title="Rp miliar",
                          yaxis2={"overlaying": "y", "side": "right", "title": "DSCR (×)", "showgrid": False})
        st.plotly_chart(ui.grafik(fig, 320), width="stretch")
        dscr_min = min((d for d in dscr if d is not None), default=None)
        if dscr_min is not None:
            st.caption(f"DSCR minimum selama masa pinjaman: {format_angka(dscr_min, 2)}× "
                       f"({'memadai' if dscr_min >= 1.25 else 'di bawah 1,25× — perlu perhatian'}).")
