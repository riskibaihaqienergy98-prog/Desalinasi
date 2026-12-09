"""Langkah 2 · Produk — mengikuti sheet PRODUK Excel: input (kapasitas, daftar produk & harga, spesifikasi air/mineral)
lalu hasil (ringkasan per kategori + cek kapasitas, spesifikasi per produk, perhitungan per tahun, referensi spesifikasi)."""
import pandas as pd
import streamlit as st

from core import fs_model as fm
from core import fs_ui as fu
from core import sesi_fs as sf
from core import ui
from core.fs_model import Produk
from core.tampilan import format_angka

KATEGORI = ["Garam", "Air", "Mineral"]
KOLOM_SPEK = ["Parameter", "Satuan", "Syarat", "Batas standar", "Standar / sumber", "Kualitas rencana"]
INFO_SPEK = ("Kelompok", "Syarat", "Parameter", "Satuan")

fu.kepala(2, "Produk", "Mengikuti sheet PRODUK Excel. Bagian INPUT: kapasitas pabrik, daftar produk & harga jual, "
          "spesifikasi air/mineral. Bagian HASIL: ringkasan per kategori, cek kapasitas, spesifikasi per produk, "
          "pendapatan per tahun, dan referensi spesifikasi garam.")
s = sf.keadaan()
fu.bar_skenario(versi=False)
fu.kartu_excel("produk")
t = sf.target()
a1 = t["v1"]
produk = a1.produk
kunci = sf.kunci_widget()
spes = s["excel"].spesifikasi if s["excel"] else []
grup_spes = s["excel"].spesifikasi_grup if s["excel"] else {}
standar_ada = [k for k in (spes[0] if spes else {}) if k not in INFO_SPEK]

fu.bagian("INPUT", "Input produk", "Isian yang dapat diubah (sel kuning di Excel). Perubahan berlaku untuk Versi 1 dan Versi 2.")

# ------------------------------------------------------------------ input: kapasitas & operasi
with ui.kartu("produk-kapasitas"):
    ui.judul_kartu("Kapasitas pabrik & operasi", "Produksi & operasi",
                   "Kapasitas dipakai untuk cek volume produk dan dasar biaya handling (Rp/jam ÷ ton/jam). "
                   "Kapasitas 0 = sama dengan volume produk garam aktif.")
    c = st.columns(3)
    kap = c[0].number_input("Kapasitas produksi garam (t/tahun)", 0.0, value=float(a1.kapasitas_garam), step=10_000.0,
                            format="%.0f", key=f"fs_kap_garam_{kunci}")
    kap_air = c[1].number_input("Kapasitas produksi air tawar (m³/tahun)", 0.0, value=float(a1.kapasitas_air),
                                step=100_000.0, format="%.0f", key=f"fs_kap_air_{kunci}")
    jam = c[2].number_input("Jam efektif operasi (jam/tahun)", 1.0, 8784.0, float(a1.jam_operasi), 100.0,
                            key=f"fs_jam_{kunci}")
    if (kap, kap_air, jam) != (a1.kapasitas_garam, a1.kapasitas_air, a1.jam_operasi):
        sf.ubah(lambda a: (setattr(a, "kapasitas_garam", kap), setattr(a, "kapasitas_air", kap_air),
                           setattr(a, "jam_operasi", jam)))


# ------------------------------------------------------------------ input: A. daftar produk
def _df(daftar: list[Produk]) -> pd.DataFrame:
    return pd.DataFrame([{
        "Aktif": p.aktif, "Nama produk": p.nama, "Kategori": p.kategori, "Satuan": p.satuan, "Volume / tahun": p.volume,
        "Harga referensi (Rp/satuan)": p.harga_referensi, "Sumber harga referensi": p.sumber,
        "Harga dipakai (Rp/satuan)": p.harga, "Eskalasi harga (%/th)": p.eskalasi * 100,
        "Biaya proses tambahan (Rp/satuan)": p.biaya_proses, "Standar spesifikasi acuan": p.standar,
    } for p in daftar])


def _teks(x) -> str:
    return "" if x is None or pd.isna(x) else str(x).strip()


def _dari_df(df: pd.DataFrame) -> list[Produk]:
    out = []
    for _, r in df.iterrows():
        if not _teks(r["Nama produk"]):
            continue
        out.append(Produk(
            nama=_teks(r["Nama produk"]), kategori=r["Kategori"] if r["Kategori"] in KATEGORI else "Garam",
            satuan=_teks(r["Satuan"]), volume=fu.angka(r["Volume / tahun"]), harga=fu.angka(r["Harga dipakai (Rp/satuan)"]),
            eskalasi=fu.angka(r["Eskalasi harga (%/th)"]) / 100,
            biaya_proses=fu.angka(r["Biaya proses tambahan (Rp/satuan)"]),
            aktif=bool(r["Aktif"]) if not pd.isna(r["Aktif"]) else True, standar=_teks(r["Standar spesifikasi acuan"]),
            sumber=_teks(r["Sumber harga referensi"]) or "Input pengguna",
            harga_referensi=fu.angka(r["Harga referensi (Rp/satuan)"]),
        ))
    return out


