"""Langkah 9 · Asumsi — asumsi penting tiap tahap beserta sumbernya; simpan/muat skenario FS (JSON)."""
from datetime import datetime

import pandas as pd
import streamlit as st

from core import fs_model as fm
from core import fs_ui as fu
from core import laporan_fs as lf
from core import sesi_fs as sf
from core import ui
from core.tampilan import format_angka

fu.kepala(9, "Asumsi", "Asumsi penting yang dipakai di setiap tahap perhitungan (Versi 1 & Versi 2) beserta sumbernya, "
          "catatan perilaku rumus Excel, serta simpan/muat seluruh skenario FS.")
s = sf.keadaan()
fu.bar_skenario(versi=False)
fu.kartu_excel("asumsi")
sk = sf.skenario_aktif()
a1, ket1 = sf.asumsi(sk, 1)
a2, ket2 = sf.asumsi(sk, 2)

ui.baris_kpi([
    ui.kpi("Sumber data", "Excel" if s["excel"] else "Umum", "", sf.sumber_data(), "ok" if s["excel"] else "warn"),
    ui.kpi("Skenario", str(len(s["skenario"])), "tersimpan", f"aktif: {s['aktif'] or '–'}"),
    ui.kpi("Versi 1", "siap", "", ket1, "sim"),
    ui.kpi("Versi 2", "siap" if a2 is not None else "–", "", ket2, "sim" if a2 is not None else "warn"),
])

TAHAP = ["Teknologi & kapasitas", "CAPEX", "OPEX", "Pendanaan", "Modal kerja"]
tabs = st.tabs(["Produk"] + TAHAP + ["Item biaya", "Catatan perhitungan", "Simpan / muat"])

with tabs[0], ui.kartu("as-produk"):
    ui.judul_kartu("Produk & harga jual", "langkah 2")
    fu.tabel(pd.DataFrame([{"Produk": p.nama, "Aktif": "ya" if p.aktif else "tidak", "Kategori": p.kategori,
                            "Volume/tahun": p.volume, "Satuan": p.satuan, "Harga (Rp/satuan)": p.harga,
                            "Eskalasi (%/th)": p.eskalasi * 100, "Sumber": p.sumber or a1.sumber_data}
                           for p in a1.produk]), {"Volume/tahun": 0, "Harga (Rp/satuan)": 0, "Eskalasi (%/th)": 2})
    pg = a1.pengali
    st.caption(f"Pengali sensitivitas aktif: harga garam ×{format_angka(pg.harga_garam, 2)}, produk lain "
               f"×{format_angka(pg.harga_air, 2)}, investasi ×{format_angka(pg.investasi, 2)}, pendapatan "
               f"×{format_angka(pg.pendapatan, 2)}, utilisasi ×{format_angka(pg.utilisasi, 2)}, listrik "
               f"×{format_angka(pg.listrik, 2)}.")

for i, tahap in enumerate(TAHAP, 1):
    with tabs[i], ui.kartu(f"as-{i}"):
        ui.judul_kartu(tahap, "Versi 1 · Versi 2")
        st.dataframe(lf.tabel_parameter(a1, a2, tahap).drop(columns="Tahap"), hide_index=True, width="stretch")
        if tahap == "Teknologi & kapasitas":
            st.markdown(f"- Kapasitas garam FS: **{format_angka(a1.volume_garam, 0)} t/tahun** (volume produk garam aktif).\n"
                        f"- Versi 2: {ket2}.\n"
                        "- Rantai proses dimodelkan WaterTAP 1.8.0 (NF → SWRO → LSRRO → MVC → kristalisasi); BOM dihitung "
                        "pada kapasitas FS dengan parameter & harga di tab BOM langkah 3.")
        elif tahap == "CAPEX":
            st.markdown("- Investasi dibayar di tahun konstruksi (tahun 0), 4 triwulan × 25 %.\n"
                        "- Depresiasi garis lurus EPC ÷ umur depresiasi; nilai sisa = nilai buku di akhir umur proyek.\n"
                        "- Pra proyek = konsultan (+ commissioning V2) + start-up bahan & utilitas N hari pada kapasitas penuh.\n"
                        "- Versi 2: pos [T-P]/[T-C] Excel diganti CAPEX fisik BOM; pos PMT, engineering, sipil, gudang dari Excel.")
        elif tahap == "OPEX":
            st.markdown(f"- Tenaga kerja: {format_angka(a1.jumlah_pegawai, 0)} orang, gaji {fu.rp(a1.total_gaji)}/tahun "
                        "(V1 & V2 memakai struktur organisasi yang sama).\n"
                        "- Versi 2: konsumsi utilitas & kimia dari BOM; kemasan, bagging, dan transport/distribusi dari Excel; "
                        "biaya tetap BOM kecuali tenaga kerja, overhead, dan asuransi.\n"
                        "- HPP = biaya produksi + persediaan awal − persediaan akhir produk.")
        elif tahap == "Pendanaan":
            st.markdown(f"- WACC = porsi utang × CoD × (1 − pajak) + porsi ekuitas × CoE = **{fu.pct(a1.wacc)}**.\n"
                        "- Kredit investasi = porsi utang × investasi; angsuran pokok rata per triwulan, bunga atas saldo "
                        "awal triwulan.\n- KMK = porsi utang × kenaikan modal kerja tahun 1; bunga atas saldo setelah angsuran.\n"
                        "- Arus kas bersih = EBIT − pajak atas EBIT + depresiasi + amortisasi − Δ modal kerja; NPV pada WACC.")
        else:
            st.markdown("- Saldo tiap komponen = biaya terkait × hari ÷ hari operasi; perubahan saldo mengurangi arus kas.\n"
                        "- Persediaan produk dinilai pada biaya produksi; piutang pada penjualan; persediaan bahan pada "
                        "bahan baku berpersediaan.")

