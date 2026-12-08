"""Langkah 3 · Teknologi & Kapasitas — simulasi rantai proses air laut -> tahap 1 -> ... -> tahap n -> NaCl.

Susunan tahap diatur pengguna (tambah, hapus, geser, ganti model). Satu posisi boleh berisi lebih
dari satu model untuk dibandingkan -> beberapa skenario, lalu satu skenario dipilih untuk detail,
laporan PDF, dan Excel. Tampilan mengikuti design system di core/ui.py.
"""
from __future__ import annotations

import zlib
from dataclasses import replace

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from core import flowsheet_ui as fu
from core import rantai as rn
from core import sesi_fs as sfs
from core import sesi_rantai as sr
from core import ui
from core.ekonomi import ParameterEkonomi, hitung_plant
from core.form_input import form_input, form_opsi
from core.preset import Skenario, dari_json, daftar_preset, ke_json, muat_preset
from core.sweep import label_skenario
from core.tampilan import format_angka, kunci_solver, status_solver
from core.terjemahan import t

ION_LABEL = {"Na_+": "Na⁺", "K_+": "K⁺", "Ca_2+": "Ca²⁺", "Mg_2+": "Mg²⁺",
             "SO4_2-": "SO₄²⁻", "HCO3_-": "HCO₃⁻", "Cl_-": "Cl⁻"}
OPSI_OTOMATIS = {"FeedNaClConcentration", "FeedFlowRate"}
ID_PILIH = [m.id for k, _ in rn.KELOMPOK for m in rn.model_untuk_kelompok(k)]
ID_TAMBAH = [x for x in ID_PILIH if not rn.lewati(x)]
TERUSKAN = {"produk": "air terolah / permeat", "konsentrat": "konsentrat / brine"}


def rp(x: float) -> str:
    if x is None:
        return "–"
    for batas, akhiran in ((1e12, "T"), (1e9, "M"), (1e6, "jt")):
        if abs(x) >= batas:
            return f"Rp {format_angka(x / batas, 2)} {akhiran}"
    return f"Rp {format_angka(x, 0)}"


def rp_tile(x: float) -> tuple[str, str]:
    """(angka, satuan) untuk KPI tile, mis. ('1,23', 'juta Rp/t')."""
    for batas, akhiran in ((1e9, "miliar Rp"), (1e6, "juta Rp"), (1e3, "ribu Rp")):
        if abs(x) >= batas:
            return format_angka(x / batas, 2), akhiran
    return format_angka(x, 0), "Rp"


def label_model(mid: str) -> str:
    m = rn.MODEL[mid]
    return f"{rn.NAMA_KELOMPOK[m.kelompok]} · {m.nama}"


def judul_slot(i: int, slot: dict) -> str:
    m = rn.MODEL[slot["pilihan"][0]]
    tambahan = f" (+{len(slot['pilihan']) - 1})" if len(slot["pilihan"]) > 1 else ""
    return f"{i + 1} · {m.singkat if not rn.lewati(m.id) else 'Lewati'}{tambahan}"


s = sr.keadaan()
sk: Skenario = s["skenario"]
k = sk.konfig
v = s["versi"]
kombinasi = sr.daftar_kombinasi(s)
terlalu_banyak = len(kombinasi) > sr.BATAS_SKENARIO
kosong = not s["tahap"]

# ------------------------------------------------------------------ header
aksi = ui.kepala(
    "Simulasi Teknologi & Kapasitas",
    "Pilih teknologi tiap tahap, atur parameter, jalankan model WaterTAP, lalu tinjau hasil teknis, biaya, dan "
    "gambar proses. Umpan tiap tahap diisi otomatis dari tahap sebelumnya.",
    jejak=f"Proyek / Desalinasi air laut → NaCl {format_angka(sk.target_nacl_t_thn, 0)} ton per tahun / Langkah 3 dari 9",
    aksi=True,
)
if not status_solver().tersedia:
    st.error("Solver IPOPT belum tersedia. Buka **Panduan & status sistem** untuk melihat log.")
    st.stop()

# ------------------------------------------------------------------ skenario FS (wajib sebelum simulasi)
fs = sfs.keadaan()
with ui.kartu("skenario-fs"):
    ui.judul_kartu("Skenario FS", f"aktif: {fs['aktif']}" if fs["aktif"] else "belum ada skenario",
                   "Beri nama skenario sebelum menjalankan simulasi. Setiap skenario menyimpan konfigurasi rantai, hasil "
                   "simulasi (BOM untuk Versi 2), dan input FS langkah 2 & 4–6, sehingga dapat dibuka kembali dan "
                   "dibandingkan di langkah 7. Skenario baru menyalin konfigurasi skenario aktif.")
    c1, c2, c3, c4, c5 = st.columns([1.5, 0.9, 1.5, 0.6, 0.6], vertical_alignment="bottom")
    usul = f"Skenario {len(fs['skenario']) + 1}"
    nama_baru = c1.text_input("Nama skenario baru", key="fs_nama_baru", placeholder=usul)
    if c2.button("Buat skenario", icon=":material/add:", width="stretch", key="fs_buat",
                 type="secondary" if fs["skenario"] else "primary"):
        try:
            sfs.buat_skenario(nama_baru or usul)
        except ValueError as exc:
            st.error(str(exc))
        else:
            st.rerun()
    if fs["skenario"]:
        daftar = list(fs["skenario"])
        pilih = c3.selectbox("Skenario tersimpan", daftar, index=daftar.index(fs["aktif"]) if fs["aktif"] in daftar else 0,
                             key="fs_pilih_skenario",
                             format_func=lambda n: f"{n} · {fs['skenario'][n]['dibuat']}")
        if c4.button("Buka", key="fs_buka", width="stretch", disabled=pilih == fs["aktif"]):
            sfs.buka_skenario(pilih)
            st.rerun()
        if c5.button("Hapus", key="fs_hapus", width="stretch", help="Hapus skenario terpilih dari sesi"):
            sfs.hapus_skenario(pilih)
            st.rerun()
    else:
        c3.html(ui.badge("Simulasi terkunci sampai skenario dibuat", "warn"))

