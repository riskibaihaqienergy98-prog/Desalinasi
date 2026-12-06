"""Tahap 4: Analisis rantai — parameter sweep 1D/2D dan analisis sensitivitas (tornado)."""
from __future__ import annotations

import math

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from core import ui
from core import flowsheet_ui as fu
from core import rantai as rn
from core import sesi_rantai as sr
from core import sweep as sw
from core.tampilan import format_angka, kunci_solver, status_solver
from core.terjemahan import t

ui.kepala("Sensitivitas Proses", "Parameter sweep dan grafik tornado untuk skenario yang dipilih di Simulasi rantai "
          "proses. Model WaterTAP disimpan selama analisis (warm start), sehingga titik setelah titik pertama jauh lebih "
          "cepat.", jejak="Proyek / Desalinasi air laut → NaCl / Langkah 2 · Teknologi & Kapasitas")
if not status_solver().tersedia:
    st.error("Solver IPOPT belum tersedia.")
    st.stop()

s = sr.keadaan()
sk = s["skenario"]
pilihan_hasil = sr.hasil_terpilih(s)
model = tuple(pilihan_hasil[1]) if pilihan_hasil else sr.model_utama(s)
if len(model) != len(s["tahap"]):          # susunan tahap diubah setelah run terakhir
    model = sr.model_utama(s)
konfig = sr.konfigurasi_run(s, model)
st.info(f"Skenario dianalisis: **{sw.label_skenario(model)}** · target {format_angka(sk.target_nacl_t_thn, 0)} t NaCl/thn. "
        "Ubah skenario dan input di halaman Rantai Proses.", icon=":material/account_tree:")


def hasil_dasar_valid():
    """Hasil run terakhir untuk skenario ini jika input prosesnya belum berubah."""
    if pilihan_hasil and pilihan_hasil[2].sukses and s.get("tanda_hasil") == sr.tanda(s):
        return pilihan_hasil[2]
    return None


def kandidat_input() -> list[tuple[int, str, str, str, str, float]]:
    """(posisi, model_id, key, label, satuan, nilai sekarang) untuk input WaterTAP yang di-fix."""
    hasil = []
    for i, (slot, mid) in enumerate(zip(s["tahap"], model)):
        m = rn.MODEL[mid]
        masukan = slot["input"].get(mid)
        if not m.katalog or not masukan:
            continue
        kat = sr.katalog(m.katalog)
        for e in kat["exports"]:
            v = masukan.get(e["key"])
            if v is None or not v["fixed"] or e["name"] in m.terkunci or v["value"] in (None, 0):
                continue
            hasil.append((i, mid, e["key"], f"{i + 1}. {m.nama} · {t(e['name'])}", t(e["display_units"]),
                          float(v["value"])))
    return hasil


def pilih_sumbu(prefix: str, maks_titik: int) -> sw.Sumbu | None:
    jenis = st.radio("Jenis parameter", ["Input WaterTAP", "Parameter rantai", "Ekonomi (instan)"],
                     horizontal=True, key=f"{prefix}_jenis")
    if jenis == "Input WaterTAP":
        cand = kandidat_input()
        if not cand:
            st.warning("Tidak ada input WaterTAP yang bisa di-sweep.")
            return None
        idx = st.selectbox("Parameter", range(len(cand)), format_func=lambda i: f"{cand[i][3]} ({cand[i][4]})",
                           key=f"{prefix}_param")
        posisi, mid, key, label, satuan, sekarang = cand[idx]
    elif jenis == "Parameter rantai":
        nama = st.selectbox("Parameter", list(sw.LABEL_PARAM), format_func=lambda n: sw.LABEL_PARAM[n][0],
                            key=f"{prefix}_param")
        posisi, mid, key, (label, satuan) = None, None, nama, sw.LABEL_PARAM[nama]
        sekarang = float(getattr(konfig.param, nama))
    else:
        nama = st.selectbox("Parameter", list(sw.LABEL_EKONOMI), format_func=lambda n: sw.LABEL_EKONOMI[n][0],
                            key=f"{prefix}_param")
        posisi, mid, key, (label, satuan) = None, None, nama, sw.LABEL_EKONOMI[nama]
        sekarang = float(getattr(sk.ekonomi, nama))
    c = st.columns(3)
    awal = c[0].number_input(f"Dari ({satuan})", value=sekarang * 0.8, format="%g", key=f"{prefix}_awal_{key}")
    akhir = c[1].number_input(f"Sampai ({satuan})", value=sekarang * 1.2, format="%g", key=f"{prefix}_akhir_{key}")
    n = c[2].number_input("Jumlah titik", 2, maks_titik, min(5, maks_titik), key=f"{prefix}_n")
    kode = {"Input WaterTAP": "input", "Parameter rantai": "param", "Ekonomi (instan)": "ekonomi"}[jenis]
    return sw.Sumbu(kode, key, label, satuan, sw.rentang(awal, akhir, int(n)), mid, posisi)


