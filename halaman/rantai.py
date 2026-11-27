"""Mode Rantai Proses — air laut -> NF -> SWRO -> LSRRO -> MVC -> kristalisasi -> NaCl.

Tahap 3: rantai dasar. Tahap 4: satu atau lebih model per tahap -> beberapa skenario
dibandingkan, lalu satu skenario dipilih untuk detail (dan laporan PDF).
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
from core.form_input import form_input
from core.preset import Skenario, dari_json, daftar_preset, ke_json, muat_preset
from core.sweep import daftar_kombinasi, label_skenario
from core.tampilan import format_angka, kunci_solver, status_solver
from core.terjemahan import t

ION_LABEL = {"Na_+": "Na⁺", "K_+": "K⁺", "Ca_2+": "Ca²⁺", "Mg_2+": "Mg²⁺",
             "SO4_2-": "SO₄²⁻", "HCO3_-": "HCO₃⁻", "Cl_-": "Cl⁻"}
OPSI_OTOMATIS = {"FeedNaClConcentration", "FeedFlowRate"}


def rp(x: float) -> str:
    if x is None:
        return "–"
    for batas, akhiran in ((1e12, "T"), (1e9, "M"), (1e6, "jt")):
        if abs(x) >= batas:
            return f"Rp {format_angka(x / batas, 2)} {akhiran}"
    return f"Rp {format_angka(x, 0)}"


# ------------------------------------------------------------------ header
st.title("Rantai Proses")
st.caption(
    "Rantai produksi garam dari air laut. Setiap tahap memakai model WaterTAP dengan input gaya "
    "WaterTAP; umpan tiap tahap diisi otomatis dari tahap sebelumnya. Pilih lebih dari satu model "
    "per tahap untuk membandingkan skenario."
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

# ------------------------------------------------------------------ tab input
tab = st.tabs(["Umpan & target"] + [j for _, j in rn.TAHAP] + ["Ekonomi & lingkungan"])

with tab[0]:
    st.subheader("Komposisi air laut (mg/L)")
    kol = st.columns(4)
    for i, ion in enumerate(rn.ION_NF):
        k.ion_mg_L[ion] = kol[i % 4].number_input(ION_LABEL[ion], min_value=0.0, value=float(k.ion_mg_L.get(ion, 0.0)),
                                                  step=1.0, key=f"ion_{ion}_{v}")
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


def _form_model(mid: str) -> None:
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
        return
    kat = sr.katalog(m.katalog)
    if not kat or kat.get("status") != "ok":
        st.error(f"Katalog {m.katalog} belum tersedia.")
        return
    opsi = {n: o for n, o in kat.get("build_options", {}).items() if n not in OPSI_OTOMATIS and n != "ERD_type"}
    if opsi:
        st.markdown("**Opsi konfigurasi**")
        pilih = k.opsi_pengguna.setdefault(mid, {})
        kol = st.columns(min(3, len(opsi)))
        for i, (nama, o) in enumerate(opsi.items()):
            awal = pilih.get(nama, o["value"])
            with kol[i % len(kol)]:
                kunci = f"op_{mid}_{nama}_{v}"
                if isinstance(o["values_allowed"], list):
                    ok = o["values_allowed"]
                    pilih[nama] = st.selectbox(t(o["display_name"]), ok, index=ok.index(awal) if awal in ok else 0,
                                               format_func=lambda x: t(str(x)), key=kunci)
                elif o["values_allowed"] == "int":
                    pilih[nama] = int(st.number_input(
                        t(o["display_name"]), value=int(awal), step=1, key=kunci,
                        min_value=int(o["min_val"]) if o["min_val"] is not None else None,
                        max_value=int(o["max_val"]) if o["max_val"] is not None else None))
                else:
                    pilih[nama] = float(st.number_input(t(o["display_name"]), value=float(awal), format="%g", key=kunci))
        if mid == "LSRRO":
            st.caption("🔒 Konsentrasi dan debit umpan LSRRO diisi otomatis dari brine tahap sebelumnya.")
    mode = st.segmented_control("Tampilan input", ["Ringkas", "Lengkap"], default="Ringkas", key=f"mode_{mid}_{v}")
    form_input(f"rt_{mid}", m.katalog, kat["exports"], s["input"][mid], v, set(m.terkunci), mode or "Ringkas")


for (kunci_tahap, judul), tb in zip(rn.TAHAP, tab[1:-1]):
    with tb:
        ids = [m.id for m in rn.model_untuk_tahap(kunci_tahap)]
        dipilih = st.multiselect(
            "Model (pilih satu atau lebih untuk dibandingkan)", ids,
            default=[x for x in s["pilihan"].get(kunci_tahap, ids[:1]) if x in ids] or ids[:1],
            format_func=lambda x: rn.MODEL[x].nama, key=f"model_{kunci_tahap}_{v}",
        )
        s["pilihan"][kunci_tahap] = dipilih or ids[:1]
        if len(s["pilihan"][kunci_tahap]) == 1:
            _form_model(s["pilihan"][kunci_tahap][0])
        else:
            for sub, mid in zip(st.tabs([rn.MODEL[x].nama for x in s["pilihan"][kunci_tahap]]), s["pilihan"][kunci_tahap]):
                with sub:
                    _form_model(mid)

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
kombinasi = daftar_kombinasi(s["pilihan"])
konfig = sr.konfigurasi_run(s)
k.model = dict(konfig.model)
terlalu_banyak = len(kombinasi) > sr.BATAS_SKENARIO
c1, c2, c3 = st.columns([1, 1, 2], vertical_alignment="center")
jalan = c1.button("Jalankan rantai" if len(kombinasi) == 1 else f"Jalankan {len(kombinasi)} skenario",
                  type="primary", icon=":material/play_arrow:", disabled=terlalu_banyak)
c2.download_button("Unduh konfigurasi (JSON)", ke_json(replace(sk, konfig=konfig)),
                   file_name="konfigurasi_rantai.json", mime="application/json", icon=":material/save:")
if terlalu_banyak:
    c3.error(f"{len(kombinasi)} kombinasi melebihi batas {sr.BATAS_SKENARIO}. Kurangi pilihan model.")
else:
    c3.caption(f"{len(kombinasi)} skenario. Tahap yang sama antarskenario dihitung sekali; run pertama ±3–4 menit, "
               "run berikutnya lebih cepat karena model disimpan (warm start).")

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
                          "CO₂ (t/thn)": p.co2_t_thn, "Payback (thn)": p.payback_thn})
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
        link["source"].append(_id(a))
        link["target"].append(_id(b))
        link["value"].append(kg_jam * f / 1000)
        link["label"].append(f"{format_angka(kg_jam * f / 1000, 1)} t/jam")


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
g1, g2 = st.columns(2)
g1.plotly_chart(px.bar(rinci, x="Tahap", y="Energi (kWh/t NaCl)", title="Energi per ton NaCl"), width="stretch")
biaya = rinci.melt(id_vars="Tahap", value_vars=["Modal tahunan (Rp/t NaCl)", "Listrik (Rp/t NaCl)", "OPEX lain (Rp/t NaCl)"],
                   var_name="Komponen", value_name="Rp/t NaCl")
g2.plotly_chart(px.bar(biaya, x="Tahap", y="Rp/t NaCl", color="Komponen", title="Biaya per ton NaCl"), width="stretch")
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
