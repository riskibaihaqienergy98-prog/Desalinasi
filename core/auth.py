"""Gerbang password sederhana.

Urutan sumber `APP_PASSWORD` (yang pertama ditemukan dipakai):
1. Secrets Streamlit (`st.secrets`): Streamlit Cloud -> App settings -> Secrets, atau file
   `.streamlit/secrets.toml` lokal. Catatan: di Streamlit Cloud file `.streamlit/secrets.toml`
   milik repo DITIMPA dengan isi kotak Secrets, sehingga isi repo tidak terpakai di sana.
2. Variabel lingkungan `APP_PASSWORD`.
3. File `data/akses.toml` di repo (keputusan pemilik repo; repo publik -> password terlihat di GitHub).
"""
from __future__ import annotations

import hmac
import os
from pathlib import Path

import streamlit as st

_KUNCI_SESI = "sudah_masuk"
NAMA_KUNCI = "APP_PASSWORD"
FILE_AKSES = Path(__file__).resolve().parent.parent / "data" / "akses.toml"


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


def _baca_file_langsung() -> tuple[dict, list[str]]:
    """Baca ulang file secrets dari disk, melewati cache `st.secrets`.

    `st.secrets` mem-parse file sekali lalu menyimpannya; bila aplikasi menyala saat Secrets di
    Streamlit Cloud masih kosong dan pemantau file tidak menangkap perubahan, password yang baru
    disimpan tidak terbaca sampai aplikasi di-restart. Fungsi ini membaca isi terbaru file.
    """
    from streamlit import config

    data: dict = {}
    info: list[str] = []
    for path in config.get_option("secrets.files"):
        isi, keterangan = _baca_toml(Path(path))
        data.update(isi)
        info.append(keterangan)
    return data, info


def _baca_toml(p: Path) -> tuple[dict, str]:
    """Isi file TOML (kosong bila tidak ada/gagal) dan keterangan singkat tanpa nilai."""
    import tomllib

    if not p.is_file():
        return {}, f"{p}: tidak ada"
    try:
        isi = tomllib.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        return {}, f"{p}: gagal dibaca ({type(exc).__name__}: {str(exc)[:120]})"
    return isi, f"{p}: {len(isi)} kunci"


def _password_tersimpan() -> tuple[str | None, str]:
    """(password, keterangan diagnosis). Keterangan tidak pernah memuat nilai secret."""
    try:
        data = st.secrets.to_dict()
        galat = ""
    except Exception as exc:   # file secrets tidak ada atau format TOML salah
        data, galat = {}, f"{type(exc).__name__}: {str(exc)[:300]}"
    nilai, nama = _cari(data)
    if nilai:
        return nilai, ""
    data_disk, info_disk = _baca_file_langsung()
    nilai, nama_disk = _cari(data_disk)
    if nilai:
        st.secrets._reset()        # segarkan cache agar bagian lain Streamlit ikut membaca isi terbaru
        return nilai, ""
    nilai = (os.environ.get(NAMA_KUNCI) or "").strip() or None
    if nilai:
        return nilai, ""
    data_akses, info_akses = _baca_toml(FILE_AKSES)
    nilai, _ = _cari(data_akses)
    if nilai:
        return nilai, ""
    file = "File secrets di server: " + "; ".join(info_disk + [info_akses]) + "."
    if galat:
        return None, f"Secrets tidak bisa dibaca — {galat} {file}"
    kunci = sorted(set(nama) | set(nama_disk))
    return None, ("Secrets terbaca, tetapi kunci APP_PASSWORD tidak ada. Kunci yang terbaca: "
                  + (", ".join(kunci) if kunci else "(kosong)") + f". {file}")


def cek_password() -> bool:
    """Tampilkan form login. Kembalikan True jika pengguna sudah masuk."""
    if st.session_state.get(_KUNCI_SESI):
        return True

    diharapkan, keterangan = _password_tersimpan()
    with st.container(key="kartu-login"):
        st.html('<div class="ui-merek" style="padding:0"><div class="logo">≈</div><div>'
                '<div class="ui-label">Feasibility Study · Desalinasi → NaCl</div></div></div>')
        st.title("Desalination Plant Simulator", anchor=False)
        if diharapkan is None:
            st.error(
                "Password aplikasi belum diatur. Tambahkan `APP_PASSWORD` di "
                "Streamlit Cloud (App settings → Secrets) atau di file "
                "`.streamlit/secrets.toml` untuk penggunaan lokal."
            )
            st.code('APP_PASSWORD = "password-anda"', language="toml")
            st.caption(f"Detail pemeriksaan: {keterangan}")
            return False

        with st.form("form_login", border=False):
            masukan = st.text_input("Password", type="password", key="input_password",
                                    placeholder="Masukkan password aplikasi")
            kirim = st.form_submit_button("Masuk", type="primary", width="stretch")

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
