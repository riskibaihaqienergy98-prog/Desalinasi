"""Halaman FS langkah 8 Laporan dan 9 Asumsi, plus ekspor Excel hasil FS."""
from __future__ import annotations

import datetime
import io
import json

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import fs_desember as fd
from core import fs_hitung as fh
from core import fs_sesi as ss
from core import ui
from core import fs_komponen as fk
from core import laporan_fs_a4 as la
from core.fs_hal_a import _jk, _tag

n, pct, thn = ss.n, ss.pct, ss.thn

# ---------------------------------------------------------------- ekspor
def excel_fs(h: fh.HasilFS, judul: str, penyusun: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    tebal, kepala = Font(bold=True), PatternFill("solid", fgColor="D9E9EC")
    ws = wb.active
    ws.title = "Ringkasan"
    ws.append([judul])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([f"Penyusun: {penyusun} · dibuat {datetime.date.today():%d-%m-%Y} · dasar: Desember 26-kertas kerja ACWA manyar NBO"])
    ws.append([])
    ws.append(["Indikator", "Satuan", ss.VERSI[1], ss.VERSI[2]])
    for c in ws[4]:
        c.font, c.fill = tebal, kepala
    for k, nama, sat, _ in fh.INDIKATOR:
        ws.append([nama, sat, getattr(h.v1, k), getattr(h.v2, k)])
    ws.append(["Total investasi Th0", "Rp juta", h.v1.investasi, h.v2.investasi])
    ws.append(["CAPEX pabrik", "Rp juta", h.v1_input.capex, h.v2_input.capex])
    ws.append(["Pra-proyek", "Rp juta", h.v1_input.pra_proyek, h.v2_input.pra_proyek])
    ws.column_dimensions["A"].width = 34
    for v in (1, 2):
        L = h.versi(v)
        ws = wb.create_sheet(f"Lini masa V{v}")
        ws.append(["Baris (Rp juta)"] + [f"Th {t}" for t in range(26)])
        for c in ws[1]:
            c.font, c.fill = tebal, kepala
        for k, isi in L.baris.items():
            if k != "tahun":
                ws.append([k] + list(isi))
        ws.column_dimensions["A"].width = 28
    bom = h.bom
    ws = wb.create_sheet("BOM CAPEX V2")
    ws.append(["Bagian", "Tahap", "Item", "Kode", "Dasar (USD)", "Faktor", "Jumlah", "Harga beli (USD)", "Material (Rp)", "Instalasi (Rp)",
               "Total (Rp)", "Masuk"])
    for c in ws[1]:
        c.font, c.fill = tebal, kepala
    for nama, rows in (("Equipment", bom.equipment), ("Vessel", bom.vessel), ("Fasilitas", bom.fasilitas), ("Isi awal", bom.isi_awal)):
        for x in rows:
            ws.append([nama, x.tahap, x.item, x.kode, x.dasar, x.faktor, x.jumlah, x.harga_beli, x.material, x.instalasi, x.total, x.masuk])
    ws.append([])
    for k, v in bom.rekap.items():
        ws.append(["Rekap", k, "", "", "", "", "", "", "", "", v])
    ws = wb.create_sheet("BOM OPEX V2")
    ws.append(["Bahan (P181:Q190)", "Konsumsi per ton", "Harga (Rp juta/satuan)"])
    for c in ws[1]:
        c.font, c.fill = tebal, kepala
    for b in h.v2_input.bahan:
        ws.append([b.nama, b.konsumsi, b.harga])
    ws.append([])
    ws.append(["Titik dosis", "Zat", "Fungsi", "kg/jam per train", "t/tahun", "Harga Rp/kg", "Biaya Rp/th", "Grup"])
    for k in bom.kimia:
        ws.append([k["titik"], k["zat"], k["fungsi"], k["kg_jam"], k["t_thn"], k["harga_kg"], k["biaya"], k["grup"]])
    ws = wb.create_sheet("Data input")
    ws.append(["Data FS (JSON) — dapat dimuat ulang di langkah 9 · Asumsi"])
    ws.append([json.dumps(h.d, ensure_ascii=False, default=str)])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ================================================================ 8. LAPORAN
@st.cache_data(show_spinner=False, max_entries=8)
def _sens_cache(teks: str, alur: int, sim_id: str) -> dict:
    """Sensitivitas untuk laporan (dihitung ulang mesin), di-cache per isi data."""
    d = json.loads(teks)
    sim = ss.sim_langkah3() if sim_id != "acuan" else None
    out = la.sensitivitas(d) if sim is None else {
        "tornado": {v: fh.tornado(d, v, sim=sim) for v in (1, 2)}, "impas": {v: fh.titik_impas_harga(d, v, sim=sim) for v in (1, 2)},
        "dua": ((-0.2, -0.1, 0.0, 0.1, 0.2), fh.dua_arah(d, 2, "f_harga_salt", "f_investasi", langkah=(-0.2, -0.1, 0.0, 0.1, 0.2), sim=sim))}
    return out


ASAL_FS = [("Ringkasan, kartu penilaian, hasil keuangan", "Langkah 4–7 · mesin FS Versi 1 & 2"),
           ("Pasar, produk dan pendapatan", "Langkah 1–2 · data pasar & katalog produk"),
           ("Teknologi, kapasitas, utilitas", "Langkah 3 · simulasi WaterTAP & Detail BOM"),
           ("Investasi, biaya operasi, pendanaan", "Langkah 4–6 · CAPEX, OPEX, Modal kerja & Pendanaan"),
           ("Sensitivitas, risiko", "Langkah 7 · dihitung ulang mesin (±10 %, impas, dua arah)"),
           ("Mutu model, lampiran", "Langkah 9 · Asumsi & audit model (Koreksi Model)")]


def laporan() -> None:
    ss.kepala(8, "Laporan", "Pilih jenis laporan, atur bagian yang dimuat, lalu gulir pratinjau A4 untuk membaca isinya sebelum "
                            "diekspor. Laporan FS disusun dari langkah 1–9 (Versi 1 vs Versi 2).")
    d = ss.data()
    h = ss.hasil()
    lp = d.setdefault("laporan", {})
    lp.setdefault("judul", "Laporan Studi Kelayakan Pabrik Desalinasi dan Garam Terintegrasi")
    lp.setdefault("penyusun", "")
    lp.setdefault("status", "Internal · hasil studi untuk tahap screening")
    lp.setdefault("jenis", "fs")
    a, b = st.columns(2)
    with a, ui.kartu("lap-teknis"):
        _jk("", "Laporan Teknis", kanan="Dipilih" if lp["jenis"] == "teknis" else "",
            ket="Rancangan proses, neraca massa, peralatan, energi dan biaya dari simulasi WaterTAP. Sumber: langkah 3 Teknologi.")
        if st.button("Pilih Laporan Teknis", key="fs-lap-pilih-teknis", width="stretch", disabled=lp["jenis"] == "teknis"):
            lp["jenis"] = "teknis"
            st.rerun()
    with b, ui.kartu("lap-fs"):
        _jk("", "Laporan Studi Kelayakan (FS)", kanan="Dipilih" if lp["jenis"] == "fs" else "",
            ket="Perbandingan Versi 1 dan Versi 2: pasar, produk, CAPEX, OPEX, pendanaan, NPV/IRR, sensitivitas, risiko, dan "
                "rekomendasi. Sumber: langkah 1–9 · format A4.")
        if st.button("Pilih Laporan FS", key="fs-lap-pilih-fs", width="stretch", disabled=lp["jenis"] == "fs"):
            lp["jenis"] = "fs"
            st.rerun()

    if lp["jenis"] == "teknis":
        _laporan_teknis()
        return

    kiri, kanan = st.columns([1, 1.7])
    with kiri:
        with ui.kartu("lap-atur"):
            _jk("", "Pengaturan laporan")
            lp["judul"] = st.text_input("Judul laporan", lp["judul"], key="fs-lap-judul")
            lp["penyusun"] = st.text_input("Penyusun", lp["penyusun"], key="fs-lap-penyusun")
            tgl = st.date_input("Tanggal", datetime.date.today(), key="fs-lap-tanggal", format="DD/MM/YYYY")
            lp["status"] = st.text_input("Status dokumen", lp["status"], key="fs-lap-status")
        with ui.kartu("lap-bagian"):
            judul_bagian = st.empty()
            pilih = [k for k, nama, jml in la.BAGIAN if st.checkbox(f"{nama} · {jml} hal.", True, key=f"fs-lap-{k}")]
            hal_total = sum(j for k, _, j in la.BAGIAN if k in pilih)
            with judul_bagian:
                _jk("", "Bagian laporan", kanan=f"{len(pilih)} dari {len(la.BAGIAN)} dipilih · {hal_total} hal.")
        with ui.kartu("lap-lengkap"):
            ps = d.get("pasar", {})
            cek = [("Kebutuhan garam nasional (langkah 1)", bool(ps.get("kebutuhan_nasional")), "Kosong"),
                   ("Penyusun laporan", bool(lp["penyusun"]), "Kosong"),
                   ("Simulasi WaterTAP (acuan kertas kerja tersedia)", True, ""),
                   ("Harga & volume produk (katalog langkah 2)", True, ""),
                   ("Harga uap, listrik & vendor dikonfirmasi", False, "Cek")]
            siap = sum(x for _, x, _ in cek) / len(cek)
            _jk("", "Kelengkapan data", kanan=f"{siap:.0%} siap")
            st.progress(siap)
            for nama, ok, lbl in cek:
                st.html(ui.badge("OK" if ok else lbl, "ok" if ok else "warn", kecil=True) + f" {ui.esc(nama)}")
    meta = dict(penyusun=lp["penyusun"], tanggal=la.tanggal_id(tgl), status=lp["status"], sumber_sim=ss.sumber_sim(d)[1])
    sim3 = ss.sim_langkah3()
    sim_id = f"langkah3-{id(sim3)}" if sim3 is not None and d["pil2"].get("sumber_sim") == "langkah3" else "acuan"
    with st.spinner("Menyusun laporan (sensitivitas dihitung ulang mesin)…"):
        sens = _sens_cache(json.dumps({k: v for k, v in d.items() if k != "laporan"}, sort_keys=True, default=str),
                           d["pil2"]["alur"], sim_id)
        halaman = la.susun(h, d, meta, sens, pilih)
    kunci = json.dumps([d, meta, pilih, lp["judul"]], sort_keys=True, default=str)
    cache = st.session_state.setdefault("fs_lap_cache", {})
    if cache.get("kunci") != kunci:
        cache.clear()
        cache.update(kunci=kunci, pdf=la.buat_pdf(halaman, lp["judul"]), xlsx=excel_fs(h, lp["judul"], lp["penyusun"] or "-"),
                     html=la.html_pratinjau(halaman, lp["judul"]))
    with kanan, ui.kartu("lap-pratinjau"):
        _jk("", "Pratinjau A4", kanan=f"{len(halaman)} halaman · gulir ke bawah untuk membaca")
        e1, e2, e3 = st.columns(3)
        nama = f"Laporan FS desalinasi NaCl {tgl:%Y-%m-%d}"
        e1.download_button("Ekspor PDF (A4)", cache["pdf"], file_name=f"{nama}.pdf", mime="application/pdf",
                           icon=":material/picture_as_pdf:", type="primary", width="stretch", key="fs-lap-pdf")
        e2.download_button("Ekspor Excel", cache["xlsx"], file_name=f"{nama}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", icon=":material/table_view:",
                           width="stretch", key="fs-lap-xlsx")
        e3.download_button("Simpan skenario (.json)", json.dumps(d, ensure_ascii=False, indent=1, default=str),
                           file_name="skenario FS.json", mime="application/json", icon=":material/save:", width="stretch",
                           key="fs-lap-json")
        st.html(cache["html"])
    with ui.kartu("lap-asal"):
        _jk("", "Asal data tiap bagian", kanan="Laporan FS")
        fk.tabel(["Bagian laporan", "Diambil dari", "Status"],
                 [[nm, asal, "Perlu cek" if "Pasar" in nm and not d.get("pasar", {}).get("kebutuhan_nasional") else "Siap"]
                  for nm, asal in ASAL_FS])


def _laporan_teknis() -> None:
    """Laporan teknis = PDF "Desalination Plant Result" dari langkah 3 (8 bagian)."""
    s = st.session_state.get("rantai") or {}
    with ui.kartu("lap-teknis-isi"):
        _jk("", "Laporan Teknis · Desalination Plant Result", kanan="sumber: langkah 3 Teknologi",
            ket="Sampul, ringkasan, konfigurasi proses, neraca massa, peralatan utama, energi dan biaya, keekonomian, verifikasi. "
                "Laporan ini disusun dari hasil simulasi WaterTAP terpilih di langkah 3 (tab Laporan & ekspor).")
        if s.get("laporan"):
            pdf, nama_file, konfig_json = s["laporan"]
            c1, c2 = st.columns(2)
            c1.download_button("Unduh PDF teknis", pdf, file_name=f"{nama_file}.pdf", mime="application/pdf", type="primary",
                               icon=":material/picture_as_pdf:", width="stretch", key="fs-lap-teknis-pdf")
            c2.download_button("Unduh file input (.json)", konfig_json, file_name=f"{nama_file}.json", mime="application/json",
                               icon=":material/data_object:", width="stretch", key="fs-lap-teknis-json")
        else:
            fk.kosong("Belum ada PDF teknis. Jalankan simulasi di langkah 3, lalu tekan 'Buat laporan PDF' di tab Laporan & ekspor.")
        st.page_link("halaman/rantai.py", label="Buka langkah 3 · Teknologi & Kapasitas", icon=":material/arrow_forward:")
        fk.tabel(["Bagian laporan", "Diambil dari", "Status"],
                 [["Konfigurasi proses, peralatan", "Teknologi · Susunan, Umpan, BOM", "Siap" if s.get("hasil") else "Belum"],
                  ["Neraca massa", "Teknologi · Hasil (aliran tiap tahap)", "Siap" if s.get("hasil") else "Belum"],
                  ["Energi dan biaya", "Teknologi · Hasil, Ekonomi & lingkungan", "Siap" if s.get("hasil") else "Belum"],
                  ["Keekonomian", "Teknologi · Ekonomi & lingkungan", "Siap" if s.get("hasil") else "Belum"],
                  ["Verifikasi, langkah berikutnya", "Asumsi · audit model", "Perlu cek"]])


# ================================================================ 9. ASUMSI
def asumsi() -> None:
    ss.kepala(9, "Asumsi", "Asumsi global yang dipakai semua langkah, faktor sensitivitas, dan hasil audit model Excel (sheet Koreksi Model). "
                           "Perubahan di halaman ini berlaku untuk Versi 1 dan Versi 2.")
    d = ss.data()
    d0 = fd.muat_data()
    with ui.kartu("as-muat"):
        ui.judul_kartu("Skenario", ket="Simpan seluruh isian sebagai .json, atau muat kembali skenario yang pernah disimpan.")
        a, c = st.columns(2)
        with a:
            f = st.file_uploader("Muat skenario (.json)", type=["json"], key="fs-muat")
            if f is not None and st.button("Terapkan skenario", icon=":material/upload:"):
                try:
                    baru = json.loads(f.getvalue().decode("utf-8"))
                    assert {"umum", "investasi", "produksi", "pil2"} <= set(baru)
                    ss.ganti_data(baru)
                    st.rerun()
                except Exception as e:  # noqa: BLE001
                    st.error(f"Berkas bukan skenario FS yang valid: {e}")
        with c:
            st.download_button("Simpan skenario (.json)", json.dumps(d, ensure_ascii=False, indent=1, default=str), file_name="skenario FS.json",
                               mime="application/json", icon=":material/save:", width="stretch", key="fs-simpan-9")
    _tag("INPUT", "Asumsi global", "Nilai Excel ditampilkan sebagai pembanding.")
    with ui.kartu("as-global"):
        c = st.columns(3)
        with c[0]:
            ss.angka("Umur proyek", ("umum", "umur"), bulat=True, satuan="tahun", minimum=1, maksimum=25)
            ss.angka("Kurs USD", ("investasi", "kurs"), satuan="Rp/USD", minimum=1.0)
            ss.angka("Kurs RMB", ("investasi", "kurs_rmb"), satuan="Rp/RMB", minimum=1.0)
        with c[1]:
            ss.angka("Hari operasi", ("produksi", "hari_operasi"), satuan="hari/tahun", minimum=1.0, kunci="hari-op-9")
            ss.angka("Asuransi", ("biaya_lain", "asuransi_pct"), persen=True, satuan="% CAPEX")
            ss.angka("Pemasaran & distribusi", ("biaya_lain", "pemasaran_pct"), persen=True, satuan="% penjualan garam")
        with c[2]:
            ss.angka("Administrasi", ("biaya_lain", "admin_pct"), persen=True, satuan="× gaji")
            ss.angka("Eksponen skala sipil pil 2", ("pil2", "eksponen_sipil"), satuan="×")
            ss.angka("Eksponen skala TK pil 2", ("pil2", "eksponen_tk"), satuan="×")
        rows = [("Umur proyek", d0["umum"]["umur"], d["umum"]["umur"]), ("Kurs USD", d0["investasi"]["kurs"], d["investasi"]["kurs"]),
                ("Harga garam (Rp/kg)", d0["produksi"]["harga_salt"] * 1000, d["produksi"]["harga_salt"] * 1000),
                ("Harga air (Rp/m³)", d0["produksi"]["harga_air"] * 1e6, d["produksi"]["harga_air"] * 1e6),
                ("Tarif pajak", d0["pajak_wacc"]["pajak"], d["pajak_wacc"]["pajak"]), ("Bunga KI", d0["investasi"]["bunga_ki"], d["investasi"]["bunga_ki"])]
        st.dataframe(pd.DataFrame([{"Asumsi": a_, "Excel": n(e, 4), "Dipakai": n(v, 4), "Status": "Excel" if e == v else "Diubah"}
                                   for a_, e, v in rows]), hide_index=True, width="stretch")
    _tag("INPUT", "Faktor sensitivitas", "1,00 = kondisi dasar · dipakai semua langkah (Excel E51:E56).")
    with ui.kartu("as-faktor"):
        c = st.columns(6)
        for i, (k, nama) in enumerate(fh.FAKTOR_SENS):
            with c[i]:
                ss.angka(nama, ("umum", k), satuan="×", minimum=0.0, maksimum=3.0, langkah=0.05)
    km = fh.koreksi_model()
    _tag("HASIL", "Audit model Excel", f"Sheet Koreksi Model · {len(km)} butir")
    a, c = st.columns([1, 1.3])
    with a, ui.kartu("as-dampak"):
        dampak = [x for x in km if x.get("delta_npv") is not None]
        ui.judul_kartu("Dampak usulan koreksi terhadap NPV", ket="Δ NPV, Rp juta (Versi 1, dihitung di Excel)")
        fig = go.Figure(go.Bar(y=[f"#{x['no']} {x['kategori']}" for x in dampak], x=[x["delta_npv"] for x in dampak], orientation="h",
                               marker_color=["#D2553F" if x["delta_npv"] < 0 else ui.SERI[0] for x in dampak]))
        fig.update_layout(yaxis={"autorange": "reversed"})
        st.plotly_chart(ui.grafik(fig, 360, legenda_atas=False), width="stretch")
    with c, ui.kartu("as-temuan"):
        status = sorted({str(x["status"]).split(" —")[0] for x in km})
        pilih = st.selectbox("Status", ["Semua"] + status, key="fs-audit-status")
        rows = [x for x in km if pilih == "Semua" or str(x["status"]).startswith(pilih)]
        ui.judul_kartu("Daftar temuan audit", kanan=f"{len(rows)} butir ditampilkan")
        st.dataframe(pd.DataFrame([{"No": x["no"], "Kategori": x["kategori"], "Masalah": x["masalah"], "Koreksi / usulan": x["koreksi"],
                                    "Status": x["status"], "Lokasi Panduan": x["lokasi"]} for x in rows]), hide_index=True, width="stretch",
                     height=380)
