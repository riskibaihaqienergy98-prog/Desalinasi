"""Mode Rantai Proses — air laut -> tahap 1 -> ... -> tahap n -> NaCl (urutan tahap bebas).

Susunan tahap diatur pengguna (tambah, hapus, geser, ganti model). Satu posisi boleh berisi lebih
dari satu model untuk dibandingkan -> beberapa skenario, lalu satu skenario dipilih untuk detail,
laporan PDF, dan Excel.
"""
from __future__ import annotations

from dataclasses import replace

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from core import flowsheet_ui as fu
from core import rantai as rn
from core import sesi_rantai as sr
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


def label_model(mid: str) -> str:
    m = rn.MODEL[mid]
    return f"{rn.NAMA_KELOMPOK[m.kelompok]} · {m.nama}"


# ------------------------------------------------------------------ header
st.title("Rantai Proses")
st.caption(
    "Rantai produksi garam dari air laut dengan **urutan tahap bebas**: setiap posisi boleh diisi model apa pun "
    "(pretreatment zero-order, NF, SWRO, LSRRO, MVC, kristalisator, ...). Umpan tiap tahap diisi otomatis dari "
    "tahap sebelumnya. Isi satu posisi dengan lebih dari satu model untuk membandingkan skenario."
)
if not status_solver().tersedia:
    st.error("Solver IPOPT belum tersedia. Buka halaman Beranda untuk melihat log.")
    st.stop()

s = sr.keadaan()
sk: Skenario = s["skenario"]
k = sk.konfig
v = s["versi"]

k1, k2, k3 = st.columns([3, 1, 1], vertical_alignment="bottom")
nama_preset = k1.selectbox("Preset skenario", list(daftar_preset()), key=f"preset_{v}")
if k2.button("Muat preset", icon=":material/restart_alt:"):
    st.session_state["rantai"] = sr.dari_skenario(muat_preset(nama_preset))
    st.rerun()
with k3.popover("Muat file", icon=":material/upload_file:"):
    berkas = st.file_uploader("Konfigurasi rantai (.json)", type=["json"], key=f"unggah_{v}")
    if berkas is not None and st.button("Terapkan file"):
        try:
            st.session_state["rantai"] = sr.dari_skenario(dari_json(berkas.getvalue().decode("utf-8")))
            st.rerun()
        except (ValueError, KeyError, TypeError) as exc:
            st.error(f"File tidak valid: {exc}")
if sk.deskripsi:
    st.caption(sk.deskripsi)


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
    s["tahap"].insert(posisi - 1, sr.slot_baru(s, st.session_state[kunci_model]))


def judul_slot(i: int, slot: dict) -> str:
    m = rn.MODEL[slot["pilihan"][0]]
    tambahan = f" (+{len(slot['pilihan']) - 1})" if len(slot["pilihan"]) > 1 else ""
    return f"{i + 1} · {m.singkat if not rn.lewati(m.id) else 'Lewati'}{tambahan}"


# ------------------------------------------------------------------ tab input
tab = st.tabs(["Umpan & target", "Susunan tahap", "Flowchart"] + [judul_slot(i, sl) for i, sl in enumerate(s["tahap"])]
              + ["Ekonomi & lingkungan"])
TAB_FLOWCHART, TAB_SLOT = tab[2], tab[3:-1]     # tab Flowchart diisi setelah tombol Jalankan (hasil terbaru)

with tab[0]:
    st.subheader("Komposisi air laut (mg/L)")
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

    c1, c2 = st.columns([2, 1], vertical_alignment="center")
    c1.caption(
        f"TDS dari ion: **{format_angka(total, 0)} mg/L**"
        + (f" · TDS terukur: {format_angka(sk.tds_terukur_mg_L, 0)} mg/L (model hanya memakai ion di atas)"
           if sk.tds_terukur_mg_L else "")
        + f" · Cl⁻ dari neraca muatan: {format_angka(cl_seimbang, 0)} mg/L"
    )
    c2.button("Hitung Cl⁻ dari neraca muatan", on_click=_seimbangkan)

    st.subheader("Target produksi")
    a, b = st.columns(2)
    sk.target_nacl_t_thn = a.number_input("Target produksi NaCl (ton/tahun)", min_value=1.0,
                                          value=float(sk.target_nacl_t_thn), step=10_000.0, key=f"target_{v}")
    k.debit_basis_m3_jam = b.number_input("Kapasitas satu train (m³/jam air laut)", min_value=10.0,
                                          value=float(k.debit_basis_m3_jam), step=50.0, key=f"train_{v}")
    st.caption("Jumlah train dihitung otomatis agar produksi NaCl sama dengan target. "
               "Setiap tahap dimodelkan sebagai modul identik yang dipasang paralel.")

