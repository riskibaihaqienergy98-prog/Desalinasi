"""Tes mesin studi kelayakan (core/fs_model.py), pembaca Excel, dan jembatan BOM → FS.

Validasi terhadap kertas kerja Excel pengguna hanya berjalan lokal: path diambil dari variabel
lingkungan FS_EXCEL (atau lokasi default di mesin pengembang) dan dilewati bila berkas tidak ada.
Nilai pembanding dibaca dari sheet OUTPUT workbook itu sendiri, bukan ditulis di repo.
"""
import os
from pathlib import Path

import pytest

from core import bom
from core import fs_bom
from core import fs_model as fm
from tests.test_bom import _rantai_sederhana

# Kertas kerja Excel FS pengguna TIDAK ada di repo: set FS_EXCEL, atau taruh "Kertas Kerja*.xlsx" di folder induk repo.
EXCEL = Path(os.environ["FS_EXCEL"]) if "FS_EXCEL" in os.environ else next(
    iter(sorted(Path(__file__).resolve().parents[2].glob("Kertas Kerja*.xlsx"))), Path("tidak_ada.xlsx"))


def _asumsi(**ubah) -> fm.AsumsiFS:
    a = fm.AsumsiFS(
        produk=[fm.Produk("Garam", "Garam", "ton", 100_000, 2_000_000), fm.Produk("Air", "Air", "m3", 1_000_000, 10_000)],
        epc=150_000, pra_proyek=5_000, hari_startup=30,
        konsumsi=[fm.ItemKonsumsi("Listrik", "kWh", 150, 1_400, 0.01, listrik=True),
                  fm.ItemKonsumsi("Kimia", "kg", 2, 10_000, 0.01, eskalasi_sekali=True, ikut_persediaan=True)],
        per_ton=[fm.ItemPerTon("Transport", 100_000, 0.0, "distribusi")],
        tetap=[fm.ItemTetap("Membran", 2_000, 0.02)],
        organisasi=[fm.Jabatan("Operator", 50, 5_000_000, 13)],
        rm_pct=0.02, umur_proyek=15,
    )
    for k, v in ubah.items():
        setattr(a, k, v)
    return a


def test_npv_irr_konsisten_dan_layak():
    h = fm.hitung_fs(_asumsi())
    fcf = h.baris["Arus kas bersih (FCF)"]
    assert fcf[0] == pytest.approx(-h.total_investasi)
    assert h.irr is not None
    assert fm.npv(h.irr, fcf) == pytest.approx(0, abs=1e-3)
    assert h.npv == pytest.approx(fm.npv(h.wacc, fcf))
    assert h.layak == (h.npv > 0 and h.irr > h.wacc)
    # tidak ada arus setelah umur proyek; nilai sisa di tahun terakhir
    assert all(v == 0 for v in fcf[16:])
    dep = h.baris["Depresiasi"]
    assert h.baris["Nilai sisa"][15] == pytest.approx(h.investasi["epc"] - sum(dep[1:16]))


def test_laba_rugi_dan_hpp_tersusun_benar():
    h = fm.hitung_fs(_asumsi())
    b = h.baris
    for t in (1, 2, 10):
        assert b["EBITDA"][t] == pytest.approx(b["Jumlah penjualan"][t] - b["Beban pokok penjualan (HPP)"][t]
                                               - b["Biaya pemasaran"][t] - b["Biaya transport & distribusi"][t]
                                               - b["Biaya administrasi & umum"][t])
        assert b["EAT"][t] == pytest.approx(b["EBT"][t] - b["Pajak"][t])
    # persediaan produk: tahun 1 terjual < produksi, tahun 2 = produksi
    assert b["Garam terjual (ton)"][1] < b["Produksi garam (ton)"][1]
    assert b["Garam terjual (ton)"][2] == pytest.approx(b["Produksi garam (ton)"][2])


