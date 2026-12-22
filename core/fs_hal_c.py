"""Halaman FS langkah 8 Laporan dan 9 Asumsi, plus ekspor Excel hasil FS."""
from __future__ import annotations

import datetime
import io
import json

import pandas as pd
import streamlit as st

from core import fs_desember as fd
from core import fs_hitung as fh
from core import fs_sesi as ss
from core import ui
from core import fs_komponen as fk
from core import laporan_fs_a4 as la
from core import laporan_teknis as lt
from core import word_a4 as wa
from core.fs_hal_a import _jk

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


JENIS = {
    "teknis": ("TEKNIS", "Laporan Teknis",
               "Rancangan proses, neraca massa, peralatan, energi dan biaya, serta kelayakan awal dari simulasi WaterTAP. "
               "Cocok untuk tim proses dan teknik.", "Sumber: langkah 3 Teknologi"),
    "fs": ("FS", "Laporan Studi Kelayakan (FS)",
           "Perbandingan Versi 1 dan Versi 2: pasar, produk, CAPEX, OPEX, pendanaan, NPV/IRR, sensitivitas, risiko, dan "
           "rekomendasi. Cocok untuk manajemen dan pemberi dana.", "Sumber: langkah 1–9"),
}
ASAL_TEKNIS = [("Konfigurasi proses, peralatan", "Teknologi · Susunan, Umpan, BOM"),
               ("Neraca massa", "Teknologi · Hasil (aliran tiap tahap)"),
               ("Energi dan biaya", "Teknologi · Hasil, Ekonomi & lingkungan"),
               ("Keekonomian", "Teknologi · Ekonomi & lingkungan"),
               ("Verifikasi, langkah berikutnya", "Asumsi · audit model")]