with aksi:
    a1, a2 = st.columns([1, 1.3])
    with a1.popover("Preset & file", icon=":material/folder_open:", width="stretch"):
        nama_preset = st.selectbox("Preset skenario", list(daftar_preset()), key=f"preset_{v}")
        if st.button("Muat preset", icon=":material/restart_alt:", width="stretch"):
            st.session_state["rantai"] = sr.dari_skenario(muat_preset(nama_preset))
            st.rerun()
        berkas = st.file_uploader("Konfigurasi rantai (.json)", type=["json"], key=f"unggah_{v}")
        if berkas is not None and st.button("Terapkan file", width="stretch"):
            try:
                st.session_state["rantai"] = sr.dari_skenario(dari_json(berkas.getvalue().decode("utf-8")))
                st.rerun()
            except (ValueError, KeyError, TypeError) as exc:
                st.error(f"File tidak valid: {exc}")
        if sk.deskripsi:
            st.caption(sk.deskripsi)
    jalan = a2.button("Jalankan simulasi" if len(kombinasi) == 1 else f"Jalankan {len(kombinasi)} skenario",
                      type="primary", icon=":material/play_arrow:", disabled=terlalu_banyak or kosong or not fs["skenario"],
                      width="stretch",
                      help=("Buat skenario FS terlebih dahulu. " if not fs["skenario"] else "") + f"{len(s['tahap'])} tahap, {len(kombinasi)} skenario. Run pertama ±3–5 menit; run berikutnya "
                           "lebih cepat (warm start).")

area_run = st.container()
area_strip = st.container()
if terlalu_banyak:
    area_run.error(f"{len(kombinasi)} kombinasi melebihi batas {sr.BATAS_SKENARIO}. Kurangi pilihan model pembanding.")


# ------------------------------------------------- callback susunan tahap
def _ubah_utama(slot: dict, kunci: str) -> None:
    baru = st.session_state[kunci]
    slot["pilihan"] = [baru] + [x for x in slot["pilihan"][1:] if x != baru]
    sr.pastikan_input(slot, baru)


def _ubah_alternatif(slot: dict, kunci: str) -> None:
    alt = [x for x in st.session_state[kunci] if x != slot["pilihan"][0]]
    slot["pilihan"] = [slot["pilihan"][0]] + alt
    for x in alt:
        sr.pastikan_input(slot, x)


def _geser(i: int, arah: int) -> None:
    t_ = s["tahap"]
    t_[i], t_[i + arah] = t_[i + arah], t_[i]


def _hapus(i: int) -> None:
    s["tahap"].pop(i)


def _tambah(kunci_model: str, kunci_posisi: str) -> None:
    posisi = int(st.session_state[kunci_posisi])
    baru = sr.slot_baru(s, st.session_state[kunci_model])
    s["tahap"].insert(posisi - 1, baru)
    s["tahap_aktif"] = baru["uid"]


TAB = st.tabs(["Umpan & target", "Susunan & parameter", "Ekonomi & lingkungan", "Hasil", "Flowchart",
               "BOM (Estimasi CAPEX dan OPEX Resmi)", "Laporan & ekspor"])
TAB_UMPAN, TAB_SUSUN, TAB_EKONOMI, TAB_HASIL, TAB_FLOWCHART, TAB_BOM, TAB_LAPORAN = TAB

# ------------------------------------------------------------------ tab umpan & target
with TAB_UMPAN:
    kiri, kanan = st.columns([2, 1], gap="medium")
    with kiri, ui.kartu("umpan"):
        ui.judul_kartu("Komposisi air laut", "mg/L", "Ion utama air laut untuk model NF multi-ion dan neraca garam.")
        kol = st.columns(4)
        for i, ion in enumerate(rn.ION_NF):
            k.ion_mg_L[ion] = kol[i % 4].number_input(ION_LABEL[ion], min_value=0.0, value=float(k.ion_mg_L.get(ion, 0.0)),
                                                      step=1.0, key=f"ion_{ion}_{v}")
        k.tss_mg_L = kol[len(rn.ION_NF) % 4].number_input(
            "TSS (mg/L)", min_value=0.0, max_value=5000.0, value=float(k.tss_mg_L), step=1.0, key=f"tss_{v}",
            help="Padatan tersuspensi. Disisihkan oleh unit pretreatment (clarifier, UF, cartridge); tahap membran memberi "
                 "peringatan bila TSS umpannya > 1 mg/L.")
        total = sum(k.ion_mg_L.values())
        cl_seimbang = rn.cl_neraca_muatan(k.ion_mg_L)

        def _seimbangkan():
            k.ion_mg_L["Cl_-"] = round(cl_seimbang, 1)
            s["versi"] += 1

        c1, c2 = st.columns([1.5, 1], vertical_alignment="center")
        c1.caption(
            f"TDS dari ion: **{format_angka(total, 0)} mg/L**"
            + (f" · TDS terukur: {format_angka(sk.tds_terukur_mg_L, 0)} mg/L (model hanya memakai ion di atas)"
               if sk.tds_terukur_mg_L else "")
            + f" · Cl⁻ dari neraca muatan: {format_angka(cl_seimbang, 0)} mg/L"
        )
        c2.button("Hitung Cl⁻ dari neraca muatan", on_click=_seimbangkan, width="stretch")
    with kanan, ui.kartu("target"):
        ui.judul_kartu("Target & kapasitas", ket="Jumlah train dihitung otomatis agar produksi NaCl tepat sama dengan "
                                                 "target; setiap tahap = modul identik yang dipasang paralel.")
        sk.target_nacl_t_thn = st.number_input("Target produksi NaCl (ton/tahun)", min_value=1.0,
                                               value=float(sk.target_nacl_t_thn), step=10_000.0, key=f"target_{v}")
        k.debit_basis_m3_jam = st.number_input("Kapasitas satu train (m³/jam air laut)", min_value=10.0,
                                               value=float(k.debit_basis_m3_jam), step=50.0, key=f"train_{v}")

# ------------------------------------------------------------------ tab susunan & parameter
sudah_tampil: set[str] = set()   # parameter rantai global hanya dirender sekali per run


def _param_global(nama: str, i: int) -> bool:
    """True bila blok parameter global `nama` belum dirender pada run ini."""
    if nama in sudah_tampil:
        st.caption(f"Parameter {nama} berlaku untuk semua tahap sejenis dan diatur di atas.")
        return False
    sudah_tampil.add(nama)
    return True