with tab[1]:
    st.caption("Atur urutan tahap dari air laut (atas) sampai produk (bawah). Aliran yang diteruskan ke tahap "
               "berikutnya mengikuti jenis model: **pretreatment & NF** meneruskan air terolah/permeat (limbahnya "
               "dibuang), **RO, LSRRO, OARO, ED, MD, MVC, kristalisator** meneruskan konsentrat/brine (air tawarnya "
               "menjadi produk). Kolom *Bandingkan dengan* membuat skenario tambahan untuk posisi itu.")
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
    st.dataframe(pd.DataFrame([
        {"Tahap": i + 1, "Model": rn.MODEL[mid].nama, "Kelompok": rn.NAMA_KELOMPOK[rn.MODEL[mid].kelompok],
         "Diteruskan ke tahap berikut": "–" if rn.lewati(mid) else TERUSKAN[rn.MODEL[mid].teruskan],
         "Alternatif": ", ".join(rn.MODEL[x].singkat for x in slot["pilihan"][1:]) or "–"}
        for i, (mid, slot) in enumerate(zip(utama, s["tahap"]))
    ]), hide_index=True, width="stretch")
    for tingkat, pesan in rn.periksa_urutan(utama):
        {"error": st.error, "warning": st.warning, "info": st.info}[tingkat](pesan)

sudah_tampil: set[str] = set()   # parameter rantai global hanya dirender sekali per run


def _param_global(nama: str, i: int) -> bool:
    """True bila blok parameter global `nama` belum dirender pada run ini."""
    if nama in sudah_tampil:
        st.caption(f"Parameter {nama} berlaku untuk semua tahap sejenis dan diatur pada tab tahap sebelumnya.")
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
        st.markdown("**Parameter kristalisasi** (berlaku untuk semua model kristalisasi)")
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
        st.markdown("**Opsi konfigurasi**")
        pilih = slot["opsi"].setdefault(mid, {})
        pilih.update(form_opsi(m.fid, opsi, pilih, kunci=lambda nama: f"op_{mid}_{nama}_{uid}_{v}"))
        if mid == "LSRRO":
            st.caption("🔒 Konsentrasi dan debit umpan LSRRO diisi otomatis dari brine tahap sebelumnya.")
    mode = st.segmented_control("Tampilan input", ["Ringkas", "Lengkap"], default="Ringkas", key=f"mode_{mid}_{uid}_{v}")
    form_input(f"rt_{mid}_{uid}", m.katalog, kat["exports"], masukan, v, set(m.terkunci), mode or "Ringkas")


for i, (slot, tb) in enumerate(zip(s["tahap"], TAB_SLOT)):
    with tb:
        st.markdown(f"**Tahap {i + 1}** — diteruskan ke tahap berikut: "
                    f"{TERUSKAN[rn.MODEL[slot['pilihan'][0]].teruskan] if not rn.lewati(slot['pilihan'][0]) else '–'}. "
                    "Ganti model atau urutan di tab **Susunan tahap**.")
        if len(slot["pilihan"]) == 1:
            _form_model(slot, slot["pilihan"][0], i)
        else:
            for sub, mid in zip(st.tabs([rn.MODEL[x].nama for x in slot["pilihan"]]), slot["pilihan"]):
                with sub:
                    _form_model(slot, mid, i)

with tab[-1]:
    e = sk.ekonomi
    st.caption("Nilai default adalah **ASUMSI** contoh. Ganti dengan data terbaru; hasil ekonomi dihitung "
               "ulang seketika tanpa menjalankan WaterTAP lagi.")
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

