"""Halaman Beranda: ringkasan aplikasi, status solver, dan peta jalan."""
import platform
import sys
from importlib import metadata

import pandas as pd
import streamlit as st

from core.tampilan import status_solver, ulangi_cek_solver
from core.versi import PETA_JALAN, VERSI_APLIKASI

st.title("Desalination Plant Simulator")
st.write(
    "Simulasi rantai produksi garam dan air tawar dari air laut "
    "(bawaan 9 tahap: **koagulasi-flokulasi → clarifier → UF → antiscalant + cartridge → NF → SWRO → LSRRO → MVC → "
    "kristalisasi → NaCl**, urutan tahap bisa diubah) berbasis model "
    "[WaterTAP](https://github.com/watertap-org/watertap)."
)

with st.container(border=True):
    st.markdown(
        """
**Cara memakai**
1. Buka **Rantai Proses** — preset 9 tahap (default) sudah termuat. Atur urutan di tab **Susunan tahap**
   (ganti model, geser, hapus, tambah tahap), lalu periksa umpan, input tiap tahap, dan parameter ekonomi
   (nilai bertanda ASUMSI perlu diganti data terbaru).
2. Isi kolom *Bandingkan dengan* pada suatu posisi bila ingin membandingkan skenario, lalu klik **Jalankan**
   (run pertama ±3–5 menit).
3. Pilih skenario terbaik, tinjau hasil, dan (opsional) lakukan sweep/tornado di **Analisis Sensitivitas**.
4. Kembali ke **Rantai Proses** → **Buat laporan PDF** untuk mengunduh *Desalination Plant Result*.

Untuk menjalankan satu model WaterTAP secara mandiri, gunakan **Model Tunggal**. Penjelasan model dan
asumsi ada di **Metodologi**.
"""
    )

kiri, kanan = st.columns([3, 2], gap="large")

with kiri:
    st.subheader("Peta jalan pembangunan")
    label_status = {"selesai": "✅ Selesai", "berjalan": "🔧 Sedang dikerjakan", "rencana": "⏳ Rencana"}
    tabel = pd.DataFrame(
        [(f"Tahap {no}", nama, label_status[status]) for no, nama, status in PETA_JALAN],
        columns=["Tahap", "Isi", "Status"],
    )
    st.dataframe(tabel, hide_index=True, width="stretch")

with kanan:
    st.subheader("Status sistem")
    status = status_solver()
    if status.tersedia:
        st.success(f"Solver siap: {status.versi}", icon=":material/check_circle:")
        if status.diunduh_sekarang:
            st.caption(f"Solver baru saja diunduh (build: {status.distro}).")
    else:
        st.error("Solver IPOPT belum tersedia. Simulasi belum bisa dijalankan.", icon=":material/error:")
        with st.expander("Log penyiapan solver"):
            st.code("\n".join(status.log) or "(kosong)")
        if st.button("Coba siapkan solver lagi"):
            ulangi_cek_solver()
            st.rerun()

    def versi_paket(nama: str) -> str:
        try:
            return metadata.version(nama)
        except metadata.PackageNotFoundError:
            return "-"

    info = {
        "Aplikasi": VERSI_APLIKASI,
        "WaterTAP": versi_paket("watertap"),
        "IDAES": versi_paket("idaes-pse"),
        "Pyomo": versi_paket("pyomo"),
        "Streamlit": versi_paket("streamlit"),
        "Python": sys.version.split()[0],
        "Platform": platform.platform(terse=True),
    }
    st.dataframe(
        pd.DataFrame(info.items(), columns=["Komponen", "Versi"]),
        hide_index=True,
        width="stretch",
    )