with ui.kartu("produk-daftar"):
    ui.judul_kartu("A. Daftar produk & harga jual", f"{sum(p.aktif for p in produk)} aktif dari {len(produk)}",
                   "Centang Aktif untuk memasukkan produk ke pendapatan. Harga dipakai = harga yang masuk perhitungan; "
                   "harga referensi & sumbernya sebagai pembanding. Volume garam aktif = kapasitas produksi FS dan dasar "
                   "konsumsi bahan baku per ton. Pilih standar spesifikasi acuan untuk tiap produk.")
    kolom_std = (st.column_config.SelectboxColumn(options=[""] + standar_ada, width="medium") if standar_ada
                 else st.column_config.TextColumn(width="medium"))
    ed = fu.editor(
        f"fs_produk_{kunci}", lambda: _df(produk), num_rows="dynamic", hide_index=True, width="stretch",
        column_config={
            "Kategori": st.column_config.SelectboxColumn(options=KATEGORI, required=True),
            "Volume / tahun": st.column_config.NumberColumn(format="localized", min_value=0.0),
            "Harga referensi (Rp/satuan)": st.column_config.NumberColumn(format="localized", min_value=0.0),
            "Harga dipakai (Rp/satuan)": st.column_config.NumberColumn(format="localized", min_value=0.0),
            "Eskalasi harga (%/th)": st.column_config.NumberColumn(format="%.2f"),
            "Biaya proses tambahan (Rp/satuan)": st.column_config.NumberColumn(format="localized", min_value=0.0),
            "Standar spesifikasi acuan": kolom_std,
        })
    baru = _dari_df(ed)
    if baru != produk:
        sf.ubah(lambda a: setattr(a, "produk", [Produk(**vars(p)) for p in baru]))
        produk = baru


# ------------------------------------------------------------------ input: F & G spesifikasi air / mineral
def _df_spek(baris: list[dict]) -> pd.DataFrame:
    return pd.DataFrame([{k: str(r.get(k, "")) for k in KOLOM_SPEK} for r in baris], columns=KOLOM_SPEK, dtype=str)


with ui.kartu("produk-spek-input"):
    ui.judul_kartu("F–G. Spesifikasi air & mineral", "isian mutu",
                   "Isi parameter mutu, syarat (min/maks), batas standar, dan kualitas rencana; hasil cek tampil di bagian "
                   "HASIL. Tabel ini masih kosong di Excel dan dapat diisi di sini (tambah baris di bawah tabel).")
    tab_air, tab_min = st.tabs(["F. Air minum / air industri", "G. Mineral (Mg, K, dll.)"])
    for tab, attr, nama in ((tab_air, "spek_air", "air"), (tab_min, "spek_mineral", "mineral")):
        with tab:
            ed = fu.editor(f"fs_spek_{nama}_{kunci}", lambda attr=attr: _df_spek(getattr(a1, attr)), num_rows="dynamic",
                           hide_index=True, width="stretch",
                           column_config={"Syarat": st.column_config.SelectboxColumn(options=["min", "maks"]),
                                          "Parameter": st.column_config.TextColumn(width="medium")})
            rows = [{k: _teks(r[k]) for k in KOLOM_SPEK} for _, r in ed.iterrows() if _teks(r["Parameter"])]
            if rows != getattr(a1, attr):
                sf.ubah(lambda a, attr=attr, rows=rows: setattr(a, attr, [dict(x) for x in rows]))

# ================================================================== HASIL
fu.bagian("HASIL", "Hasil produk", "Dihitung otomatis dari input di atas (sebelum utilisasi & sensitivitas).")
aktif = [p for p in produk if p.aktif]
garam = sum(p.volume for p in aktif if p.kategori == "Garam")
air = sum(p.volume for p in aktif if p.kategori == "Air")
pend = {k: sum(p.volume * p.harga for p in aktif if p.kategori == k) / 1e6 for k in KATEGORI}
total = sum(pend.values())
kap_g = a1.kapasitas_garam or garam
cek_ok = garam <= kap_g + 1e-6
ui.baris_kpi([
    ui.kpi("Volume garam aktif", format_angka(garam / 1000, 0), "ribu t/tahun",
           f"kapasitas {format_angka(kap_g / 1000, 0)} ribu t", "ok" if cek_ok else "warn"),
    ui.kpi("Harga rata-rata garam", format_angka(pend["Garam"] * 1e6 / garam if garam else 0, 0), "Rp/t", "tertimbang volume"),
    ui.kpi("Pendapatan potensial th-1", *fu.tile(total), f"garam {format_angka(100 * pend['Garam'] / total if total else 0, 0)} %"),
    ui.kpi("Produk aktif", str(len(aktif)), "produk", ", ".join(sorted({p.kategori for p in aktif})) or "–"),
])