tab_sweep, tab_tornado = st.tabs(["Parameter sweep", "Tornado"])

# ------------------------------------------------------------------- sweep
with tab_sweep:
    dua = st.toggle("Sweep 2 parameter (peta warna)", key="sw_dua")
    st.markdown("**Parameter 1 (sumbu X)**")
    s1 = pilih_sumbu("sw1", 6 if dua else 10)
    s2 = None
    if dua:
        st.markdown("**Parameter 2 (sumbu Y)**")
        s2 = pilih_sumbu("sw2", 6)
    metrik = st.selectbox("Metrik yang ditampilkan", list(sw.METRIK), format_func=lambda m: sw.METRIK[m][0], key="sw_metrik")
    if s1:
        n_titik = len(s1.nilai) * (len(s2.nilai) if s2 else 1)
        perlu_model = s1.butuh_wattertap or (s2 is not None and s2.butuh_wattertap)
        st.caption(f"{n_titik} titik." + (" Perkiraan: ±3–4 menit untuk titik pertama (jika model belum disimpan), "
                                         "lalu ±0,5–2 menit per titik." if perlu_model else " Instan (tanpa WaterTAP)."))
        if st.button("Jalankan sweep", type="primary", icon=":material/insights:", key="sw_jalan"):
            with st.status("Menjalankan sweep…", expanded=True) as status:
                bar = st.progress(0.0)
                with kunci_solver():
                    baris = sw.sweep_rantai(konfig, sk.ekonomi, sk.target_nacl_t_thn, s1, s2, pelari=s["pelari"],
                                            kemajuan=lambda teks, f: bar.progress(min(1.0, f), text=teks),
                                            hasil_dasar=hasil_dasar_valid())
                gagal = sum(1 for b in baris if not b["sukses"])
                status.update(label=f"Sweep selesai ({gagal} titik gagal)" if gagal else "Sweep selesai",
                              state="complete")
            s["sweep"] = {"baris": baris, "s1": s1, "s2": s2, "metrik": metrik, "label": sw.label_skenario(model)}

    hasil = s.get("sweep")
    if hasil:
        df = pd.DataFrame(hasil["baris"])
        a, b = hasil["s1"], hasil["s2"]
        nama_m, satuan_m = sw.METRIK[metrik]
        if metrik not in df:
            st.error("Tidak ada titik yang berhasil dihitung.")
        elif b is None:
            fig = px.line(df, x="x", y=metrik, markers=True,
                          labels={"x": f"{a.label} ({a.satuan})", metrik: f"{nama_m} ({satuan_m})"},
                          title=f"{nama_m} vs {a.label}")
            st.plotly_chart(fig, width="stretch")
        else:
            peta = df.pivot(index="y", columns="x", values=metrik)
            fig = px.imshow(peta, aspect="auto", origin="lower", color_continuous_scale="Viridis",
                            labels={"x": f"{a.label} ({a.satuan})", "y": f"{b.label} ({b.satuan})", "color": satuan_m},
                            title=f"{nama_m}")
            fig.update_traces(text=peta.map(lambda x: "" if pd.isna(x) else format_angka(x, 0)).values,
                              texttemplate="%{text}")
            st.plotly_chart(fig, width="stretch")
        gagal = df[~df["sukses"]]
        if len(gagal):
            st.warning(f"{len(gagal)} titik gagal (tidak konvergen/infeasible) dan ditampilkan kosong.")
        tampil = df.drop(columns=["i", "j"]).rename(columns={"x": a.label, "y": b.label if b else "y"})
        if b is None:
            tampil = tampil.drop(columns=["y"])
        st.dataframe(tampil, hide_index=True, width="stretch")
        st.download_button("Unduh hasil sweep (CSV)", fu.tabel_ke_csv(tampil.to_dict("records")),
                           file_name="sweep_rantai.csv", mime="text/csv", icon=":material/table:")

