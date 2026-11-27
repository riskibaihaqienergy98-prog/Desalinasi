"""Gerbang password sederhana.

Password diambil dari `st.secrets["APP_PASSWORD"]`:
- lokal  : file `.streamlit/secrets.toml` (tidak di-commit)
- cloud  : Streamlit Cloud -> App settings -> Secrets
"""
from __future__ import annotations

import hmac

import streamlit as st

_KUNCI_SESI = "sudah_masuk"


def _password_tersimpan() -> str | None:
    try:
        nilai = st.secrets.get("APP_PASSWORD")
    except Exception:  # file secrets tidak ada sama sekali
        return None
    return str(nilai) if nilai else None


def cek_password() -> bool:
    """Tampilkan form login. Kembalikan True jika pengguna sudah masuk."""
    if st.session_state.get(_KUNCI_SESI):
        return True

    diharapkan = _password_tersimpan()
    st.title("Desalination Plant Simulator")
    if diharapkan is None:
        st.error(
            "Password aplikasi belum diatur. Tambahkan `APP_PASSWORD` di "
            "Streamlit Cloud (App settings → Secrets) atau di file "
            "`.streamlit/secrets.toml` untuk penggunaan lokal."
        )
        return False

    with st.form("form_login"):
        masukan = st.text_input("Password", type="password", key="input_password")
        kirim = st.form_submit_button("Masuk", type="primary")

    if kirim:
        if hmac.compare_digest(masukan.encode(), diharapkan.encode()):
            st.session_state[_KUNCI_SESI] = True
            st.rerun()
        else:
            st.error("Password salah.")
    return False


def keluar() -> None:
    st.session_state.pop(_KUNCI_SESI, None)
    st.rerun()