with ui.kartu("produk-kategori"):
    ui.judul_kartu("A–B. Pendapatan per produk & ringkasan per kategori", fu.rp(total) + " · tahun 1")
    fu.tabel(pd.DataFrame([{
        "Produk": p.nama, "Status": "aktif" if p.aktif else "non aktif", "Kategori": p.kategori, "Volume / tahun": p.volume,
        "Satuan": p.satuan, "Harga dipakai (Rp/satuan)": p.harga,
        "Selisih vs referensi (%)": 100 * (p.harga / p.harga_referensi - 1) if p.harga_referensi else None,
        "Pendapatan potensial th-1 (Rp juta)": p.volume * p.harga / 1e6 if p.aktif else 0.0,
    } for p in produk]), {"Volume / tahun": 0, "Harga dipakai (Rp/satuan)": 0, "Pendapatan potensial th-1 (Rp juta)": 0})
    ui.label_bagian("Ringkasan per kategori (produk aktif)")
    fu.tabel(pd.DataFrame([{
        "Kategori": k,
        "Volume aktif": sum(p.volume for p in aktif if p.kategori == k),
        "Satuan": next((p.satuan for p in aktif if p.kategori == k), "-"),
        "Pendapatan potensial th-1 (Rp juta)": pend[k],
        "Porsi (%)": 100 * pend[k] / total if total else 0,
    } for k in KATEGORI]), {"Volume aktif": 0, "Pendapatan potensial th-1 (Rp juta)": 0})
    if cek_ok:
        st.success(f"Cek kapasitas garam: OK — total garam aktif {format_angka(garam, 0)} t ≤ kapasitas pabrik "
                   f"{format_angka(kap_g, 0)} t/tahun.", icon=":material/check_circle:")
    else:
        st.error(f"Cek kapasitas garam: MELEBIHI — total garam aktif {format_angka(garam, 0)} t > kapasitas pabrik "
                 f"{format_angka(kap_g, 0)} t/tahun.", icon=":material/error:")
    if a1.kapasitas_air and air > a1.kapasitas_air + 1e-6:
        st.warning(f"Volume air aktif {format_angka(air, 0)} m³ melebihi kapasitas air {format_angka(a1.kapasitas_air, 0)} "
                   "m³/tahun.", icon=":material/warning:")
    r = (s["skenario"].get(s["aktif"]) or {}).get("rantai") if s["aktif"] else st.session_state.get("rantai")
    if r is not None and r.get("skenario") is not None:
        tgt = r["skenario"].target_nacl_t_thn
        if abs(tgt - garam) > 1:
            st.caption(f"Catatan: target simulasi WaterTAP {format_angka(tgt, 0)} t/tahun, sedangkan volume garam FS "
                       f"{format_angka(garam, 0)} t/tahun. BOM Versi 2 dihitung pada volume garam FS.")

# ------------------------------------------------------------------ hasil: spesifikasi per produk (Excel N:AB)
if spes:
    with ui.kartu("produk-spek-produk"):
        ui.judul_kartu("Spesifikasi per produk", "otomatis dari standar acuan",
                       "Batas mutu tiap produk sesuai standar acuan yang dipilih di tabel A (kolom N–AB sheet PRODUK).")
        dgn_std = [p for p in produk if p.standar in standar_ada]
        param = [b for b in spes if b["Kelompok"] != "Keterangan" and not b["Parameter"].startswith("Angka di sumber")]
        if dgn_std:
            st.dataframe(pd.DataFrame([{
                "Produk": p.nama, "Status": "aktif" if p.aktif else "non aktif", "Standar": p.standar,
                **{f"{b['Parameter']} ({b['Syarat']}; {b['Satuan']})": str(b.get(p.standar, "")) for b in param},
            } for p in dgn_std]), hide_index=True, width="stretch")
        else:
            st.caption("Belum ada produk dengan standar spesifikasi acuan. Pilih standar di tabel A.")

