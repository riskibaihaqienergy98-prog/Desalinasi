"""Tab "BOM (Estimasi CAPEX dan OPEX Resmi)" di halaman Simulasi rantai proses."""
from __future__ import annotations

import io
from dataclasses import fields

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import bom
from core import rantai as rn
from core import ui
from core.tampilan import format_angka

KUNCI_EDITOR = "bom_editor_harga"
KOLOM_HARGA = "Harga dipakai"
PARAM_UI = [  # (nama field, label, faktor tampilan, langkah, bantuan)
    ("faktor_impor", "Faktor barang impor (×)", 1.0, 0.05,
     "Pengali harga barang impor (membran, vessel, cartridge, kimia indeks luar negeri): ongkos kirim, asuransi, bea masuk, "
     "margin distributor. ASUMSI 1,25."),
    ("jarak_km", "Jarak ke pelanggan (km)", 1.0, 10.0, "Untuk biaya angkutan garam."),
    ("entalpi_uap", "Panas kondensasi uap (kJ/kg)", 1.0, 50.0,
     "Panas yang dilepas 1 kg uap jenuh ±4 bar di pemanas (≈ 2.100 kJ/kg). Kebutuhan uap = panas ÷ nilai ini."),
    ("efisiensi_boiler", "Efisiensi boiler CNG (%)", 100.0, 1.0, "Untuk opsi boiler CNG: harga panas = CNG ÷ efisiensi."),
    ("pengali_gaji", "Gaji rata-rata (× UMK)", 1.0, 0.1, "Dipakai hanya untuk biaya tim operasi saat pra-operasi. Biaya pegawai tahunan memakai struktur organisasi FS (langkah 5)."),
    ("pemeliharaan", "Pemeliharaan (% CAPEX equipment/tahun)", 100.0, 0.25, ""),
    ("asuransi", "Asuransi (% CAPEX/tahun)", 100.0, 0.1, ""),
    ("hari_simpan", "Stok gudang (hari produksi)", 1.0, 5.0, "Menentukan luas gudang garam."),
    ("siklus_cip_thn", "CIP membran (siklus/tahun)", 1.0, 1.0, "Pembersihan kimia membran (asam sitrat, NaOH, HCl)."),
]
PARAM_PRA = [
    ("hari_flushing", "Flushing & uji tekan (hari)", 1.0, 1.0, "Pre-commissioning dengan air laut, 30 % debit desain."),
    ("hari_komisi", "Commissioning bertahap (hari)", 1.0, 5.0, "Start-up per seksi: pretreatment → membran → termal → kristal."),
    ("beban_komisi", "Beban rata-rata commissioning (%)", 100.0, 5.0, ""),
    ("hari_uji", "Uji kinerja beban penuh (hari)", 1.0, 1.0, "Performance/guarantee test."),
    ("bulan_pra", "Tim operasi sebelum COD (bulan)", 1.0, 1.0, "Lama gaji tim operasi dibayar sebelum produksi komersial."),
    ("suku_cadang_komisi", "Suku cadang commissioning (% CAPEX equipment)", 100.0, 0.25, ""),
    ("cadangan_membran", "Elemen membran cadangan (% isi awal)", 100.0, 0.5, ""),
    ("orang_vendor", "Teknisi vendor per paket teknologi (orang)", 1.0, 1.0, ""),
]


PILIHAN = {
    "sumber_uap": ("Sumber uap pemanas", {"jiipe": "Beli uap kawasan JIIPE Gresik", "boiler": "Boiler CNG sendiri"}),
    "sumber_listrik": ("Pasokan listrik", {"kawasan": "Kawasan JIIPE (harga lampiran)", "pln": "PLN (golongan I-3/I-4 otomatis)"}),
}


def _rp(x: float) -> str:
    for batas, akhiran in ((1e12, "T"), (1e9, "M"), (1e6, "jt")):
        if abs(x) >= batas:
            return f"Rp {format_angka(x / batas, 2)} {akhiran}"
    return f"Rp {format_angka(x, 0)}"


