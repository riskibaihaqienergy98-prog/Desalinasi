"""Langkah 2 · Produk — daftar produk, harga jual, spesifikasi (dapat diedit; sumber awal sheet PRODUK Excel)."""
import pandas as pd
import streamlit as st

from core import fs_ui as fu
from core import sesi_fs as sf
from core import ui
from core.fs_model import Produk
from core.tampilan import format_angka

KATEGORI = ["Garam", "Air", "Mineral"]

fu.kepala(2, "Produk", "Daftar produk yang dijual, harga, volume per tahun, dan spesifikasi acuan. Harga garam dan air "
          "dapat diatur bebas; produk lain (mineral, garam farmasi, AMDK) dapat ditambahkan.")
s = sf.keadaan()
fu.bar_skenario(versi=False)
fu.kartu_excel("produk")
t = sf.target()
produk = t["v1"].produk


def _df(daftar: list[Produk]) -> pd.DataFrame:
    return pd.DataFrame([{
        "Aktif": p.aktif, "Nama produk": p.nama, "Kategori": p.kategori, "Satuan": p.satuan, "Volume / tahun": p.volume,
        "Harga (Rp/satuan)": p.harga, "Eskalasi harga (%/th)": p.eskalasi * 100,
        "Biaya proses tambahan (Rp/satuan)": p.biaya_proses, "Standar spesifikasi": p.standar, "Sumber harga": p.sumber,
    } for p in daftar])


def _dari_df(df: pd.DataFrame) -> list[Produk]:
    out = []
    for _, r in df.iterrows():
        if pd.isna(r["Nama produk"]) or not str(r["Nama produk"]).strip():
            continue
        out.append(Produk(
            nama=str(r["Nama produk"]).strip(), kategori=r["Kategori"] if r["Kategori"] in KATEGORI else "Garam", satuan="" if pd.isna(r["Satuan"]) else str(r["Satuan"]),
            volume=fu.angka(r["Volume / tahun"]), harga=fu.angka(r["Harga (Rp/satuan)"]),
            eskalasi=fu.angka(r["Eskalasi harga (%/th)"]) / 100, biaya_proses=fu.angka(r["Biaya proses tambahan (Rp/satuan)"]),
            aktif=bool(r["Aktif"]) if not pd.isna(r["Aktif"]) else True, standar="" if pd.isna(r["Standar spesifikasi"]) else str(r["Standar spesifikasi"]),
            sumber="Input pengguna" if pd.isna(r["Sumber harga"]) else str(r["Sumber harga"]),
        ))
    return out


with ui.kartu("produk-daftar"):
    ui.judul_kartu("Daftar produk & harga", f"{sum(p.aktif for p in produk)} aktif",
                   "Ubah langsung di tabel (centang Aktif untuk memasukkan ke pendapatan). Volume garam aktif = kapasitas "
                   "produksi FS dan dasar konsumsi bahan baku per ton. Perubahan berlaku untuk Versi 1 dan Versi 2.")
    ed = fu.editor(
        f"fs_produk_{sf.kunci_widget()}", lambda: _df(produk), num_rows="dynamic", hide_index=True, width="stretch",
        column_config={
            "Kategori": st.column_config.SelectboxColumn(options=KATEGORI, required=True),
            "Volume / tahun": st.column_config.NumberColumn(format="localized", min_value=0.0),
            "Harga (Rp/satuan)": st.column_config.NumberColumn(format="localized", min_value=0.0),
            "Eskalasi harga (%/th)": st.column_config.NumberColumn(format="%.2f"),
            "Biaya proses tambahan (Rp/satuan)": st.column_config.NumberColumn(format="localized", min_value=0.0),
            "Standar spesifikasi": st.column_config.TextColumn(width="medium"),
        })
    baru = _dari_df(ed)
    if baru != produk:
        sf.ubah(lambda a: setattr(a, "produk", [Produk(**vars(p)) for p in baru]))
        produk = baru

aktif = [p for p in produk if p.aktif]
garam = sum(p.volume for p in aktif if p.kategori == "Garam")
pend = {k: sum(p.volume * p.harga for p in aktif if p.kategori == k) / 1e6 for k in KATEGORI}
total = sum(pend.values())
ui.baris_kpi([
    ui.kpi("Kapasitas garam", format_angka(garam / 1000, 0), "ribu t/tahun", "volume produk garam aktif", "sim"),
    ui.kpi("Harga rata-rata garam", format_angka(pend["Garam"] * 1e6 / garam if garam else 0, 0), "Rp/t", "tertimbang volume"),
    ui.kpi("Pendapatan potensial th-1", *fu.tile(total), f"garam {format_angka(100 * pend['Garam'] / total if total else 0, 0)} %"),
    ui.kpi("Produk aktif", str(len(aktif)), "produk", ", ".join(sorted({p.kategori for p in aktif})) or "–"),
])

with ui.kartu("produk-kategori"):
    ui.judul_kartu("Ringkasan per kategori", "produk aktif, sebelum utilisasi & sensitivitas")
    fu.tabel(pd.DataFrame([{
        "Kategori": k,
        "Volume aktif": sum(p.volume for p in aktif if p.kategori == k),
        "Satuan": next((p.satuan for p in aktif if p.kategori == k), "-"),
        "Pendapatan th-1 (Rp juta)": pend[k],
        "Porsi (%)": 100 * pend[k] / total if total else 0,
    } for k in KATEGORI]), {"Volume aktif": 0, "Pendapatan th-1 (Rp juta)": 0})
    r = (s["skenario"].get(s["aktif"]) or {}).get("rantai") if s["aktif"] else st.session_state.get("rantai")
    if r is not None and r.get("skenario") is not None:
        tgt = r["skenario"].target_nacl_t_thn
        if abs(tgt - garam) > 1:
            st.caption(f"Catatan: target simulasi WaterTAP {format_angka(tgt, 0)} t/tahun, sedangkan volume garam FS "
                       f"{format_angka(garam, 0)} t/tahun. BOM Versi 2 dihitung pada volume garam FS.")

spes = s["excel"].spesifikasi if s["excel"] else []
with ui.kartu("produk-spek"):
    ui.judul_kartu("Spesifikasi standar acuan", "SNI / Permenperin" if spes else "tersedia setelah Excel diunggah",
                   "Batas mutu per standar dari sheet PRODUK. Kolom yang tampil mengikuti standar yang dipilih produk aktif.")
    if spes:
        df = pd.DataFrame(spes)
        dipakai = [p.standar for p in aktif if p.standar and p.standar in df.columns]
        pilih = st.multiselect("Standar ditampilkan", [c for c in df.columns if c not in ("Parameter", "Satuan", "Batas")],
                               default=dipakai, key="fs_spek_pilih")
        st.dataframe(df[["Parameter", "Satuan", "Batas"] + pilih].astype(str), hide_index=True, width="stretch")
    else:
        st.caption("Unggah Excel untuk menampilkan tabel spesifikasi. Spesifikasi air & mineral belum diisi di Excel.")
