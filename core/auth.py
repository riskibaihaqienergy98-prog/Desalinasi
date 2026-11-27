"""Gerbang password sederhana.

Password diambil dari `st.secrets["APP_PASSWORD"]`:
- lokal  : file `.streamlit/secrets.toml` (tidak di-commit)
- cloud  : Streamlit Cloud -> App settings -> Secrets
"""
from __future__ import annotations

import hmac
import os

import streamlit as st

_KUNCI_SESI = "sudah_masuk"
NAMA_KUNCI = "APP_PASSWORD"


def _cari(d: dict, awalan: str = "") -> tuple[str | None, list[str]]:
    """Cari APP_PASSWORD (tanpa peduli huruf besar/kecil) di semua bagian; kembalikan (nilai, nama kunci)."""
    nama: list[str] = []
    for k, v in d.items():
        if isinstance(v, dict):
            nilai, sub = _cari(v, f"{awalan}{k}.")
            nama += sub
            if nilai:
                return nilai, nama
        else:
            nama.append(f"{awalan}{k}")
            if str(k).strip().upper() == NAMA_KUNCI and str(v).strip():
                return str(v).strip(), nama
    return None, nama


def _password_tersimpan() -> tuple[str | None, str]:
    """(password, keterangan diagnosis). Keterangan tidak pernah memuat nilai secret."""
    try:
        data = st.secrets.to_dict()
        galat = ""
    except Exception as exc:   # file secrets tidak ada atau format TOML salah
        data, galat = {}, f"{type(exc).__name__}: {str(exc)[:300]}"
    nilai, nama = _cari(data)
    nilai = nilai or (os.environ.get(NAMA_KUNCI) or "").strip() or None
    if nilai:
        return nilai, ""
    if galat:
        return None, f"Secrets tidak bisa dibaca — {galat}"
    return None, ("Secrets terbaca, tetapi kunci APP_PASSWORD tidak ada. Kunci yang terbaca: "
                  + (", ".join(nama) if nama else "(kosong)"))


def cek_password() -> bool:
    """Tampilkan form login. Kembalikan True jika pengguna sudah masuk."""
    if st.session_state.get(_KUNCI_SESI):
        return True

    diharapkan, keterangan = _password_tersimpan()
    st.title("Desalination Plant Simulator")
    if diharapkan is None:
        st.error(
            "Password aplikasi belum diatur. Tambahkan `APP_PASSWORD` di "
            "Streamlit Cloud (App settings → Secrets) atau di file "
            "`.streamlit/secrets.toml` untuk penggunaan lokal."
        )
        st.code('APP_PASSWORD = "password-anda"', language="toml")
        st.caption(f"Detail pemeriksaan: {keterangan}")
        return False

    with st.form("form_login"):
        masukan = st.text_input("Password", type="password", key="input_password")
        kirim = st.form_submit_button("Masuk", type="primary")

    if kirim:
        if hmac.compare_digest(masukan.strip().encode(), diharapkan.encode()):
            st.session_state[_KUNCI_SESI] = True
            st.rerun()
        else:
            st.error("Password salah.")
    return False


def keluar() -> None:
    st.session_state.pop(_KUNCI_SESI, None)
    st.rerun()