# ---------------------------------------------------------- jalankan & simpan
kombinasi = sr.daftar_kombinasi(s)
konfig = sr.konfigurasi_run(s)
terlalu_banyak = len(kombinasi) > sr.BATAS_SKENARIO
kosong = not s["tahap"]
c1, c2, c3 = st.columns([1, 1, 2], vertical_alignment="center")
jalan = c1.button("Jalankan rantai" if len(kombinasi) == 1 else f"Jalankan {len(kombinasi)} skenario",
                  type="primary", icon=":material/play_arrow:", disabled=terlalu_banyak or kosong)
c2.download_button("Unduh konfigurasi (JSON)", ke_json(replace(sk, konfig=konfig)),
                   file_name="konfigurasi_rantai.json", mime="application/json", icon=":material/save:")
if terlalu_banyak:
    c3.error(f"{len(kombinasi)} kombinasi melebihi batas {sr.BATAS_SKENARIO}. Kurangi pilihan model.")
else:
    c3.caption(f"{len(s['tahap'])} tahap, {len(kombinasi)} skenario. Tahap yang sama antarskenario dihitung sekali; "
               "run pertama ±3–5 menit, run berikutnya lebih cepat karena model disimpan (warm start).")

if jalan:
    hasil_semua = []
    with st.status("Menjalankan rantai WaterTAP…", expanded=True) as status:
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

# ---------------------------------------------------------- tab flowchart
with TAB_FLOWCHART:
    from core import flowchart as fc

    if s.get("hasil"):
        # Pilihan skenario dibaca dari widget-nya langsung (widget dirender di bagian Hasil, di bawah).
        idx = st.session_state.get(f"terpilih_{v}_{s.get('run_ke', 0)}", s.get("terpilih", 0))
        label_fc, model_fc, r_fc = s["hasil"][min(idx, len(s["hasil"]) - 1)]
        try:
            p_fc = hitung_plant(r_fc, sk.target_nacl_t_thn, k.debit_basis_m3_jam, sk.ekonomi) if r_fc.sukses else None
        except ValueError:
            p_fc = None
        if s.get("tanda_hasil") != sr.tanda(s):
            st.warning("Susunan atau input berubah sejak run terakhir — flowchart di bawah memakai hasil run terakhir. "
                       "Klik **Jalankan** untuk memperbaruinya.", icon=":material/sync_problem:")
        fc.tampilkan(r_fc, p_fc, model_fc, label_fc if len(s["hasil"]) > 1 else None)
    else:
        fc.tampilkan(None, None, sr.model_utama(s))

if not s.get("hasil"):
    st.info("Atur input lalu klik **Jalankan rantai**.")
    st.stop()

# ------------------------------------------------------------------- hasil
st.divider()
st.header("Hasil")
if s.get("tanda_hasil") != sr.tanda(s):
    st.warning("Input proses berubah sejak run terakhir. Klik **Jalankan** untuk memperbarui hasil.",
               icon=":material/sync_problem:")

daftar = s["hasil"]
if len(daftar) > 1:
    st.subheader("Perbandingan skenario")
    baris = []
    for label, _, r in daftar:
        b = {"Skenario": label, "Status": "✅" if r.sukses else f"❌ {r.pesan[:60]}"}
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
                 .highlight_min(subset=[c for c in ("Biaya bersih (Rp/t)", "Energi (kWh/t)") if c in df], color="#d8f3dc"),
                 hide_index=True, width="stretch")
    if "Biaya bersih (Rp/t)" in df:
        g1, g2 = st.columns(2)
        g1.plotly_chart(px.bar(df, x="Skenario", y="Biaya bersih (Rp/t)", title="Biaya bersih per ton NaCl"), width="stretch")
        g2.plotly_chart(px.bar(df, x="Skenario", y="Energi (kWh/t)", title="Energi per ton NaCl"), width="stretch")
    s["terpilih"] = st.selectbox(
        "Skenario terpilih (untuk detail dan laporan PDF)", range(len(daftar)), index=min(s["terpilih"], len(daftar) - 1),
        format_func=lambda i: daftar[i][0] + ("  ★ biaya bersih terendah" if i == s.get("terpilih_awal", -1) else ""),
        key=f"terpilih_{v}_{s.get('run_ke', 0)}",
    )