def _form_model(slot: dict, mid: str, i: int) -> None:
    m = rn.MODEL[mid]
    uid = slot["uid"]
    st.caption(m.keterangan)
    if rn.lewati(mid):
        return
    if mid == "MVC" and _param_global("MVC", i):
        k.param = replace(k.param, target_brine_mvc=st.number_input(
            "Target salinitas brine keluar MVC (fraksi massa TDS)", 0.05, 0.30,
            float(k.param.target_brine_mvc), 0.01, key=f"brine_{v}",
            help="Recovery MVC dihitung otomatis dari salinitas umpan dan target ini. NaCl jenuh ≈ 0,264."))
    if m.kelompok == "kristal" and _param_global("kristalisasi", i):
        ui.label_bagian("Parameter kristalisasi (berlaku untuk semua model kristalisasi)")
        c = st.columns(2)
        k.param = replace(
            k.param,
            yield_nacl=c[0].number_input("Yield NaCl (fraksi NaCl tersedia yang mengkristal)", 0.1, 0.99,
                                         float(k.param.yield_nacl), 0.05, key=f"yield_{v}"),
            cairan_terbawa=c[1].number_input("Cairan induk terbawa (fraksi massa kristal) — untuk kemurnian", 0.0, 0.5,
                                             float(k.param.cairan_terbawa), 0.01, key=f"terbawa_{v}"),
        )
    if mid == "KRISTAL_SEDERHANA" and _param_global("kristalisasi sederhana", i):
        st.warning("Model sederhana berbasis ASUMSI (pembanding cepat).", icon=":material/info:")
        c = st.columns(3)
        k.param = replace(
            k.param,
            energi_kristal_kwh_t=c[0].number_input("Energi (kWh/t NaCl)", 0.0, 2000.0,
                                                   float(k.param.energi_kristal_kwh_t), 10.0, key=f"ekr_{v}"),
            capex_kristal_usd_per_t_thn=c[1].number_input("CAPEX (USD per t/tahun)", 0.0, 5000.0,
                                                          float(k.param.capex_kristal_usd_per_t_thn), 10.0, key=f"ckr_{v}"),
            fraksi_bittern=c[2].number_input("TDS bittern (fraksi)", 0.27, 0.45, float(k.param.fraksi_bittern), 0.01, key=f"bit_{v}"),
        )
    if mid == "TAMBAK_SURYA" and _param_global("tambak surya", i):
        st.warning("Model sederhana buatan sendiri, **bukan WaterTAP**. Semua parameter ASUMSI — ganti dengan data "
                   "iklim dan biaya lokasi.", icon=":material/info:")
        c = st.columns(5)
        k.param = replace(
            k.param,
            evaporasi_bersih_m_thn=c[0].number_input("Evaporasi bersih (m/tahun)", 0.05, 5.0,
                                                     float(k.param.evaporasi_bersih_m_thn), 0.05, key=f"evap_{v}",
                                                     help="Evaporasi tahunan dikurangi curah hujan."),
            efisiensi_tambak=c[1].number_input("Efisiensi tambak", 0.1, 1.0, float(k.param.efisiensi_tambak), 0.05, key=f"eft_{v}"),
            capex_tambak_usd_m2=c[2].number_input("Biaya tambak (USD/m²)", 0.0, 200.0,
                                                  float(k.param.capex_tambak_usd_m2), 1.0, key=f"ctb_{v}"),
            energi_tambak_kwh_m3=c[3].number_input("Energi pompa (kWh/m³ brine)", 0.0, 10.0,
                                                   float(k.param.energi_tambak_kwh_m3), 0.1, key=f"etb_{v}"),
            fraksi_bittern=c[4].number_input("TDS bittern (fraksi)", 0.27, 0.45, float(k.param.fraksi_bittern), 0.01, key=f"bit2_{v}"),
        )
    if not m.katalog:
        return
    kat = sr.katalog(m.katalog)
    if not kat or kat.get("status") != "ok":
        st.error(f"Katalog {m.katalog} belum tersedia.")
        return
    masukan = sr.pastikan_input(slot, mid)
    opsi = {n: o for n, o in kat.get("build_options", {}).items() if n not in OPSI_OTOMATIS and n != "ERD_type"}
    if opsi:
        ui.label_bagian("Opsi konfigurasi")
        pilih = slot["opsi"].setdefault(mid, {})
        pilih.update(form_opsi(m.fid, opsi, pilih, kunci=lambda nama: f"op_{mid}_{nama}_{uid}_{v}"))
        if mid == "LSRRO":
            st.caption("🔒 Konsentrasi dan debit umpan LSRRO diisi otomatis dari brine tahap sebelumnya.")
    ui.label_bagian("Parameter model")
    mode = st.segmented_control("Tampilan input", ["Ringkas", "Lengkap"], default="Ringkas", key=f"mode_{mid}_{uid}_{v}")
    form_input(f"rt_{mid}_{uid}", m.katalog, kat["exports"], masukan, v, set(m.terkunci), mode or "Ringkas")


with TAB_SUSUN:
    with ui.kartu("susunan"):
        ui.judul_kartu("Susunan tahap", f"{len(s['tahap'])} tahap · {len(kombinasi)} skenario",
                       "Urutan dari air laut (atas) sampai produk (bawah). Pretreatment & NF meneruskan air terolah/"
                       "permeat; RO, LSRRO, OARO, ED, MD, MVC, kristalisator meneruskan konsentrat/brine. Kolom "
                       "Bandingkan dengan membuat skenario tambahan untuk posisi itu.")
        n_tahap = len(s["tahap"])
        for i, slot in enumerate(s["tahap"]):
            uid = slot["uid"]
            tampil = "visible" if i == 0 else "collapsed"
            c = st.columns([0.35, 3.6, 3.0, 0.5, 0.5, 0.5], vertical_alignment="bottom")
            c[0].markdown(f"**{i + 1}**")
            ku = f"slot_{uid}_{v}"
            c[1].selectbox("Model", ID_PILIH, index=ID_PILIH.index(slot["pilihan"][0]), key=ku, format_func=label_model,
                           on_change=_ubah_utama, args=(slot, ku), label_visibility=tampil)
            ka = f"alt_{uid}_{v}"
            c[2].multiselect("Bandingkan dengan (opsional)", ID_PILIH, default=slot["pilihan"][1:], key=ka,
                             format_func=label_model, on_change=_ubah_alternatif, args=(slot, ka), placeholder="—",
                             label_visibility=tampil)
            c[3].button("↑", key=f"naik_{uid}_{v}", on_click=_geser, args=(i, -1), disabled=i == 0, help="Geser ke atas")
            c[4].button("↓", key=f"turun_{uid}_{v}", on_click=_geser, args=(i, 1), disabled=i == n_tahap - 1,
                        help="Geser ke bawah")
            c[5].button("✕", key=f"hapus_{uid}_{v}", on_click=_hapus, args=(i,), disabled=n_tahap == 1, help="Hapus tahap")

        c = st.columns([3.6, 1.2, 1.4], vertical_alignment="bottom")
        km, kp = f"tambah_model_{v}", f"tambah_posisi_{v}_{n_tahap}"
        c[0].selectbox("Tambah tahap", ID_TAMBAH, key=km, format_func=label_model)
        c[1].number_input("di posisi", 1, n_tahap + 1, n_tahap + 1, key=kp)
        c[2].button("Tambah tahap", icon=":material/add:", on_click=_tambah, args=(km, kp),
                    disabled=n_tahap >= sr.BATAS_TAHAP, width="stretch")

        utama = sr.model_utama(s)
        st.markdown("**Diagram alir (model utama):** Air laut → " + " → ".join(
            f"{i + 1}. {rn.MODEL[mid].singkat}" for i, mid in enumerate(utama) if not rn.lewati(mid)) + " → NaCl")
        for tingkat, pesan in rn.periksa_urutan(utama):
            {"error": st.error, "warning": st.warning, "info": st.info}[tingkat](pesan)

    if s["tahap"]:
        with ui.kartu("parameter"):
            uids = [sl["uid"] for sl in s["tahap"]]
            aktif_uid = s.get("tahap_aktif") if s.get("tahap_aktif") in uids else uids[0]
            ui.judul_kartu("Parameter tahap", "pilih tahap yang ingin diatur")
            pilih_uid = st.radio(
                "Tahap", uids, index=uids.index(aktif_uid), horizontal=True, label_visibility="collapsed",
                format_func=lambda u: judul_slot(uids.index(u), s["tahap"][uids.index(u)]),
                key=f"segmen-tahap-{v}-{zlib.crc32('|'.join(map(str, uids)).encode())}")
            s["tahap_aktif"] = pilih_uid
            i_aktif = uids.index(pilih_uid)
            slot = s["tahap"][i_aktif]
            mid0 = slot["pilihan"][0]
            st.html(f'<div class="ui-kartu-judul" style="margin-top:6px"><span class="h">Tahap {i_aktif + 1} · '
                    f'{ui.esc(rn.MODEL[mid0].nama)}</span>'
                    + (ui.badge("diteruskan: " + TERUSKAN[rn.MODEL[mid0].teruskan], "sim", kecil=True)
                       if not rn.lewati(mid0) else "") + "</div>")
            if len(slot["pilihan"]) == 1:
                _form_model(slot, mid0, i_aktif)
            else:
                for sub, mid in zip(st.tabs([rn.MODEL[x].nama for x in slot["pilihan"]]), slot["pilihan"]):
                    with sub:
                        _form_model(slot, mid, i_aktif)

