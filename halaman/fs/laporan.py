"""Langkah 8 · Laporan — laporan studi kelayakan terstruktur dengan kesimpulan LAYAK / TIDAK LAYAK."""
import streamlit as st

from core import fs_ui as fu
from core import laporan_fs as lf
from core import sesi_fs as sf
from core import ui
from core.tampilan import format_angka

fu.kepala(8, "Laporan", "Laporan studi kelayakan berurutan: ringkasan eksekutif, produk, teknologi, investasi, biaya operasi, "
          "pendanaan, proyeksi keuangan, kelayakan, sensitivitas, kesimpulan & rekomendasi, serta lampiran asumsi.")
s = sf.keadaan()
versi = fu.bar_skenario()
fu.wajib_skenario()

hs = sf.hasil()
status = sf.status_hasil()
if not hs:
    st.info("Belum ada hasil FS untuk skenario ini. Jalankan di **langkah 7 · FS & Sensitivitas**.", icon=":material/info:")
    st.page_link("halaman/fs/fs_sensitivitas.py", label="Buka langkah 7 · FS & Sensitivitas", icon=":material/arrow_forward:")
    st.stop()
if hs.get(versi) is None:
    st.warning(hs["catatan_v2"], icon=":material/warning:")
    st.stop()
if status == "warn":
    st.warning("Input berubah sejak FS terakhir dijalankan — laporan memakai hasil lama. Jalankan ulang di langkah 7.",
               icon=":material/sync_problem:")

nama = s["aktif"] or "Nilai dasar"
h = hs[versi]
info = {"Sumber Versi 2": hs["catatan_v2"], "Hasil FS dihitung": hs["waktu"]}
_, r, _ = sf._rantai_hasil(sf.skenario_aktif())
if r is not None:
    info["Simulasi WaterTAP"] = f"{len(r.tahap)} tahap, berhasil"
rt = (sf.skenario_aktif() or {}).get("rantai")
if rt is not None and rt.get("skenario") is not None:
    info["Target simulasi"] = f"{format_angka(rt['skenario'].target_nacl_t_thn, 0)} t NaCl/tahun"
banding = {}
for nm in s["skenario"]:
    r_ = sf.hasil(nm)
    for v in (1, 2):
        if r_ and r_.get(v) is not None:
            banding[f"{nm} · V{v}"] = r_[v]

bagian = lf.susun(hs, versi, nama, info, banding if len(banding) > 2 else None)
judul = f"Studi Kelayakan Pabrik Desalinasi → NaCl — {nama} (Versi {versi})"

ui.spanduk("ok" if h.layak else "bad", f"Kesimpulan: {h.status}",
           f"NPV {fu.rp(h.npv)} · IRR {fu.pct(h.irr)} vs WACC {fu.pct(h.wacc)} · payback {fu.tahun(h.payback)}",
           "LAYAK bila NPV > 0 dan IRR > WACC.")

c1, c2, c3 = st.columns(3)
c1.download_button("Unduh Markdown (.md)", lf.ke_markdown(bagian, judul).encode("utf-8"),
                   file_name=f"Laporan_FS_{nama}_V{versi}.md".replace(" ", "_"), icon=":material/description:",
                   mime="text/markdown", width="stretch")
if c2.button("Buat PDF", icon=":material/picture_as_pdf:", width="stretch", type="primary"):
    with st.spinner("Menyusun PDF…"):
        st.session_state["fs_laporan_pdf"] = (lf.ke_pdf(bagian, judul, f"{lf.rp(h.total_investasi)} · {h.status} · "
                                                         f"sumber: {h.asumsi.sumber_data}"), nama, versi, hs["waktu"])
pdf = st.session_state.get("fs_laporan_pdf")
if pdf and pdf[1:] == (nama, versi, hs["waktu"]):
    c3.download_button("Unduh PDF", pdf[0], file_name=f"Laporan_FS_{nama}_V{versi}.pdf".replace(" ", "_"),
                       icon=":material/download:", mime="application/pdf", width="stretch")

with ui.kartu("lap-daftar"):
    ui.judul_kartu("Daftar isi", f"{len(bagian)} bagian")
    st.markdown("\n".join(f"{i}. {b.judul}" for i, b in enumerate(bagian, 1)))

for i, b in enumerate(bagian, 1):
    with ui.kartu(f"lap-{i}"):
        ui.judul_kartu(f"{i}. {b.judul}", "")
        for p in b.paragraf:
            st.markdown(p)
        if b.butir:
            st.markdown("\n".join(f"- {x}" for x in b.butir))
        for jdl, df in b.tabel:
            if df.empty:
                continue
            ui.label_bagian(jdl)
            fu.tabel(df, {c: 0 for c in df.columns})
        if b.catatan:
            st.caption(b.catatan)