label, model_terpilih, r = sr.hasil_terpilih(s)
st.subheader(f"Skenario: {label}")
st.dataframe(pd.DataFrame([
    {"Tahap": h.posisi or i + 1, "Model": h.nama_model, "Status": "✅" if h.sukses else "❌",
     "Waktu (detik)": format_angka(h.waktu_detik, 1), "Pesan": h.pesan}
    for i, h in enumerate(r.tahap)
]), hide_index=True, width="stretch")
if not r.sukses:
    st.error(r.pesan)
    st.stop()

try:
    p = hitung_plant(r, sk.target_nacl_t_thn, k.debit_basis_m3_jam, sk.ekonomi)
except ValueError as exc:
    st.error(str(exc))
    st.stop()

m = st.columns(4)
m[0].metric("Produksi NaCl", f"{format_angka(p.garam_t_thn, 0)} t/thn")
m[1].metric("Air tawar", f"{format_angka(p.air_tawar_m3_thn / 365, 0)} m³/hari")
m[2].metric("Air laut", f"{format_angka(p.debit_air_laut_m3_jam, 0)} m³/jam", f"{p.jumlah_train} train", delta_color="off")
m[3].metric("Energi spesifik", f"{format_angka(p.energi_kwh_per_t, 0)} kWh/t NaCl")
m = st.columns(4)
m[0].metric("Biaya per ton NaCl", rp(p.biaya_per_t_rp))
m[1].metric("Biaya bersih per ton", rp(p.biaya_bersih_per_t_rp), help="Setelah dikurangi pendapatan air tawar.")
m[2].metric("CAPEX", rp(p.capex_rp))
m[3].metric("Payback sederhana", "–" if p.payback_thn is None else f"{format_angka(p.payback_thn, 1)} tahun")
m = st.columns(4)
m[0].metric("Daya listrik", f"{format_angka(p.daya_mw, 1)} MW")
m[1].metric("Emisi CO₂", f"{format_angka(p.co2_t_thn, 0)} t/thn", help="Listrik + panas (uap), memakai faktor emisi di tab Ekonomi.")
m[2].metric("Bittern", f"{format_angka(p.bittern_m3_thn / 365, 0)} m³/hari")
buangan = p.konsentrat_nf_m3_thn + p.limbah_pretreatment_m3_thn + p.brine_buang_m3_thn
m[3].metric("Buangan cair", f"{format_angka(buangan / 365, 0)} m³/hari",
            help=f"Konsentrat NF {format_angka(p.konsentrat_nf_m3_thn / 365, 0)} m³/hari · limbah pretreatment "
                 f"(lumpur/backwash) {format_angka(p.limbah_pretreatment_m3_thn / 365, 0)} m³/hari · brine keluar plant "
                 f"{format_angka(p.brine_buang_m3_thn / 365, 0)} m³/hari.")
m = st.columns(4)
m[0].metric("Kemurnian NaCl (perkiraan)", "–" if p.kemurnian_persen is None else f"{format_angka(p.kemurnian_persen, 1)} %",
            help="Perkiraan kasar: gipsum ikut mengendap + cairan induk yang menempel pada kristal (ASUMSI).")
m[1].metric("Energi termal", f"{format_angka(p.energi_panas_kwh_per_t, 0)} kWh_th/t NaCl",
            help="Panas untuk kristalisator (uap). Biaya uap sudah termasuk dalam OPEX.")
m[2].metric("Panas terpasang", f"{format_angka(p.panas_mw, 1)} MW_th")
m[3].metric("Luas tambak surya", "–" if p.luas_tambak_ha is None else f"{format_angka(p.luas_tambak_ha, 0)} ha")