# ------------------------------------------------------------------ tab ekonomi
with TAB_EKONOMI, ui.kartu("ekonomi"):
    e = sk.ekonomi
    st.html('<div class="ui-kartu-judul"><span class="h">Parameter ekonomi & lingkungan</span>'
            + ui.badge("ASUMSI — ganti dengan data terbaru", "warn", kecil=True) + "</div>"
            '<div class="ui-ket">Hasil ekonomi dihitung ulang seketika tanpa menjalankan WaterTAP lagi.</div>')
    c = st.columns(4)
    sk.ekonomi = ParameterEkonomi(
        kurs_rp_per_usd=c[0].number_input("Kurs (Rp/USD)", 1.0, value=float(e.kurs_rp_per_usd), step=100.0, key=f"kurs_{v}"),
        tarif_listrik_rp_kwh=c[1].number_input("Tarif listrik (Rp/kWh)", 0.0, value=float(e.tarif_listrik_rp_kwh), step=10.0, key=f"tarif_{v}"),
        harga_garam_rp_t=c[2].number_input("Harga garam (Rp/ton)", 0.0, value=float(e.harga_garam_rp_t), step=50_000.0, key=f"hg_{v}"),
        harga_air_rp_m3=c[3].number_input("Harga air tawar (Rp/m³)", 0.0, value=float(e.harga_air_rp_m3), step=500.0, key=f"ha_{v}"),
        faktor_emisi_kg_kwh=c[0].number_input("Faktor emisi listrik (kg CO₂/kWh)", 0.0, value=float(e.faktor_emisi_kg_kwh), step=0.01, key=f"fe_{v}"),
        suku_bunga=c[1].number_input("Suku bunga / diskonto (fraksi)", 0.0, 0.5, float(e.suku_bunga), 0.01, key=f"sb_{v}"),
        umur_tahun=int(c[2].number_input("Umur plant (tahun)", 1, 50, int(e.umur_tahun), key=f"umur_{v}")),
        jam_operasi=c[3].number_input("Jam operasi (jam/tahun)", 1.0, 8760.0, float(e.jam_operasi), 100.0, key=f"jam_{v}"),
        faktor_emisi_panas_kg_kwh=c[0].number_input("Faktor emisi panas (kg CO₂/kWh termal)", 0.0,
                                                    value=float(e.faktor_emisi_panas_kg_kwh), step=0.01, key=f"fep_{v}",
                                                    help="Untuk uap kristalisator. Contoh: boiler gas alam ±0,2–0,25."),
    )

# ---------------------------------------------------------- jalankan
if jalan:
    hasil_semua = []
    with area_run, st.status("Menjalankan rantai WaterTAP…", expanded=True) as status:
        bar = st.progress(0.0)
        with kunci_solver():
            for n, model in enumerate(kombinasi):
                label = label_skenario(model)

                def kemajuan(teks, f, n=n, label=label):
                    bar.progress(min(1.0, (n + f) / len(kombinasi)), text=f"[{n + 1}/{len(kombinasi)}] {label} · {teks}")

                r = rn.jalankan_rantai(sr.konfigurasi_run(s, model), kemajuan, jalankan=s["pelari"])
                hasil_semua.append((label, model, r))
        berhasil = sum(1 for _, _, r in hasil_semua if r.sukses)
        status.update(label=f"{berhasil}/{len(hasil_semua)} skenario berhasil",
                      state="complete" if berhasil else "error")
    s["hasil"], s["tanda_hasil"] = hasil_semua, sr.tanda(s)
    ringkas = [(i, hitung_plant(r, sk.target_nacl_t_thn, k.debit_basis_m3_jam, sk.ekonomi).biaya_bersih_per_t_rp)
               for i, (_, _, r) in enumerate(hasil_semua) if r.sukses and rn.kristal_kg_jam(r) > 0]
    s["terpilih"] = s["terpilih_awal"] = min(ringkas, key=lambda x: x[1])[0] if ringkas else 0
    s["run_ke"] = s.get("run_ke", 0) + 1
    st.rerun()                    # segarkan status langkah di sidebar & strip KPI


def kosong_hasil(teks: str, kunci: str) -> None:
    with ui.kartu(f"kosong-{kunci}"):
        st.html(f'<div class="ui-kosong" style="min-height:260px">{ui.badge("Belum dijalankan", "netral")}'
                f'<div>{ui.esc(teks)}</div></div>')


berubah = bool(s.get("hasil")) and s.get("tanda_hasil") != sr.tanda(s)


