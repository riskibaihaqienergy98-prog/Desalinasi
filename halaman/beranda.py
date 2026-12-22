"""Halaman Panduan & status sistem: cara memakai, status solver, versi paket, dan peta jalan."""
import platform
import sys
from importlib import metadata

import pandas as pd
import streamlit as st

from core import ui
from core.tampilan import status_solver, ulangi_cek_solver
from core.versi import PETA_JALAN, VERSI_APLIKASI

ui.kepala(
    "Panduan & Status Sistem",
    "Desalination Plant Simulator: simulasi rantai produksi garam dan air tawar dari air laut berbasis model WaterTAP "
    "(bawaan 9 tahap: koagulasi-flokulasi → clarifier → UF → antiscalant + cartridge → NF → SWRO → LSRRO → MVC → "
    "kristalisasi → NaCl; urutan tahap bisa diubah).",
    jejak="Proyek / Desalinasi air laut → NaCl / Referensi",
)

with ui.kartu("cara"):
    ui.judul_kartu("Cara memakai", "yang aktif saat ini: langkah 3 · Teknologi & Kapasitas")
    st.markdown(
        """
1. Buka langkah **3 · Teknologi & Kapasitas → Simulasi rantai proses**, lalu **beri nama skenario** (wajib sebelum
   simulasi). Preset 9 tahap sudah termuat. Atur urutan
   dan model di tab **Susunan & parameter**, lalu periksa umpan dan parameter ekonomi (nilai bertanda ASUMSI perlu
   diganti data terbaru).
2. Isi kolom *Bandingkan dengan* pada suatu posisi bila ingin membandingkan skenario, lalu klik **Jalankan simulasi**
   (run pertama ±3–5 menit). Status langkah 3 di sidebar berubah hijau bila hasil terbaru.
3. Tinjau tab **Hasil** dan **Flowchart**, lalu (opsional) lakukan sweep/tornado di **Sensitivitas proses**.
4. Buka tab **BOM (Estimasi CAPEX dan OPEX Resmi)** untuk kebutuhan bahan kimia, utilitas, equipment, membran, dan
   OPEX per kapasitas (100–500 ribu t/tahun) lengkap dengan sumber harga.
5. Buka langkah 8 **Laporan** → pilih **Laporan Teknis** → Ekspor PDF / Word / Excel perhitungan.

6. Langkah studi kelayakan di sidebar (Pasar, Produk, CAPEX, OPEX, Pendanaan, FS, Laporan, Asumsi) memakai kertas
   kerja Desember 26. Isian bawaan = nilai Excel; ubah isian untuk uji skenario, tombol **Reset ke nilai Excel**
   mengembalikannya. Versi 1 = referensi, Versi 2 = BOM WaterTAP.
Untuk menjalankan satu model WaterTAP secara mandiri, gunakan **Model tunggal WaterTAP**; penjelasan model dan
asumsi ada di **Metodologi**.
"""
    )

kiri, kanan = st.columns([3, 2], gap="large")

with kiri, ui.kartu("peta"):
    ui.judul_kartu("Peta jalan pembangunan")
    label_status = {"selesai": "✅ Selesai", "berjalan": "🔧 Sedang dikerjakan", "rencana": "⏳ Rencana"}
    tabel = pd.DataFrame(
        [(f"Tahap {no}", nama, label_status[status]) for no, nama, status in PETA_JALAN],
        columns=["Tahap", "Isi", "Status"],
    )
    st.dataframe(tabel, hide_index=True, width="stretch")

with kanan, ui.kartu("sistem"):
    ui.judul_kartu("Status sistem")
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