with tabs[len(TAHAP) + 1], ui.kartu("as-item"):
    ui.judul_kartu("Item biaya per versi", "bahan & utilitas · biaya per ton · biaya tetap")
    for v, a in ((1, a1), (2, a2)):
        if a is None:
            continue
        ui.label_bagian(f"Versi {v} — bahan baku & utilitas (per ton garam)")
        fu.tabel(pd.DataFrame([{"Item": k.nama, "Satuan": k.satuan, "Per ton": k.per_ton, "Harga (Rp)": k.harga,
                                "Eskalasi (%/th)": k.eskalasi * 100, "Sumber": k.sumber or a.sumber_data}
                               for k in a.konsumsi]), {"Per ton": 4, "Harga (Rp)": 0, "Eskalasi (%/th)": 2})
        per_ton = fm.per_ton_dipakai(a)
        if per_ton:
            ui.label_bagian(f"Versi {v} — biaya variabel per ton")
            fu.tabel(pd.DataFrame([{"Kelompok": x.kelompok, "Item": x.nama, "Rp/ton": x.rp_per_ton, "Pos": x.pos,
                                    "Sumber": x.sumber or a.sumber_data} for x in per_ton]), {"Rp/ton": 0})
        if a.tetap:
            ui.label_bagian(f"Versi {v} — biaya tetap")
            fu.tabel(pd.DataFrame([{"Kelompok": x.kelompok, "Item": x.nama, "Rp juta/tahun": x.rp_juta,
                                    "Sumber": x.sumber or a.sumber_data} for x in a.tetap]), {"Rp juta/tahun": 1})

with tabs[len(TAHAP) + 2], ui.kartu("as-catatan"):
    ui.judul_kartu("Catatan perhitungan", "perilaku rumus Excel yang diikuti / diperbaiki")
    st.markdown("\n".join(f"- {x}" for x in lf.CATATAN_EXCEL))
    for v, a in ((1, a1), (2, a2)):
        if a is not None:
            catatan = fm.hitung_fs(a).catatan
            if catatan:
                ui.label_bagian(f"Versi {v} — catatan mesin")
                st.markdown("\n".join(f"- {x}" for x in catatan))

with tabs[len(TAHAP) + 3], ui.kartu("as-json"):
    ui.judul_kartu("Simpan / muat skenario FS", "JSON",
                   "Menyimpan seluruh input FS (nilai dasar & semua skenario, V1 & V2) ke berkas JSON. Hasil simulasi "
                   "WaterTAP tidak ikut disimpan — simpan konfigurasi rantai di langkah 3 (Preset & file).")
    st.download_button("Unduh skenario FS (.json)", sf.ke_json().encode("utf-8"),
                       file_name=f"Skenario_FS_{datetime.now():%Y%m%d_%H%M}.json", mime="application/json",
                       icon=":material/download:")
    berkas = st.file_uploader("Muat skenario FS (.json)", type=["json"], key="fs_json_unggah")
    if berkas is not None and st.button("Terapkan berkas", key="fs_json_pakai", icon=":material/upload:"):
        try:
            sf.dari_json(berkas.getvalue().decode("utf-8"))
        except (ValueError, KeyError, TypeError) as exc:
            st.error(f"Berkas tidak valid: {exc}")
        else:
            st.success("Skenario FS dimuat.")
            st.rerun()