def test_eskalasi_sekali_dan_majemuk():
    h = fm.hitung_fs(_asumsi())
    kimia = h.baris["Bahan – Kimia"]
    listrik = h.baris["Bahan – Listrik"]
    assert kimia[2] == pytest.approx(kimia[1] * 1.01) and kimia[3] == pytest.approx(kimia[2])
    assert listrik[3] == pytest.approx(listrik[1] * 1.01 ** 2)


def test_kredit_angsuran_dan_bunga_triwulan():
    a = _asumsi()
    h = fm.hitung_fs(a)
    pokok = h.kredit["pokok_ki"]
    assert pokok == pytest.approx(h.total_investasi * a.porsi_debt)
    assert sum(h.baris["Angsuran KI"]) == pytest.approx(pokok)
    # bunga tahun 1 = r/4 × (P + P(1-1/24) + P(1-2/24) + P(1-3/24))
    assert h.baris["Bunga kredit investasi"][1] == pytest.approx(a.bunga_ki / 4 * pokok * (4 - 6 / 24))
    assert h.baris["Bunga kredit investasi"][a.tenor_ki + 1] == 0
    assert h.kredit["pokok_kmk"] == pytest.approx(a.porsi_debt * h.baris["Perubahan modal kerja"][1])


def test_idc_menambah_investasi_dan_amortisasi():
    tanpa = fm.hitung_fs(_asumsi())
    dengan = fm.hitung_fs(_asumsi(aktif_idc=True))
    assert tanpa.investasi["idc"] == 0 and dengan.investasi["idc"] > 0
    assert dengan.total_investasi == pytest.approx(tanpa.total_investasi + dengan.investasi["idc"])
    assert dengan.baris["Amortisasi"][1] > tanpa.baris["Amortisasi"][1]


def test_startup_ikut_harga_listrik():
    a = _asumsi()
    s1 = sum(fm.rincian_startup(a).values())
    s2 = sum(fm.rincian_startup(fm.dengan_pengali(a, listrik=1.2)).values())
    assert s2 > s1 > 0
    assert fm.hitung_fs(a).investasi["pra_proyek"] == pytest.approx(a.pra_proyek + s1)


def test_payback_interpolasi():
    h = fm.hitung_fs(_asumsi())
    s = h.baris["Saldo payback"]
    t = int(h.payback)
    assert s[t] < 0 <= s[t + 1]


def test_grid_sensitivitas_monoton():
    a = _asumsi()
    harga = [0.8, 1.0, 1.2]
    g = fm.grid_sensitivitas(a, ("harga_garam", harga), ("harga_air", [0.9, 1.1]), ["NPV", "IRR", "EBITDA"])
    assert len(g["NPV"]) == 2 and len(g["NPV"][0]) == 3
    assert g["NPV"][0][0] < g["NPV"][0][1] < g["NPV"][0][2]
    assert g["NPV"][0][1] < g["NPV"][1][1]
    assert g["NPV"][0][1] == pytest.approx(fm.hitung_fs(fm.dengan_pengali(a, harga_air=0.9)).npv)


def test_simpan_muat_dict():
    a = _asumsi()
    b = fm.AsumsiFS.dari_dict(a.ke_dict())
    assert fm.hitung_fs(b).npv == pytest.approx(fm.hitung_fs(a).npv)