# ---- Sankey aliran massa (t/jam, skala plant)
f = p.faktor
node, link = ["Air laut"], {"source": [], "target": [], "value": [], "label": []}
TUJUAN = {"air_tawar": "Air tawar", "limbah": "Limbah / konsentrat dibuang", "brine": "Brine keluar plant",
          "bittern": "Bittern", "penguapan": "Penguapan ke atmosfer", "diluat": "Diluat (payau)",
          "proses": "Aliran keluar lain"}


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


asal = "Air laut"
for h in r.tahap:
    if rn.lewati(h.model_id):
        continue
    nama = f"{h.posisi}. {h.nama_model.split(' (')[0]}"
    _hub(asal, nama, h.umpan.massa_kg_jam)
    if h.kristal_kg_jam:
        _hub(nama, "NaCl (kristal)", h.kristal_kg_jam)
    lanjut = rn.aliran_ke_tahap_berikut(h) if h is not r.tahap[-1] else None
    for a in (h.produk, h.konsentrat):
        if a is not None and a is not lanjut:
            _hub(nama, TUJUAN.get(a.jenis, a.nama), a.massa_kg_jam)
    if lanjut is not None:
        asal = nama
fig = go.Figure(go.Sankey(
    node={"label": node, "pad": 18, "thickness": 16},
    link={**link, "hovertemplate": "%{source.label} → %{target.label}<br>%{value:.1f} t/jam<extra></extra>"},
))
fig.update_layout(title="Aliran massa plant (t/jam)", height=460, margin={"l": 10, "r": 10, "t": 40, "b": 10})
st.plotly_chart(fig, width="stretch")

# ---- tabel aliran
baris = []
for h in r.tahap:
    for a in (h.produk, h.konsentrat):
        if a is None or rn.lewati(h.model_id):
            continue
        baris.append({"Tahap": rn.label_tahap(h), "Aliran": a.nama, "Debit (m³/jam)": a.debit * f,
                      "Air (t/jam)": a.air_kg_jam * f / 1000, "TDS (t/jam)": a.tds_kg_jam * f / 1000,
                      "Konsentrasi (g/L)": a.konsentrasi_g_L, "Fraksi massa TDS (%)": 100 * a.fraksi_massa,
                      "TSS (mg/L)": a.tss_mg_L})
st.subheader("Aliran")
st.dataframe(pd.DataFrame(baris).style.format(precision=2, thousands=".", decimal=","), hide_index=True, width="stretch")

# ---- neraca massa
st.subheader("Pemeriksaan neraca massa")
neraca = pd.DataFrame(rn.neraca_massa(r))
maks = neraca[["Galat air (%)", "Galat TDS (%)"]].abs().max().max()
if maks > 1:
    st.warning(f"Galat neraca massa maksimum {format_angka(maks, 2)} % (> 1 %). Periksa tahap dengan galat terbesar.",
               icon=":material/warning:")
else:
    st.success(f"Neraca massa tertutup: galat maksimum {format_angka(maks, 3)} %.", icon=":material/balance:")
st.dataframe(neraca.style.format(precision=3, decimal=","), hide_index=True, width="stretch")

# ---- energi & biaya per tahap
st.subheader("Energi & biaya per tahap")
rinci = pd.DataFrame(p.rincian)
g1, g2 = st.columns(2)
energi = rinci.melt(id_vars="Tahap", value_vars=["Energi (kWh/t NaCl)", "Panas (kWh_th/t NaCl)"],
                    var_name="Jenis", value_name="kWh/t NaCl")
energi["Jenis"] = energi["Jenis"].map({"Energi (kWh/t NaCl)": "Listrik", "Panas (kWh_th/t NaCl)": "Panas (termal)"})
g1.plotly_chart(px.bar(energi, x="Tahap", y="kWh/t NaCl", color="Jenis", barmode="group", title="Energi per ton NaCl"),
                width="stretch")
biaya = rinci.melt(id_vars="Tahap", value_vars=["Modal tahunan (Rp/t NaCl)", "Listrik (Rp/t NaCl)", "OPEX lain (Rp/t NaCl)"],
                   var_name="Komponen", value_name="Rp/t NaCl")
