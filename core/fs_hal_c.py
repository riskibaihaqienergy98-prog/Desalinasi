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
from core.fs_hal_a import _tag

n, pct, thn = ss.n, ss.pct, ss.thn
BAGIAN = [("sampul", "Sampul", 1), ("ringkasan", "Ringkasan eksekutif", 1), ("pasar", "Pasar & produk", 1),
          ("teknologi", "Teknologi & BOM", 1), ("capex", "CAPEX", 1), ("opex", "OPEX", 1), ("pendanaan", "Pendanaan & arus kas", 1),
          ("kelayakan", "Kelayakan & sensitivitas", 1)]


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
def laporan() -> None:
    ss.kepala(8, "Laporan", "Pilih bagian laporan, cek kelengkapan data, baca pratinjau, lalu ekspor.")
    d = ss.data()
    h = ss.hasil()
    lp = d.setdefault("laporan", {"judul": "Laporan Studi Kelayakan Pabrik Desalinasi dan Garam Terintegrasi", "penyusun": ""})
    a, c = st.columns([1, 1.6])
    with a:
        with ui.kartu("lap-atur"):
            ui.judul_kartu("Pengaturan laporan")
            lp["judul"] = st.text_input("Judul laporan", lp["judul"], key="fs-lap-judul")
            lp["penyusun"] = st.text_input("Penyusun", lp["penyusun"], key="fs-lap-penyusun")
            pilih = [k for k, nama, _ in BAGIAN if st.checkbox(nama, True, key=f"fs-lap-{k}")]
            st.caption(f"{len(pilih)} dari {len(BAGIAN)} bagian dipilih.")
        with ui.kartu("lap-lengkap"):
            ps = d.get("pasar", {})
            cek = [("Kebutuhan garam nasional (langkah 1)", bool(ps.get("kebutuhan_nasional"))),
                   ("Penyusun laporan", bool(lp["penyusun"])),
                   ("Simulasi WaterTAP (acuan kertas kerja tersedia)", True),
                   ("Harga & volume produk (katalog langkah 2)", True),
                   ("Indikator kelayakan Versi 1 & 2", True)]
            siap = sum(x for _, x in cek) / len(cek)
            ui.judul_kartu("Kelengkapan data", kanan=f"{siap:.0%} siap")
            for nama, ok in cek:
                st.html(ui.badge("OK" if ok else "Lengkapi", "ok" if ok else "warn", kecil=True) + f" {ui.esc(nama)}")
        with ui.kartu("lap-ekspor"):
            ui.judul_kartu("Ekspor")
            st.download_button("Ekspor Excel hasil FS", excel_fs(h, lp["judul"], lp["penyusun"] or "-"),
                               file_name=f"FS desalinasi NaCl {datetime.date.today():%Y-%m-%d}.xlsx", icon=":material/download:",
                               mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")
            st.download_button("Simpan skenario (.json)", json.dumps(d, ensure_ascii=False, indent=1, default=str),
                               file_name="skenario FS.json", mime="application/json", icon=":material/save:", width="stretch")
    with c, ui.kartu("lap-pratinjau"):
        ui.judul_kartu("Pratinjau", kanan=f"{len(pilih)} bagian")
        v1, v2 = h.v1, h.v2
        teks = []
        if "sampul" in pilih:
            teks.append(f"# {lp['judul']}\n\n**Penyusun:** {lp['penyusun'] or '–'}  \n**Tanggal:** {datetime.date.today():%d-%m-%Y}  \n"
                        "**Dasar perhitungan:** Desember 26-kertas kerja ACWA manyar NBO + simulasi WaterTAP 1.8.0")
        if "ringkasan" in pilih:
            teks.append(f"## Ringkasan eksekutif\n\nVersi 1 (referensi): NPV **{n(v1.npv)}** Rp juta, IRR **{pct(v1.irr, 2)}**, payback "
                        f"{thn(v1.payback)}.  \nVersi 2 (BOM WaterTAP): NPV **{n(v2.npv)}** Rp juta, IRR **{pct(v2.irr, 2)}**, payback "
                        f"{thn(v2.payback)}. WACC {pct(h.v2_input.wacc, 2)}.")
        if "pasar" in pilih:
            teks.append(f"## Pasar & produk\n\nKapasitas Versi 2 {n(h.p2.kapasitas_salt)} t garam/tahun, harga basis "
                        f"{n(d['produksi']['harga_salt'] * 1000, 1)} Rp/kg; air tawar {n(h.v2_input.kapasitas_air)} m³/tahun pada "
                        f"{n(d['produksi']['harga_air'] * 1e6)} Rp/m³. Utilisasi {pct(d['produksi']['utilisasi'], 0)}.")
        if "teknologi" in pilih:
            teks.append(f"## Teknologi & BOM\n\nAlur pil 2: {fh.NAMA_ALUR[d['pil2']['alur']]}; {h.bom.N} train (faktor plant "
                        f"{n(h.bom.F, 3)}). Sumber simulasi: {ss.sumber_sim(d)[1]}. Daya terpasang {n(h.bom.param.daya_kw)} kW, "
                        f"uap {n(h.bom.param.steam_t_thn)} t/tahun.")
        if "capex" in pilih:
            teks.append(f"## CAPEX\n\n| | Versi 1 | Versi 2 |\n|---|---:|---:|\n| CAPEX pabrik (Rp juta) | {n(h.v1_input.capex)} | "
                        f"{n(h.v2_input.capex)} |\n| Pra-proyek | {n(h.v1_input.pra_proyek)} | {n(h.v2_input.pra_proyek)} |\n"
                        f"| Total investasi | {n(v1.investasi)} | {n(v2.investasi)} |")
        if "opex" in pilih:
            teks.append(f"## OPEX (Th2, Rp juta)\n\n| | Versi 1 | Versi 2 |\n|---|---:|---:|\n| Bahan baku & utilitas | "
                        f"{n(v1.baris['bahan_baku'][2])} | {n(v2.baris['bahan_baku'][2])} |\n| Biaya produksi | {n(v1.baris['biaya_produksi'][2])} | "
                        f"{n(v2.baris['biaya_produksi'][2])} |\n| EBITDA | {n(v1.baris['ebitda'][2])} | {n(v2.baris['ebitda'][2])} |")
        if "pendanaan" in pilih:
            teks.append(f"## Pendanaan & arus kas\n\nKI {pct(d['investasi']['porsi_ki'], 0)} ({n(v2.kredit_ki)} Rp juta Versi 2), bunga "
                        f"{pct(d['investasi']['bunga_ki'], 1)}, tenor {d['investasi']['tenor_ki']} th; KMK {pct(d['investasi']['porsi_kmk'], 0)}, "
                        f"bunga {pct(d['investasi']['bunga_kmk'], 1)}. Pajak {pct(d['pajak_wacc']['pajak'], 0)}.")
        if "kelayakan" in pilih:
            rows = "\n".join(f"| {nama} | {krit} | {n(getattr(v1, k), 2) if k in ('pi', 'bcr', 'npv') else (pct(getattr(v1, k), 2) if k == 'irr' else thn(getattr(v1, k)))} | "
                             f"{n(getattr(v2, k), 2) if k in ('pi', 'bcr', 'npv') else (pct(getattr(v2, k), 2) if k == 'irr' else thn(getattr(v2, k)))} |"
                             for k, nama, _, krit in fh.INDIKATOR)
            teks.append(f"## Kelayakan\n\n| Indikator | Kriteria | Versi 1 | Versi 2 |\n|---|---|---:|---:|\n{rows}")
        st.markdown("\n\n---\n\n".join(teks))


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