def test_komponen_handling_kemasan_dan_item_dipakai():
    a = _asumsi(jam_operasi=8000, handling_rp_ton=999, kemasan_rp_ton=999)
    a.komponen_handling = [fm.KomponenBiaya("BBM", 1, 10_000, "Rp/jam"), fm.KomponenBiaya("Forklift", 1, 30_000, "Rp/jam", False)]
    a.komponen_kemasan = [fm.KomponenBiaya("Karung", 20, 3_000, "pcs"), fm.KomponenBiaya("Palet", 0.5, 100_000, "pcs", False)]
    assert a.handling_efektif == pytest.approx(10_000 / (100_000 / 8000))  # Rp/jam ÷ t/jam
    assert a.kemasan_efektif == pytest.approx(60_000)
    a.kapasitas_garam = 200_000  # kapasitas pabrik > volume → t/jam lebih besar, Rp/t lebih kecil
    assert a.handling_efektif == pytest.approx(10_000 / 25)
    h = fm.hitung_fs(a)
    assert h.baris["Biaya kemasan"][1] == pytest.approx(60_000 * h.baris["Produksi garam (ton)"][1] / 1e6)
    b = fm.AsumsiFS.dari_dict(a.ke_dict())
    assert b.komponen_kemasan == a.komponen_kemasan and b.handling_efektif == a.handling_efektif
    # Kolom "Dipakai" Lampiran: item non aktif tidak dihitung.
    mati = _asumsi()
    mati.per_ton[0].aktif = False
    mati.tetap[0].aktif = False
    h0, h1 = fm.hitung_fs(_asumsi()), fm.hitung_fs(mati)
    assert h0.baris["Biaya transport & distribusi"][1] > 0 and h1.baris["Biaya transport & distribusi"][1] == 0
    assert h1.baris["Biaya tetap (lampiran)"][1] == 0 and h1.npv > h0.npv


def test_prediksi_epc_six_tenths():
    a = _asumsi(epc_ref_usd=100e6, kurs_usd=16_000, epc_kap_acuan=50_000, epc_eksponen=0.6,
                epc_tahun_dasar=2025, epc_tahun_bangun=2027, epc_eskalasi=0.05)
    usd, idr = a.prediksi_epc
    assert usd == pytest.approx(100e6 * 2 ** 0.6 * 1.05 ** 2)
    assert idr == pytest.approx(usd * 16_000 / 1e6)
    assert fm.hitung_fs(a).npv == fm.hitung_fs(_asumsi()).npv  # informasi saja

def test_v2_bom_mengganti_pos_teknologi():
    r = _rantai_sederhana()
    hb = bom.hitung_bom(r, 200_000, 8000)
    dasar = _asumsi()
    dasar.produk[0].volume = 200_000
    dasar.rincian_capex = [
        fm.PosRincian("I. General", "Project Management Team [O-G-01]", 10_000),
        fm.PosRincian("III. Procurement", "Mechanical Material [T-P-01]", 90_000),
        fm.PosRincian("IV. Construction", "Site Preparation [L-C-01]", 5_000),
        fm.PosRincian("IV. Construction", "Mechanical & Piping Installation [T-C-01]", 20_000),
    ]
    dasar.rincian_pra = [fm.PosRincian("Konsultan", "Konsultan", 3_000)]
    dasar.per_ton = [fm.ItemPerTon("Bagging", 30_000, kelompok="B.4 Bagging & Warehousing"),
                     fm.ItemPerTon("Chemical", 5_000, kelompok="B.1 Chemical PTBC"),
                     fm.ItemPerTon("Transport", 300_000, pos="distribusi", kelompok="B.5 Transport to Client")]
    a = fs_bom.asumsi_v2_bom(dasar, hb)
    nama = [p.nama for p in a.rincian_capex]
    assert not any("[T-P-" in n or "[T-C-" in n for n in nama)
    assert "Project Management Team [O-G-01]" in nama and "Site Preparation [L-C-01]" in nama
    bom_capex = sum(b.total_rp for b in hb.capex if b.kode != "gudang") / 1e6
    assert a.epc == pytest.approx(15_000 + bom_capex)
    assert a.pra_proyek == pytest.approx(3_000 + hb.praoperasi_rp / 1e6)
    assert {i.kelompok for i in a.per_ton} == {"B.4 Bagging & Warehousing", "B.5 Transport to Client"}
    assert not any(t.kelompok in ("Tenaga kerja", "Overhead", "Asuransi") for t in a.tetap)
    assert a.rm_pct == 0
    # OPEX variabel BOM per ton × produksi = biaya BOM tahun 1 (tanpa eskalasi di tahun 1)
    h = fm.hitung_fs(a)
    util = sum(u["rp_thn"] for u in hb.utilitas) + sum(k.rp_thn for k in hb.kimia)  # dasar tanpa packing → packing BOM
    assert h.baris["Bahan baku & utilitas"][1] == pytest.approx(util / 1e6, rel=1e-9)


