"""Langkah 5 · OPEX — bagian INPUT (bahan baku & utilitas, handling & kemasan, organisasi & gaji, persentase biaya,
Lampiran V2, transport) lalu HASIL (OPEX per pos, per item, tenaga kerja)."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import fs_bom
from core import fs_ui as fu
from core import sesi_fs as sf
from core import ui
from core.fs_model import Jabatan, KomponenBiaya
from core.tampilan import format_angka

fu.kepala(5, "OPEX", "Biaya operasi mengikuti struktur Excel: bahan baku & utilitas, handling, kemasan, tenaga kerja, "
          "overhead, pemeliharaan, asuransi, pemasaran, transport & distribusi, administrasi. Bagian INPUT berisi isian "
          "yang dapat diubah; bagian HASIL dihitung otomatis.")
s = sf.keadaan()
versi = fu.bar_skenario()
fu.wajib_skenario()
t = sf.target()
kunci = sf.kunci_widget()
pakai_bom = versi == 2 and sf.v2_pakai_bom()
vk = f"v{versi}"
tv = t[vk]
org = t["v1"].organisasi

fu.bagian("INPUT", f"Input OPEX · Versi {versi}",
          "Versi 1: konsumsi & harga Excel. Versi 2: "
          + ("konsumsi & harga bahan baku/utilitas dari BOM simulasi, biaya tetap teknologi dari BOM, ditambah pos Excel "
             "yang tidak ada di BOM (packing, bagging, transport, organisasi)." if pakai_bom
             else "simulasi belum dijalankan → Lampiran Excel."))

# ------------------------------------------------------------------ 1. bahan baku & utilitas
with ui.kartu("opex-bahan-input"):
    ui.judul_kartu("1. Bahan baku & utilitas", "konsumsi per ton × harga × eskalasi",
                   "Konsumsi per ton garam, harga awal, dan kenaikan harga per tahun (tabel konsumsi Excel INPUT).")
    if pakai_bom:
        idx = [k for k, i in enumerate(tv.konsumsi) if "packing" in i.nama.lower()]
        st.caption("Air laut, steam, listrik, make-up water, CNG, dan bahan kimia memakai konsumsi & harga BOM simulasi "
                   "(ubah di langkah 3 › tab BOM; rinciannya di bagian HASIL). Yang diisi di sini: packing bag dari Excel.")
    else:
        idx = list(range(len(tv.konsumsi)))
    if idx:
        ed = fu.editor(f"fs_kons_{vk}_{'bom' if pakai_bom else 'xl'}_{kunci}", lambda: pd.DataFrame([{
            "Item": tv.konsumsi[k].nama, "Satuan": tv.konsumsi[k].satuan, "Konsumsi per ton": tv.konsumsi[k].per_ton,
            "Harga (Rp/satuan)": tv.konsumsi[k].harga, "Eskalasi (%/th)": tv.konsumsi[k].eskalasi * 100} for k in idx]),
            hide_index=True, width="stretch", disabled=["Item", "Satuan"],
            column_config={"Harga (Rp/satuan)": st.column_config.NumberColumn(format="localized", min_value=0.0),
                           "Konsumsi per ton": st.column_config.NumberColumn(format="%.4f", min_value=0.0),
                           "Eskalasi (%/th)": st.column_config.NumberColumn(format="%.2f")})
        baru = [(fu.angka(r["Konsumsi per ton"]), fu.angka(r["Harga (Rp/satuan)"]), fu.angka(r["Eskalasi (%/th)"]) / 100)
                for _, r in ed.iterrows()]
        if baru != [(tv.konsumsi[k].per_ton, tv.konsumsi[k].harga, tv.konsumsi[k].eskalasi) for k in idx]:
            def _set(a, baru=baru, idx=idx):
                for k, (kon, hrg, e) in zip(idx, baru):
                    a.konsumsi[k].per_ton, a.konsumsi[k].harga, a.konsumsi[k].eskalasi = kon, hrg, e
            sf.ubah(_set, (vk,))
        sekali = [tv.konsumsi[k].nama for k in idx if tv.konsumsi[k].eskalasi_sekali]
        if sekali:
            st.caption("Catatan Excel: harga " + ", ".join(sekali) + " hanya naik sekali di tahun 2 lalu datar (rumus "
                       "kolom H = G di sheet asumsi); diikuti apa adanya.")
    elif not pakai_bom:
        st.caption("Belum ada item konsumsi. Unggah Excel FS atau jalankan simulasi (Versi 2 memakai BOM).")


# ------------------------------------------------------------------ 2. handling & kemasan
def _komponen(judul: str, attr: str, fallback: str, satuan_harga: str, per_ton: bool):
    daftar = getattr(tv, attr)
    if not daftar:
        x = st.number_input(f"{judul} (Rp/t)", 0.0, value=float(getattr(tv, fallback)), step=100.0,
                            key=f"fs_{fallback}_{kunci}")
        if x != getattr(tv, fallback):
            sf.ubah(lambda a: setattr(a, fallback, x))
        return
    kol = {"Komponen": [k.nama for k in daftar]}
    if per_ton:
        kol |= {"Jumlah per ton": [k.jumlah for k in daftar], "Satuan": [k.satuan for k in daftar]}
    kol |= {f"Harga ({satuan_harga})": [k.harga for k in daftar], "Aktif": [k.aktif for k in daftar]}
    ed = fu.editor(f"fs_{attr}_{kunci}", lambda: pd.DataFrame(kol), hide_index=True, width="stretch",
                   disabled=["Komponen", "Satuan"],
                   column_config={f"Harga ({satuan_harga})": st.column_config.NumberColumn(format="localized", min_value=0.0),
                                  "Jumlah per ton": st.column_config.NumberColumn(format="%.4f", min_value=0.0)})
    baru = [KomponenBiaya(k.nama, fu.angka(r["Jumlah per ton"]) if per_ton else k.jumlah,
                          fu.angka(r[f"Harga ({satuan_harga})"]), k.satuan, bool(r["Aktif"]))
            for k, (_, r) in zip(daftar, ed.iterrows())]
    if baru != daftar:
        sf.ubah(lambda a: setattr(a, attr, [KomponenBiaya(**vars(k)) for k in baru]))


with ui.kartu("opex-handling"):
    ui.judul_kartu("2. Handling & kemasan produk", "berlaku V1 & V2",
                   "Handling: biaya alat Rp/jam ÷ (kapasitas ÷ jam efektif) = Rp/ton. Kemasan: jumlah per ton × harga "
                   "(karung, benang, palet; non aktif bila sudah tercakup di packing bag).")
    kiri, kanan = st.columns(2, gap="medium")
    with kiri:
        ui.label_bagian("Biaya handling produk")
        _komponen("Handling produk", "komponen_handling", "handling_rp_ton", "Rp/jam", False)
        a_h = t[vk]
        if a_h.komponen_handling:
            tj = a_h.kapasitas_garam_efektif / a_h.jam_operasi if a_h.jam_operasi else 0
            st.caption(f"= Rp {format_angka(a_h.handling_efektif, 0)}/t (kapasitas {format_angka(tj, 1)} t/jam; ubah "
                       "kapasitas & jam efektif di langkah 2 · Produk).")
    with kanan:
        ui.label_bagian("Biaya pengemasan")
        _komponen("Kemasan", "komponen_kemasan", "kemasan_rp_ton", "Rp/satuan", True)
        if t[vk].komponen_kemasan:
            st.caption(f"= Rp {format_angka(t[vk].kemasan_efektif, 0)}/t garam.")

# ------------------------------------------------------------------ 3. organisasi & gaji
with ui.kartu("opex-org"):
    ui.judul_kartu("3. Struktur organisasi & gaji", f"{format_angka(sum(j.jumlah for j in org if j.aktif), 0)} orang aktif",
                   "Jabatan, jumlah, dan gaji dapat diubah/ditambah (berlaku V1 & V2). Centang 'Aktif' = jabatan dihitung di "
                   "jumlah pegawai pabrik (mis. Direksi/Kadiv non aktif seperti Excel); gaji semua jabatan tetap masuk biaya — "
                   "isi jumlah 0 untuk menghapus biayanya. Biaya pegawai V1 & V2 memakai tabel ini (BOM tidak menghitung "
                   "operator). Gaji per tahun = jumlah × gaji/bulan × kali gaji (12 bulan + THR/bonus).")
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

# ------------------------------------------------------------------ 4. persentase biaya
with ui.kartu("opex-persen"):
    ui.judul_kartu("4. Persentase biaya operasional", "Excel INPUT · Biaya operasional")
    a0 = t["v1"]
    c = st.columns(3)
    esk = c[0].number_input("Kenaikan gaji (%/tahun)", 0.0, 50.0, a0.eskalasi_gaji * 100, 0.5, key=f"fs_eskgaji_{kunci}")
    ovh = c[1].number_input("Overhead tenaga kerja (% gaji)", 0.0, 200.0, a0.overhead_tk * 100, 1.0, key=f"fs_ovh_{kunci}")
    adm = c[2].number_input("Administrasi & umum (% gaji)", 0.0, 200.0, a0.admin_pct * 100, 1.0, key=f"fs_adm_{kunci}")
    c = st.columns(3)
    pms = c[0].number_input("Pemasaran & distribusi (% penjualan garam)", 0.0, 50.0, a0.pemasaran_pct * 100, 0.25,
                            key=f"fs_pms_{kunci}")
    asr = c[1].number_input("Asuransi (% EPC)", 0.0, 10.0, a0.asuransi_pct * 100, 0.05, format="%.2f",
                            key=f"fs_asr_{kunci}", help="Dihitung sekali (V1 & V2).")
    nilai = {"eskalasi_gaji": esk / 100, "overhead_tk": ovh / 100, "admin_pct": adm / 100, "pemasaran_pct": pms / 100,
             "asuransi_pct": asr / 100}
    if any(abs(getattr(a0, k) - v) > 1e-12 for k, v in nilai.items()):
        sf.ubah(lambda a: [setattr(a, k, v) for k, v in nilai.items()])
    if versi == 1:
        rm = c[2].number_input("Repair & maintenance (% EPC)", 0.0, 50.0, t["v1"].rm_pct * 100, 0.5,
                               key=f"fs_rm_{kunci}", help="Khusus Versi 1 (Excel INPUT).")
        if abs(rm / 100 - t["v1"].rm_pct) > 1e-12:
            sf.ubah(lambda a: setattr(a, "rm_pct", rm / 100), ("v1",))
    else:
        c[2].caption("Versi 2: pemeliharaan dari " + ("BOM (biaya tetap teknologi)." if pakai_bom else
                                                       "Lampiran C (Maintenance Cost)."))

# ------------------------------------------------------------------ 5. lampiran V2
if versi == 2 and (t["v2"].per_ton or t["v2"].tetap):
    v2 = t["v2"]
    with ui.kartu("opex-lampiran"):
        ui.judul_kartu("5. Lampiran Versi 2", "B: variabel Rp/ton · C: tetap Rp juta/tahun",
                       "Nilai, eskalasi, dan kolom Dipakai (1/0) Lampiran Excel."
                       + (" Dengan simulasi, Lampiran B hanya bagging & transport yang dipakai; Lampiran C diganti biaya "
                          "tetap BOM." if pakai_bom else ""))
        tab_b, tab_c = st.tabs(["B. Variabel (Lampiran 1)", "C. Tetap (Lampiran 2)"])
        with tab_b:
            def _status_b(i):
                if pakai_bom and not fs_bom.POLA_NON_BOM.search(i.kelompok or i.nama):
                    return "diganti BOM"
                if v2.rute_transport and v2.transport_ganti_lampiran and "transport" in (i.kelompok + i.nama).lower():
                    return "diganti tarif rute"
                return "dipakai" if i.aktif else "tidak dipakai"
            ed = fu.editor(f"fs_lampb_{kunci}", lambda: pd.DataFrame([{
                "Kelompok": i.kelompok, "Item": i.nama, "Rp/ton": i.rp_per_ton, "Eskalasi (%/th)": i.eskalasi * 100,
                "Dipakai": i.aktif} for i in v2.per_ton]), hide_index=True, width="stretch",
                disabled=["Kelompok", "Item"],
                column_config={"Rp/ton": st.column_config.NumberColumn(format="localized", min_value=0.0),
                               "Eskalasi (%/th)": st.column_config.NumberColumn(format="%.2f")})
            baru_b = [(fu.angka(r["Rp/ton"]), fu.angka(r["Eskalasi (%/th)"]) / 100, bool(r["Dipakai"])) for _, r in ed.iterrows()]
            if baru_b != [(i.rp_per_ton, i.eskalasi, i.aktif) for i in v2.per_ton]:
                def _b(a, baru=baru_b):
                    for i, (rp_, e, on) in zip(a.per_ton, baru):
                        i.rp_per_ton, i.eskalasi, i.aktif = rp_, e, on
                sf.ubah(_b, ("v2",))
            lain = [f"{i.nama} — {_status_b(i)}" for i in t["v2"].per_ton if _status_b(i) != "dipakai"]
            st.caption("Item tidak dihitung: " + "; ".join(lain) if lain else "Semua item Lampiran B dipakai.")
        with tab_c:
            if pakai_bom:
                st.caption("Simulasi aktif: Lampiran C tidak dipakai (diganti biaya tetap BOM: pemeliharaan, penggantian "
                           "membran, cartridge, lain-lain). Nilai di bawah tetap disimpan untuk Versi 2 tanpa simulasi.")
            ed = fu.editor(f"fs_lampc_{kunci}", lambda: pd.DataFrame([{
                "Kelompok": i.kelompok, "Item": i.nama, "Rp juta/tahun": i.rp_juta, "Eskalasi (%/th)": i.eskalasi * 100,
                "Dipakai": i.aktif} for i in v2.tetap]), hide_index=True, width="stretch",
                disabled=["Kelompok", "Item"],
                column_config={"Rp juta/tahun": st.column_config.NumberColumn(format="localized", min_value=0.0),
                               "Eskalasi (%/th)": st.column_config.NumberColumn(format="%.2f")})
            baru_c = [(fu.angka(r["Rp juta/tahun"]), fu.angka(r["Eskalasi (%/th)"]) / 100, bool(r["Dipakai"]))
                      for _, r in ed.iterrows()]
            if baru_c != [(i.rp_juta, i.eskalasi, i.aktif) for i in v2.tetap]:
                def _c(a, baru=baru_c):
                    for i, (rp_, e, on) in zip(a.tetap, baru):
                        i.rp_juta, i.eskalasi, i.aktif = rp_, e, on
                sf.ubah(_c, ("v2",))
            st.caption("Asuransi Lampiran C tidak dipakai: asuransi dihitung sekali sebagai % EPC (input 4).")

# ------------------------------------------------------------------ 6. transport (V2)
data = s["excel"]
if versi == 2:
    with ui.kartu("opex-transport"):
        ui.judul_kartu("6. Transport & distribusi ke pelanggan", "Versi 2",
                       "Rute dari tabel tarif transport + bongkar muat Excel (asal pabrik). Tarif rute bisa menggantikan atau "
                       "ditambahkan ke 'Transport to Client' Lampiran B.5. Masuk biaya transport & distribusi (di bawah "
                       "laba kotor).")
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
        ganti = c[2].radio("Transport Lampiran B.5", ["Digantikan", "Ditambahkan"],
                           index=0 if v2.transport_ganti_lampiran else 1, key=f"fs_b5_{kunci}", horizontal=True,
                           disabled=not aktif_tr)
        esk_tr = c[3].number_input("Eskalasi tarif (%/th)", 0.0, 20.0, v2.eskalasi_transport * 100, 0.1,
                                   key=f"fs_esktr_{kunci}")
        nilai_tr = {"rute_transport": pilih if aktif_tr else "", "transport_rp_ton": tarif if aktif_tr else 0.0,
                    "transport_ganti_lampiran": ganti == "Digantikan", "eskalasi_transport": esk_tr / 100}
        if any(getattr(v2, k) != v for k, v in nilai_tr.items()):
            sf.ubah(lambda a: [setattr(a, k, v) for k, v in nilai_tr.items()], ("v2",))
        if rute:
            with st.expander("Tabel tarif rute (Excel)"):
                fu.tabel(pd.DataFrame([{"Asal": r.asal, "Tujuan": r.tujuan, "Tarif (Rp/t)": r.rp_ton,
                                        "Transporter": r.transporter} for r in rute]), {"Tarif (Rp/t)": 0})
        st.caption(f"Lokasi pabrik/asal pengiriman: {rute[0].asal if rute else '—'}.")
else:
    st.caption("Versi 1 tidak memuat biaya transport terpisah; distribusi tercakup di biaya pemasaran (% penjualan). "
               "Lampiran & transport rute ada di Versi 2.")

# ================================================================== HASIL
fu.bagian("HASIL", f"Hasil OPEX · Versi {versi}", "Dihitung otomatis dari input di atas.")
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
    ui.kpi("Tenaga kerja", format_angka(a.jumlah_pegawai, 0), "orang aktif", f"gaji {fu.rp(a.total_gaji)}/tahun"),
])

with ui.kartu("opex-ringkas"):
    ui.judul_kartu("Gambaran besar OPEX", f"Versi {versi} · tahun 1",
                   "Biaya produksi (HPP sebelum persediaan) + beban usaha. Eskalasi tiap pos mengikuti input.")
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

with ui.kartu("opex-bahan"):
    ui.judul_kartu("Rincian bahan baku, utilitas & biaya per item", "tahun 1",
                   "Konsumsi & harga yang dipakai perhitungan (Versi 2 dengan simulasi: dari BOM) dan biaya per item.")
    if a.konsumsi:
        ui.label_bagian("Bahan baku & utilitas dipakai")
        fu.tabel(pd.DataFrame([{
            "Item": i.nama, "Satuan": i.satuan, "Konsumsi per ton": i.per_ton, "Harga (Rp/satuan)": i.harga,
            "Eskalasi (%/th)": i.eskalasi * 100, "Biaya per ton garam (Rp)": i.per_ton * i.harga, "Sumber": i.sumber or a.sumber_data,
        } for i in a.konsumsi]), {"Konsumsi per ton": 4, "Harga (Rp/satuan)": 0, "Eskalasi (%/th)": 2,
                                  "Biaya per ton garam (Rp)": 0})
    ui.label_bagian("Biaya per item")
    rinci = [{"Pos": k.split(" – ", 1)[1], "Jenis": k.split(" – ", 1)[0], "Tahun 1 (Rp juta)": v[1],
              "Per ton (Rp)": v[1] * 1e6 / prod} for k, v in B.items()
             if k.split(" – ", 1)[0] in ("Bahan", "Variabel", "Distribusi", "Tetap") and v[1]]
    rinci += [{"Pos": "Handling produk", "Jenis": "Variabel", "Tahun 1 (Rp juta)": B["Biaya handling produk"][1],
               "Per ton (Rp)": a.handling_efektif},
              {"Pos": "Kemasan (karung, benang, palet)", "Jenis": "Variabel", "Tahun 1 (Rp juta)": B["Biaya kemasan"][1],
               "Per ton (Rp)": a.kemasan_efektif}]
    rinci = [r for r in rinci if r["Tahun 1 (Rp juta)"]]
    fu.tabel(pd.DataFrame(rinci), {"Tahun 1 (Rp juta)": 1, "Per ton (Rp)": 0}, height=min(36 * len(rinci) + 40, 560))

with ui.kartu("opex-org-hasil"):
    total_gaji = sum(j.gaji_tahun_juta for j in org)
    ui.judul_kartu("Tenaga kerja & gaji", f"{format_angka(sum(j.jumlah for j in org if j.aktif), 0)} orang aktif · "
                   f"{fu.rp(total_gaji)}/tahun")
    df_org = pd.DataFrame([{"Jabatan": j.nama, "Status": "aktif" if j.aktif else "non aktif", "Jumlah": j.jumlah,
                            "Gaji per tahun (Rp juta)": j.gaji_tahun_juta,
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
               f"(semua jabatan). Overhead TK {fu.rp(B['Overhead tenaga kerja'][1])}, administrasi & umum "
               f"{fu.rp(B['Biaya administrasi & umum'][1])} di tahun 1.")