# ------------------------------------------------------------------- hasil
def tampil_hasil():
    """Isi tab Hasil; kembalikan (label, model, r, p) skenario terpilih atau None."""
    daftar = s["hasil"]
    if len(daftar) > 1:
        with ui.kartu("banding"):
            ui.judul_kartu("Perbandingan skenario", "★ = biaya bersih terendah")
            baris = []
            for label, _, r in daftar:
                b = {"Skenario": label, "Status": "Berhasil" if r.sukses else f"Gagal: {r.pesan[:60]}"}
                if r.sukses:
                    try:
                        p = hitung_plant(r, sk.target_nacl_t_thn, k.debit_basis_m3_jam, sk.ekonomi)
                        b.update({"Biaya bersih (Rp/t)": p.biaya_bersih_per_t_rp, "Biaya (Rp/t)": p.biaya_per_t_rp,
                                  "Energi (kWh/t)": p.energi_kwh_per_t, "CAPEX (Rp miliar)": p.capex_rp / 1e9,
                                  "Air laut (m³/jam)": p.debit_air_laut_m3_jam, "Air tawar (m³/hari)": p.air_tawar_m3_thn / 365,
                                  "CO₂ (t/thn)": p.co2_t_thn, "Payback (thn)": p.payback_thn,
                                  "Panas (kWh_th/t)": p.energi_panas_kwh_per_t, "Kemurnian (%)": p.kemurnian_persen})
                    except ValueError:
                        pass
                baris.append(b)
            df = pd.DataFrame(baris)
            st.dataframe(df.style.format(precision=1, thousands=".", decimal=",", na_rep="–")
                         .highlight_min(subset=[c for c in ("Biaya bersih (Rp/t)", "Energi (kWh/t)") if c in df],
                                        color=ui.T["ok_bg"]), hide_index=True, width="stretch")
            if "Biaya bersih (Rp/t)" in df:
                g1, g2 = st.columns(2)
                g1.plotly_chart(ui.grafik(px.bar(df, x="Skenario", y="Biaya bersih (Rp/t)", title="Biaya bersih per ton NaCl"),
                                          340), width="stretch")
                g2.plotly_chart(ui.grafik(px.bar(df, x="Skenario", y="Energi (kWh/t)", title="Energi per ton NaCl"), 340),
                                width="stretch")
            s["terpilih"] = st.selectbox(
                "Skenario terpilih (untuk detail, gambar proses, dan laporan)", range(len(daftar)),
                index=min(s["terpilih"], len(daftar) - 1),
                format_func=lambda i: daftar[i][0] + ("  ★ biaya bersih terendah" if i == s.get("terpilih_awal", -1) else ""),
                key=f"terpilih_{v}_{s.get('run_ke', 0)}",
            )

    label, model_terpilih, r = sr.hasil_terpilih(s)
    if not r.sukses:
        ui.spanduk("bad", "Gagal", f"Simulasi skenario {label} gagal", r.pesan)
        st.dataframe(pd.DataFrame([{"Tahap": h.posisi or i + 1, "Model": h.nama_model,
                                    "Status": "Berhasil" if h.sukses else "Gagal", "Pesan": h.pesan}
                                   for i, h in enumerate(r.tahap)]), hide_index=True, width="stretch")
        return None
    try:
        p = hitung_plant(r, sk.target_nacl_t_thn, k.debit_basis_m3_jam, sk.ekonomi)
    except ValueError as exc:
        ui.spanduk("bad", "Tidak lengkap", "Ekonomi plant tidak dapat dihitung", str(exc))
        return None

    neraca = pd.DataFrame(rn.neraca_massa(r))
    maks = float(neraca[["Galat air (%)", "Galat TDS (%)"]].abs().max().max())
    beban = 100 * p.faktor / p.jumlah_train
    isi = (f"{p.jumlah_train} train paralel · beban tiap train {format_angka(beban, 1)} % · galat neraca massa maks "
           f"{format_angka(maks, 3)} %" + (f" · skenario {label}" if len(s['hasil']) > 1 else ""))
    if berubah:
        ui.spanduk("warn", "Perlu dijalankan ulang", "Input berubah sejak run terakhir",
                   "Angka di bawah masih memakai hasil run sebelumnya. Klik Jalankan simulasi untuk memperbarui. " + isi)
    elif maks > 1:
        ui.spanduk("warn", "Periksa neraca", f"Simulasi berhasil, tetapi galat neraca massa {format_angka(maks, 2)} %", isi)
    else:
        ui.spanduk("ok", "Berhasil", f"Simulasi {len([h for h in r.tahap if not rn.lewati(h.model_id)])} tahap berhasil "
                   "dan neraca massa tertutup", isi)

    # ---- KPI utama (selalu dengan pembanding)
    selisih_target = p.garam_t_thn / sk.target_nacl_t_thn - 1
    harga = sk.ekonomi.harga_garam_rp_t
    b_nilai, b_sat = rp_tile(p.biaya_bersih_per_t_rp)
    if harga > 0:
        margin = 1 - p.biaya_bersih_per_t_rp / harga
        pil_biaya = (f"harga garam {rp(harga)}/t · {'margin' if margin >= 0 else 'rugi'} "
                     f"{format_angka(abs(100 * margin), 0)} %")
        st_biaya = "ok" if margin >= 0.1 else "warn" if margin >= 0 else "bad"
    else:
        pil_biaya, st_biaya = "harga garam belum diisi", "netral"
    ui.baris_kpi([
        ui.kpi("Produksi NaCl", format_angka(p.garam_t_thn, 0), "t/tahun",
               f"target {format_angka(sk.target_nacl_t_thn, 0)} · "
               + ("tepat" if abs(selisih_target) < 0.005 else f"{format_angka(100 * selisih_target, 1)} %"),
               "ok" if abs(selisih_target) < 0.005 else "warn"),
        ui.kpi("Biaya bersih per ton NaCl", b_nilai, b_sat + "/t", pil_biaya, st_biaya),
        ui.kpi("Energi spesifik (listrik)", format_angka(p.energi_kwh_per_t, 0), "kWh/t",
               f"+ termal {format_angka(p.energi_panas_kwh_per_t, 0)} kWh/t" if p.energi_panas_kwh_per_t else
               "tanpa energi termal", "netral"),
        ui.kpi("Emisi CO₂", format_angka(p.co2_t_thn / 1000, 1), "ribu t/tahun",
               f"{format_angka(1000 * p.co2_t_thn / p.garam_t_thn, 0)} kg CO₂ per ton NaCl", "netral"),
    ])

    with ui.kartu("rincian"):
        ui.judul_kartu("Rincian plant", "total plant per tahun kecuali disebut lain")
        buangan = p.konsentrat_nf_m3_thn + p.limbah_pretreatment_m3_thn + p.brine_buang_m3_thn
        isi = [
            ("Air tawar", f"{format_angka(p.air_tawar_m3_thn / 365, 0)} m³/hari", None),
            ("Air laut", f"{format_angka(p.debit_air_laut_m3_jam, 0)} m³/jam", f"{p.jumlah_train} train paralel"),
            ("Biaya per ton NaCl", rp(p.biaya_per_t_rp), "Sebelum dikurangi pendapatan air tawar."),
            ("CAPEX", rp(p.capex_rp), None),
            ("Payback sederhana", "–" if p.payback_thn is None else f"{format_angka(p.payback_thn, 1)} tahun", None),
            ("Daya listrik", f"{format_angka(p.daya_mw, 1)} MW", None),
            ("Bittern", f"{format_angka(p.bittern_m3_thn / 365, 0)} m³/hari", None),
            ("Buangan cair", f"{format_angka(buangan / 365, 0)} m³/hari",
             f"Konsentrat NF {format_angka(p.konsentrat_nf_m3_thn / 365, 0)} m³/hari · limbah pretreatment "
             f"(lumpur/backwash) {format_angka(p.limbah_pretreatment_m3_thn / 365, 0)} m³/hari · brine keluar plant "
             f"{format_angka(p.brine_buang_m3_thn / 365, 0)} m³/hari."),
            ("Kemurnian NaCl", "–" if p.kemurnian_persen is None else f"{format_angka(p.kemurnian_persen, 1)} %",
             "Perkiraan kasar: gipsum ikut mengendap + cairan induk yang menempel pada kristal (ASUMSI)."),
            ("Energi termal", f"{format_angka(p.energi_panas_kwh_per_t, 0)} kWh_th/t",
             "Panas untuk kristalisator (uap). Biaya uap sudah termasuk dalam OPEX."),
            ("Panas terpasang", f"{format_angka(p.panas_mw, 1)} MW_th", None),
            ("Luas tambak surya", "–" if p.luas_tambak_ha is None else f"{format_angka(p.luas_tambak_ha, 0)} ha", None),
        ]
        for n in range(0, len(isi), 4):
            for kol, (lb, nl, ket) in zip(st.columns(4), isi[n:n + 4]):
                kol.metric(lb, nl, help=ket)

    # ---- aliran massa + ringkasan
    f = p.faktor
    node, link = ["Air laut"], {"source": [], "target": [], "value": [], "label": [], "color": []}
    TUJUAN = {"air_tawar": "Air tawar", "limbah": "Limbah / konsentrat dibuang", "brine": "Brine keluar plant",
              "bittern": "Bittern", "penguapan": "Penguapan ke atmosfer", "diluat": "Diluat (payau)",
              "proses": "Aliran keluar lain"}
    WARNA_LINK = {"Air tawar": "rgba(8,145,178,.35)", "NaCl (kristal)": "rgba(138,82,0,.45)",
                  "Penguapan ke atmosfer": "rgba(234,88,12,.3)"}

    def _id(n):
        if n not in node:
            node.append(n)
        return node.index(n)

    def _hub(a, b, kg_jam):
        if kg_jam > 0:
            link["source"].append(_id(a))
            link["target"].append(_id(b))
            link["value"].append(kg_jam * f / 1000)
            link["label"].append(f"{format_angka(kg_jam * f / 1000, 1)} t/jam")
            buang = b in ("Limbah / konsentrat dibuang", "Brine keluar plant", "Bittern")
            link["color"].append("rgba(192,57,43,.28)" if buang else WARNA_LINK.get(b, "rgba(11,110,127,.22)"))

    asal = "Air laut"
    for h in r.tahap:
        if rn.lewati(h.model_id):
            continue
        nama = f"{h.posisi} · {rn.MODEL[h.model_id].singkat or h.nama_model.split(' (')[0]}"
        _hub(asal, nama, h.umpan.massa_kg_jam)
        if h.kristal_kg_jam:
            _hub(nama, "NaCl (kristal)", h.kristal_kg_jam)
        lanjut = rn.aliran_ke_tahap_berikut(h) if h is not r.tahap[-1] else None
        for a in (h.produk, h.konsentrat):
            if a is not None and a is not lanjut:
                _hub(nama, TUJUAN.get(a.jenis, a.nama), a.massa_kg_jam)
        if lanjut is not None:
            asal = nama
    kiri, kanan = st.columns([1.8, 1], gap="medium")
    with kiri, ui.kartu("sankey"):
        ui.judul_kartu("Aliran massa plant", "t/jam · total plant")
        fig = go.Figure(go.Sankey(
            node={"label": node, "pad": 18, "thickness": 14, "color": ui.T["accent"], "line": {"width": 0}},
            link={**link, "hovertemplate": "%{source.label} → %{target.label}<br>%{value:.1f} t/jam<extra></extra>"},
        ))
        st.plotly_chart(ui.grafik(fig, 430, legenda_atas=False).update_layout(margin={"l": 4, "r": 4, "t": 8, "b": 4}),
                        width="stretch")
    rinci = pd.DataFrame(p.rincian)
    pendek = {rn.label_tahap(h): f"{h.posisi} · {rn.MODEL[h.model_id].singkat or h.nama_model}" for h in r.tahap}
    with kanan, ui.kartu("ringkasan"):
        ui.judul_kartu("Ringkasan eksekutif")
        kol_biaya = ["Modal tahunan (Rp/t NaCl)", "Listrik (Rp/t NaCl)", "OPEX lain (Rp/t NaCl)"]
        blok = [("Kesimpulan", f"{format_angka(p.garam_t_thn, 0)} t/tahun NaCl dari {format_angka(p.debit_air_laut_m3_jam, 0)} "
                               f"m³/jam air laut dengan {p.jumlah_train} train paralel; air tawar "
                               f"{format_angka(p.air_tawar_m3_thn / 365, 0)} m³/hari, CAPEX {rp(p.capex_rp)}.")]
        if not rinci.empty and all(c in rinci for c in kol_biaya):
            total = rinci[kol_biaya].sum(axis=1)
            jb = int(total.idxmax())
            je = int((rinci["Energi (kWh/t NaCl)"] + rinci["Panas (kWh_th/t NaCl)"]).idxmax())
            blok.append(("Penyumbang terbesar",
                         f"Biaya terbesar di {pendek.get(rinci.loc[jb, 'Tahap'], rinci.loc[jb, 'Tahap'])} ({rp(total[jb])}/t, "
                         f"{format_angka(100 * total[jb] / total.sum(), 0)} % biaya per ton). Energi terbesar di "
                         f"{pendek.get(rinci.loc[je, 'Tahap'], rinci.loc[je, 'Tahap'])}."))
            saran = (f"Biaya bersih di atas harga garam — uji parameter {pendek.get(rinci.loc[jb, 'Tahap'], rinci.loc[jb, 'Tahap'])} di Sensitivitas proses."
                     if harga and p.biaya_bersih_per_t_rp > harga else
                     "Uji ketahanan hasil terhadap tarif listrik, harga garam, dan recovery tahap utama di "
                     "Sensitivitas proses.")
            blok.append(("Rekomendasi", saran))
        ui.ringkasan(blok)
        st.page_link("halaman/analisis.py", label="Buka sensitivitas proses", icon=":material/arrow_forward:")

    # ---- energi & biaya per tahap
    with ui.kartu("energi"):
        ui.judul_kartu("Energi & biaya per tahap", "per ton NaCl")
        g1, g2 = st.columns(2)
        grafik_rinci = rinci.assign(Tahap=rinci["Tahap"].map(lambda x: pendek.get(x, x)))
        energi = grafik_rinci.melt(id_vars="Tahap", value_vars=["Energi (kWh/t NaCl)", "Panas (kWh_th/t NaCl)"],
                            var_name="Jenis", value_name="kWh/t NaCl")
        energi["Jenis"] = energi["Jenis"].map({"Energi (kWh/t NaCl)": "Listrik", "Panas (kWh_th/t NaCl)": "Panas (termal)"})
        with g1:
            ui.label_bagian("Energi per ton NaCl")
            st.plotly_chart(ui.grafik(px.bar(energi, x="Tahap", y="kWh/t NaCl", color="Jenis", barmode="group"), 340)
                            .update_layout(margin={"t": 30}), width="stretch")
        biaya = grafik_rinci.melt(id_vars="Tahap", value_vars=["Modal tahunan (Rp/t NaCl)", "Listrik (Rp/t NaCl)",
                                                        "OPEX lain (Rp/t NaCl)"], var_name="Komponen", value_name="Rp/t NaCl")
        biaya["Komponen"] = biaya["Komponen"].str.replace(" (Rp/t NaCl)", "", regex=False)
        with g2:
            ui.label_bagian("Biaya per ton NaCl")
            st.plotly_chart(ui.grafik(px.bar(biaya, x="Tahap", y="Rp/t NaCl", color="Komponen"), 340)
                            .update_layout(margin={"t": 30}), width="stretch")
        with st.expander("Tabel energi & biaya per tahap"):
            st.dataframe(rinci.style.format(precision=2, thousands=".", decimal=","), hide_index=True, width="stretch")

    # ---- aliran & neraca
    baris = []
    for h in r.tahap:
        for a in (h.produk, h.konsentrat):
            if a is None or rn.lewati(h.model_id):
                continue
            baris.append({"Tahap": rn.label_tahap(h), "Aliran": a.nama, "Debit (m³/jam)": a.debit * f,
                          "Air (t/jam)": a.air_kg_jam * f / 1000, "TDS (t/jam)": a.tds_kg_jam * f / 1000,
                          "Konsentrasi (g/L)": a.konsentrasi_g_L, "Fraksi massa TDS (%)": 100 * a.fraksi_massa,
                          "TSS (mg/L)": a.tss_mg_L})
    with ui.kartu("aliran"):
        ui.judul_kartu("Aliran tiap tahap", "total plant")
        st.dataframe(pd.DataFrame(baris).style.format(precision=2, thousands=".", decimal=","), hide_index=True,
                     width="stretch")
        st.download_button("Unduh tabel aliran (CSV)", fu.tabel_ke_csv(baris), file_name="aliran_rantai.csv",
                           mime="text/csv", icon=":material/table:")
    with ui.kartu("neraca"):
        ui.judul_kartu("Pemeriksaan neraca massa", "galat per tahap")
        if maks > 1:
            st.warning(f"Galat neraca massa maksimum {format_angka(maks, 2)} % (> 1 %). Periksa tahap dengan galat terbesar.",
                       icon=":material/warning:")
        else:
            st.success(f"Neraca massa tertutup: galat maksimum {format_angka(maks, 3)} %.", icon=":material/balance:")
        st.dataframe(neraca.style.format(precision=3, decimal=","), hide_index=True, width="stretch")

    # ---- detail tiap tahap
    with ui.kartu("detail"):
        ui.judul_kartu("Detail model per tahap", "nilai WaterTAP basis 1 train")
        st.dataframe(pd.DataFrame([
            {"Tahap": h.posisi or i + 1, "Model": h.nama_model, "Status": "Berhasil" if h.sukses else "Gagal",
             "Waktu (detik)": format_angka(h.waktu_detik, 1), "Pesan": h.pesan}
            for i, h in enumerate(r.tahap)
        ]), hide_index=True, width="stretch")
        for h in r.tahap:
            if rn.lewati(h.model_id):
                continue
            with st.expander(rn.label_tahap(h)):
                c = st.columns(4)
                c[0].metric("SEC (WaterTAP)", "–" if h.sec_kwh_m3 is None else f"{format_angka(h.sec_kwh_m3, 2)} kWh/m³")
                c[1].metric("LCOW (WaterTAP)", "–" if h.lcow_usd_m3 is None else f"{format_angka(h.lcow_usd_m3, 3)} USD/m³",
                            help="Dihitung WaterTAP dengan harga listrik bawaan model; ekonomi plant memakai parameter Rupiah.")
                c[2].metric("Modul paralel (basis)", format_angka(h.faktor_skala, 1))
                c[3].metric("Daya (basis)", f"{format_angka(h.daya_kw, 0)} kW")
                for pesan in h.peringatan:
                    st.warning(pesan)
                if h.asumsi:
                    st.caption("ASUMSI: " + "; ".join(h.asumsi))
                keluaran = [e for e in h.keluaran if e["is_output"]]
                if keluaran:
                    st.dataframe(pd.DataFrame([
                        {"Kategori": t(e["output_category"] or "Lainnya"), "Parameter": t(e["name"]),
                         "Nilai": format_angka(e["value"], max(2, int(e["rounding"] or 0))) if e["value"] is not None else "–",
                         "Satuan": t(e["display_units"])} for e in keluaran
                    ]), hide_index=True, width="stretch")
        if sk.asumsi:
            with st.expander("Asumsi skenario"):
                for a in sk.asumsi:
                    st.markdown(f"- {a}")
    return label, model_terpilih, r, p