def _tile(x: float) -> tuple[str, str]:
    for batas, akhiran in ((1e12, "triliun Rp"), (1e9, "miliar Rp"), (1e6, "juta Rp")):
        if abs(x) >= batas:
            return format_angka(x / batas, 2), akhiran
    return format_angka(x, 0), "Rp"


def _timpaan() -> dict[str, float]:
    """Harga yang diubah pengguna di editor (dibaca sebelum editor dirender pada run ini)."""
    keadaan = st.session_state.get(KUNCI_EDITOR) or {}
    hasil = {}
    for i, ubah in (keadaan.get("edited_rows") or {}).items():
        i = int(i)
        if 0 <= i < len(bom.HARGA) and ubah.get(KOLOM_HARGA) is not None:
            hasil[bom.HARGA[i].kode] = float(ubah[KOLOM_HARGA])
    return hasil


def _parameter() -> bom.ParameterBOM:
    dasar = bom.ParameterBOM()
    nilai = {}
    for nama, _, kali, _, _ in PARAM_UI + PARAM_PRA:
        x = st.session_state.get(f"bom_p_{nama}")
        if x is not None:
            nilai[nama] = float(x) / kali
    for nama in PILIHAN:
        x = st.session_state.get(f"bom_p_{nama}")
        if x is not None:
            nilai[nama] = x
    return bom.ParameterBOM(**{**{f.name: getattr(dasar, f.name) for f in fields(dasar)}, **nilai})


def _form_parameter() -> None:
    dasar = bom.ParameterBOM()
    kol = st.columns(4)
    for i, (nama, (label, opsi)) in enumerate(PILIHAN.items()):
        kunci = list(opsi)
        kol[i].selectbox(label, kunci, index=kunci.index(getattr(dasar, nama)), format_func=opsi.get, key=f"bom_p_{nama}")
    for judul, daftar in (("", PARAM_UI), ("Pra-operasi (start-up & commissioning)", PARAM_PRA)):
        if judul:
            ui.label_bagian(judul)
        kol = st.columns(4)
        for i, (nama, label, kali, langkah, bantu) in enumerate(daftar):
            kol[i % 4].number_input(label, min_value=0.0, value=float(getattr(dasar, nama)) * kali, step=langkah,
                                    key=f"bom_p_{nama}", help=bantu or None)


def _sumber(kode: str | None) -> tuple[str, str, str]:
    if kode == bom.KODE_TURUNAN:
        return "Turunan perhitungan BOM", "Harga per zat/elemen dari tabel Bahan kimia & CAPEX fisik", ""
    if not kode or kode not in bom.HARGA_KODE:
        return "Estimasi / ASUMSI", "", ""
    h = bom.HARGA_KODE[kode]
    return bom.JENIS[h.jenis][0], h.sumber, h.url


def _df_opex(hb: bom.HasilBOM) -> pd.DataFrame:
    K = hb.kapasitas_t
    baris = []

    def tambah(deskripsi, rp_thn, dasar="", kode=None, level=2):
        jenis, sumber, url = _sumber(kode) if level == 2 else ("", "", "")
        baris.append({"Deskripsi biaya operasional (OPEX)": ("      " if level == 2 else "   " if level == 1 else "") + deskripsi,
                      "Nilai (Rp/tahun)": rp_thn, "Spesifik (Rp/ton)": rp_thn / K, "Spesifik (Rp/kg)": rp_thn / K / 1000,
                      "Dasar perhitungan": dasar, "Jenis sumber": jenis, "Sumber harga": sumber, "Tautan": url or None,
                      "_level": level})

    for kelompok, judul in (("Variabel", "OPEX – BIAYA VARIABEL"), ("Tetap", "OPEX – BIAYA TETAP")):
        isi = [b for b in hb.opex if b.kelompok == kelompok]
        tambah(judul, sum(b.rp_thn for b in isi), level=0)
        subs = list(dict.fromkeys(b.sub for b in isi))
        for sub in subs:
            anggota = [b for b in isi if b.sub == sub]
            if len(anggota) > 1 or anggota[0].item != sub:
                tambah(sub, sum(b.rp_thn for b in anggota), level=1)
            for b in anggota:
                tambah(b.item, b.rp_thn, b.dasar, b.kode)
    tambah("TOTAL OPEX", hb.opex_rp_thn, level=0)
    return pd.DataFrame(baris)


