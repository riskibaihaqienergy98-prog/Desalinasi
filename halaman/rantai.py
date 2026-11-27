"""Tahap 3: Mode Rantai Proses — air laut -> NF -> SWRO -> LSRRO -> MVC -> kristalisasi -> NaCl."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, replace

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from core import flowsheet_ui as fu
from core import rantai as rn
from core.ekonomi import ParameterEkonomi, hitung_plant
from core.form_input import form_input, input_awal
from core.preset import Skenario, dari_json, daftar_preset, ke_json, muat_preset
from core.tampilan import format_angka, kunci_solver, status_solver
from core.terjemahan import t

ION_LABEL = {"Na_+": "Na⁺", "K_+": "K⁺", "Ca_2+": "Ca²⁺", "Mg_2+": "Mg²⁺",
             "SO4_2-": "SO₄²⁻", "HCO3_-": "HCO₃⁻", "Cl_-": "Cl⁻"}
OPSI_OTOMATIS = {"FeedNaClConcentration", "FeedFlowRate"}


# ------------------------------------------------------------ cache & state
@st.cache_data(show_spinner=False)
def katalog(kid: str) -> dict | None:
    return fu.baca_katalog(kid)


@st.cache_data(show_spinner=False, max_entries=200)
def _tahap_tercache(model_id, umpan, input_json, opsi_json, param):
    return rn.jalankan_tahap(model_id, umpan, json.loads(input_json), json.loads(opsi_json), param)


def _jalankan_tercache(mid, umpan, inp, opsi, param):
    return _tahap_tercache(mid, umpan, json.dumps(inp, sort_keys=True, default=float),
                           json.dumps(opsi, sort_keys=True, default=str), param)


def _dari_skenario(sk: Skenario) -> dict:
    masukan = {}
    for mid, m in rn.MODEL.items():
        k = katalog(m.katalog) if m.katalog else None
        if not k or k.get("status") != "ok":
            continue
        dasar = input_awal(k["exports"])
        for key, nilai in sk.konfig.input_pengguna.get(mid, {}).items():
            if key in dasar:
                dasar[key].update(nilai)
        masukan[mid] = dasar
    return {"skenario": sk, "input": masukan, "versi": st.session_state.get("rantai", {}).get("versi", 0) + 1,
            "hasil": None, "tanda_hasil": None}


def keadaan() -> dict:
    if "rantai" not in st.session_state:
        st.session_state["rantai"] = _dari_skenario(muat_preset(next(iter(daftar_preset()))))
    return st.session_state["rantai"]


def konfigurasi_run(s: dict) -> rn.KonfigurasiRantai:
    sk: Skenario = s["skenario"]
    k = sk.konfig
    masukan = {}
    for tahap, mid in k.model.items():
        m = rn.MODEL[mid]
        if mid not in s["input"]:
            continue
        nama = {e["key"]: e["name"] for e in katalog(m.katalog)["exports"]}
        masukan[mid] = {key: v for key, v in s["input"][mid].items() if nama.get(key) not in m.terkunci}
    return replace(k, input_pengguna=masukan)


def tanda(konfig: rn.KonfigurasiRantai) -> str:
    data = json.dumps({"ion": konfig.ion_mg_L, "basis": konfig.debit_basis_m3_jam, "model": konfig.model,
                       "inp": konfig.input_pengguna, "opsi": konfig.opsi_pengguna, "param": asdict(konfig.param)},
                      sort_keys=True, default=str)
    return hashlib.sha256(data.encode()).hexdigest()


# ------------------------------------------------------------------ header
st.title("Rantai Proses")
st.caption(
    "Rantai produksi garam dari air laut. Setiap tahap memakai model WaterTAP dengan input "
    "gaya WaterTAP; umpan tiap tahap diisi otomatis dari tahap sebelumnya."
)
if not status_solver().tersedia:
    st.error("Solver IPOPT belum tersedia. Buka halaman Beranda untuk melihat log.")
    st.stop()

s = keadaan()
sk: Skenario = s["skenario"]
k = sk.konfig
v = s["versi"]

k1, k2, k3 = st.columns([3, 1, 1], vertical_alignment="bottom")
nama_preset = k1.selectbox("Preset skenario", list(daftar_preset()), key=f"preset_{v}")
if k2.button("Muat preset", icon=":material/restart_alt:"):
    st.session_state["rantai"] = _dari_skenario(muat_preset(nama_preset))
    st.rerun()
with k3.popover("Muat file", icon=":material/upload_file:"):
    berkas = st.file_uploader("Konfigurasi rantai (.json)", type=["json"], key=f"unggah_{v}")
    if berkas is not None and st.button("Terapkan file"):
        try:
            st.session_state["rantai"] = _dari_skenario(dari_json(berkas.getvalue().decode("utf-8")))
            st.rerun()
        except (ValueError, KeyError, TypeError) as exc:
            st.error(f"File tidak valid: {exc}")
if sk.deskripsi:
    st.caption(sk.deskripsi)

# ------------------------------------------------------------------ tab input
judul_tab = ["Umpan & target"] + [j for _, j in rn.TAHAP] + ["Ekonomi & lingkungan"]
tab = st.tabs(judul_tab)

with tab[0]:
    st.subheader("Komposisi air laut (mg/L)")
    kol = st.columns(4)
    ion_baru = {}
    for i, ion in enumerate(rn.ION_NF):
        ion_baru[ion] = kol[i % 4].number_input(ION_LABEL[ion], min_value=0.0, value=float(k.ion_mg_L.get(ion, 0.0)),
                                                step=1.0, key=f"ion_{ion}_{v}")
    k.ion_mg_L.update(ion_baru)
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

for (kunci_tahap, judul), tb in zip(rn.TAHAP, tab[1:-1]):
    with tb:
        pilihan = rn.model_untuk_tahap(kunci_tahap)
        ids = [m.id for m in pilihan]
        sekarang = k.model.get(kunci_tahap, ids[0])
        mid = st.selectbox("Model", ids, index=ids.index(sekarang) if sekarang in ids else 0,
                           format_func=lambda x: rn.MODEL[x].nama, key=f"model_{kunci_tahap}_{v}")
        k.model[kunci_tahap] = mid
        m = rn.MODEL[mid]
        st.caption(m.keterangan)

        if mid == "MVC":
            k.param = replace(k.param, target_brine_mvc=st.number_input(
                "Target salinitas brine keluar MVC (fraksi massa TDS)", 0.05, 0.30,
                float(k.param.target_brine_mvc), 0.01, key=f"brine_{v}",
                help="Recovery MVC dihitung otomatis dari salinitas umpan dan target ini. NaCl jenuh ≈ 0,264."))
        if mid == "KRISTAL_SEDERHANA":
            st.warning("Model sederhana berbasis ASUMSI; diganti model Crystallizer WaterTAP di tahap 5.",
                       icon=":material/info:")
            c = st.columns(4)
            k.param = replace(
                k.param,
                yield_nacl=c[0].number_input("Yield NaCl (fraksi)", 0.1, 1.0, float(k.param.yield_nacl), 0.05, key=f"yield_{v}"),
                energi_kristal_kwh_t=c[1].number_input("Energi (kWh/t NaCl)", 0.0, 2000.0,
                                                       float(k.param.energi_kristal_kwh_t), 10.0, key=f"ekr_{v}"),
                capex_kristal_usd_per_t_thn=c[2].number_input("CAPEX (USD per t/tahun)", 0.0, 5000.0,
                                                              float(k.param.capex_kristal_usd_per_t_thn), 10.0, key=f"ckr_{v}"),
                fraksi_bittern=c[3].number_input("TDS bittern (fraksi)", 0.27, 0.45, float(k.param.fraksi_bittern), 0.01, key=f"bit_{v}"),
            )
        if not m.katalog:
            continue
        kat = katalog(m.katalog)
        if not kat or kat.get("status") != "ok":
            st.error(f"Katalog {m.katalog} belum tersedia.")
            continue

        opsi = {n: o for n, o in kat.get("build_options", {}).items() if n not in OPSI_OTOMATIS}
        if opsi:
            st.markdown("**Opsi konfigurasi**")
            pilih = k.opsi_pengguna.setdefault(mid, {})
            kol = st.columns(min(3, len(opsi)))
            for i, (nama, o) in enumerate(opsi.items()):
                awal = pilih.get(nama, o["value"])
                with kol[i % len(kol)]:
                    if isinstance(o["values_allowed"], list):
                        nilai_ok = o["values_allowed"]
                        pilih[nama] = st.selectbox(t(o["display_name"]), nilai_ok,
                                                   index=nilai_ok.index(awal) if awal in nilai_ok else 0,
                                                   format_func=lambda x: t(str(x)), key=f"op_{mid}_{nama}_{v}")
                    elif o["values_allowed"] == "int":
                        pilih[nama] = int(st.number_input(t(o["display_name"]), value=int(awal), step=1,
                                                          min_value=int(o["min_val"]) if o["min_val"] is not None else None,
                                                          max_value=int(o["max_val"]) if o["max_val"] is not None else None,
                                                          key=f"op_{mid}_{nama}_{v}"))
                    else:
                        pilih[nama] = float(st.number_input(t(o["display_name"]), value=float(awal), format="%g",
                                                            key=f"op_{mid}_{nama}_{v}"))
            if mid == "LSRRO":
                st.caption("🔒 Konsentrasi dan debit umpan LSRRO diisi otomatis dari brine tahap sebelumnya.")

        mode = st.segmented_control("Tampilan input", ["Ringkas", "Lengkap"], default="Ringkas",
                                    key=f"mode_{mid}_{v}")
        form_input(f"rt_{mid}", m.katalog, kat["exports"], s["input"][mid], v, set(m.terkunci), mode or "Ringkas")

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
    )

# ---------------------------------------------------------- jalankan & simpan
konfig = konfigurasi_run(s)
c1, c2 = st.columns([1, 1])
jalan = c1.button("Jalankan rantai", type="primary", icon=":material/play_arrow:")
c2.download_button("Unduh konfigurasi (JSON)", ke_json(replace(sk, konfig=konfig)),
                   file_name="konfigurasi_rantai.json", mime="application/json", icon=":material/save:")

if jalan:
    with st.status("Menjalankan rantai WaterTAP… (run pertama ±3–4 menit)", expanded=True) as status:
        bar = st.progress(0.0)

        def kemajuan(teks, f):
            bar.progress(min(1.0, f), text=teks)

        with kunci_solver():
            r = rn.jalankan_rantai(konfig, kemajuan, jalankan=_jalankan_tercache)
        status.update(label=r.pesan, state="complete" if r.sukses else "error")
    s["hasil"], s["tanda_hasil"] = r, tanda(konfig)

r: rn.HasilRantai | None = s.get("hasil")
if r is None:
    st.info("Atur input lalu klik **Jalankan rantai**. Hasil tahap yang tidak berubah disimpan, "
            "sehingga run berikutnya lebih cepat.")
    st.stop()

# ------------------------------------------------------------------- hasil
st.divider()
st.header("Hasil")
if s.get("tanda_hasil") != tanda(konfig):
    st.warning("Input proses berubah sejak run terakhir. Klik **Jalankan rantai** untuk memperbarui hasil.",
               icon=":material/sync_problem:")

st.dataframe(pd.DataFrame([
    {"Tahap": judul, "Model": h.nama_model, "Status": "✅" if h.sukses else "❌",
     "Waktu (detik)": format_angka(h.waktu_detik, 1), "Pesan": h.pesan}
    for (_, judul), h in zip(rn.TAHAP, r.tahap)
]), hide_index=True, width="stretch")
if not r.sukses:
    st.error(r.pesan)
    st.stop()

try:
    p = hitung_plant(r, sk.target_nacl_t_thn, k.debit_basis_m3_jam, sk.ekonomi)
except ValueError as exc:
    st.error(str(exc))
    st.stop()


def rp(x: float) -> str:
    if abs(x) >= 1e12:
        return f"Rp {format_angka(x / 1e12, 2)} T"
    if abs(x) >= 1e9:
        return f"Rp {format_angka(x / 1e9, 2)} M"
    if abs(x) >= 1e6:
        return f"Rp {format_angka(x / 1e6, 2)} jt"
    return f"Rp {format_angka(x, 0)}"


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
m[0].metric("Daya terpasang", f"{format_angka(p.daya_mw, 1)} MW")
m[1].metric("Emisi CO₂", f"{format_angka(p.co2_t_thn, 0)} t/thn")
m[2].metric("Bittern", f"{format_angka(p.bittern_m3_thn / 365, 0)} m³/hari")
m[3].metric("Konsentrat NF dibuang", f"{format_angka(p.konsentrat_nf_m3_thn / 365, 0)} m³/hari")

# ---- Sankey aliran massa (t/jam, skala plant)
f = p.faktor
node, link = ["Air laut"], {"source": [], "target": [], "value": [], "label": []}


def _id(n):
    if n not in node:
        node.append(n)
    return node.index(n)


def _hub(a, b, kg_jam):
    if kg_jam > 0:
        link["source"].append(_id(a)), link["target"].append(_id(b))
        link["value"].append(kg_jam * f / 1000), link["label"].append(f"{format_angka(kg_jam * f / 1000, 1)} t/jam")


asal = "Air laut"
for h in r.tahap:
    if h.model_id.startswith("LEWATI"):
        continue
    nama = h.nama_model.split(" (")[0]
    _hub(asal, nama, h.umpan.massa_kg_jam)
    if h.tahap == "pretreatment":
        _hub(nama, "Konsentrat NF (dibuang)", h.konsentrat.massa_kg_jam)
        asal = nama
    elif h.tahap == "kristal":
        _hub(nama, "NaCl (kristal)", h.kristal_kg_jam)
        _hub(nama, "Bittern", h.konsentrat.massa_kg_jam)
        _hub(nama, "Air tawar", h.produk.massa_kg_jam)
    else:
        _hub(nama, "Air tawar", h.produk.massa_kg_jam)
        asal = nama
fig = go.Figure(go.Sankey(
    node={"label": node, "pad": 18, "thickness": 16},
    link={**link, "hovertemplate": "%{source.label} → %{target.label}<br>%{value:.1f} t/jam<extra></extra>"},
))
fig.update_layout(title="Aliran massa plant (t/jam)", height=420, margin={"l": 10, "r": 10, "t": 40, "b": 10})
st.plotly_chart(fig, width="stretch")

# ---- tabel aliran
baris = []
for h in r.tahap:
    for a in (h.produk, h.konsentrat):
        if a is None or h.model_id.startswith("LEWATI"):
            continue
        baris.append({"Tahap": h.nama_model, "Aliran": a.nama, "Debit (m³/jam)": a.debit * f,
                      "Air (t/jam)": a.air_kg_jam * f / 1000, "TDS (t/jam)": a.tds_kg_jam * f / 1000,
                      "Konsentrasi (g/L)": a.konsentrasi_g_L, "Fraksi massa TDS (%)": 100 * a.fraksi_massa})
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
k1, k2 = st.columns(2)
k1.plotly_chart(px.bar(rinci, x="Tahap", y="Energi (kWh/t NaCl)", title="Energi per ton NaCl"), width="stretch")
biaya = rinci.melt(id_vars="Tahap", value_vars=["Modal tahunan (Rp/t NaCl)", "Listrik (Rp/t NaCl)", "OPEX lain (Rp/t NaCl)"],
                   var_name="Komponen", value_name="Rp/t NaCl")
k2.plotly_chart(px.bar(biaya, x="Tahap", y="Rp/t NaCl", color="Komponen", title="Biaya per ton NaCl"), width="stretch")
st.dataframe(rinci.style.format(precision=2, thousands=".", decimal=","), hide_index=True, width="stretch")

# ---- detail tiap tahap
st.subheader("Detail model per tahap")
for h in r.tahap:
    if h.model_id.startswith("LEWATI"):
        continue
    with st.expander(h.nama_model):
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