with TAB_HASIL:
    terpilih = tampil_hasil() if s.get("hasil") else None
    if not s.get("hasil"):
        kosong_hasil("Atur input lalu klik Jalankan simulasi. Hasil teknis, biaya, dan neraca massa tampil di sini.", "hasil")

# ---------------------------------------------------------- strip KPI (pratinjau di atas halaman)
with area_strip:
    if terpilih:
        _, _, _, p_ = terpilih
        ui.strip_kpi("Hasil simulasi", [
            ("Produksi NaCl", format_angka(p_.garam_t_thn / 1000, 1), "ribu t/thn"),
            ("Biaya bersih", rp_tile(p_.biaya_bersih_per_t_rp)[0], rp_tile(p_.biaya_bersih_per_t_rp)[1] + "/t"),
            ("Energi", format_angka(p_.energi_kwh_per_t, 0), "kWh/t"),
            ("Air tawar", format_angka(p_.air_tawar_m3_thn / 365 / 1000, 1), "ribu m³/hari"),
            ("Train", f"{p_.jumlah_train}", "paralel"),
        ], "Perlu dijalankan ulang" if berubah else "Hasil terbaru", "warn" if berubah else "ok")
    elif s.get("hasil"):
        ui.strip_kpi("Hasil simulasi", [("Status", "Gagal", "lihat tab Hasil")], "Gagal", "bad")
    else:
        ui.strip_kpi("Hasil simulasi", [("Produksi NaCl", "–", ""), ("Biaya bersih", "–", ""), ("Energi", "–", ""),
                                        ("Air tawar", "–", "")], "Belum dijalankan", "netral")

