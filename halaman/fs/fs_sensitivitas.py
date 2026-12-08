"""Langkah 7 · FS & Sensitivitas — jalankan FS skenario, indikator kelayakan, pivot sensitivitas, banding skenario."""
import io
import json

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import fs_model as fm
from core import fs_ui as fu
from core import sesi_fs as sf
from core import ui
from core.tampilan import format_angka

fu.kepala(7, "FS & Sensitivitas", "Jalankan studi kelayakan skenario terpilih untuk Versi 1 dan Versi 2: NPV, IRR, payback, "
          "proyeksi laba rugi & arus kas, pivot sensitivitas dua arah, dan perbandingan antar skenario.")
s = sf.keadaan()
versi = fu.bar_skenario()
fu.wajib_skenario()

LR = ["Jumlah penjualan", "Beban pokok penjualan (HPP)", "Laba kotor", "Biaya pemasaran", "Biaya transport & distribusi",
      "Biaya administrasi & umum", "EBITDA", "Depresiasi", "Amortisasi", "EBIT", "Bunga kredit investasi", "Bunga KMK", "EBT",
      "Pajak", "EAT"]
AK = ["EBIT", "Pajak atas EBIT", "Depresiasi", "Amortisasi", "Perubahan modal kerja", "Arus kas operasi", "Arus kas investasi",
      "Arus kas bersih (FCF)", "Akumulasi FCF"]
METRIK_KELAYAKAN = ["IRR", "NPV", "Payback"]
METRIK_TAHUNAN = ["EBITDA", "EBIT", "EAT", "Arus kas bersih", "Jumlah penjualan"]

# ------------------------------------------------------------------ run
status = sf.status_hasil()
k1, k2 = st.columns([1, 3], vertical_alignment="center")
if k1.button("Jalankan FS", type="primary", icon=":material/play_arrow:", width="stretch",
             help="Hitung V1 & V2 untuk skenario aktif dengan input terkini"):
    sf.jalankan()
    st.rerun()
hs = sf.hasil()
if not hs:
    k2.html(ui.badge("Belum dijalankan", "netral") + " &nbsp;Klik <b>Jalankan FS</b> untuk menghitung skenario aktif.")
    st.stop()
k2.html(ui.badge({"ok": "Hasil terbaru", "warn": "Input berubah — jalankan ulang"}[status], status)
        + f" &nbsp;<span class='ui-ket'>dijalankan {hs['waktu']} · {ui.esc(hs['catatan_v2'])}</span>")
h: fm.HasilFS | None = hs.get(versi)
if h is None:
    st.warning(hs["catatan_v2"], icon=":material/warning:")
    st.stop()
a = h.asumsi

ui.spanduk("ok" if h.layak else "bad", h.status,
           f"{a.nama} · Versi {versi}: NPV {fu.rp(h.npv)}, IRR {fu.pct(h.irr)} vs WACC {fu.pct(h.wacc)}",
           "Kriteria: LAYAK bila NPV > 0 dan IRR > WACC (sama dengan sheet OUTPUT Excel).")
ui.baris_kpi([
    ui.kpi("NPV", *fu.tile(h.npv), f"pada WACC {fu.pct(h.wacc)}", "ok" if h.npv > 0 else "bad"),
    ui.kpi("IRR", format_angka((h.irr or 0) * 100, 2), "%", "> WACC" if h.layak else "≤ WACC", "ok" if h.layak else "bad"),
    ui.kpi("Payback period", format_angka(h.payback, 2) if h.payback else "–", "tahun", f"umur proyek {a.umur_proyek} th"),
    ui.kpi("Total investasi", *fu.tile(h.total_investasi), f"EBITDA th-2 {fu.rp(h.baris['EBITDA'][2])}", "sim"),
])

tab_proy, tab_pivot, tab_satu, tab_banding = st.tabs(["Proyeksi keuangan", "Pivot sensitivitas", "Sensitivitas satu arah",
                                                      "Perbandingan skenario"])