g2.plotly_chart(px.bar(biaya, x="Tahap", y="Rp/t NaCl", color="Komponen", title="Biaya per ton NaCl"), width="stretch")
st.dataframe(rinci.style.format(precision=2, thousands=".", decimal=","), hide_index=True, width="stretch")

# ---- detail tiap tahap
st.subheader("Detail model per tahap")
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

st.download_button("Unduh tabel aliran (CSV)", fu.tabel_ke_csv(baris), file_name="aliran_rantai.csv",
                   mime="text/csv", icon=":material/table:")

# ---------------------------------------------------------- laporan PDF
st.divider()
st.header("Laporan PDF")
st.caption(f"Laporan **Desalination Plant Result** berbahasa Indonesia untuk skenario terpilih: **{label}**. "
           "File konfigurasi (.json) ikut diunduh agar hasil dapat dihitung ulang persis.")
c1, c2 = st.columns(2)
judul_proyek = c1.text_input("Judul proyek (opsional)", value=s.get("judul_proyek", ""), key="lap_judul")
penyusun = c2.text_input("Disusun oleh (opsional)", value=s.get("penyusun", ""), key="lap_penyusun")
s["judul_proyek"], s["penyusun"] = judul_proyek, penyusun
analisis = {n: s.get(n) for n in ("sweep", "tornado") if s.get(n) and s[n].get("label") == label}
sertakan = False
if analisis:
    sertakan = st.checkbox(f"Sertakan analisis sensitivitas ({', '.join(analisis)}) dari halaman Analisis", value=True)
if s.get("tanda_hasil") != sr.tanda(s):
    st.warning("Input berubah sejak run terakhir — laporan akan memakai hasil run terakhir.", icon=":material/sync_problem:")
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
            sweep=analisis.get("sweep") if sertakan else None, tornado=analisis.get("tornado") if sertakan else None,
            tanggal=sekarang,
        ))
    nama_file = f"Desalination_Plant_Result_{sekarang:%Y%m%d_%H%M}"
    s["laporan"] = (pdf, nama_file, ke_json(replace(sk, konfig=sr.konfigurasi_run(s, model_terpilih))))
if s.get("laporan"):
    pdf, nama_file, konfig_json = s["laporan"]
    d1, d2 = st.columns(2)
    d1.download_button("Unduh PDF", pdf, file_name=f"{nama_file}.pdf", mime="application/pdf",
                       icon=":material/download:", type="primary")
    d2.download_button("Unduh file input (.json)", konfig_json, file_name=f"{nama_file}.json",
                       mime="application/json", icon=":material/data_object:")

# ---------------------------------------------------------- Excel perhitungan
st.divider()
st.header("Excel perhitungan equipment")
st.caption("Workbook .xlsx berisi input, rumus, dan output tiap tahap (pretreatment zero-order, NF, SWRO, LSRRO, MVC, "
           "kristalisator), jumlah stage & elemen equipment, ekonomi, ringkasan overall, BOM, dan sumber harga. Rumusnya "
           "hidup (bisa diubah di Excel) dan tiap baris dibandingkan dengan hasil WaterTAP. Dibuat dari hasil run "
           f"skenario terpilih: **{label}**.")
from core.excel_perhitungan import alasan_tidak_didukung  # noqa: E402

alasan_excel = alasan_tidak_didukung(r)
if alasan_excel:
    st.info(alasan_excel, icon=":material/info:")
else:
    if st.button("Buat Excel perhitungan", icon=":material/table_view:"):
        from datetime import datetime

        from core.excel_perhitungan import buat_excel
        from core.versi import VERSI_APLIKASI

        with st.spinner("Menyusun Excel…"):
            data_excel = buat_excel(r, replace(sk, konfig=sr.konfigurasi_run(s, model_terpilih)), label, VERSI_APLIKASI)
        s["excel"] = (data_excel, f"Perhitungan_Equipment_{datetime.now():%Y%m%d_%H%M}", label)
    if s.get("excel") and s["excel"][2] == label:
        data_excel, nama_excel, _ = s["excel"]
        st.download_button("Unduh Excel (.xlsx)", data_excel, file_name=f"{nama_excel}.xlsx", type="primary",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", icon=":material/download:")
