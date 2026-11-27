"""Desalination Plant Simulator — file utama Streamlit.

Jalankan lokal :  streamlit run app.py
Streamlit Cloud:  Main file path = app.py
"""
import streamlit as st

from core.auth import cek_password, keluar
from core.versi import VERSI_APLIKASI

st.set_page_config(
    page_title="Desalination Plant Simulator",
    page_icon=":material/water_drop:",
    layout="wide",
)

if not cek_password():
    st.stop()

navigasi = st.navigation(
    {
        "Umum": [
            st.Page("halaman/beranda.py", title="Beranda", icon=":material/home:", default=True),
        ],
        "Simulasi": [
            st.Page("halaman/rantai.py", title="Rantai Proses", icon=":material/account_tree:"),
            st.Page("halaman/analisis.py", title="Analisis Sensitivitas", icon=":material/insights:"),
            st.Page("halaman/model_tunggal.py", title="Model Tunggal", icon=":material/tune:"),
        ],
        "Dokumentasi": [
            st.Page("halaman/metodologi.py", title="Metodologi", icon=":material/menu_book:"),
        ],
        "Uji sistem": [
            st.Page("halaman/uji_ro.py", title="Uji Model RO (skala)", icon=":material/science:"),
        ],
    }
)

with st.sidebar:
    st.caption(f"Versi {VERSI_APLIKASI} · WaterTAP 1.8.0")
    if st.button("Keluar", icon=":material/logout:"):
        keluar()

navigasi.run()
