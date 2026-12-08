"""Desalination Plant Simulator — file utama Streamlit.

Jalankan lokal :  streamlit run app.py
Streamlit Cloud:  Main file path = app.py

Navigasi mengikuti alur Feasibility Study 9 langkah (sidebar stepper): 1 Pasar (belum aktif), 2 Produk,
3 Teknologi & Kapasitas (simulasi WaterTAP + skenario FS), 4 CAPEX, 5 OPEX, 6 Modal kerja & Pendanaan,
7 FS & Sensitivitas, 8 Laporan, 9 Asumsi. Data kertas kerja Excel FS diunggah di aplikasi (langkah 2/9).
"""
import streamlit as st

from core import ui
from core.auth import cek_password, keluar
from core.versi import VERSI_APLIKASI

st.set_page_config(
    page_title="Desalination Plant Simulator",
    page_icon=":material/water_drop:",
    layout="wide",
)
ui.pasang_gaya()

if not cek_password():
    st.stop()


def _hal(path: str, judul: str, ikon: str, **kw) -> st.Page:
    return st.Page(path, title=judul, icon=ikon, **kw)


SIMULASI = _hal("halaman/rantai.py", "Simulasi rantai proses", ":material/account_tree:", default=True)
SENS_PROSES = _hal("halaman/analisis.py", "Sensitivitas proses", ":material/insights:")
TUNGGAL = _hal("halaman/model_tunggal.py", "Model tunggal", ":material/tune:")
NO_TEKNOLOGI = 3
LANGKAH = [  # (nomor, judul, halaman utama)
    (1, "Pasar", _hal("halaman/fs/pasar.py", "Pasar", ":material/storefront:")),
    (2, "Produk", _hal("halaman/fs/produk.py", "Produk", ":material/inventory_2:")),
    (3, "Teknologi & Kapasitas", SIMULASI),
    (4, "CAPEX", _hal("halaman/fs/capex.py", "CAPEX", ":material/construction:")),
    (5, "OPEX", _hal("halaman/fs/opex.py", "OPEX", ":material/payments:")),
    (6, "Modal kerja & Pendanaan", _hal("halaman/fs/pendanaan.py", "Modal kerja & Pendanaan", ":material/account_balance:")),
    (7, "FS & Sensitivitas", _hal("halaman/fs/fs_sensitivitas.py", "FS & Sensitivitas", ":material/assessment:")),
    (8, "Laporan", _hal("halaman/fs/laporan.py", "Laporan", ":material/description:")),
    (9, "Asumsi", _hal("halaman/fs/asumsi.py", "Asumsi", ":material/fact_check:")),
]
SUB_TEKNOLOGI = [SIMULASI, SENS_PROSES, TUNGGAL]
REFERENSI = [
    _hal("halaman/beranda.py", "Panduan & status sistem", ":material/help:"),
    _hal("halaman/metodologi.py", "Metodologi", ":material/menu_book:"),
    _hal("halaman/uji_ro.py", "Uji model RO", ":material/science:"),
]
halaman = st.navigation([p for _, _, p in LANGKAH] + SUB_TEKNOLOGI[1:] + REFERENSI, position="hidden")


def _status_simulasi() -> str:
    """ok = hasil terbaru sukses; warn = input berubah sejak run; bad = gagal; kosong = belum dijalankan."""
    s = st.session_state.get("rantai")
    if not s or not s.get("hasil"):
        return "kosong"
    try:
        from core import sesi_rantai as sr

        _, _, r = sr.hasil_terpilih(s)
        if not r.sukses:
            return "bad"
        return "ok" if s.get("tanda_hasil") == sr.tanda(s) else "warn"
    except Exception:
        return "warn"


def _status_fs(no: int) -> str:
    """Status langkah FS: 2 = Excel terunggah; 4–9 = hasil FS skenario aktif (langkah 7)."""
    try:
        from core import sesi_fs as sf

        if no == 2:
            return "ok" if sf.keadaan()["excel"] else "kosong"
        if no >= 4:
            return sf.status_hasil()
    except Exception:
        return "kosong"
    return "kosong"


KET_STATUS = {"ok": "hasil terbaru", "warn": "input berubah — jalankan ulang", "bad": "gagal", "kosong": "belum diisi"}

with st.sidebar:
    st.html('<div class="ui-merek"><div class="logo">≈</div><div><div class="nm">Desalinasi → NaCl</div>'
            '<div class="sb">Feasibility Study</div></div></div><div class="ui-sb-label">Langkah</div>')
    for no, judul, hal in LANGKAH:
        status = _status_simulasi() if no == NO_TEKNOLOGI else _status_fs(no)
        aktif = halaman.url_path == hal.url_path or (no == NO_TEKNOLOGI and halaman.url_path in [p.url_path for p in SUB_TEKNOLOGI])
        with st.container(key=f"lk-{no}-{status}{'-aktif' if aktif else ''}"):
            st.page_link(hal, label=judul, icon=f":material/counter_{no}:", width="stretch",
                         help=f"Langkah {no} · {KET_STATUS[status]}")
        if no == NO_TEKNOLOGI:
            for n, sub in enumerate(SUB_TEKNOLOGI):
                with st.container(key=f"sub-{n}{'-aktif' if halaman.url_path == sub.url_path else ''}"):
                    st.page_link(sub, label=sub.title, width="stretch")
    st.divider()
    for n, ref in enumerate(REFERENSI):
        with st.container(key=f"ref-{n}{'-aktif' if halaman.url_path == ref.url_path else ''}"):
            st.page_link(ref, label=ref.title, icon=ref.icon, width="stretch")
    st.divider()
    st.html(f'<div class="ui-sb-kaki">Versi {VERSI_APLIKASI} · WaterTAP 1.8.0</div>')
    if st.button("Keluar", icon=":material/logout:"):
        keluar()

halaman.run()