def test_asumsi_default_bisa_dihitung():
    r = _rantai_sederhana()
    hb = bom.hitung_bom(r, 500_000, 8000)
    a = fs_bom.asumsi_v2_bom(fs_bom.asumsi_default(), hb)
    assert any(p.kelompok == "I. General" for p in a.rincian_capex)
    h = fm.hitung_fs(a)
    assert h.total_investasi > 0 and h.baris["Jumlah penjualan"][2] > 0


@pytest.mark.skipif(not EXCEL.exists(), reason="kertas kerja Excel FS pengguna tidak tersedia (hanya lokal)")
def test_cocok_dengan_excel_pengguna():
    from core.fs_excel import baca_excel

    d = baca_excel(EXCEL)
    acuan = d.acuan
    # Jumlah pegawai = jabatan berstatus di '1. ASUMSI' (tanpa Direksi & Kadiv); gaji semua jabatan masuk biaya.
    assert d.v1.jumlah_pegawai == 180 and not d.v1.organisasi[0].aktif and d.v1.organisasi[2].aktif
    # Asuransi V2 cukup sekali (% × EPC): pos 'Insurance' Lampiran C dibuang. Kembalikan untuk mereplikasi Excel apa adanya.
    assert not any("Insurance" in x.kelompok for x in d.v2.tetap)
    v2_excel = d.v2.salin()
    import openpyxl

    from core import fs_excel as fx

    _, _, tetap_lampiran = fx._lampiran(fx._Buku(openpyxl.load_workbook(EXCEL, data_only=True)))
    asuransi = [x for x in tetap_lampiran if "Insurance" in x.kelompok]
    assert len(asuransi) == 1
    v2_excel.tetap += asuransi
    h_baru, h_excel = fm.hitung_fs(d.v2), fm.hitung_fs(v2_excel)
    assert h_baru.npv > h_excel.npv
    for kunci, a in (("V1", d.v1), ("V2", v2_excel)):
        h = fm.hitung_fs(a)
        assert h.npv == pytest.approx(acuan["NPV"][kunci], rel=1e-9)
        assert h.irr == pytest.approx(acuan["IRR"][kunci], rel=1e-7)
        assert h.payback == pytest.approx(acuan["Payback period"][kunci], rel=1e-7)
        assert h.total_investasi == pytest.approx(acuan["Total investasi"][kunci], rel=1e-9)
        assert h.baris["EBITDA"][1] == pytest.approx(acuan["EBITDA – tahun 1"][kunci], rel=1e-9)
        assert h.baris["EAT"][1] == pytest.approx(acuan["Laba bersih (EAT) – tahun 1"][kunci], rel=1e-7)
        assert h.status == acuan["Kesimpulan kelayakan"][kunci]



@pytest.mark.skipif(not EXCEL.exists(), reason="kertas kerja Excel pengguna tidak tersedia")
def test_excel_input_produk_capex_opex_lengkap():
    """Input rinci sheet INPUT/PRODUK terbaca: komponen handling/kemasan, prediksi EPC, spesifikasi + kelompok sumber."""
    import openpyxl

    from core.fs_excel import baca_excel

    d = baca_excel(EXCEL)
    wb = openpyxl.load_workbook(EXCEL, data_only=True)
    nama = {n: v.attr_text.replace("$", "").split("!") for n, v in wb.defined_names.items()}

    def sel(n):
        sh, ref = nama[n]
        return wb[sh.strip("'")][ref].value

    a = d.v1
    assert len(a.komponen_handling) == 3 and len(a.komponen_kemasan) == 3
    assert a.handling_efektif == pytest.approx(a.handling_rp_ton) and a.kemasan_efektif == pytest.approx(a.kemasan_rp_ton)
    assert a.prediksi_epc[0] == pytest.approx(sel("out_PrediksiEPC_USD"), rel=1e-9)
    assert a.prediksi_epc[1] == pytest.approx(sel("out_PrediksiEPC_IDR"), rel=1e-9)
    assert a.kapasitas_garam == sel("inp_Kapasitas")
    assert any(p.harga_referensi > 0 for p in a.produk)
    assert list(d.spesifikasi[0])[:4] == ["Kelompok", "Syarat", "Parameter", "Satuan"]
    assert d.spesifikasi[0]["Syarat"] in ("min", "maks") and d.spesifikasi_grup and d.catatan_produk
    assert all(p.standar in d.spesifikasi[0] for p in a.produk if p.standar)
    assert all(i.aktif for i in d.v2.per_ton + d.v2.tetap)

