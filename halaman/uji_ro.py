"""Tahap 1: uji model WaterTAP "RO with energy recovery"."""
from dataclasses import asdict

import pandas as pd
import streamlit as st

from core import ui
from core.tampilan import format_angka, kunci_solver, status_solver
from models.ro_erd import BATAS, DEBIT_ACUAN_M3_JAM, TIPE_ERD, InputRO, jalankan_ro

ui.kepala("Uji Model RO dengan Energy Recovery", "Halaman uji sistem: memastikan WaterTAP + solver IPOPT berjalan. "
          "Model: watertap.flowsheets.RO_with_energy_recovery (NaCl, RO 0D).", jejak="Proyek / Desalinasi air laut → NaCl / Referensi")

status = status_solver()
if not status.tersedia:
    st.error("Solver IPOPT belum tersedia. Buka halaman Beranda untuk melihat log.")
    st.stop()

with st.form("form_ro"):
    st.subheader("Input")
    k1, k2 = st.columns(2)
    with k1:
        tipe_erd = st.selectbox(
            "Tipe energy recovery device (ERD)",
            options=list(TIPE_ERD),
            format_func=TIPE_ERD.get,
        )
        debit = st.number_input(
            "Debit umpan (m³/jam)",
            min_value=BATAS["debit_umpan_m3_jam"][0],
            max_value=BATAS["debit_umpan_m3_jam"][1],
            value=DEBIT_ACUAN_M3_JAM,
            step=1.0,
            format="%.2f",
        )
        salinitas = st.number_input(
            "Salinitas NaCl umpan (g/kg)",
            min_value=BATAS["salinitas_g_kg"][0],
            max_value=BATAS["salinitas_g_kg"][1],
            value=35.0,
            step=1.0,
        )
    with k2:
        recovery = st.slider(
            "Recovery air (%)",
            min_value=BATAS["recovery_persen"][0],
            max_value=BATAS["recovery_persen"][1],
            value=50.0,
            step=1.0,
        )
        faktor = st.slider(
            "Faktor tekanan lebih (× tekanan osmotik brine)",
            min_value=BATAS["faktor_tekanan_lebih"][0],
            max_value=BATAS["faktor_tekanan_lebih"][1],
            value=1.3,
            step=0.05,
        )
    jalankan = st.form_submit_button("Jalankan simulasi", type="primary", icon=":material/play_arrow:")

if jalankan:
    masukan = InputRO(
        tipe_erd=tipe_erd,
        debit_umpan_m3_jam=debit,
        salinitas_g_kg=salinitas,
        recovery_persen=recovery,
        faktor_tekanan_lebih=faktor,
    )
    with st.spinner("Menjalankan WaterTAP… (run pertama bisa 10–60 detik)"):
        with kunci_solver():
            st.session_state["hasil_ro"] = (masukan, jalankan_ro(masukan))

if "hasil_ro" not in st.session_state:
    st.info("Isi input lalu klik **Jalankan simulasi**.")
    st.stop()

masukan, hasil = st.session_state["hasil_ro"]
st.divider()
st.subheader("Hasil")

if not hasil.sukses:
    st.error(hasil.pesan, icon=":material/error:")
    st.stop()

st.success(
    f"{hasil.pesan} Waktu hitung {format_angka(hasil.waktu_detik, 1)} detik · "
    f"ERD: {TIPE_ERD[masukan.tipe_erd]}",
    icon=":material/check_circle:",
)

m1, m2, m3, m4 = st.columns(4)
m1.metric("SEC", f"{format_angka(hasil.nilai('Konsumsi energi spesifik (SEC)'), 3)} kWh/m³")
m2.metric("LCOW", f"{format_angka(hasil.nilai('Biaya air terlevelisasi (LCOW)'), 3)} USD/m³")
m3.metric("Tekanan operasi", f"{format_angka(hasil.nilai('Tekanan operasi'), 1)} bar")
m4.metric("Luas membran", f"{format_angka(hasil.nilai('Luas membran'), 0)} m²")

tabel = pd.DataFrame(
    [
        {
            "Kategori": k.kategori,
            "Parameter": k.parameter,
            "Nilai": format_angka(k.nilai, 3 if abs(k.nilai) < 100 else 1),
            "Satuan": k.satuan,
        }
        for k in hasil.keluaran
    ]
)
st.dataframe(tabel, hide_index=True, width="stretch")

if abs(hasil.faktor_skala - 1) > 1e-9:
    st.caption(
        f"Model di-solve pada debit acuan WaterTAP {format_angka(DEBIT_ACUAN_M3_JAM, 1)} m³/jam, "
        f"lalu debit, luas, dan daya dikalikan {format_angka(hasil.faktor_skala, 2)}× "
        "(setara modul identik yang dipasang paralel). SEC, LCOW, tekanan, dan "
        "konsentrasi tidak berubah oleh skala."
    )

with st.expander("Input yang dipakai"):
    st.json(asdict(masukan))