MIME = {"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
KAKI = {"teknis": "Internal · Hasil simulasi untuk tahap screening, bukan desain detail",
        "fs": "Studi kelayakan · hasil perhitungan model, bukan desain detail"}
CSS_LAP = """
[class*="st-key-kartu-lapj-"]{min-height:100%%}
[class*="st-key-kartu-lapj-"][class*="-on"]{border:2px solid #12A0B4 !important;background:linear-gradient(180deg,#F2FAFB,#fff) !important}
.lj-h{display:flex;align-items:center;gap:10px}.lj-n{font-size:17px;font-weight:700;color:#14212B}
[class*="st-key-kartu-lapj-"] .ui-badge{text-transform:none;letter-spacing:0;font-weight:600}
[class*="st-key-kartu-lapj-"] [data-testid="stHorizontalBlock"] [data-testid="stColumn"]:last-child{align-items:flex-end}
[class*="st-key-fs-lap-pilih-"] button{min-height:26px!important;height:26px;padding:0 14px!important;border-radius:999px!important;
  background:#E8EEF2!important;border:0!important;box-shadow:none!important;width:auto!important}
[class*="st-key-fs-lap-pilih-"] button p{font-size:12.5px!important;font-weight:600;color:#364853}
[class*="st-key-fs-lap-pilih-"]{display:flex;justify-content:flex-end}
.st-key-kartu-lap-pratinjau .ui-badge{text-transform:none;letter-spacing:0;font-weight:600}
.lj-m{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
.lj-c{background:#E8EEF2;color:#364853;border-radius:999px;padding:3px 10px;font-size:12px;font-weight:600}
[class*="st-key-lapb-"]{border:1px solid #E3EBEE;border-radius:10px;padding:4px 12px;background:#FBFDFD}
[class*="st-key-lapb-"] [data-testid="stCheckbox"] label p{font-size:13.5px;font-weight:500}
.lapb-hal{font-size:12px;color:#6B7D87;white-space:nowrap}
.lap-cek{display:flex;gap:8px;align-items:center;font-size:13px;color:#364853;margin:4px 0}
"""


def _tandai(kunci: str) -> None:
    ss.data().setdefault("laporan", {})[kunci] = True


def _sim_teknis():
    """(state rantai, skenario, label, model, HasilRantai, RingkasanPlant) hasil terpilih langkah 3, atau None."""
    from core import sesi_rantai as sr
    from core.ekonomi import hitung_plant

    s = st.session_state.get("rantai") or {}
    t = sr.hasil_terpilih(s) if s.get("hasil") else None
    if not t or not t[2].sukses:
        return None
    label, model, r = t
    sk = s["skenario"]
    try:
        p = hitung_plant(r, sk.target_nacl_t_thn, sk.konfig.debit_basis_m3_jam, sk.ekonomi)
    except ValueError:
        return None
    return s, sk, label, model, r, p


def _kartu_jenis(kode: str, lp: dict, meta: list[str]) -> None:
    tag, nama, ket, _ = JENIS[kode]
    dipilih = lp["jenis"] == kode
    with st.container(key=f"kartu-lapj-{kode}{'-on' if dipilih else ''}"):
        c1, c2 = st.columns([4, 1], vertical_alignment="center")
        c1.html(f'<div class="lj-h">{ui.badge(tag, "sim", kecil=True)}<span class="lj-n">{ui.esc(nama)}</span></div>')
        with c2:
            if dipilih:
                st.html(f'<div style="text-align:right">{ui.badge("Dipilih", "ok", kecil=True)}</div>')
            elif st.button("Pilih", key=f"fs-lap-pilih-{kode}", width="content"):
                lp["jenis"] = kode
                st.rerun()
        st.html(f'<div class="ui-ket">{ui.esc(ket)}</div><div class="lj-m">'
                + "".join(f'<span class="lj-c">{ui.esc(x)}</span>' for x in meta) + "</div>")


def laporan() -> None:
    aksi = ss.kepala(8, "Laporan", "Pilih jenis laporan, atur bagian yang dimuat, lalu gulir pratinjau untuk membaca isinya sebelum "
                                   "diekspor. Struktur dan isi mengikuti dua laporan acuan SALTSIM.", tombol_reset=False)
    st.html(f"<style>{CSS_LAP % {}}</style>")
    d = ss.data()
    h = ss.hasil()
    lp = d.setdefault("laporan", {})
    lp.setdefault("judul", "Laporan Studi Kelayakan Pabrik Desalinasi dan Garam Terintegrasi")
    lp.setdefault("judul_teknis", "Pabrik Desalinasi dan Garam Terintegrasi")
    lp.setdefault("penyusun", "")
    lp.setdefault("status", "Internal · hasil studi untuk tahap screening")
    lp.setdefault("jenis", "fs")
    sim = _sim_teknis()
    n_tahap = sum(1 for x in sim[4].tahap if not lt.rn.lewati(x.model_id)) if sim else 0
    a, b = st.columns(2)
    with a:
        _kartu_jenis("teknis", lp, [f"{len(lt.BAGIAN)} halaman", JENIS["teknis"][3],
                                    f"Skema {n_tahap} tahap" if sim else "Belum ada hasil simulasi"])
    with b:
        _kartu_jenis("fs", lp, [f"{sum(j for _, _, j in la.BAGIAN)} halaman", JENIS["fs"][3], "Versi 1 vs Versi 2"])

    jenis = lp["jenis"]
    teknis = jenis == "teknis"
    daftar = lt.BAGIAN if teknis else la.BAGIAN
    kj = "judul_teknis" if teknis else "judul"
    kiri, kanan = st.columns([1, 1.7])
    with kiri:
        with ui.kartu("lap-atur"):
            _jk("", "Pengaturan laporan")
            lp[kj] = st.text_input("Judul laporan", lp[kj], key=f"fs-lap-{kj}")
            lp["penyusun"] = st.text_input("Penyusun", lp["penyusun"], key="fs-lap-penyusun")
            tgl = st.date_input("Tanggal", datetime.date.today(), key="fs-lap-tanggal", format="DD/MM/YYYY")
            lp["status"] = st.text_input("Status dokumen", lp["status"], key="fs-lap-status")
        with ui.kartu("lap-bagian"):
            judul_bagian = st.empty()
            pilih = []
            for k, nama, jml in daftar:
                with st.container(horizontal=True, vertical_alignment="center", key=f"lapb-{jenis}-{k}"):
                    if st.checkbox(nama, True, key=f"fs-lap-{'t-' if teknis else ''}{k}", width="stretch"):
                        pilih.append(k)
                    st.html(f'<span class="lapb-hal">{jml} hal.</span>', width="content")
            with judul_bagian:
                _jk("", "Bagian laporan", kanan=f"{len(pilih)} dari {len(daftar)} dipilih")
        with ui.kartu("lap-lengkap"):
            if teknis:
                cek = [("Belum ada hasil simulasi langkah 3", sim is not None, "Kosong")]
                if sim and sim[1].tds_terukur_mg_L:
                    ion = sum(sim[1].konfig.ion_mg_L.values())
                    beda = sim[1].tds_terukur_mg_L / ion - 1 if ion else 0
                    cek.append((f"Kualitas air laut: TDS terukur dan jumlah ion berbeda {pct(abs(beda), 0)}", abs(beda) <= 0.05, "Cek"))
                cek.append(("Harga uap dan panas belum dikonfirmasi vendor", False, "Cek"))
            else:
                ps = d.get("pasar", {})
                cek = [("Kebutuhan garam nasional (langkah 1) belum diisi", bool(ps.get("kebutuhan_nasional")), "Kosong"),
                       ("Harga uap, listrik & vendor belum dikonfirmasi", False, "Cek")]
            cek += [("Penyusun laporan belum diisi", bool(lp["penyusun"]), "Kosong"),
                    ("Laporan belum pernah diekspor", bool(lp.get(f"diekspor_{jenis}")), "Kosong")]
            siap = sum(ok for _, ok, _ in cek) / len(cek)
            _jk("", "Kelengkapan data", kanan=f"{siap:.0%} siap")
            st.progress(siap)
            kurang = [(t, lbl) for t, ok, lbl in cek if not ok]
            st.html(f'<div class="ui-ket"><b>{siap:.0%}</b> siap diekspor.'
                    + (" Butir di bawah masih perlu dilengkapi." if kurang else " Semua butir lengkap.") + "</div>"
                    + "".join(f'<div class="lap-cek">{ui.badge(lbl, "warn" if lbl == "Cek" else "netral", kecil=True)}'
                              f'<span>{ui.esc(t)}</span></div>' for t, lbl in kurang))

    meta = dict(judul=lp[kj], penyusun=lp["penyusun"], tanggal=la.tanggal_id(tgl), status=lp["status"])
    judul = lp[kj]
    excel, alasan_excel = None, None
    if teknis:
        nama = f"Laporan Teknis desalinasi NaCl {tgl:%Y-%m-%d}"
        if sim is None:
            halaman = []
            alasan_excel = "Jalankan simulasi di langkah 3 terlebih dahulu."
        else:
            from dataclasses import replace
            from importlib import metadata

            from core import sesi_rantai as sr
            from core.excel_perhitungan import alasan_tidak_didukung, buat_excel
            from core.versi import VERSI_APLIKASI

            s, sk, label, model, r, p = sim
            halaman = lt.susun(sk, label, r, p, meta | {"watertap": metadata.version("watertap")}, pilih)
            alasan_excel = alasan_tidak_didukung(r)
            if alasan_excel is None:
                sk_run = replace(sk, konfig=sr.konfigurasi_run(s, model))
                excel = lambda: buat_excel(r, sk_run, label, VERSI_APLIKASI)  # noqa: E731
    else:
        nama = f"Laporan FS desalinasi NaCl {tgl:%Y-%m-%d}"
        meta["sumber_sim"] = ss.sumber_sim(d)[1]
        sim3 = ss.sim_langkah3()
        sim_id = f"langkah3-{id(sim3)}" if sim3 is not None and d["pil2"].get("sumber_sim") == "langkah3" else "acuan"
        with st.spinner("Menyusun laporan (sensitivitas dihitung ulang mesin)…"):
            sens = _sens_cache(json.dumps({k: v for k, v in d.items() if k != "laporan"}, sort_keys=True, default=str),
                               d["pil2"]["alur"], sim_id)
            halaman = la.susun(h, d, meta, sens, pilih)
        penyusun = lp["penyusun"] or "-"
        excel = lambda: excel_fs(h, judul, penyusun)  # noqa: E731

    kaki = KAKI[jenis]
    with aksi:
        st.download_button("Ekspor Excel", excel or b"", file_name=f"{nama}.xlsx", mime=MIME["xlsx"], key="fs-lap-xlsx",
                           disabled=excel is None, help=alasan_excel, on_click=_tandai, args=(f"diekspor_{jenis}",))
        st.download_button("Ekspor Word", (lambda: wa.buat_docx(halaman, judul, kaki)) if halaman else b"", file_name=f"{nama}.docx",
                           mime=MIME["docx"], key="fs-lap-docx", disabled=not halaman, on_click=_tandai, args=(f"diekspor_{jenis}",))
        st.download_button("Ekspor PDF", (lambda: la.buat_pdf(halaman, judul, kaki)) if halaman else b"", file_name=f"{nama}.pdf",
                           mime=MIME["pdf"], key="fs-lap-pdf", type="primary", disabled=not halaman,
                           on_click=_tandai, args=(f"diekspor_{jenis}",))

    with kanan, ui.kartu("lap-pratinjau"):
        st.html(f'<div class="ui-kartu-judul"><span class="h"><span class="t">Pratinjau A4</span> '
                f'{ui.badge(JENIS[jenis][1], "sim", kecil=True)}</span>'
                f'<span class="k">{len(halaman)} halaman · gulir ke bawah untuk membaca</span></div>')
        if halaman:
            st.html(la.html_pratinjau(halaman, judul))
        elif teknis and sim is None:
            fk.kosong("Laporan Teknis disusun dari hasil simulasi WaterTAP. Jalankan simulasi di langkah 3 · Teknologi & "
                      "Kapasitas, lalu kembali ke halaman ini.")
            st.page_link("halaman/rantai.py", label="Buka langkah 3 · Teknologi & Kapasitas", icon=":material/arrow_forward:")
        else:
            fk.kosong("Belum ada bagian yang dipilih.")
    with ui.kartu("lap-asal"):
        _jk("", "Asal data tiap bagian", kanan=JENIS[jenis][1])
        if teknis:
            fk.tabel(["Bagian laporan", "Diambil dari", "Status"],
                     [[nm, asal, "Perlu cek" if "Verifikasi" in nm else ("Siap" if sim else "Belum")] for nm, asal in ASAL_TEKNIS])
        else:
            fk.tabel(["Bagian laporan", "Diambil dari", "Status"],
                     [[nm, asal, "Perlu cek" if "Pasar" in nm and not d.get("pasar", {}).get("kebutuhan_nasional") else "Siap"]
                      for nm, asal in ASAL_FS])


# ================================================================ 9. ASUMSI
STATUS_AUDIT = [("Diterapkan", "Sudah diterapkan", "ok", "#13917A"), ("Usulan", "Usulan", "warn", "#E8892B"),
                ("Simulasi", "Simulasi", "sim", "#1FA2B5"), ("Catatan", "Catatan", "netral", "#A7B3BA")]


def _grup_audit(status: str) -> str:
    s = str(status)
    if s.startswith("Sudah"):
        return "Diterapkan"
    for g in ("Usulan", "Simulasi"):
        if s.startswith(g):
            return g
    return "Catatan"


def _ambil_jalur(d: dict, jalur: tuple):
    x = d
    for k in jalur:
        x = x[k]
    return x


def _field(kunci: str, label: str, sumber: str, *, jalur: tuple | None = None, tampil: str | None = None, satuan: str = "",
           ket: str = "", d: dict, d0: dict, **kw) -> None:
    """Satu isian asumsi bergaya mock-up: label + badge sumber (Excel/Default/Manual, atau Diubah), kotak isian dengan satuan, keterangan."""
    beda = jalur is not None and _ambil_jalur(d, jalur) != _ambil_jalur(d0, jalur)
    badge = ui.badge("Diubah", "warn", kecil=True) if beda else ui.badge(
        sumber, {"Excel": "ok", "Default": "netral", "Manual": "warn", "Turunan": "sim"}[sumber], kecil=True)
    with st.container(key=f"asf-{kunci}"):
        st.html(f'<div class="asf-h"><b>{ui.esc(label)}</b>{badge}</div>'
                + (f'<span class="asf-sat">{ui.esc(satuan)}</span>' if satuan else ""))
        if jalur is not None:
            ss.angka(label, jalur, kunci=f"as-{kunci}", label_visibility="collapsed", **kw)
        else:
            st.text_input(label, value=tampil or "", disabled=True, key=f"as-ro-{kunci}", label_visibility="collapsed")
        if ket:
            st.html(f'<div class="asf-k">{ui.esc(ket)}</div>')


def _grup(judul: str, isi: list[dict], d: dict, d0: dict, kolom: int = 4) -> None:
    ui.label_bagian(judul)
    for i in range(0, len(isi), kolom):
        cols = st.columns(kolom)
        for c, f in zip(cols, isi[i:i + kolom]):
            with c:
                _field(d=d, d0=d0, **f)


def asumsi() -> None:
    aksi = ss.kepala(9, "Asumsi", "Asumsi global yang dipakai semua langkah, sumbernya, dan hasil audit model Excel (31 butir). Perubahan pada "
                                  "halaman ini berlaku untuk Versi 1 dan Versi 2.")
    d = ss.data()
    d0 = fd.muat_data()
    with aksi:
        with st.popover("Muat skenario (.json)"):
            f = st.file_uploader("Muat skenario (.json)", type=["json"], key="fs-muat", label_visibility="collapsed")
            if f is not None and st.button("Terapkan skenario", icon=":material/upload:", key="fs-terapkan"):
                try:
                    baru = json.loads(f.getvalue().decode("utf-8"))
                    assert {"umum", "investasi", "produksi", "pil2"} <= set(baru)
                    ss.ganti_data(baru)
                    st.rerun()
                except Exception as e:  # noqa: BLE001
                    st.error(f"Berkas bukan skenario FS yang valid: {e}")
        st.download_button("Simpan skenario", json.dumps(d, ensure_ascii=False, indent=1, default=str), file_name="skenario FS.json",
                           mime="application/json", type="primary", key="fs-simpan-9")
    km = fh.koreksi_model()
    grup = {g: [x for x in km if _grup_audit(x["status"]) == g] for g, *_ in STATUS_AUDIT}
    gab = next((x for x in km if _grup_audit(x["status"]) == "Simulasi" and x.get("delta_npv") is not None), None)
    h = ss.hasil()
    L1 = h.versi(1)
    pw = d["pajak_wacc"]
    rumus = (1 - pw["porsi_utang"]) * (pw["rf"] + pw["beta"] * pw["mrp"]) + pw["porsi_utang"] * pw["kd"] * (1 - pw["pajak"])
    ui.baris_kpi([
        ui.kpi("Butir audit", str(len(km)), "", "sheet Koreksi Model"),
        ui.kpi("Sudah diterapkan", str(len(grup["Diterapkan"])), "", "di model saat ini"),
        ui.kpi("Usulan belum diterapkan", str(len(grup["Usulan"])), "", "perlu keputusan"),
        ui.kpi("Dampak gabungan usulan", ("−" if gab and gab["delta_npv"] < 0 else "+") + n(abs(gab["delta_npv"])) if gab else "–", "Rp juta",
               f"NPV Versi 1 → {n(gab['npv_setelah'])}" if gab else ""),
        ui.kpi("Selisih WACC", n((pw["wacc_ketik"] - rumus) * 100, 2), "pp", f"diketik {pct(pw['wacc_ketik'], 2).replace(' ', '')} vs rumus "
                                                                              f"{pct(rumus, 2).replace(' ', '')}"),
    ])
    pr = d["produksi"]
    jam = pr["jam_per_hari"] * pr["hari_operasi"] + pr["tambahan_jam"]
    with ui.kartu("as-global"):
        k1, k2 = st.columns([2, 1], vertical_alignment="center")
        with k1:
            _jk("INPUT", "Asumsi global")
        with k2:
            st.html('<div class="fk-chips" style="justify-content:flex-end">' + ui.badge("Excel", "ok", kecil=True)
                    + ui.badge("Default", "netral", kecil=True) + ui.badge("Manual", "warn", kecil=True) + "</div>")
        _grup("Umum", [
            dict(kunci="umur", label="Horizon proyek", sumber="Excel", jalur=("umum", "umur"), bulat=True, satuan="tahun", minimum=1, maksimum=25,
                 ket=f"Th0 + Th1–{d['umum']['umur']}"),
            dict(kunci="kurs", label="Kurs USD", sumber="Excel", jalur=("investasi", "kurs"), satuan="Rp/USD", minimum=1.0, format="%g",
                 ket="sama untuk CAPEX dan gas"),
            dict(kunci="kurs-rmb", label="Kurs RMB", sumber="Excel", jalur=("investasi", "kurs_rmb"), satuan="Rp/RMB", minimum=1.0, format="%g",
                 ket="tabel EPC referensi"),
            dict(kunci="pajak", label="Tarif pajak", sumber="Excel", jalur=("pajak_wacc", "pajak"), persen=True, satuan="%", minimum=0.0,
                 maksimum=100.0, ket="diketik di model (#19)"),
            dict(kunci="susut", label="Masa penyusutan", sumber="Excel", jalur=("pajak_wacc", "umur_depresiasi"), bulat=True, satuan="tahun",
                 minimum=1, maksimum=50, ket="amortisasi pra-proyek diatur di langkah 6"),
        ], d, d0)
        _grup("Operasi & kapasitas", [
            dict(kunci="kap-garam", label="Kapasitas garam", sumber="Turunan", tampil=n(pr["laju_salt"] * jam), satuan="t/th",
                 ket=f"laju {n(pr['laju_salt'], 1)} t/jam × {n(jam)} jam"),
            dict(kunci="kap-air", label="Kapasitas air tawar", sumber="Turunan", tampil=n(pr["laju_air"] * jam), satuan="m³/th",
                 ket=f"laju {n(pr['laju_air'])} m³/jam × {n(jam)} jam"),
            dict(kunci="hari-op", label="Hari operasi", sumber="Excel", jalur=("produksi", "hari_operasi"), satuan="hari", minimum=1.0,
                 ket="hasil hitung 334,6 (#22)"),
            dict(kunci="jam", label="Jam efektif operasi", sumber="Turunan", tampil=n(jam), satuan="jam/th",
                 ket=f"{n(pr['jam_per_hari'])} × {n(pr['hari_operasi'])} + {n(pr['tambahan_jam'])} (#23)"),
            dict(kunci="listrik", label="Tarif listrik", sumber="Excel", tampil=n(d["bahan"][3]["harga"] * 1e6), satuan="Rp/kWh",
                 ket="Versi 1; diubah di tabel bahan OPEX"),
        ], d, d0)
        _grup("Harga jual", [
            dict(kunci="harga-garam", label="Harga garam basis", sumber="Excel", tampil=n(pr["harga_salt"] * 1000, 1), satuan="Rp/kg",
                 ket="rata-rata tertimbang Produk (langkah 1)"),
            dict(kunci="harga-air", label="Harga air (Excel)", sumber="Excel", tampil=n(pr["harga_air"] * 1e6), satuan="Rp/m³",
                 ket="diatur di langkah 1 · Pasar"),
            dict(kunci="esk-garam", label="Eskalasi harga garam", sumber="Manual", jalur=("produksi", "eskalasi_salt"), persen=True,
                 satuan="%/th", ket="isi sesuai kebijakan harga"),
            dict(kunci="esk-air", label="Eskalasi harga air", sumber="Manual", jalur=("produksi", "eskalasi_air"), persen=True,
                 satuan="%/th", ket="isi sesuai kontrak offtake"),
        ], d, d0, kolom=4)
        _grup("Biaya modal & teknologi", [
            dict(kunci="wacc", label="WACC", sumber="Excel", jalur=("pajak_wacc", "wacc_ketik"), persen=True, satuan="%", minimum=0.0,
                 ket=f"diketik; rumus {pct(rumus, 2).replace(' ', '')} (#13)"),
            dict(kunci="eks-sipil", label="Eksponen skala sipil", sumber="Default", jalur=("pil2", "eksponen_sipil"), satuan="",
                 ket="Versi 2 · six-tenths"),
            dict(kunci="eks-tk", label="Eksponen skala tenaga kerja", sumber="Default", jalur=("pil2", "eksponen_tk"), satuan="",
                 ket="uji kapasitas"),
        ], d, d0)
        _grup("Biaya lain", [
            dict(kunci="asuransi", label="Asuransi", sumber="Excel", jalur=("biaya_lain", "asuransi_pct"), persen=True, satuan="% CAPEX"),
            dict(kunci="pemasaran", label="Pemasaran & distribusi", sumber="Excel", jalur=("biaya_lain", "pemasaran_pct"), persen=True,
                 satuan="% penjualan"),
            dict(kunci="admin", label="Administrasi", sumber="Excel", jalur=("biaya_lain", "admin_pct"), persen=True, satuan="× gaji"),
        ], d, d0)
    with ui.kartu("as-faktor"):
        _jk("", "Faktor sensitivitas", kanan="1,00 = kondisi dasar · dipakai langkah 7")
        c = st.columns(6)
        for i, (k, nama) in enumerate(fh.FAKTOR_SENS):
            with c[i]:
                ss.angka(nama, ("umum", k), minimum=0.0, maksimum=3.0, langkah=0.05, format="%.2f")
    a, c = st.columns([1, 1.25])
    with a, ui.kartu("as-audit"):
        _jk("", "Audit model Excel", kanan="sheet Koreksi Model")
        fk.donut([(lab, len(grup[g]), w) for g, lab, _, w in STATUS_AUDIT], str(len(km)), "butir",
                 nilai=lambda x: str(int(x)), tanpa_persen=True)
        st.caption(f"Dasar perbandingan: model saat ini NPV {n(L1.npv)} Rp juta, IRR {pct(L1.irr, 2).replace(' ', '')} (Versi 1).")
    with c, ui.kartu("as-dampak"):
        dampak = [x for x in km if x.get("delta_npv") is not None and _grup_audit(x["status"]) in ("Usulan", "Simulasi")]
        _jk("", "Dampak usulan koreksi terhadap NPV", kanan="Δ NPV, Rp juta (Versi 1)")
        fk.batang([(f"#{x['no']} {x['kategori']}", x["delta_npv"], ("−" if x["delta_npv"] < 0 else "+") + n(abs(x["delta_npv"])),
                    "#E0564A" if x["delta_npv"] < 0 else "#0B6E7F") for x in dampak])
        if gab:
            st.caption(f"Bila usulan #7–11 diterapkan bersama, NPV menjadi {n(gab['npv_setelah'])} dan IRR "
                       f"{pct(gab['irr_setelah'], 2).replace(' ', '')}; pajak dari EBIT (#7) menyumbang hampir seluruh dampaknya.")
    with ui.kartu("as-temuan"):
        lab = {"Semua": f"Semua ({len(km)})", **{g: f"{g} ({len(grup[g])})" for g in ("Diterapkan", "Usulan", "Catatan", "Simulasi")}}
        k1, k2 = st.columns([3, 1], vertical_alignment="center")
        with k1:
            _jk("", "Daftar temuan audit")
        with st.container(key="segmen-audit"):
            pilih = st.radio("Status", list(lab), format_func=lab.get, horizontal=True, key="fs-audit-status", label_visibility="collapsed")
        rows = [x for x in km if pilih == "Semua" or _grup_audit(x["status"]) == pilih]
        with k2:
            st.html(f'<div class="ui-ket" style="text-align:right">{len(rows)} butir ditampilkan</div>')
        gaya = {g: (lab_, s) for g, lab_, s, _ in STATUS_AUDIT}

        def dnpv(x):
            v = x.get("delta_npv")
            if v is None:
                return '<span class="nol">—</span>'
            return f'<span class="{"neg" if v < 0 else "pos"}">{"−" if v < 0 else "+"}{n(abs(v))}</span>'

        tr = "".join(f'<tr><td>{x["no"]}</td><td><b>{ui.esc(x["kategori"])}</b></td><td class="lk" title="{ui.esc(x["sel"])}">{ui.esc(str(x["sel"]).split("; ")[0].split(" vs ")[0])}</td>'
                     f'<td>{ui.esc(str(x["masalah"]).split(" → ")[0].split("; ")[0])}</td>'
                     f'<td><span class="fk-pil {gaya[_grup_audit(x["status"])][1]}">{gaya[_grup_audit(x["status"])][0]}</span></td>'
                     f'<td class="n">{dnpv(x)}</td></tr>' for x in rows)
        st.html(f'<table class="fk-tab fk-audit"><thead><tr><th>No.</th><th>Kategori</th><th>Lokasi</th><th>Masalah</th><th>Status</th>'
                f'<th class="n">Δ NPV</th></tr></thead><tbody>{tr}</tbody></table>')
        with st.expander("Rincian koreksi / usulan per butir"):
            st.dataframe(pd.DataFrame([{"No": x["no"], "Kategori": x["kategori"], "Masalah": x["masalah"], "Koreksi / usulan": x["koreksi"],
                                        "Status": x["status"], "Lokasi Panduan": x["lokasi"]} for x in rows]), hide_index=True, width="stretch")