# ---------------------------------------------------------- tab flowchart
with TAB_FLOWCHART:
    from core import flowchart as fc

    if s.get("hasil"):
        idx = st.session_state.get(f"terpilih_{v}_{s.get('run_ke', 0)}", s.get("terpilih", 0))
        label_fc, model_fc, r_fc = s["hasil"][min(idx, len(s["hasil"]) - 1)]
        try:
            p_fc = hitung_plant(r_fc, sk.target_nacl_t_thn, k.debit_basis_m3_jam, sk.ekonomi) if r_fc.sukses else None
        except ValueError:
            p_fc = None
        if berubah:
            st.warning("Susunan atau input berubah sejak run terakhir — gambar di bawah memakai hasil run terakhir. "
                       "Klik **Jalankan simulasi** untuk memperbaruinya.", icon=":material/sync_problem:")
        fc.tampilkan(r_fc, p_fc, model_fc, label_fc if len(s["hasil"]) > 1 else None)
    else:
        fc.tampilkan(None, None, sr.model_utama(s))

# ---------------------------------------------------------- tab BOM
with TAB_BOM:
    if not terpilih:
        kosong_hasil("BOM (estimasi CAPEX & OPEX bersumber) tersedia setelah simulasi berhasil dijalankan.", "bom")
    else:
        from core import bom_ui

        label_bom, _, r_bom, _ = terpilih
        if berubah:
            st.warning("Input berubah sejak run terakhir — BOM memakai hasil run terakhir.", icon=":material/sync_problem:")
        bom_ui.tampilkan(r_bom, label_bom, sk.ekonomi.jam_operasi, sk.ekonomi.suku_bunga, sk.ekonomi.umur_tahun,
                         sk.target_nacl_t_thn)