# ----------------------------------------------------------------- tornado
with tab_tornado:
    c = st.columns(3)
    metrik_t = c[0].selectbox("Metrik", list(sw.METRIK)[:4], format_func=lambda m: sw.METRIK[m][0], key="tor_metrik")
    persen = c[1].number_input("Variasi (± %)", 1, 80, 20, key="tor_persen") / 100
    cand = kandidat_input()
    proses = c[2].multiselect(
        "Parameter proses (opsional, butuh WaterTAP)", range(len(cand)),
        format_func=lambda i: cand[i][3], key="tor_proses",
        help="Setiap parameter proses butuh 2 run rantai (±0,5–2 menit per run setelah model disimpan).",
    )
    param_rantai = st.multiselect("Parameter rantai (opsional)", list(sw.LABEL_PARAM),
                                  format_func=lambda n: sw.LABEL_PARAM[n][0], key="tor_param")
    st.caption("Semua parameter ekonomi selalu disertakan dan dihitung instan.")
    if st.button("Jalankan tornado", type="primary", icon=":material/bar_chart:", key="tor_jalan"):
        sumbu = sw.sumbu_ekonomi_tornado(sk.ekonomi, persen)
        for i in proses:
            posisi, mid, key, label, satuan, v = cand[i]
            sumbu.append(sw.Sumbu("input", key, label, satuan, (v * (1 - persen), v * (1 + persen)), mid, posisi))
        for nama in param_rantai:
            v = float(getattr(konfig.param, nama))
            sumbu.append(sw.Sumbu("param", nama, *sw.LABEL_PARAM[nama], (v * (1 - persen), v * (1 + persen))))
        dasar_r = hasil_dasar_valid()
        with st.status("Menghitung tornado…", expanded=True) as status:
            bar = st.progress(0.0)
            try:
                with kunci_solver():
                    dasar, baris = sw.tornado(konfig, sk.ekonomi, sk.target_nacl_t_thn, sumbu, metrik_t, dasar_r,
                                              s["pelari"], kemajuan=lambda teks, f: bar.progress(min(1.0, f), text=teks))
                s["tornado"] = {"dasar": dasar, "baris": baris, "metrik": metrik_t, "persen": persen,
                                "label": sw.label_skenario(model)}
                status.update(label="Tornado selesai", state="complete")
            except RuntimeError as exc:
                status.update(label=f"Gagal: {exc}", state="error")

    tor = s.get("tornado")
    if tor:
        nama_m, satuan_m = sw.METRIK[tor["metrik"]]
        df = pd.DataFrame(tor["baris"]).iloc[::-1]
        fig = go.Figure()
        for kolom, warna, label in (("Hasil rendah", "#3a86ff", f"Parameter −{tor['persen']:.0%}"),
                                    ("Hasil tinggi", "#ff006e", f"Parameter +{tor['persen']:.0%}")):
            fig.add_bar(y=df["Parameter"], x=df[kolom] - tor["dasar"], base=tor["dasar"], orientation="h",
                        name=label, marker_color=warna,
                        hovertemplate="%{y}: %{customdata:,.0f}<extra></extra>", customdata=df[kolom])
        fig.add_vline(x=tor["dasar"], line_dash="dash", line_color="gray")
        fig.update_layout(barmode="overlay", title=f"Sensitivitas {nama_m} (dasar {format_angka(tor['dasar'], 0)} {satuan_m})",
                          xaxis_title=f"{nama_m} ({satuan_m})", height=120 + 40 * len(df))
        st.plotly_chart(fig, width="stretch")
        tampil = pd.DataFrame(tor["baris"])
        st.dataframe(tampil.style.format(precision=2, thousands=".", decimal=",", na_rep="–"), hide_index=True, width="stretch")
        st.download_button("Unduh hasil tornado (CSV)", fu.tabel_ke_csv(tor["baris"]), file_name="tornado.csv",
                           mime="text/csv", icon=":material/table:")
