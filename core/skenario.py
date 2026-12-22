"""Skenario bernama di sesi: tiap skenario menyimpan konfigurasi rantai proses dan hasil simulasinya."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime

import streamlit as st

from core import sesi_rantai as sr

KUNCI = "skenario"


def keadaan() -> dict:
    s = st.session_state.setdefault(KUNCI, {"skenario": {}, "aktif": None})
    # Skenario aktif = rantai yang sedang terbuka (mis. setelah muat preset/berkas).
    sk = s["skenario"].get(s["aktif"]) if s["aktif"] else None
    if sk is not None and "rantai" in st.session_state:
        sk["rantai"] = st.session_state["rantai"]
    return s


def buat_skenario(nama: str) -> None:
    """Skenario pertama memakai rantai yang sedang terbuka (beserta hasilnya); skenario berikutnya menyalin
    konfigurasi rantai aktif tanpa hasil."""
    s = keadaan()
    nama = nama.strip()
    if not nama:
        raise ValueError("Nama skenario wajib diisi.")
    if nama in s["skenario"]:
        raise ValueError(f"Skenario '{nama}' sudah ada.")
    rantai = sr.keadaan()
    if s["skenario"]:
        rantai = sr.dari_skenario(replace(rantai["skenario"], konfig=sr.konfigurasi_run(rantai)))
    s["skenario"][nama] = {"rantai": rantai, "dibuat": datetime.now().strftime("%d-%m-%Y %H:%M")}
    buka_skenario(nama)


def buka_skenario(nama: str) -> None:
    s = keadaan()
    rantai = s["skenario"][nama]["rantai"]
    lama = st.session_state.get("rantai")
    if lama is not None and lama is not rantai and lama.get("pelari") is not None:
        rantai["pelari"] = lama["pelari"]          # warm start solver dipakai bersama
    st.session_state["rantai"] = rantai
    s["aktif"] = nama


def hapus_skenario(nama: str) -> None:
    s = keadaan()
    s["skenario"].pop(nama, None)
    if s["aktif"] == nama:
        s["aktif"] = None          # dilepas dulu agar keadaan() tidak menimpa skenario berikutnya dengan rantai yang dihapus
        if s["skenario"]:
            buka_skenario(next(iter(s["skenario"])))