# ---------------------------------------------------------- tab laporan & ekspor
with TAB_LAPORAN:
    if not terpilih:
        kosong_hasil("Laporan PDF dan Excel perhitungan tersedia setelah simulasi berhasil dijalankan.", "laporan")
    else:
        label, model_terpilih, r, p = terpilih
        if berubah:
            st.warning("Input berubah sejak run terakhir — laporan dan Excel memakai hasil run terakhir.",
                       icon=":material/sync_problem:")
        kiri, kanan = st.columns(2, gap="medium")
        with kiri, ui.kartu("pdf"):
            ui.judul_kartu("Laporan PDF", "Desalination Plant Result",
                           f"Laporan berbahasa Indonesia untuk skenario {label}. File konfigurasi (.json) ikut "
                           "diunduh agar hasil dapat dihitung ulang persis.")
            judul_proyek = st.text_input("Judul proyek (opsional)", value=s.get("judul_proyek", ""), key="lap_judul")
            penyusun = st.text_input("Disusun oleh (opsional)", value=s.get("penyusun", ""), key="lap_penyusun")
            s["judul_proyek"], s["penyusun"] = judul_proyek, penyusun
            analisis = {n: s.get(n) for n in ("sweep", "tornado") if s.get(n) and s[n].get("label") == label}
            sertakan = False
            if analisis:
                sertakan = st.checkbox(f"Sertakan analisis sensitivitas ({', '.join(analisis)})", value=True)
            if st.button("Buat laporan PDF", type="primary", icon=":material/picture_as_pdf:"):
                from datetime import datetime
                from importlib import metadata

                from core.laporan import DataLaporan, buat_pdf
                from core.versi import VERSI_APLIKASI

                sekarang = datetime.now()
                with st.spinner("Menyusun laporan…"):
                    pdf = buat_pdf(DataLaporan(
                        skenario=sk, label=label, hasil=r, plant=p, versi_aplikasi=VERSI_APLIKASI,
                        versi_watertap=metadata.version("watertap"), disusun_oleh=penyusun, judul_proyek=judul_proyek,
                        sweep=analisis.get("sweep") if sertakan else None,
                        tornado=analisis.get("tornado") if sertakan else None, tanggal=sekarang,
                    ))
                nama_file = f"Desalination_Plant_Result_{sekarang:%Y%m%d_%H%M}"
                s["laporan"] = (pdf, nama_file, ke_json(replace(sk, konfig=sr.konfigurasi_run(s, model_terpilih))))
            if s.get("laporan"):
                pdf, nama_file, konfig_json = s["laporan"]
                d1, d2 = st.columns(2)
                d1.download_button("Unduh PDF", pdf, file_name=f"{nama_file}.pdf", mime="application/pdf",
                                   icon=":material/download:", type="primary", width="stretch")
                d2.download_button("Unduh file input (.json)", konfig_json, file_name=f"{nama_file}.json",
                                   mime="application/json", icon=":material/data_object:", width="stretch")
        with kanan, ui.kartu("excel"):
            ui.judul_kartu("Excel perhitungan equipment", ".xlsx · rumus hidup",
                           "Input, rumus, dan output tiap tahap, jumlah stage & elemen, ekonomi, BOM, dan sumber harga; "
                           f"tiap baris dibandingkan dengan hasil WaterTAP. Skenario: {label}.")
            from core.excel_perhitungan import alasan_tidak_didukung

            alasan_excel = alasan_tidak_didukung(r)
            if alasan_excel:
                st.info(alasan_excel, icon=":material/info:")
            else:
                if st.button("Buat Excel perhitungan", icon=":material/table_view:"):
                    from datetime import datetime

                    from core.excel_perhitungan import buat_excel
                    from core.versi import VERSI_APLIKASI

                    with st.spinner("Menyusun Excel…"):
                        data_excel = buat_excel(r, replace(sk, konfig=sr.konfigurasi_run(s, model_terpilih)), label,
                                                VERSI_APLIKASI)
                    s["excel"] = (data_excel, f"Perhitungan_Equipment_{datetime.now():%Y%m%d_%H%M}", label)
                if s.get("excel") and s["excel"][2] == label:
                    data_excel, nama_excel, _ = s["excel"]
                    st.download_button("Unduh Excel (.xlsx)", data_excel, file_name=f"{nama_excel}.xlsx", type="primary",
                                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                       icon=":material/download:")
    with ui.kartu("konfig"):
        ui.judul_kartu("Konfigurasi simulasi", ".json",
                       "Simpan susunan tahap dan semua input saat ini; muat kembali lewat tombol Preset & file.")
        st.download_button("Unduh konfigurasi (JSON)", ke_json(replace(sk, konfig=sr.konfigurasi_run(s))),
                           file_name="konfigurasi_rantai.json", mime="application/json", icon=":material/save:")