def _gaya_opex(df: pd.DataFrame):
    level = df["_level"].tolist()

    def warna(row):
        lv = level[row.name]
        gaya = ("background-color:#EAF5F7;font-weight:700" if lv == 0 else "background-color:#F6F9FA;font-weight:600" if lv == 1 else "")
        return [gaya] * len(row)

    tampil = df.drop(columns=["_level"])
    return (tampil.style.apply(warna, axis=1)
            .format({"Nilai (Rp/tahun)": lambda x: format_angka(x, 0), "Spesifik (Rp/ton)": lambda x: format_angka(x, 0),
                     "Spesifik (Rp/kg)": lambda x: format_angka(x, 0)}, na_rep="–"))


def _df_capex(hb: bom.HasilBOM, kurs: float, baris_capex: list | None = None) -> pd.DataFrame:
    baris = []
    for c in (hb.capex if baris_capex is None else baris_capex):
        jenis, sumber, url = _sumber(c.kode)
        baris.append({"Tahap": c.tahap, "Kategori": c.kategori, "Item": c.item, "Spesifikasi": c.spesifikasi,
                      "Jumlah": c.jumlah, "Satuan": c.satuan, "Harga satuan (USD)": c.harga_satuan_usd,
                      "Faktor instalasi": c.faktor_instalasi, "Total terpasang (Rp miliar)": c.total_rp / 1e9,
                      "Jenis sumber": jenis, "Sumber harga": sumber, "Tautan": url or None})
    return pd.DataFrame(baris)


def _df_praoperasi(hb: bom.HasilBOM, kurs: float) -> pd.DataFrame:
    """Biaya pra-operasi per fase dengan harga satuan dalam Rupiah."""
    total = hb.praoperasi_rp or 1.0
    baris = []
    for c in hb.praoperasi:
        jenis, sumber, url = _sumber(c.kode)
        baris.append({"Fase": c.tahap, "Pos biaya": c.item, "Dasar perhitungan": c.spesifikasi,
                      "Jumlah": c.jumlah, "Satuan": c.satuan, "Harga satuan (Rp)": (c.harga_satuan_usd or 0) * kurs,
                      "Total (Rp juta)": c.total_rp / 1e6, "Porsi (%)": 100 * c.total_rp / total,
                      "Jenis sumber": jenis, "Sumber harga": sumber, "Tautan": url or None})
    return pd.DataFrame(baris)


def _df_utilitas(hb: bom.HasilBOM) -> pd.DataFrame:
    """Harga bahan baku + utilitas dalam format lampiran (Rp juta per satuan)."""
    baris = []
    for u in hb.utilitas:
        jenis, sumber, url = _sumber(u["kode"])
        baris.append({"Bahan baku / utilitas": u["item"], "Satuan harga": f"Rp juta/{u['satuan']}",
                      "Harga (Rp juta/satuan)": u["harga_rp"] / 1e6, "Kebutuhan per tahun": u["jumlah"],
                      "Satuan kebutuhan": u["satuan"], "Biaya (Rp miliar/tahun)": u["rp_thn"] / 1e9,
                      "Porsi OPEX (%)": 100 * u["rp_thn"] / hb.opex_rp_thn if hb.opex_rp_thn else None,
                      "Jenis sumber": jenis, "Sumber harga": sumber, "Tautan": url or None})
    return pd.DataFrame(baris)


def _df_kimia(hb: bom.HasilBOM, buku: bom.Buku) -> pd.DataFrame:
    baris = []
    for k in hb.kimia:
        jenis, sumber, url = _sumber(k.kode)
        baris.append({"Zat": k.zat, "Fungsi": k.fungsi, "Titik dosing": k.titik, "Dosis": k.dosis, "Dasar dosis": k.dasar,
                      "Kebutuhan (t/tahun)": k.t_thn, "Harga (Rp/kg)": k.rp_thn / (k.t_thn * 1000) if k.t_thn else None,
                      "Biaya (Rp juta/tahun)": k.rp_thn / 1e6, "Jenis sumber": jenis, "Sumber harga": sumber, "Tautan": url or None})
    return pd.DataFrame(baris)