# ------------------------------------------------------------------ hasil: C. perhitungan per tahun
with ui.kartu("produk-tahunan"):
    n = fm.HORIZON
    ui.judul_kartu("C. Perhitungan per tahun", f"tahun operasi 1–{n}",
                   "Volume × harga dipakai × eskalasi harga per produk aktif (dibaca oleh perhitungan FS; sebelum "
                   "utilisasi & sensitivitas).")
    g_aktif = [p for p in aktif if p.kategori == "Garam"]
    l_aktif = [p for p in aktif if p.kategori != "Garam"]
    th = range(1, n + 1)
    pend_g = [sum(p.volume * p.harga * fm._idx(p.eskalasi, y) for p in g_aktif) / 1e6 for y in th]
    baris = {
        "Volume garam aktif (ton)": [garam for _ in th],
        "Pendapatan garam (Rp juta)": pend_g,
        "Harga rata-rata tertimbang garam (Rp juta/ton)": [v / garam if garam else 0.0 for v in pend_g],
        "Pendapatan air & mineral / produk sampingan (Rp juta)":
            [sum(p.volume * p.harga * fm._idx(p.eskalasi, y) for p in l_aktif) / 1e6 for y in th],
        "Biaya proses tambahan semua produk (Rp juta)": [sum(p.volume * p.biaya_proses for p in aktif) / 1e6 for _ in th],
    }
    df = pd.DataFrame({"Uraian": list(baris), **{f"Th {y}": [v[y - 1] for v in baris.values()] for y in th}})
    st.dataframe(df.style.format({c: (lambda x: format_angka(x, 4 if abs(x) < 100 else 0)) for c in df.columns[1:]}),
                 hide_index=True, width="stretch")
    if n > a1.umur_proyek:
        st.caption(f"Umur proyek {a1.umur_proyek} tahun: tahun > {a1.umur_proyek} tidak dipakai dalam NPV/IRR.")


# ------------------------------------------------------------------ hasil: F–G cek spesifikasi air/mineral
def _cek(r: dict) -> str:
    syarat = str(r.get("Syarat", "")).lower()
    try:
        batas = float(str(r["Batas standar"]).replace(",", "."))
        nilai = float(str(r["Kualitas rencana"]).replace(",", "."))
    except (TypeError, ValueError, KeyError):
        return "–"
    if "min" in syarat:
        return "Sesuai" if nilai >= batas else "Di bawah batas"
    if "maks" in syarat:
        return "Sesuai" if nilai <= batas else "Melebihi batas"
    return "–"


with ui.kartu("produk-spek-cek"):
    ui.judul_kartu("F–G. Hasil cek spesifikasi air & mineral", "kualitas rencana vs batas standar")
    ada = False
    for judul, rows in (("Air minum / air industri", a1.spek_air), ("Mineral", a1.spek_mineral)):
        if rows:
            ada = True
            ui.label_bagian(judul)
            st.dataframe(pd.DataFrame([{**{k: str(r.get(k, "")) for k in KOLOM_SPEK}, "Hasil cek": _cek(r)} for r in rows]),
                         hide_index=True, width="stretch")
    if not ada:
        st.caption("Belum ada data spesifikasi air/mineral. Isi tabel F–G di bagian INPUT.")

# ------------------------------------------------------------------ hasil: E. referensi spesifikasi garam
with ui.kartu("produk-spek"):
    ui.judul_kartu("E. Referensi spesifikasi garam", f"{len(standar_ada)} kolom acuan" if spes else "tersedia setelah Excel diunggah",
                   "Standar resmi, industri, pelanggan, dan spesifikasi internal dari sheet PRODUK. Pilih kelompok sumber "
                   "lalu kolom yang ditampilkan.")
    if spes:
        df = pd.DataFrame(spes)
        grup = list(dict.fromkeys(grup_spes.get(k, "Lainnya") for k in standar_ada))
        dipakai = {p.standar for p in aktif if p.standar}
        awal_g = [g for g in grup if any(grup_spes.get(k) == g for k in dipakai)] or grup[:2]
        c1, c2 = st.columns([1, 2])
        pilih_g = c1.multiselect("Kelompok sumber", grup, default=awal_g, key=f"fs_spek_grup_{kunci}")
        calon = [k for k in standar_ada if grup_spes.get(k, "Lainnya") in pilih_g]
        pilih = c2.multiselect("Kolom ditampilkan", calon, default=calon,
                               key=f"fs_spek_pilih_{kunci}_{abs(hash(tuple(pilih_g)))}")
        st.dataframe(df[list(INFO_SPEK) + pilih].astype(str), hide_index=True, width="stretch",
                     height=min(36 * len(df) + 40, 680))
        cat = s["excel"].catatan_produk
        if cat:
            with st.expander("Catatan sheet PRODUK"):
                st.markdown("\n".join(f"{i}. {c}" for i, c in enumerate(cat, 1)))
    else:
        st.caption("Unggah Excel untuk menampilkan tabel referensi spesifikasi.")
