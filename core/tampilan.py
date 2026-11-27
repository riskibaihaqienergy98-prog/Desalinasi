"""Bantuan tampilan Streamlit yang dipakai banyak halaman."""
from __future__ import annotations

import threading

import streamlit as st

from core.solver import StatusSolver, pastikan_solver


@st.cache_resource(show_spinner=False)
def _status_solver_tersimpan() -> StatusSolver:
    return pastikan_solver(boleh_unduh=True)


def status_solver() -> StatusSolver:
    """Cek/siapkan IPOPT sekali per proses server (hasil disimpan)."""
    with st.spinner("Menyiapkan solver IPOPT… (sekali saja; di server bisa 1–3 menit)"):
        return _status_solver_tersimpan()


def ulangi_cek_solver() -> None:
    _status_solver_tersimpan.clear()


@st.cache_resource
def kunci_solver() -> threading.Lock:
    """Satu simulasi pada satu waktu, agar beberapa pengguna tidak saling ganggu."""
    return threading.Lock()


def format_angka(nilai: float, desimal: int = 2) -> str:
    """Format angka gaya Indonesia: 1.234,56"""
    teks = f"{nilai:,.{desimal}f}"
    return teks.replace(",", "_").replace(".", ",").replace("_", ".")
