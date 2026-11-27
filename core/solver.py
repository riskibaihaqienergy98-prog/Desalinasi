"""Memastikan solver IPOPT (dari IDAES) tersedia.

Di laptop Windows solver biasanya sudah terpasang lewat `idaes get-extensions`.
Di Streamlit Cloud (Linux Debian) solver diunduh otomatis saat aplikasi pertama
kali dibuka. IDAES tidak mengenali Debian 11/12 secara otomatis, jadi beberapa
build Linux dicoba berurutan sampai ada yang benar-benar bisa dijalankan.
"""
from __future__ import annotations

import logging
import platform
import subprocess
import sys
from dataclasses import dataclass, field

# Urutan build yang dicoba. "auto" = deteksi bawaan IDAES.
KANDIDAT_DISTRO = ("auto", "ubuntu2204", "ubuntu2004", "el8")


@dataclass
class StatusSolver:
    tersedia: bool
    path: str | None = None
    versi: str | None = None
    diunduh_sekarang: bool = False
    distro: str | None = None
    log: list[str] = field(default_factory=list)


def senyapkan_log() -> None:
    """Kurangi keluaran log IDAES/Pyomo agar tidak membanjiri terminal."""
    for nama in ("idaes", "pyomo", "watertap"):
        logging.getLogger(nama).setLevel(logging.ERROR)


def _cari_ipopt() -> str | None:
    import idaes  # noqa: F401  (menambahkan folder bin IDAES ke PATH)
    from pyomo.common import Executable

    Executable("ipopt").rehash()
    return Executable("ipopt").path()


def _versi_ipopt(path: str) -> str | None:
    try:
        hasil = subprocess.run(
            [path, "--version"], capture_output=True, text=True, timeout=60
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if hasil.returncode != 0:
        return None
    baris = (hasil.stdout or "").strip().splitlines()
    return baris[0] if baris else "tidak diketahui"


def _unduh_ekstensi(distro: str) -> subprocess.CompletedProcess:
    perintah = [
        sys.executable,
        "-c",
        "from idaes.commands.base import command_base; command_base()",
        "get-extensions",
    ]
    if distro != "auto":
        perintah += ["--distro", distro]
    return subprocess.run(perintah, capture_output=True, text=True, timeout=1200)


def pastikan_solver(boleh_unduh: bool = True) -> StatusSolver:
    """Cek IPOPT; jika belum ada dan `boleh_unduh`, unduh lewat IDAES."""
    path = _cari_ipopt()
    versi = _versi_ipopt(path) if path else None
    if versi:
        return StatusSolver(tersedia=True, path=path, versi=versi)

    status = StatusSolver(tersedia=False)
    status.log.append(f"Platform: {platform.platform()}")
    if not boleh_unduh:
        status.log.append("IPOPT tidak ditemukan dan unduhan dinonaktifkan.")
        return status

    for distro in KANDIDAT_DISTRO:
        status.log.append(f"Mencoba unduh solver IDAES (distro={distro}) ...")
        try:
            hasil = _unduh_ekstensi(distro)
        except subprocess.SubprocessError as exc:
            status.log.append(f"  gagal: {exc}")
            continue
        if hasil.returncode != 0:
            pesan = (hasil.stderr or hasil.stdout or "").strip().splitlines()
            status.log.append("  gagal: " + (pesan[-1] if pesan else "tanpa pesan"))
            continue
        path = _cari_ipopt()
        versi = _versi_ipopt(path) if path else None
        if versi:
            status.tersedia = True
            status.path, status.versi = path, versi
            status.diunduh_sekarang, status.distro = True, distro
            status.log.append(f"  berhasil: {versi}")
            return status
        status.log.append("  terunduh, tetapi IPOPT tidak bisa dijalankan.")
    return status