def test_pengali_harga_per_produk():
    a = _asumsi()
    dasar = fm.hitung_fs(a)
    naik = fm.hitung_fs(fm.dengan_pengali(a, **{"produk:Air": 1.5}))
    assert naik.baris["Penjualan produk lain"][2] == pytest.approx(1.5 * dasar.baris["Penjualan produk lain"][2])
    assert naik.baris["Penjualan garam"][2] == pytest.approx(dasar.baris["Penjualan garam"][2])


def test_laporan_fs_urutan_dan_ekspor():
    from core import laporan_fs as lf

    a = fs_bom.asumsi_default()
    a.epc = 2_000_000.0
    h = fm.hitung_fs(a)
    bagian = lf.susun({1: h, 2: None}, 1, "Uji")
    assert [b.judul for b in bagian] == lf.STRUKTUR
    md = lf.ke_markdown(bagian, "Laporan uji")
    assert "## 10. Kesimpulan & rekomendasi" in md and h.status in md
    assert lf.ke_pdf(bagian, "Laporan uji", "sub")[:5] == b"%PDF-"
    df = lf.tabel_parameter(a, None)
    assert len(df) == len(lf.PARAMETER) and set(df["Versi 2"]) == {"–"}


def test_skala_capex_referensi():
    a = _asumsi()
    a.produk[0].volume = 500_000
    a.kapasitas_garam = 500_000
    a.capex_kap_ref, a.capex_eksponen = 100_000, 1.0
    a.rincian_capex = [fm.PosRincian("I. General", "PMT", 0, kode="O-G-01", referensi=10_000),
                       fm.PosRincian("IV. Construction", "Fencing", 0, kode="L-C-04", referensi=2_000, ikut_skala=False)]
    assert a.faktor_capex == pytest.approx(5.0)
    a.sesuaikan_capex()
    assert [p.nilai for p in a.rincian_capex] == pytest.approx([50_000, 2_000])
    assert a.epc == pytest.approx(52_000)
    a.capex_eksponen = 0.6
    assert a.faktor_capex == pytest.approx(5 ** 0.6)


def test_working_capital_rumus_excel():
    a = _asumsi()
    h = fm.hitung_fs(a)
    inv = h.investasi
    mk1 = sum(inv["rincian_mk_th1"].values())
    assert inv["wc_losses"] == pytest.approx(inv["wc_bahan"] * a.wc_losses)
    assert inv["working_capital"] == pytest.approx(mk1 + inv["wc_bahan"] * (1 - a.wc_losses))
    assert inv["total_dengan_wc"] == pytest.approx(h.total_investasi + inv["working_capital"])


