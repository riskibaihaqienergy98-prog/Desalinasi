"""Langkah 5 · OPEX — biaya variabel & tetap (V1 Excel / V2 BOM + pos Excel), organisasi & gaji, transport."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import fs_ui as fu
from core import sesi_fs as sf
from core import ui
from core.fs_model import ItemKonsumsi, Jabatan
from core.tampilan import format_angka

fu.kepala(5, "OPEX", "Biaya operasi mengikuti struktur Excel: bahan baku & utilitas, biaya produksi langsung, tenaga kerja, "
          "overhead, pemeliharaan, asuransi, pemasaran, transport & distribusi, administrasi. Versi 2 memakai OPEX "
          "variabel & tetap teknologi dari BOM, ditambah pos Excel yang tidak ada di BOM (transport, kemasan, bagging).")
s = sf.keadaan()
versi = fu.bar_skenario()
fu.wajib_skenario()
t = sf.target()
kunci = sf.kunci_widget()
org = t["v1"].organisasi

# ------------------------------------------------------------------ organisasi & gaji
with ui.kartu("opex-org"):
    ui.judul_kartu("Struktur organisasi & gaji", f"{format_angka(sum(j.jumlah for j in org if j.aktif), 0)} orang aktif",
                   "Jabatan, jumlah, dan gaji dapat diubah/ditambah (berlaku V1 & V2). Centang 'Aktif' = jabatan dihitung di "
                   "jumlah pegawai pabrik (mis. Direksi/Kadiv non aktif seperti Excel); gaji semua jabatan tetap masuk biaya — isi "
                   "jumlah 0 untuk menghapus biayanya. Biaya pegawai V1 & V2 memakai tabel ini (BOM tidak menghitung operator). "
                   "Gaji per tahun = jumlah × gaji/bulan × "
                   "kali gaji (12 bulan + THR/bonus).")
    ed = fu.editor(f"fs_org_{kunci}", lambda: pd.DataFrame([{
        "Aktif": j.aktif, "Jabatan": j.nama, "Jumlah (orang)": j.jumlah, "Gaji / bulan (Rp)": j.gaji_bulan, "Kali gaji / tahun": j.kali_gaji}
        for j in org]), num_rows="dynamic", hide_index=True, width="stretch",
        column_config={"Aktif": st.column_config.CheckboxColumn(help="Dihitung di jumlah pegawai pabrik", default=True),
                       "Gaji / bulan (Rp)": st.column_config.NumberColumn(format="localized", min_value=0.0),
                       "Jumlah (orang)": st.column_config.NumberColumn(min_value=0.0, step=1.0),
                       "Kali gaji / tahun": st.column_config.NumberColumn(min_value=0.0, step=0.5)})
    baru = [Jabatan(str(r["Jabatan"]).strip(), fu.angka(r["Jumlah (orang)"]), fu.angka(r["Gaji / bulan (Rp)"]),
                    fu.angka(r["Kali gaji / tahun"], 12.0), aktif=True if pd.isna(r["Aktif"]) else bool(r["Aktif"]))
            for _, r in ed.iterrows() if not pd.isna(r["Jabatan"]) and str(r["Jabatan"]).strip()]
    for j in baru:
        lama = next((x for x in org if x.nama == j.nama), None)
        j.ikut_skala = lama.ikut_skala if lama else False
    if baru != org:
        sf.ubah(lambda a: setattr(a, "organisasi", [Jabatan(**vars(j)) for j in baru]))
        org = baru
    c = st.columns(4)
    esk = c[0].number_input("Kenaikan gaji (%/tahun)", 0.0, 50.0, t["v1"].eskalasi_gaji * 100, 0.5, key=f"fs_eskgaji_{kunci}")
    ovh = c[1].number_input("Overhead TK (% gaji)", 0.0, 200.0, t["v1"].overhead_tk * 100, 1.0, key=f"fs_ovh_{kunci}")
    adm = c[2].number_input("Administrasi & umum (% gaji)", 0.0, 200.0, t["v1"].admin_pct * 100, 1.0, key=f"fs_adm_{kunci}")
    pms = c[3].number_input("Pemasaran (% penjualan garam)", 0.0, 50.0, t["v1"].pemasaran_pct * 100, 0.25, key=f"fs_pms_{kunci}")
    nilai = {"eskalasi_gaji": esk / 100, "overhead_tk": ovh / 100, "admin_pct": adm / 100, "pemasaran_pct": pms / 100}
    if any(abs(getattr(t["v1"], k) - v) > 1e-12 for k, v in nilai.items()):
        sf.ubah(lambda a: [setattr(a, k, v) for k, v in nilai.items()])
    total_gaji = sum(j.gaji_tahun_juta for j in org)
    df_org = pd.DataFrame([{"Jabatan": j.nama, "Status": "aktif" if j.aktif else "non aktif", "Jumlah": j.jumlah, "Gaji per tahun (Rp juta)": j.gaji_tahun_juta,
                            "Porsi (%)": 100 * j.gaji_tahun_juta / total_gaji if total_gaji else 0} for j in org])
    kiri, kanan = st.columns([1.2, 1], gap="medium")
    with kiri:
        fu.tabel(df_org, {"Jumlah": 0, "Gaji per tahun (Rp juta)": 0})
    with kanan:
        fig = go.Figure(go.Bar(x=[j.jumlah for j in org], y=[j.nama for j in org], orientation="h"))
        fig.update_layout(xaxis_title="orang", yaxis={"autorange": "reversed"})
        st.plotly_chart(ui.grafik(fig, 260, legenda_atas=False), width="stretch")
    st.caption(f"Jumlah pegawai aktif {format_angka(sum(j.jumlah for j in org if j.aktif), 0)} orang dari "
               f"{format_angka(sum(j.jumlah for j in org), 0)} orang di tabel; total gaji {fu.rp(total_gaji)}/tahun "
               "(semua jabatan).")

# ------------------------------------------------------------------ transport & lokasi (V2)
data = s["excel"]
with ui.kartu("opex-transport"):
    ui.judul_kartu("Transport & distribusi ke pelanggan", "Versi 2",
                   "Rute dari tabel tarif transport + bongkar muat Excel (asal pabrik). Tarif rute bisa menggantikan atau "
                   "ditambahkan ke 'Transport to Client' Lampiran 1. Masuk Biaya Transport & Distribusi (di bawah laba kotor).")
    rute = data.rute if data else []
    v2 = t["v2"]
    c = st.columns([2, 1, 1, 1])
    label = ["(tidak aktif)"] + [r.label for r in rute] + ["Custom"]
    awal = v2.rute_transport if v2.rute_transport in label else ("Custom" if v2.rute_transport else "(tidak aktif)")
    pilih = c[0].selectbox("Rute pengiriman", label, index=label.index(awal), key=f"fs_rute_{kunci}")
    aktif_tr = pilih != "(tidak aktif)"
    tarif = next((r.rp_ton for r in rute if r.label == pilih), 0.0)
    if pilih == "Custom":
        tarif = c[1].number_input("Tarif custom (Rp/t)", 0.0, value=float(v2.transport_rp_ton), step=5_000.0,
                                  key=f"fs_tarif_{kunci}")
    else:
        c[1].metric("Tarif rute", f"Rp {format_angka(tarif, 0)}/t")
    ganti = c[2].radio("Transport Lampiran B.5", ["Digantikan", "Ditambahkan"], index=0 if v2.transport_ganti_lampiran else 1,
                       key=f"fs_b5_{kunci}", horizontal=True, disabled=not aktif_tr)
    esk_tr = c[3].number_input("Eskalasi tarif (%/th)", 0.0, 20.0, v2.eskalasi_transport * 100, 0.1, key=f"fs_esktr_{kunci}")
    nilai_tr = {"rute_transport": pilih if aktif_tr else "", "transport_rp_ton": tarif if aktif_tr else 0.0,
                "transport_ganti_lampiran": ganti == "Digantikan", "eskalasi_transport": esk_tr / 100}
    if any(getattr(v2, k) != v for k, v in nilai_tr.items()):
        sf.ubah(lambda a: [setattr(a, k, v) for k, v in nilai_tr.items()], ("v2",))
    if rute:
        with st.expander("Tabel tarif rute (Excel)"):
            fu.tabel(pd.DataFrame([{"Asal": r.asal, "Tujuan": r.tujuan, "Tarif (Rp/t)": r.rp_ton, "Transporter": r.transporter}
                                   for r in rute]), {"Tarif (Rp/t)": 0})
    st.caption(f"Lokasi pabrik/asal pengiriman: {rute[0].asal if rute else '—'}. Versi 1 tidak memuat biaya "
               "transport terpisah; distribusi tercakup di biaya pemasaran (% penjualan).")

# ------------------------------------------------------------------ hasil OPEX
h, ket = sf.hitung_langsung(versi)
st.caption(ket)
if h is None:
    st.warning(ket, icon=":material/warning:")
    st.stop()
a = h.asumsi
B = h.baris
prod = B["Produksi garam (ton)"][1] or 1.0
pos = [
    ("Bahan baku & utilitas", "Variabel"), ("Biaya variabel per ton (HPP)", "Variabel"), ("Biaya handling produk", "Variabel"),
    ("Biaya kemasan", "Variabel"), ("Biaya proses tambahan produk", "Variabel"), ("Tenaga kerja langsung", "Tetap"),
    ("Overhead tenaga kerja", "Tetap"), ("Repair & maintenance", "Tetap"), ("Biaya tetap (lampiran)", "Tetap"),
    ("Asuransi", "Tetap"), ("Biaya pemasaran", "Beban usaha"), ("Biaya transport & distribusi", "Beban usaha"),
    ("Biaya administrasi & umum", "Beban usaha"),
]
df = pd.DataFrame([{"Pos biaya": n, "Jenis": j, "Tahun 1 (Rp juta)": B[n][1], "Tahun 2 (Rp juta)": B[n][2],
                    "Per ton garam (Rp)": B[n][1] * 1e6 / prod} for n, j in pos if abs(B[n][1]) > 0 or abs(B[n][2]) > 0])
total1 = df["Tahun 1 (Rp juta)"].sum()
df["Porsi th-1 (%)"] = 100 * df["Tahun 1 (Rp juta)"] / total1
var1 = df.loc[df["Jenis"] == "Variabel", "Tahun 1 (Rp juta)"].sum()
tetap1 = df.loc[df["Jenis"] == "Tetap", "Tahun 1 (Rp juta)"].sum()
ui.baris_kpi([
    ui.kpi("OPEX tahun 1", *fu.tile(total1), f"{format_angka(total1 * 1e6 / prod, 0)} Rp/t garam", "sim"),
    ui.kpi("Biaya variabel", *fu.tile(var1), f"{format_angka(100 * var1 / total1, 0)} % OPEX"),
    ui.kpi("Biaya tetap produksi", *fu.tile(tetap1), f"{format_angka(100 * tetap1 / total1, 0)} % OPEX"),
    ui.kpi("Tenaga kerja", format_angka(a.jumlah_pegawai, 0), "orang", f"gaji {fu.rp(a.total_gaji)}/tahun"),
])

with ui.kartu("opex-ringkas"):
    ui.judul_kartu("Gambaran besar OPEX", f"Versi {versi} · tahun 1",
                   "Biaya produksi (HPP sebelum persediaan) + beban usaha. Eskalasi tiap pos mengikuti Excel.")
    kiri, kanan = st.columns([1.35, 1], gap="medium")
    with kiri:
        fu.tabel(df, {"Tahun 1 (Rp juta)": 0, "Tahun 2 (Rp juta)": 0, "Per ton garam (Rp)": 0})
    with kanan:
        fig = go.Figure(go.Bar(x=df["Tahun 1 (Rp juta)"] / 1e3, y=df["Pos biaya"], orientation="h",
                               marker_color=[{"Variabel": ui.SERI[0], "Tetap": ui.SERI[2], "Beban usaha": ui.SERI[4]}[j]
                                             for j in df["Jenis"]]))
        fig.update_layout(xaxis_title="Rp miliar (tahun 1)", yaxis={"autorange": "reversed"})
        st.plotly_chart(ui.grafik(fig, 420, legenda_atas=False), width="stretch")
    n = a.umur_proyek
    fig = go.Figure()
    for nama in ("Bahan baku & utilitas", "Tenaga kerja langsung", "Biaya tetap (lampiran)", "Repair & maintenance",
                 "Biaya transport & distribusi"):
        if any(B[nama][1:n + 1]):
            fig.add_scatter(x=list(range(1, n + 1)), y=[x / 1e3 for x in B[nama][1:n + 1]], name=nama, mode="lines+markers")
    fig.update_layout(xaxis_title="Tahun operasi", yaxis_title="Rp miliar")
    st.plotly_chart(ui.grafik(fig, 300), width="stretch")

# ------------------------------------------------------------------ rincian bahan baku & variabel
with ui.kartu("opex-bahan"):
    ui.judul_kartu("Bahan baku, utilitas & biaya variabel", "per ton produk garam",
                   "Versi 1: konsumsi & harga Excel (dapat diubah). Versi 2: konsumsi dari BOM simulasi (ubah harga di tab "
                   "BOM langkah 3) + kemasan Excel.")
    if versi == 1:
        ed = fu.editor(f"fs_kons_v1_{kunci}", lambda: pd.DataFrame([{
            "Item": i.nama, "Satuan": i.satuan, "Konsumsi per ton": i.per_ton, "Harga (Rp/satuan)": i.harga,
            "Eskalasi (%/th)": i.eskalasi * 100} for i in t["v1"].konsumsi]),
            hide_index=True, width="stretch", disabled=["Item", "Satuan"],
            column_config={"Harga (Rp/satuan)": st.column_config.NumberColumn(format="localized", min_value=0.0),
                           "Konsumsi per ton": st.column_config.NumberColumn(format="%.4f", min_value=0.0)})
        baru = [(fu.angka(r["Konsumsi per ton"]), fu.angka(r["Harga (Rp/satuan)"]), fu.angka(r["Eskalasi (%/th)"]) / 100)
                for _, r in ed.iterrows()]
        if baru != [(i.per_ton, i.harga, i.eskalasi) for i in t["v1"].konsumsi]:
            def _set(a, baru=baru):
                for i, (k, hrg, e) in zip(a.konsumsi, baru):
                    i.per_ton, i.harga, i.eskalasi = k, hrg, e
            sf.ubah(_set, ("v1",))
            st.rerun()
        if any(i.eskalasi_sekali for i in t["v1"].konsumsi):
            st.caption("Catatan Excel: harga " + ", ".join(i.nama for i in t["v1"].konsumsi if i.eskalasi_sekali)
                       + " hanya naik sekali di tahun 2 lalu datar (rumus kolom H = G di '1. ASUMSI'); diikuti apa adanya.")
    rinci = [{"Pos": k.split(" – ", 1)[1], "Jenis": k.split(" – ", 1)[0], "Tahun 1 (Rp juta)": v[1],
              "Per ton (Rp)": v[1] * 1e6 / prod} for k, v in B.items()
             if k.split(" – ", 1)[0] in ("Bahan", "Variabel", "Distribusi", "Tetap") and v[1]]
    fu.tabel(pd.DataFrame(rinci), {"Tahun 1 (Rp juta)": 1, "Per ton (Rp)": 0}, height=min(36 * len(rinci) + 40, 560))
    c = st.columns(3)
    hnd = c[0].number_input("Handling produk (Rp/t)", 0.0, value=float(t["v1"].handling_rp_ton), step=50.0, key=f"fs_hnd_{kunci}")
    kms = c[1].number_input("Kemasan (karung, benang, palet) (Rp/t)", 0.0, value=float(t["v1"].kemasan_rp_ton), step=500.0,
                            key=f"fs_kms_{kunci}", help="0 = kemasan sudah tercakup di packing bag")
    if (hnd, kms) != (t["v1"].handling_rp_ton, t["v1"].kemasan_rp_ton):
        sf.ubah(lambda a: (setattr(a, "handling_rp_ton", hnd), setattr(a, "kemasan_rp_ton", kms)))
        st.rerun()
    if versi == 2:
        bag = [i for i in t["v2"].per_ton if "bagging" in (i.kelompok + i.nama).lower()]
        if bag:
            on = c[2].toggle("Bagging & warehousing (Lampiran B.4)", value=bag[0].rp_per_ton > 0, key=f"fs_bag_{kunci}")
            asal = st.session_state.setdefault(f"fs_bag_asal_{kunci}", bag[0].rp_per_ton or 33_000.0)
            if on != (bag[0].rp_per_ton > 0):
                sf.ubah(lambda a: [setattr(i, "rp_per_ton", asal if on else 0.0) for i in a.per_ton
                                   if "bagging" in (i.kelompok + i.nama).lower()], ("v2",))
                st.rerun()