def _df_peta(r: rn.HasilRantai, hb: bom.HasilBOM) -> pd.DataFrame:
    """Peta per teknologi: bahan kimia, utilitas, dan consumable yang dipakai tiap tahap."""
    baris = []
    for h in [x for x in r.tahap if x.sukses and not rn.lewati(x.model_id)]:
        lb = rn.label_tahap(h)
        kimia = [k.zat.split(" (")[0] for k in hb.kimia if k.titik == lb]
        if h.kelompok in rn.KELOMPOK_MEMBRAN and h.model_id != "ED_PEM" and any(m["tahap"] == lb for m in hb.membran):
            kimia += ["CIP: asam sitrat, NaOH, HCl"]
        if h is r.tahap[0]:
            kimia = ["NaOCl (klorinasi intake)"] + kimia
        cons = [f"{m['nama'].replace('Elemen ', 'membran ')}: {format_angka(m['jumlah'], 0)}" for m in hb.membran if m["tahap"] == lb]
        if h.model_id == "ANTISKALAN_ZO":
            cons.append("cartridge filter 5 µm")
        baris.append({"Tahap / teknologi": lb, "Bahan baku & kimia": ", ".join(dict.fromkeys(kimia)) or "–",
                      "Listrik (MW)": h.daya_kw * hb.faktor / 1000, "Panas/uap (MW_th)": h.panas_kw * hb.faktor / 1000,
                      "Consumable & membran": "; ".join(cons) or "–"})
    return pd.DataFrame(baris)


STATUS = {"ok": "✓ Sesuai", "warn": "⚠ Perlu dicek", "info": "ℹ Catatan"}


def _df_validasi(hb: bom.HasilBOM) -> pd.DataFrame:
    return pd.DataFrame([{"Status": STATUS[v["status"]], "Aspek": v["aspek"], "Equipment / objek": v["objek"],
                          "Nilai BOM": v["nilai"], "Acuan": v["acuan"], "Catatan": v["catatan"], "Sumber acuan": v["sumber"],
                          "Tautan": v["url"] or None} for v in hb.validasi])


def _df_harga(hb: bom.HasilBOM, timpa: dict[str, float]) -> pd.DataFrame:
    dipakai = hb.kode_dipakai()
    return pd.DataFrame([{
        "Item": h.item, "Kategori": h.kategori, "Harga sumber": h.nilai, "Satuan": h.label_satuan,
        KOLOM_HARGA: timpa.get(h.kode, h.nilai), "Impor": "ya" if h.impor else "", "Jenis sumber": bom.JENIS[h.jenis][0],
        "Sumber": h.sumber, "Tautan": h.url or None, "Tanggal data": h.tanggal, "Catatan": h.catatan,
        "Dipakai": "✓" if h.kode in dipakai else "",
    } for h in bom.HARGA])


def _df_ringkas(semua: list[bom.HasilBOM]) -> pd.DataFrame:
    return pd.DataFrame([{
        "Kapasitas (t NaCl/tahun)": x.kapasitas_t, "Jumlah train": x.jumlah_train, "Air laut (m³/jam)": x.debit_m3_jam,
        "Daya (MW)": x.daya_mw, "Pasokan listrik": x.golongan_listrik, "CAPEX fisik (Rp miliar)": x.capex_rp / 1e9,
        "di antaranya isi awal membran (Rp miliar)": x.isi_awal_rp / 1e9, "Pra-operasi (Rp miliar)": x.praoperasi_rp / 1e9,
        "Total investasi (Rp miliar)": x.modal_rp / 1e9,
        "CAPEX WaterTAP (Rp miliar)": x.capex_watertap_rp / 1e9,
        "CAPEX per kapasitas (Rp/(t/thn))": x.capex_rp / x.kapasitas_t, "OPEX (Rp miliar/tahun)": x.opex_rp_thn / 1e9,
        "OPEX (Rp/t)": x.opex_rp_t, "Biaya total (Rp/t)": x.biaya_total_rp_t,
    } for x in semua])