def test_v2_bom_engineering_rasio_dan_instalasi():
    r = _rantai_sederhana()
    hb = bom.hitung_bom(r, 200_000, 8000)
    dasar = _asumsi()
    dasar.produk[0].volume = 200_000
    dasar.rincian_capex = [
        fm.PosRincian("II. Engineering", "Mechanical, Instrument, Electrical, Piping", 0, kode="T-E-01", referensi=9_000),
        fm.PosRincian("III. Procurement", "Mechanical Material", 0, kode="T-P-01", referensi=60_000),
        fm.PosRincian("III. Procurement", "Piping Material", 0, kode="T-P-02", referensi=30_000),
        fm.PosRincian("IV. Construction", "Site Preparation", 0, kode="L-C-01", referensi=5_000),
        fm.PosRincian("IV. Construction", "Mechanical & Piping Installation", 0, kode="T-C-01", referensi=20_000),
    ]
    teknologi = sum(b.total_rp for b in hb.capex if b.kode != "gudang") / 1e6
    a = fs_bom.asumsi_v2_bom(dasar, hb)
    kode = {p.kode: p for p in a.rincian_capex}
    assert "T-P-01" not in kode and "T-C-01" not in kode
    assert kode["T-E-01"].nilai == pytest.approx(0.1 * teknologi)  # 9.000 / (60.000 + 30.000)
    assert kode["L-C-01"].nilai == pytest.approx(5_000 * dasar.faktor_capex)
    dasar.bom_ganti_instalasi = False
    b = fs_bom.asumsi_v2_bom(dasar, hb)
    assert any(p.kode == "T-C-01" for p in b.rincian_capex)
    assert b.epc - a.epc == pytest.approx(20_000 * dasar.faktor_capex)


def test_katalog_produk_gabung_excel():
    from core import fs_produk as fp

    kat = fp.katalog()
    assert {p.kelompok for p in kat} == set(fp.KELOMPOK)
    excel = [fm.Produk("Garam Industri Kimia (CAP)", "Garam", "ton", 100_000, 2_000_000, harga_referensi=2_000_000),
             fm.Produk("Produk Baru X", "Garam", "ton", 5_000, 1_500_000)]
    nama_kat = kat[0].nama
    excel[0].nama = nama_kat + " (Excel)"
    g = fp.gabung(excel, [])
    assert len(g) == len(kat) + 1
    ganti = next(p for p in g if p.nama == nama_kat + " (Excel)")
    assert ganti.kelompok == kat[0].kelompok and ganti.volume == 100_000 and ganti.basis == "Lokal"
    baru = next(p for p in g if p.nama == "Produk Baru X")
    assert baru.kelompok == "D" and baru.basis == "Custom"
    assert all(not p.aktif and p.volume == 0 for p in g if p.nama not in (ganti.nama, baru.nama))
    assert [p.kelompok for p in g] == sorted((p.kelompok for p in g), key=list(fp.KELOMPOK).index)


@pytest.mark.skipif(not EXCEL.exists(), reason="kertas kerja Excel pengguna tidak tersedia")
def test_working_capital_dan_capex_v2_cocok_excel():
    """Working capital = '1. ASUMSI'!B33; EPC V2 terskala = Σ biaya disesuaikan A2 Excel."""
    import openpyxl

    from core import fs_excel as fx
    from core.fs_excel import baca_excel

    d = baca_excel(EXCEL)
    wb = openpyxl.load_workbook(EXCEL, data_only=True)
    assert fm.hitung_fs(d.v1).investasi["working_capital"] == pytest.approx(wb["1. ASUMSI"]["B33"].value, rel=1e-9)
    v2 = d.v2.salin()
    _, _, tetap_lampiran = fx._lampiran(fx._Buku(wb))
    v2.tetap += [x for x in tetap_lampiran if "Insurance" in x.kelompok]
    v2.sesuaikan_capex()
    assert fm.hitung_fs(v2).investasi["working_capital"] == pytest.approx(wb["1. ASUMSI V2"]["B33"].value, rel=1e-9)
    assert v2.faktor_capex == pytest.approx(next(
        r[1] for r in wb["1. ASUMSI V2"].iter_rows(values_only=True) if r[0] and "Faktor skala" in str(r[0])), rel=1e-9)
    assert v2.epc == pytest.approx(sum(p.nilai for p in d.v2.rincian_capex), rel=1e-9)
    assert all(p.kode for p in d.v2.rincian_capex)
