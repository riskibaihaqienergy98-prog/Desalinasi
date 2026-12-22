"""Desalination Plant Simulator — file utama Streamlit.

Jalankan lokal :  streamlit run app.py
Streamlit Cloud:  Main file path = app.py

Navigasi mengikuti alur Feasibility Study 9 langkah (sidebar stepper). Langkah 3 = simulasi WaterTAP; langkah FS lain
dihitung dari kertas kerja "Desember 26" (Versi 1 · Referensi = pil 1, Versi 2 · WaterTAP BOM = pil 2).
"""
import base64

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
_V1, _V2 = "Versi 1 · Referensi", "Versi 2 · WaterTAP BOM"
SUB_FS = {  # langkah → sub-halaman versi (halaman pertama = halaman utama langkah)
    4: [LANGKAH[3][2], _hal("halaman/fs/capex_v2.py", "CAPEX · Versi 2", ":material/construction:")],
    5: [LANGKAH[4][2], _hal("halaman/fs/opex_v2.py", "OPEX · Versi 2", ":material/payments:")],
    6: [LANGKAH[5][2], _hal("halaman/fs/pendanaan_v2.py", "Pendanaan · Versi 2 rata-rata", ":material/account_balance:"),
        _hal("halaman/fs/pendanaan_v2n.py", "Pendanaan · Versi 2 per N tahun", ":material/account_balance:")],
    7: [LANGKAH[6][2], _hal("halaman/fs/fs_sensitivitas_v2.py", "FS · Versi 2", ":material/assessment:")],
}
LABEL_SUB = {4: [_V1, _V2], 5: [_V1, _V2], 6: [_V1, "Versi 2 · membran rata-rata", "Versi 2 · membran per N tahun"], 7: [_V1, _V2]}
REFERENSI = [
    _hal("halaman/beranda.py", "Panduan & status sistem", ":material/help:"),
    _hal("halaman/metodologi.py", "Metodologi", ":material/menu_book:"),
    _hal("halaman/uji_ro.py", "Uji model RO", ":material/science:"),
]
halaman = st.navigation([p for _, _, p in LANGKAH] + SUB_TEKNOLOGI[1:] + [p for v in SUB_FS.values() for p in v[1:]] + REFERENSI,
                       position="hidden")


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


def _status_fs() -> str:
    """ok = nilai kertas kerja Excel; warn = ada isian yang diubah."""
    try:
        from core import fs_sesi

        return "ok" if fs_sesi.jumlah_ubahan() == 0 else "warn"
    except Exception:
        return "warn"


KET_STATUS = {"ok": "hasil terbaru / nilai Excel", "warn": "input berubah dari Excel atau perlu dijalankan ulang", "bad": "gagal",
              "kosong": "belum diisi"}

LOGO = ('<svg width="42" height="42" viewBox="0 0 64 64" fill="none" aria-hidden="true" style="flex:0 0 42px"><defs>'
        '<linearGradient id="slHex" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#5FD0E0"/>'
        '<stop offset="1" stop-color="#1FA3B8"/></linearGradient><clipPath id="slClip">'
        '<polygon points="32,4 56.2,18 56.2,46 32,60 7.8,46 7.8,18"/></clipPath></defs>'
        '<polygon points="32,4 56.2,18 56.2,46 32,60 7.8,46 7.8,18" stroke="url(#slHex)" stroke-width="4" stroke-linejoin="round"/>'
        '<g clip-path="url(#slClip)" stroke="#FFFFFF" stroke-width="3.4" stroke-linecap="round">'
        '<path d="M2 24q7.5-7 15 0t15 0t15 0t15 0"/><path d="M2 33q7.5-7 15 0t15 0t15 0t15 0" stroke-opacity=".7"/>'
        '<path d="M2 42q7.5-7 15 0t15 0t15 0t15 0" stroke-opacity=".45"/></g></svg>')
LOGO_B64 = base64.b64encode(LOGO.replace('aria-hidden="true" style="flex:0 0 42px"', 'xmlns="http://www.w3.org/2000/svg"')
                            .encode()).decode()
TAB_SIM = ["Umpan & target", "Susunan & parameter", "Ekonomi & lingkungan", "Hasil", "Flowchart", "BOM (CAPEX & OPEX resmi)"]
LABEL_TAB_SIM = ["1. Umpan & target", "2. Susunan & parameter", "3. Ekonomi & lingkungan", "4. Hasil simulasi", "5. Flowchart",
                 "6. BOM (CAPEX & OPEX)"]

with st.sidebar:
    st.html(f'<div class="ui-merek"><div class="baris"><img alt="Logo SaltSim" src="data:image/svg+xml;base64,{LOGO_B64}">'
            '<div class="nama">SALT<span>SIM</span></div></div><div class="sb">Desalinasi → NaCl · Feasibility Study</div></div>'
            '<div class="ui-sb-label">Langkah</div>')
    tab_aktif = st.query_params.get("tab") or st.session_state.get("tab") or TAB_SIM[0]
    for no, judul, hal in LANGKAH:
        status = _status_simulasi() if no == NO_TEKNOLOGI else _status_fs()
        anak = SUB_TEKNOLOGI if no == NO_TEKNOLOGI else SUB_FS.get(no, [])
        aktif = halaman.url_path == hal.url_path or halaman.url_path in [p.url_path for p in anak]
        with st.container(key=f"lk-{no}-{status}{'-aktif' if aktif else ''}"):
            st.page_link(hal, label=judul, width="stretch", help=f"Langkah {no} · {KET_STATUS[status]}")
        if no == NO_TEKNOLOGI:
            for n, (tab, lab) in enumerate(zip(TAB_SIM, LABEL_TAB_SIM)):
                on = halaman.url_path == SIMULASI.url_path and tab_aktif == tab
                with st.container(key=f"sub-sim-{n}{'-aktif' if on else ''}"):
                    st.page_link(SIMULASI, label=lab, width="stretch", query_params={"tab": tab})
        elif no in SUB_FS:
            for n, (sub, lab) in enumerate(zip(SUB_FS[no], LABEL_SUB[no])):
                with st.container(key=f"sub-fs{no}-{n}{'-aktif' if halaman.url_path == sub.url_path else ''}"):
                    st.page_link(sub, label=lab, width="stretch")
    st.divider()
    for n, ref in enumerate(SUB_TEKNOLOGI[1:] + REFERENSI):
        with st.container(key=f"ref-{n}{'-aktif' if halaman.url_path == ref.url_path else ''}"):
            st.page_link(ref, label=ref.title, icon=ref.icon, width="stretch")
    st.divider()
    st.html(f'<div class="ui-sb-kaki">Versi {VERSI_APLIKASI} · WaterTAP 1.8.0</div>')
    if st.button("Keluar", icon=":material/logout:"):
        keluar()

halaman.run()