def _gaya(df: pd.DataFrame, khusus: dict | None = None, desimal: int = 1):
    """Styler angka gaya Indonesia untuk semua kolom numerik (satu panggilan format agar tidak saling menimpa)."""
    fm = {c: (lambda x, d=desimal: format_angka(x, d)) for c in df.columns if pd.api.types.is_numeric_dtype(df[c])}
    for c, d in (khusus or {}).items():
        if c in df.columns:
            fm[c] = lambda x, d=d: format_angka(x, d)
    return df.style.format(fm, na_rep="–")
TAUTAN = st.column_config.LinkColumn("Tautan", display_text="buka ↗", width="small")


def excel_bom(semua: list[bom.HasilBOM], hb: bom.HasilBOM, r: rn.HasilRantai, kurs: float, timpa: dict) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xl:
        _df_ringkas(semua).to_excel(xl, sheet_name="Ringkasan kapasitas", index=False)
        _df_opex(hb).drop(columns=["_level"]).to_excel(xl, sheet_name="OPEX", index=False)
        _df_utilitas(hb).to_excel(xl, sheet_name="Bahan baku & utilitas", index=False)
        _df_kimia(hb, None).to_excel(xl, sheet_name="Kimia", index=False)
        _df_peta(r, hb).to_excel(xl, sheet_name="Pemakaian per teknologi", index=False)
        _df_capex(hb, kurs).to_excel(xl, sheet_name="CAPEX fisik", index=False)
        _df_praoperasi(hb, kurs).to_excel(xl, sheet_name="Pra-operasi", index=False)
        _df_validasi(hb).to_excel(xl, sheet_name="Validasi", index=False)
        _df_harga(hb, timpa).to_excel(xl, sheet_name="Sumber harga", index=False)
        for ws in xl.book.worksheets:
            for kol in ws.columns:
                ws.column_dimensions[kol[0].column_letter].width = min(60, max(10, max(len(str(c.value or "")) for c in kol[:60]) + 2))
    return buf.getvalue()