# ------------------------------------------------------------------ proyeksi
with tab_proy:
    n = a.umur_proyek
    with ui.kartu("fs-lr"):
        ui.judul_kartu("Proyeksi laba rugi", "Rp juta")
        fu.tabel(fu.tabel_tahunan(h, LR), {f"Th {t}": 0 for t in range(n + 1)})
    with ui.kartu("fs-ak"):
        ui.judul_kartu("Arus kas proyek & kelayakan", "Rp juta",
                       "Arus kas bersih = EBIT − pajak atas EBIT + depresiasi + amortisasi − Δ modal kerja; tahun 0 = investasi; "
                       "tahun terakhir + nilai sisa aset fisik. Payback = akumulasi (depresiasi + amortisasi + EAT) vs investasi.")
        fu.tabel(fu.tabel_tahunan(h, AK), {f"Th {t}": 0 for t in range(n + 1)})
        fig = go.Figure()
        fig.add_bar(x=list(range(n + 1)), y=[x / 1e3 for x in h.baris["Arus kas bersih (FCF)"][: n + 1]], name="Arus kas bersih")
        fig.add_scatter(x=list(range(n + 1)), y=[x / 1e3 for x in h.baris["Akumulasi FCF"][: n + 1]], name="Akumulasi",
                        mode="lines+markers")
        fig.update_layout(xaxis_title="Tahun", yaxis_title="Rp miliar")
        st.plotly_chart(ui.grafik(fig, 320), width="stretch")
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        fu.tabel_tahunan(h, LR).to_excel(xw, sheet_name="Laba rugi", index=False)
        fu.tabel_tahunan(h, AK).to_excel(xw, sheet_name="Arus kas", index=False)
        fu.tabel_tahunan(h, list(h.baris)).to_excel(xw, sheet_name="Semua baris", index=False)
        pd.DataFrame([{"Indikator": k, "Nilai": v} for k, v in h.ringkas().items()]).to_excel(xw, sheet_name="Ringkasan", index=False)
    st.download_button("Unduh proyeksi (.xlsx)", buf.getvalue(), file_name=f"FS_{a.nama}_V{versi}.xlsx".replace(" ", "_"),
                       icon=":material/download:", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ------------------------------------------------------------------ pivot
@st.cache_data(show_spinner=False, max_entries=64)
def _grid(asumsi_json: str, xs: tuple, ys: tuple, tetap: tuple, tahun: int) -> dict:
    a_ = fm.AsumsiFS.dari_dict(json.loads(asumsi_json))
    hasil = {m: [] for m in METRIK_KELAYAKAN + METRIK_TAHUNAN + ["Layak"]}
    for yk, yv in ys:
        baris = {m: [] for m in hasil}
        for xk, xv in xs:
            h_ = fm.hitung_fs(fm.dengan_pengali(a_, **dict(tetap), **{xk: xv, yk: yv}))
            for m in METRIK_KELAYAKAN + METRIK_TAHUNAN:
                baris[m].append(fm.METRIK[m](h_, tahun))
            baris["Layak"].append(h_.layak)
        for m in hasil:
            hasil[m].append(baris[m])
    return hasil


def _kunci_produk(p) -> str:
    return f"produk:{p.nama}"


with tab_pivot:
    aktif = [p for p in a.produk if p.aktif]
    with ui.kartu("fs-pivot"):
        ui.judul_kartu("Pivot sensitivitas dua arah", f"Versi {versi}",
                       "Sel berwarna hijau = LAYAK (NPV > 0 dan IRR > WACC), merah = TIDAK LAYAK. Filter investasi mengalikan "
                       "EPC (sama dengan pengali 'Investasi' di sheet SENSITIVITAS).")
        mode = st.radio("Sumbu", ["Harga produk A × harga produk B", "Produktivitas × harga jual"], horizontal=True,
                        key="fs_pv_mode")
        c = st.columns(4)
        lo, hi = c[0].slider("Rentang harga (% harga dasar)", 10, 300, (50, 150), 5, key="fs_pv_rentang")
        langkah = c[1].select_slider("Langkah (%)", [5, 10, 20, 25], value=10, key="fs_pv_langkah")
        inv = c[2].select_slider("Filter total investasi (%)", list(range(50, 155, 5)), value=100, key="fs_pv_inv")
        harga = [x / 100 for x in range(lo, hi + 1, langkah)]
        nama = [p.nama for p in aktif]
        siap = True
        xs, ys, pilihan_metrik = (), (), METRIK_KELAYAKAN
        if mode.startswith("Harga") and len(nama) < 2:
            st.info("Butuh minimal dua produk aktif (langkah 2) untuk pivot harga A × B.")
            siap = False
        elif mode.startswith("Harga"):
            pa = c[3].selectbox("Produk A (horizontal)", nama, index=0, key="fs_pv_a")
            pb = st.selectbox("Produk B (vertikal)", [x for x in nama if x != pa], index=0, key="fs_pv_b")
            xs = tuple((f"produk:{pa}", v) for v in harga)
            ys = tuple((f"produk:{pb}", v) for v in harga)
            lx, ly = [f"{v * 100:g} %" for v in harga], [f"{v * 100:g} %" for v in harga]
            jx, jy = f"Harga {pa}", f"Harga {pb}"
            pilihan_metrik = METRIK_KELAYAKAN
        else:
            pa = c[3].selectbox("Harga jual (horizontal)", [p.nama for p in aktif], index=0, key="fs_pv_jual")
            kap = a.volume_garam / 1000
            k1_, k2_, k3_ = st.columns(3)
            pmin = k1_.number_input("Produktivitas min (ribu t)", 0.0, value=round(kap * 0.6, 0), step=25.0, key="fs_pv_pmin")
            pmax = k2_.number_input("Produktivitas maks (ribu t)", 0.0, value=round(kap * 1.2, 0), step=25.0, key="fs_pv_pmax")
            pstep = k3_.number_input("Langkah (ribu t)", 1.0, value=max(25.0, round(kap * 0.1, 0)), step=5.0, key="fs_pv_pstep")
            prod = list(np.arange(pmin, pmax + 1e-9, pstep)) if pmax > pmin else [kap]
            xs = tuple((f"produk:{pa}", v) for v in harga)
            ys = tuple(("utilisasi", v / kap if kap else 1.0) for v in prod)
            lx, ly = [f"{v * 100:g} %" for v in harga], [f"{format_angka(v, 0)} rb t" for v in prod]
            jx, jy = f"Harga {pa}", "Produktivitas garam"
            pilihan_metrik = METRIK_TAHUNAN + METRIK_KELAYAKAN
        m1, m2 = st.columns([2, 1])
        metrik = m1.segmented_control("Isi sel", pilihan_metrik, default=pilihan_metrik[0], key=f"fs_pv_m_{mode[:5]}") \
            or pilihan_metrik[0]
        th = m2.number_input("Tahun (metrik tahunan)", 1, a.umur_proyek, 1, key="fs_pv_th",
                             disabled=metrik in METRIK_KELAYAKAN)
    if siap and len(xs) * len(ys) > 900:
        st.warning("Grid terlalu besar (> 900 sel). Perbesar langkah.")
        siap = False
    if siap:
        g = _grid(json.dumps(a.ke_dict(), default=str), xs, ys, (("investasi", inv / 100),), int(th))
        nilai = np.array([[np.nan if v is None else v for v in r] for r in g[metrik]], dtype=float)
        layak = np.array(g["Layak"])
        if metrik == "IRR":
            teks = [[fu.pct(v) if not np.isnan(v) else "–" for v in r] for r in nilai]
        elif metrik == "Payback":
            teks = [[format_angka(v, 1) if not np.isnan(v) else "–" for v in r] for r in nilai]
        else:
            teks = [[format_angka(v / 1e3, 0) if not np.isnan(v) else "–" for v in r] for r in nilai]
        z = np.where(layak, 1.0, 0.0)
        fig = go.Figure(go.Heatmap(z=z, x=lx, y=ly, text=teks, texttemplate="%{text}", colorscale=[[0, "#F6D3CF"], [1, "#CDEBD9"]],
                                   zmin=0, zmax=1, showscale=False, xgap=2, ygap=2,
                                   hovertemplate=f"{jx}: %{{x}}<br>{jy}: %{{y}}<br>{metrik}: %{{text}}<extra></extra>"))
        satuan = {"IRR": "", "Payback": " (tahun)"}.get(metrik, " (Rp miliar)")
        fig.update_layout(xaxis_title=jx, yaxis_title=jy, title=f"{metrik}{satuan} · investasi {inv} %")
        st.plotly_chart(ui.grafik(fig, max(320, 34 * len(ly) + 140), legenda_atas=False), width="stretch")
        st.caption(f"{int(layak.sum())} dari {layak.size} kombinasi LAYAK.")

# ------------------------------------------------------------------ satu arah
with tab_satu:
    with ui.kartu("fs-satu"):
        ui.judul_kartu("Sensitivitas satu arah", "seperti sheet 3. SENSITIVITAS",
                       "Setiap faktor diubah sendiri-sendiri (lainnya tetap). Tornado memakai ±20 %.")
        faktor = {"Harga garam": "harga_garam", "Pendapatan produk lain (air)": "harga_air", "Investasi (EPC)": "investasi",
                  "Pendapatan total": "pendapatan", "Utilisasi / produksi": "utilisasi", "Harga listrik": "listrik"}
        dev = [0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3]
        baris = []
        for label, kunci in faktor.items():
            for d in dev:
                h_ = fm.hitung_fs(fm.dengan_pengali(a, **{kunci: d}))
                baris.append({"Faktor": label, "Deviasi": d, "NPV (Rp juta)": h_.npv, "IRR (%)": (h_.irr or 0) * 100,
                              "Payback (tahun)": h_.payback, "Status": h_.status})
        df = pd.DataFrame(baris)
        kiri, kanan = st.columns(2, gap="medium")
        with kiri:
            fig = go.Figure()
            for label in faktor:
                d_ = df[df["Faktor"] == label]
                fig.add_scatter(x=d_["Deviasi"] * 100, y=d_["IRR (%)"], name=label, mode="lines+markers")
            fig.add_hline(y=h.wacc * 100, line_dash="dash", annotation_text="WACC")
            fig.update_layout(xaxis_title="Deviasi (% nilai dasar)", yaxis_title="IRR (%)")
            st.plotly_chart(ui.grafik(fig, 380), width="stretch")
        with kanan:
            tor = []
            for label, kunci in faktor.items():
                rendah = fm.hitung_fs(fm.dengan_pengali(a, **{kunci: 0.8})).npv - h.npv
                tinggi = fm.hitung_fs(fm.dengan_pengali(a, **{kunci: 1.2})).npv - h.npv
                tor.append((label, rendah, tinggi))
            tor.sort(key=lambda x: abs(x[2] - x[1]))
            fig = go.Figure()
            fig.add_bar(y=[x[0] for x in tor], x=[x[1] / 1e3 for x in tor], orientation="h", name="−20 %")
            fig.add_bar(y=[x[0] for x in tor], x=[x[2] / 1e3 for x in tor], orientation="h", name="+20 %")
            fig.update_layout(barmode="overlay", xaxis_title="Δ NPV (Rp miliar)")
            st.plotly_chart(ui.grafik(fig, 380), width="stretch")
        tabel = df.pivot_table(index="Faktor", columns="Deviasi", values="NPV (Rp juta)", sort=False)
        tabel.columns = [f"{c * 100:g} %" for c in tabel.columns]
        ui.label_bagian("NPV (Rp juta) per deviasi")
        fu.tabel(tabel.reset_index(), {c: 0 for c in tabel.columns})

# ------------------------------------------------------------------ perbandingan
with tab_banding:
    with ui.kartu("fs-banding"):
        ui.judul_kartu("Perbandingan skenario × versi", f"{len(s['skenario'])} skenario",
                       "Bandingkan skenario 1, 2, 3, … untuk Versi 1 dan Versi 2. Klik 'Jalankan semua' untuk menghitung ulang "
                       "seluruh skenario dengan input terkini.")
        if st.button("Jalankan semua skenario", icon=":material/playlist_play:", disabled=not s["skenario"]):
            aktif_lama = s["aktif"]
            for nm in list(s["skenario"]):
                sf.buka_skenario(nm)
                sf.jalankan(nm)
            sf.buka_skenario(aktif_lama)
            st.rerun()
        kolom = {}
        for nm in s["skenario"] or [None]:
            r_ = sf.hasil(nm)
            if not r_:
                continue
            for v in (1, 2):
                h_ = r_.get(v)
                if h_ is None:
                    continue
                B_ = h_.baris
                kolom[f"{nm or 'dasar'} · V{v}"] = {
                    "EPC + PMC + sipil + gudang (Rp juta)": h_.investasi["epc"],
                    "Pra proyek (Rp juta)": h_.investasi["pra_proyek"],
                    "Total investasi (Rp juta)": h_.total_investasi,
                    "Kapasitas garam (t/tahun)": h_.asumsi.volume_garam,
                    "Bahan baku & utilitas th-1 (Rp juta)": B_["Bahan baku & utilitas"][1],
                    "Biaya produksi th-1 (Rp juta)": B_["Biaya produksi"][1],
                    "Penjualan th-1 (Rp juta)": B_["Jumlah penjualan"][1],
                    "EBITDA th-1 (Rp juta)": B_["EBITDA"][1],
                    "EAT th-1 (Rp juta)": B_["EAT"][1],
                    "NPV (Rp juta)": h_.npv,
                    "IRR (%)": (h_.irr or 0) * 100,
                    "WACC (%)": h_.wacc * 100,
                    "Payback (tahun)": h_.payback or np.nan,
                    "Status": h_.status,
                }
        if not kolom:
            st.info("Belum ada hasil. Jalankan FS untuk skenario aktif atau semua skenario.")
        else:
            df = pd.DataFrame(kolom)
            st.dataframe(df.map(lambda x: x if isinstance(x, str) else format_angka(x, 2 if abs(x) < 100 else 0)),
                         width="stretch")
            fig = go.Figure()
            fig.add_bar(x=list(kolom), y=[kolom[k]["NPV (Rp juta)"] / 1e3 for k in kolom],
                        marker_color=[ui.T["ok_fg"] if kolom[k]["Status"] == "LAYAK" else "#B42318" for k in kolom])
            fig.update_layout(yaxis_title="NPV (Rp miliar)")
            st.plotly_chart(ui.grafik(fig, 320, legenda_atas=False), width="stretch")