def tampilkan(r: rn.HasilRantai, label: str, jam: float, suku_bunga: float, umur: int, target: float) -> None:
    p = _parameter()
    timpa = _timpaan()
    try:
        semua = bom.ringkasan_kapasitas(r, jam, p, timpa, suku_bunga, umur)
    except ValueError as e:
        st.warning(str(e), icon=":material/warning:")
        return
    buku = bom.Buku(p, timpa)

    with ui.kartu("bom-kepala"):
        ui.judul_kartu("BOM — Estimasi CAPEX dan OPEX Resmi", f"Skenario: {label}",
                       "Kuantitas diambil dari hasil simulasi (luas membran, daya, panas, debit, dosis model). Setiap harga "
                       "satuan dicantumkan sumbernya (tautan) beserta jenisnya. Harga dapat diganti dengan penawaran vendor "
                       "di kartu Daftar harga & sumber.")
        st.html("<div style='display:flex;gap:6px;flex-wrap:wrap'>" + "".join(
            ui.badge(lbl, stt, kecil=True) for lbl, stt in bom.JENIS.values()) + "</div>")
        pilihan = [int(k) for k in bom.KAPASITAS]
        awal = min(pilihan, key=lambda k: abs(k - target))
        k_pilih = st.segmented_control("Kapasitas produksi NaCl (t/tahun)", pilihan, default=awal, key="bom_kapasitas",
                                       format_func=lambda k: f"{format_angka(k / 1000, 0)} ribu t")
        k_pilih = k_pilih or awal
        with st.expander("Parameter & asumsi BOM", icon=":material/tune:"):
            _form_parameter()
            st.caption(f"Kurs dipakai: Rp {format_angka(buku.kurs, 0)}/USD (JISDOR) · eskalasi korelasi CEPCI "
                       f"{format_angka(buku.nilai('cepci25'), 0)}/{format_angka(buku.nilai('cepci18'), 1)} = ×{format_angka(buku.eskalasi, 3)} · "
                       f"suku bunga {format_angka(suku_bunga * 100, 1)} %, umur {umur} tahun (dari tab Ekonomi).")
    hb = next(x for x in semua if x.kapasitas_t == k_pilih)

    selisih = hb.capex_rp / hb.capex_watertap_rp - 1 if hb.capex_watertap_rp else 0
    ui.baris_kpi([
        ui.kpi("CAPEX fisik", *_tile(hb.capex_rp), f"+ pra-operasi {_rp(hb.praoperasi_rp)} = investasi {_rp(hb.modal_rp)} · "
               f"vs WaterTAP {'+' if selisih >= 0 else '−'}{format_angka(abs(selisih) * 100, 0)} %", "netral"),
        ui.kpi("OPEX per tahun", *_tile(hb.opex_rp_thn),
               f"{format_angka(hb.opex_rp_t / 1e6, 2)} jt Rp/t", "netral"),
        ui.kpi("Biaya total per ton", format_angka(hb.biaya_total_rp_t / 1e6, 2), "juta Rp/t",
               "total investasi × CRF + OPEX", "netral"),
        ui.kpi("Konfigurasi", str(hb.jumlah_train), "train", f"{format_angka(hb.daya_mw, 1)} MW · {hb.golongan_listrik}", "sim"),
    ])

    with ui.kartu("bom-ringkas"):
        ui.judul_kartu("Perbandingan kapasitas 100–500 ribu t/tahun", "train penuh × N + skala ekonomi fasilitas",
                       "Equipment per train dikalikan jumlah train (dibulatkan ke atas), elemen membran mengikuti luas, "
                       "fasilitas bersama memakai korelasi berpangkat < 1. Pembanding: CAPEX WaterTAP linear (dieskalasi CEPCI).")
        df = _df_ringkas(semua)
        st.dataframe(_gaya(df, {"Kapasitas (t NaCl/tahun)": 0, "Jumlah train": 0, "Air laut (m³/jam)": 0,
                                "CAPEX per kapasitas (Rp/(t/thn))": 0, "OPEX (Rp/t)": 0, "Biaya total (Rp/t)": 0}),
                       hide_index=True, width="stretch")
        fig = go.Figure()
        x = [f"{format_angka(k / 1000, 0)} rb" for k in df["Kapasitas (t NaCl/tahun)"]]
        fig.add_bar(x=x, y=df["OPEX (Rp/t)"] / 1e6, name="OPEX")
        fig.add_bar(x=x, y=(df["Biaya total (Rp/t)"] - df["OPEX (Rp/t)"]) / 1e6, name="Modal tahunan (× CRF)")
        fig.update_layout(barmode="stack", yaxis_title="juta Rp per t NaCl")
        kiri, kanan = st.columns(2, gap="medium")
        with kiri:
            ui.label_bagian("Biaya per ton NaCl")
            st.plotly_chart(ui.grafik(fig, 300), width="stretch")
        fig2 = go.Figure()
        fig2.add_bar(x=x, y=df["CAPEX fisik (Rp miliar)"] / 1e3, name="CAPEX fisik BOM", offsetgroup="bom")
        fig2.add_bar(x=x, y=df["Pra-operasi (Rp miliar)"] / 1e3, name="Pra-operasi", offsetgroup="bom")
        fig2.add_bar(x=x, y=df["CAPEX WaterTAP (Rp miliar)"] / 1e3, name="CAPEX WaterTAP (linear)", offsetgroup="wt")
        fig2.update_layout(barmode="relative", yaxis_title="triliun Rp")
        with kanan:
            ui.label_bagian("CAPEX per kapasitas")
            st.plotly_chart(ui.grafik(fig2, 300), width="stretch")

    with ui.kartu("bom-opex"):
        ui.judul_kartu(f"OPEX — kapasitas {format_angka(k_pilih, 0)} t/tahun", f"Total {_rp(hb.opex_rp_thn)}/tahun",
                       "Format mengikuti tabel OPEX referensi: biaya variabel (bahan baku & utilitas, listrik, bahan kimia, "
                       "angkutan), biaya tetap, dan biaya spesifik per ton & per kg. Isi awal membran masuk CAPEX fisik, "
                       "start-up/commissioning di biaya pra-operasi; penggantian membran & cartridge di OPEX.")
        df = _df_opex(hb)
        st.dataframe(_gaya_opex(df), hide_index=True, width="stretch", height=min(38 * len(df) + 40, 900),
                     column_config={"Tautan": TAUTAN, "Dasar perhitungan": st.column_config.TextColumn(width="large"),
                                    "Deskripsi biaya operasional (OPEX)": st.column_config.TextColumn(width="large"),
                                    "Nilai (Rp/tahun)": st.column_config.TextColumn(width="medium")})

    with ui.kartu("bom-utilitas"):
        ui.judul_kartu("Harga bahan baku + utilitas", "format lampiran (Rp juta per satuan)",
                       "Harga air laut, uap, CNG, listrik, air make-up, dan packing bag dari lampiran pengguna; sumber uap dan "
                       "pasokan listrik dapat diganti di Parameter & asumsi BOM.")
        df = _df_utilitas(hb)
        st.dataframe(_gaya(df, {"Harga (Rp juta/satuan)": 4, "Kebutuhan per tahun": 0, "Biaya (Rp miliar/tahun)": 2}),
                     hide_index=True, width="stretch", column_config={"Tautan": TAUTAN})
        if hb.uap_t_thn > 0 and p.sumber_uap == "jiipe":
            harga_uap = buku.rp("uap")
            pesan = (f"Kebutuhan uap {format_angka(hb.uap_t_thn / 1e6, 2)} juta t/tahun "
                     f"({format_angka(hb.uap_t_thn / jam, 1)} t/jam). Pembanding biaya produksi uap dengan boiler CNG: "
                     f"Rp {format_angka(hb.biaya_uap_cng_rp_t, 0)}/t.")
            if harga_uap < 0.25 * hb.biaya_uap_cng_rp_t:
                st.warning(pesan + f" Harga uap dipakai (Rp {format_angka(harga_uap, 0)}/t) jauh di bawah biaya bahan bakarnya "
                           "saja — mohon cek satuan & konfirmasi harga ke pengelola kawasan (PT BKMS).", icon=":material/warning:")
            else:
                st.caption(pesan)

    with ui.kartu("bom-kimia"):
        ui.judul_kartu("Bahan kimia yang dibutuhkan", f"{len(hb.kimia)} pemakaian",
                       "Dosis dari model WaterTAP bila tersedia (koagulan, polimer, antiscalant pretreatment); dosis lain "
                       "ASUMSI desain berdasarkan manual DuPont FilmTec.")
        st.dataframe(_gaya(_df_kimia(hb, buku), {"Harga (Rp/kg)": 0}),
                     hide_index=True, width="stretch", column_config={"Tautan": TAUTAN})
        st.caption(f"Rujukan dosis: [{bom.RUJUKAN_DOSIS[0]}]({bom.RUJUKAN_DOSIS[1]})")
        ui.label_bagian("Pemakaian bahan baku, utilitas & consumable per teknologi")
        st.dataframe(_gaya(_df_peta(r, hb), desimal=2), hide_index=True, width="stretch")

    with ui.kartu("bom-capex"):
        ui.judul_kartu(f"CAPEX fisik — equipment & komponen pendukung ({format_angka(k_pilih, 0)} t/tahun)", _rp(hb.capex_rp),
                       "Harga satuan = harga peralatan (tanpa instalasi); total = harga × jumlah × faktor instalasi (TIC "
                       "WaterTAP). Isi awal membran & cartridge (first fill) termasuk CAPEX fisik karena merupakan aset "
                       "(WaterTAP juga memasukkan membran ke capital cost). Korelasi WaterTAP dieskalasi ke 2025 dengan CEPCI.")
        df = _df_capex(hb, buku.kurs)
        per_kat = df.groupby("Kategori", sort=False)["Total terpasang (Rp miliar)"].sum()
        kol = st.columns(len(per_kat))
        for c, (kat, nilai) in zip(kol, per_kat.items()):
            c.metric(kat, f"Rp {format_angka(nilai, 1)} M")
        st.dataframe(_gaya(df, {"Jumlah": 0, "Harga satuan (USD)": 0}),
                     hide_index=True, width="stretch", height=520, column_config={"Tautan": TAUTAN})
        ui.label_bagian(f"Biaya pra-operasi (dipisah dari CAPEX fisik) — {_rp(hb.praoperasi_rp)} · "
                        f"{format_angka(100 * hb.praoperasi_rp / hb.capex_rp, 1)} % CAPEX fisik")
        df = _df_praoperasi(hb, buku.kurs)
        per_fase = df.groupby("Fase", sort=False)["Total (Rp juta)"].sum()
        kol = st.columns(len(per_fase))
        for c, (fase, nilai) in zip(kol, per_fase.items()):
            c.metric(fase, _rp(nilai * 1e6))
        st.dataframe(_gaya(df, {"Jumlah": 0, "Harga satuan (Rp)": 0, "Total (Rp juta)": 0}),
                     hide_index=True, width="stretch", column_config={
                         "Tautan": TAUTAN, "Dasar perhitungan": st.column_config.TextColumn(width="large")})
        st.caption("Utilitas & bahan kimia commissioning = pemakaian per hari pada OPEX variabel × hari ekuivalen beban penuh. "
                   "Tidak termasuk: stok awal bahan kimia & garam (modal kerja) dan kredit penjualan produk selama uji "
                   "kinerja (konservatif). Durasi & persentase dapat diubah di Parameter & asumsi BOM.")
        st.markdown(f"**Total investasi** = CAPEX fisik {_rp(hb.capex_rp)} + pra-operasi {_rp(hb.praoperasi_rp)} = "
                    f"**{_rp(hb.modal_rp)}** — dipakai untuk biaya per ton (× CRF).")

    with ui.kartu("bom-validasi"):
        n_warn = sum(v["status"] == "warn" for v in hb.validasi)
        ui.judul_kartu("Validasi BOM terhadap equipment", f"{n_warn} perlu dicek" if n_warn else "semua sesuai",
                       "Cek kewajaran ukuran & biaya equipment terhadap pedoman desain pabrikan dan data biaya proyek "
                       "desalinasi. Ini estimasi kelas studi (± 30–50 %), bukan pengganti penawaran vendor.")
        st.dataframe(_df_validasi(hb), hide_index=True, width="stretch",
                     column_config={"Tautan": TAUTAN, "Catatan": st.column_config.TextColumn(width="large")})

    with ui.kartu("bom-harga"):
        ui.judul_kartu("Daftar harga & sumber", f"ditelusuri {bom.TGL_TELUSUR}",
                       "Ubah kolom Harga dipakai untuk memakai penawaran vendor — semua tabel di atas langsung dihitung "
                       "ulang. Harga marketplace & indeks belum termasuk PPN; barang impor dikalikan faktor impor.")
        st.data_editor(_df_harga(hb, timpa), key=KUNCI_EDITOR, hide_index=True, width="stretch", height=520,
                       disabled=[c for c in _df_harga(hb, timpa).columns if c != KOLOM_HARGA],
                       column_config={"Tautan": TAUTAN, KOLOM_HARGA: st.column_config.NumberColumn(format="localized", min_value=0.0),
                                      "Harga sumber": st.column_config.NumberColumn(format="localized")})
        c1, c2, _ = st.columns([1, 1, 2])
        if timpa and c2.button("Kembalikan ke harga sumber", icon=":material/restart_alt:"):
            st.session_state.pop(KUNCI_EDITOR, None)
            st.rerun()
        c1.download_button("Unduh BOM (.xlsx)", excel_bom(semua, hb, r, buku.kurs, timpa),
                           file_name=f"BOM_CAPEX_OPEX_{int(k_pilih / 1000)}kt.xlsx", icon=":material/download:",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")
