"""Tes Mode Rantai Proses: kimia aliran, kristalisasi, ekonomi, dan rantai penuh."""
from dataclasses import replace
from pathlib import Path

import pytest

from core import rantai as rn
from core.ekonomi import ParameterEkonomi, faktor_pemulihan_modal, hitung_plant
from core.preset import dari_json, ke_json, muat_preset
from core.solver import pastikan_solver

LAUT = {"Na_+": 7106, "K_+": 272, "Ca_2+": 316, "Mg_2+": 1013, "SO4_2-": 2395, "HCO3_-": 154, "Cl_-": 12861}


# ------------------------------------------------------------- unit (cepat)
def test_cl_neraca_muatan_sesuai_skrip_lama():
    assert rn.cl_neraca_muatan(LAUT) == pytest.approx(12861, rel=2e-3)


def test_aliran_air_laut_dan_fraksi_nacl():
    a = rn.aliran_air_laut(100.0, LAUT)
    assert a.debit == 100.0
    assert a.konsentrasi_g_L == pytest.approx(sum(LAUT.values()) / 1000)
    assert 0.6 < a.fraksi_nacl_tds() < 0.85          # air laut ±75 % NaCl dari TDS ion
    assert a.ion_mg_L()["Na_+"] == pytest.approx(7106, rel=1e-9)
    b = a.skala(2.0)
    assert b.air_kg_jam == pytest.approx(2 * a.air_kg_jam) and b.fraksi_massa == pytest.approx(a.fraksi_massa)


def test_kristalisasi_sederhana_neraca_tertutup():
    komp = (("Na_+", 0.39), ("Cl_-", 0.61))   # hampir NaCl murni
    umpan = rn.Aliran("Brine", air_kg_jam=7400.0, tds_kg_jam=2600.0, komposisi=komp)
    h = rn.jalankan_tahap("KRISTAL_SEDERHANA", umpan, param=rn.ParameterRantai(yield_nacl=0.8))
    assert h.sukses
    tds_keluar = h.konsentrat.tds_kg_jam + h.kristal_kg_jam
    air_keluar = h.konsentrat.air_kg_jam + h.produk.air_kg_jam
    assert tds_keluar == pytest.approx(umpan.tds_kg_jam) and air_keluar == pytest.approx(umpan.air_kg_jam)
    assert h.kristal_kg_jam == pytest.approx(0.8 * 2600 * umpan.fraksi_nacl_tds())
    assert h.konsentrat.fraksi_massa == pytest.approx(0.30)


def test_faktor_pemulihan_modal():
    assert faktor_pemulihan_modal(0.10, 20) == pytest.approx(0.11746, rel=1e-4)
    assert faktor_pemulihan_modal(0.0, 10) == pytest.approx(0.1)


def test_preset_json_bolak_balik():
    s = muat_preset("Skema 3 (default)")
    s2 = dari_json(ke_json(s))
    assert s2.konfig.ion_mg_L == s.konfig.ion_mg_L
    assert s2.konfig.model == s.konfig.model
    assert s2.ekonomi == s.ekonomi and s2.konfig.param == s.konfig.param
    with pytest.raises(ValueError):
        dari_json('{"jenis": "model_tunggal"}')


def test_preset_dari_versi_lain_tetap_bisa_dimuat():
    import json

    d = json.loads(ke_json(muat_preset("Skema 3 (default)")))
    d["param"]["parameter_versi_baru"] = 1.0           # kunci tak dikenal diabaikan
    d["ekonomi"]["pajak_karbon"] = 50.0
    del d["ekonomi"]["kurs_rp_per_usd"]                  # kunci hilang memakai nilai bawaan
    s = dari_json(json.dumps(d))
    assert s.ekonomi.kurs_rp_per_usd == ParameterEkonomi().kurs_rp_per_usd


# --------------------------------------------------- integrasi (rantai penuh)
@pytest.fixture(scope="module")
def pelari_default():
    if not pastikan_solver(boleh_unduh=False).tersedia:
        pytest.skip("IPOPT tidak tersedia")
    from core.sweep import PelariHangat

    s = muat_preset("Skema 3 (default)")
    pel = PelariHangat()
    return s, rn.jalankan_rantai(s.konfig, jalankan=pel), pel


@pytest.fixture(scope="module")
def hasil_default(pelari_default):
    s, r, _ = pelari_default
    return s, r


def test_rantai_default_berhasil_dan_neraca_tertutup(hasil_default):
    s, r = hasil_default
    assert r.sukses, r.pesan
    for b in rn.neraca_massa(r):
        assert abs(b["Galat air (%)"]) < 1.0, b
        assert abs(b["Galat TDS (%)"]) < 1.0, b


def test_rantai_default_nilai_masuk_akal(hasil_default):
    s, r = hasil_default
    sec = {h.model_id: h.sec_kwh_m3 for h in r.tahap}
    assert 2.0 < sec["RO_PX"] < 4.0
    assert 3.0 < sec["LSRRO"] < 12.0
    assert 15.0 < sec["MVC"] < 35.0
    rej_na = next(e["value"] for e in r.tahap[0].keluaran if e["name"] == "Na_+ obs. rejection")
    rej_so4 = next(e["value"] for e in r.tahap[0].keluaran if e["name"] == "SO4_2- obs. rejection")
    assert rej_so4 > 0.9 and rej_na < 0.3                 # NF: divalen tertahan, NaCl lolos
    brine_mvc = r.tahap[3].konsentrat.fraksi_massa
    assert brine_mvc == pytest.approx(s.konfig.param.target_brine_mvc, abs=0.005)


def test_ekonomi_plant_tepat_target_dan_linear(hasil_default):
    s, r = hasil_default
    p = hitung_plant(r, 500_000, 500, s.ekonomi)
    assert p.garam_t_thn == pytest.approx(500_000, rel=1e-9)
    assert 200 < p.energi_kwh_per_t < 2000
    assert p.jumlah_train >= p.debit_air_laut_m3_jam / 500
    p2 = hitung_plant(r, 1_000_000, 500, s.ekonomi)
    assert p2.capex_rp == pytest.approx(2 * p.capex_rp, rel=1e-9)        # linear (modul paralel)
    assert p2.biaya_per_t_rp == pytest.approx(p.biaya_per_t_rp, rel=1e-9)
    murah = hitung_plant(r, 500_000, 500, replace(s.ekonomi, tarif_listrik_rp_kwh=0))
    assert murah.biaya_per_t_rp < p.biaya_per_t_rp


def test_halaman_rantai_menampilkan_hasil(hasil_default):
    from streamlit.testing.v1 import AppTest

    s, r = hasil_default
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"), default_timeout=300)
    at.secrets["APP_PASSWORD"] = "uji"
    at.run()
    at.text_input(key="input_password").input("uji")
    at.button[0].click().run()
    at.switch_page("halaman/rantai.py").run()
    assert not at.exception, at.exception
    keadaan = at.session_state["rantai"]
    keadaan["hasil"] = [("NF → RO-PX → LSRRO → MVC → Kristal", s.konfig.model, r)]
    at.session_state["rantai"] = keadaan
    at.run()
    assert not at.exception, at.exception
    label = {m.label for m in at.metric}
    assert {"Produksi NaCl", "Biaya per ton NaCl", "Energi spesifik", "Emisi CO₂"} <= label
    assert any("Neraca massa tertutup" in x.value for x in at.success)


# ------------------------------------------------------ tahap 4: skenario & sweep
def test_kombinasi_dan_label_skenario():
    from core.sweep import daftar_kombinasi, label_skenario, rentang, titik_ular

    komb = daftar_kombinasi({"pretreatment": ["NF_LAUT", "LEWATI_PRE"], "desal": ["RO_PX", "RO_PAT", "RO_NOERD"]})
    assert len(komb) == 6
    assert all(k["pemekatan"] == "LSRRO" and k["termal"] == "MVC" for k in komb)
    assert label_skenario(komb[0]) == "NF → RO-PX → LSRRO → MVC → Kristalisator"
    assert "NF" not in label_skenario(komb[-1])          # tahap dilewati tidak ditulis
    assert rentang(0.5, 0.7, 3) == pytest.approx((0.5, 0.6, 0.7))
    assert titik_ular(2, 3) == [(0, 0), (0, 1), (0, 2), (1, 2), (1, 1), (1, 0)]


def test_sweep_ekonomi_instan_dan_tornado(pelari_default):
    from core.sweep import Sumbu, sumbu_ekonomi_tornado, sweep_rantai, tornado

    s, r, pel = pelari_default
    sb = Sumbu("ekonomi", "tarif_listrik_rp_kwh", "Tarif", "Rp/kWh", (800.0, 1115.0, 1500.0))
    baris = sweep_rantai(s.konfig, s.ekonomi, s.target_nacl_t_thn, sb, pelari=pel, hasil_dasar=r)
    biaya = [b["biaya_per_t_rp"] for b in baris]
    assert all(b["sukses"] for b in baris) and biaya[0] < biaya[1] < biaya[2]
    dasar, rows = tornado(s.konfig, s.ekonomi, s.target_nacl_t_thn,
                          sumbu_ekonomi_tornado(s.ekonomi, 0.2), hasil_dasar=r, pelari=pel)
    assert dasar == pytest.approx(baris[1]["biaya_bersih_per_t_rp"])
    assert rows == sorted(rows, key=lambda b: -b["Rentang"])
    assert {b["Parameter"] for b in rows} >= {"Kurs", "Tarif listrik", "Harga air tawar"}


def test_sweep_proses_memakai_warm_start(pelari_default):
    from core.sweep import Sumbu, sweep_rantai

    s, _, pel = pelari_default
    hangat_awal = pel.jumlah_hangat
    sb = Sumbu("param", "target_brine_mvc", "Brine MVC", "fraksi", (0.26, 0.24))
    baris = sweep_rantai(s.konfig, s.ekonomi, s.target_nacl_t_thn, sb, pelari=pel)
    assert all(b["sukses"] for b in baris), [b["pesan"] for b in baris]
    assert pel.jumlah_hangat > hangat_awal                 # MVC dihitung ulang secara hangat
    assert baris[0]["energi_kwh_per_t"] != pytest.approx(baris[1]["energi_kwh_per_t"])


def test_skenario_ro_pat_lebih_boros_dari_px(pelari_default):
    s, r_px, pel = pelari_default
    k = replace(s.konfig, model={**s.konfig.model, "desal": "RO_PAT"})
    r_pat = rn.jalankan_rantai(k, jalankan=pel)
    assert r_pat.sukses, r_pat.pesan
    sec = lambda r: next(h.sec_kwh_m3 for h in r.tahap if h.tahap == "desal")
    assert sec(r_px) < sec(r_pat)                          # pressure exchanger lebih hemat energi


def test_halaman_analisis_menampilkan_sweep_dan_tornado(hasil_default):
    from streamlit.testing.v1 import AppTest
    from core.sweep import Sumbu

    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"), default_timeout=300)
    at.secrets["APP_PASSWORD"] = "uji"
    at.run()
    at.text_input(key="input_password").input("uji")
    at.button[0].click().run()
    at.switch_page("halaman/analisis.py").run()
    assert not at.exception, at.exception
    keadaan = at.session_state["rantai"]
    sb = Sumbu("ekonomi", "kurs_rp_per_usd", "Kurs", "Rp/USD", (15000.0, 17000.0))
    keadaan["sweep"] = {"s1": sb, "s2": None, "baris": [
        {"i": 0, "j": 0, "x": 15000.0, "y": None, "sukses": True, "pesan": "", "biaya_bersih_per_t_rp": 9e5},
        {"i": 1, "j": 0, "x": 17000.0, "y": None, "sukses": True, "pesan": "", "biaya_bersih_per_t_rp": 1e6}]}
    keadaan["tornado"] = {"dasar": 9.5e5, "metrik": "biaya_bersih_per_t_rp", "persen": 0.2, "baris": [
        {"Parameter": "Kurs", "Satuan": "Rp/USD", "Nilai rendah": 1, "Nilai tinggi": 2,
         "Hasil rendah": 8e5, "Hasil tinggi": 1.1e6, "Rentang": 3e5}]}
    at.session_state["rantai"] = keadaan
    at.run()
    assert not at.exception, at.exception


# ------------------------------------------------------ tahap 5: model tambahan
KOMP_BRINE = (("Na_+", 0.352), ("Cl_-", 0.583), ("K_+", 0.013), ("Ca_2+", 0.004), ("Mg_2+", 0.0065),
              ("SO4_2-", 0.0040), ("HCO3_-", 0.0375))


def test_tambak_surya_neraca_luas_dan_bukan_air_tawar():
    umpan = rn.Aliran("Brine", air_kg_jam=13616.0, tds_kg_jam=4784.0, komposisi=KOMP_BRINE)
    p = rn.ParameterRantai(evaporasi_bersih_m_thn=1.0, efisiensi_tambak=0.5)
    h = rn.jalankan_tahap("TAMBAK_SURYA", umpan, param=p)
    assert h.sukses and h.daya_kw > 0 and h.panas_kw == 0
    uap_m3_thn = h.produk.air_kg_jam * 8760 / 1000
    assert h.luas_tambak_ha == pytest.approx(uap_m3_thn / (1.0 * 0.5) / 1e4)
    assert h.produk.nama.startswith("Penguapan")
    r = rn.HasilRantai([h], True, "", umpan)
    assert rn.air_tawar_kg_jam(r) == 0                      # air yang menguap bukan produk


def test_luas_dan_capex_tambak_mengikuti_jam_operasi_plant():
    """Brine hanya dihasilkan selama jam operasi; volume tahunan yang diuapkan ∝ jam operasi."""
    umpan = rn.Aliran("Brine", air_kg_jam=13616.0, tds_kg_jam=4784.0, komposisi=KOMP_BRINE)
    h = rn.jalankan_tahap("TAMBAK_SURYA", umpan)
    r = rn.HasilRantai([h], True, "", umpan)
    e = ParameterEkonomi(jam_operasi=8000)
    p = hitung_plant(r, 500_000, 500, e)
    assert p.luas_tambak_ha == pytest.approx(h.luas_tambak_ha * p.faktor * 8000 / 8760)
    assert p.capex_rp == pytest.approx(h.capex_usd * p.faktor * 8000 / 8760 * e.kurs_rp_per_usd)
    # operasi kontinu: tanpa koreksi
    p2 = hitung_plant(r, 500_000, 500, replace(e, jam_operasi=8760))
    assert p2.luas_tambak_ha == pytest.approx(h.luas_tambak_ha * p2.faktor)


def test_kemurnian_turun_bila_cairan_terbawa_naik():
    umpan = rn.Aliran("Brine", air_kg_jam=13616.0, tds_kg_jam=4784.0, komposisi=KOMP_BRINE)
    murni = [rn.jalankan_tahap("KRISTAL_SEDERHANA", umpan, param=rn.ParameterRantai(cairan_terbawa=x)).kemurnian_persen
             for x in (0.0, 0.05, 0.2)]
    assert 95 < murni[0] <= 100 and murni[0] > murni[1] > murni[2]


def test_rantai_default_memakai_kristalisator_watertap(hasil_default):
    s, r = hasil_default
    h = r.tahap[-1]
    assert h.model_id == "KRISTAL_WT" and h.sukses
    assert h.panas_kw > 0 and h.kristal_kg_jam > 0
    assert 90 < h.kemurnian_persen < 100
    p = hitung_plant(r, 500_000, 500, s.ekonomi)
    assert p.energi_panas_kwh_per_t > 0 and p.co2_t_thn > p.energi_mwh_thn * s.ekonomi.faktor_emisi_kg_kwh


def test_opex_non_listrik_konsisten_dengan_costing_watertap(hasil_default):
    """OPEX WaterTAP = tetap + Σ biaya aliran × utilisasi. Pada jam operasi = 8760 × utilisasi,
    OPEX non-listrik aplikasi harus sama dengan OPEX WaterTAP dikurangi listrik × utilisasi."""
    from pyomo.environ import value

    _, r = hasil_default
    assert all(h.opex_lain_usd_thn >= 0 for h in r.tahap), [(h.model_id, h.opex_lain_usd_thn) for h in r.tahap]
    wadah = {}
    h = rn.jalankan_tahap("KRISTAL_WT", r.tahap[-1].umpan, wadah_fsi=wadah)
    assert h.sukses, h.pesan
    c = wadah["KRISTAL_WT"].fs_exp.m.fs.costing
    uf, k = value(c.utilization_factor), h.faktor_skala
    listrik = value(c.aggregate_flow_costs["electricity"])
    assert h.opex_aliran_usd_jam > 0                                   # uap kristalisator
    assert h.opex_lain_usd_thn + h.opex_aliran_usd_jam * 8760 * uf == pytest.approx(
        (value(c.total_operating_cost) - listrik * uf) * k, rel=1e-9)


@pytest.mark.parametrize("mid", ["OARO", "ED_PEM", "MD_PEM"])
def test_model_pemekatan_alternatif(pelari_default, mid):
    s, _, pel = pelari_default
    k = replace(s.konfig, model={**s.konfig.model, "pemekatan": mid})
    r = rn.jalankan_rantai(k, jalankan=pel)
    assert r.sukses, r.pesan
    for b in rn.neraca_massa(r):
        assert abs(b["Galat TDS (%)"]) < 1.0 and abs(b["Galat air (%)"]) < 1.0, b


# ------------------------------------------------------------ tahap 6: laporan PDF
def test_laporan_pdf_dengan_analisis(hasil_default):
    from core import sweep as sw
    from core.laporan import DataLaporan, buat_pdf

    s, r = hasil_default
    p = hitung_plant(r, s.target_nacl_t_thn, s.konfig.debit_basis_m3_jam, s.ekonomi)
    sb = sw.Sumbu("ekonomi", "kurs_rp_per_usd", "Kurs", "Rp/USD", (15000.0, 16000.0, 17000.0))
    baris = sw.sweep_rantai(s.konfig, s.ekonomi, s.target_nacl_t_thn, sb, hasil_dasar=r)
    dasar, tor = sw.tornado(s.konfig, s.ekonomi, s.target_nacl_t_thn, sw.sumbu_ekonomi_tornado(s.ekonomi, 0.2), hasil_dasar=r)
    pdf = buat_pdf(DataLaporan(
        skenario=s, label="NF → RO-PX → LSRRO → MVC → Kristalisator", hasil=r, plant=p, versi_aplikasi="uji",
        versi_watertap="1.8.0", disusun_oleh="Penguji", judul_proyek="Uji",
        sweep={"baris": baris, "s1": sb, "s2": None, "metrik": "biaya_bersih_per_t_rp"},
        tornado={"dasar": dasar, "baris": tor, "metrik": "biaya_bersih_per_t_rp", "persen": 0.2}))
    assert pdf[:5] == b"%PDF-" and len(pdf) > 50_000
    assert pdf.count(b"/Type /Page\n") + pdf.count(b"/Type /Page ") + pdf.count(b"/Type/Page") >= 6


def test_tombol_laporan_di_halaman_rantai(hasil_default):
    from streamlit.testing.v1 import AppTest

    s, r = hasil_default
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"), default_timeout=300)
    at.secrets["APP_PASSWORD"] = "uji"
    at.run()
    at.text_input(key="input_password").input("uji")
    at.button[0].click().run()
    at.switch_page("halaman/rantai.py").run()
    keadaan = at.session_state["rantai"]
    keadaan["hasil"] = [("NF → RO-PX → LSRRO → MVC → Kristalisator", s.konfig.model, r)]
    at.session_state["rantai"] = keadaan
    at.run()
    next(b for b in at.button if b.label == "Buat laporan PDF").click().run()
    assert not at.exception, at.exception
    pdf, nama, konfig_json = at.session_state["rantai"]["laporan"]
    assert pdf[:5] == b"%PDF-" and nama.startswith("Desalination_Plant_Result_") and '"ion_mg_L"' in konfig_json


# ------------------------------------------------- Excel perhitungan equipment
def _cek_excel(data: bytes, r, s, toleransi: float) -> None:
    """Semua rumus terhitung tanpa error dan hasil utama Excel = hasil aplikasi."""
    from bantu_excel import hitung_workbook, nilai_nama

    nilai, error = hitung_workbook(data)
    assert not error, error[:5]
    p = hitung_plant(r, s.target_nacl_t_thn, s.konfig.debit_basis_m3_jam, s.ekonomi)
    for nama, acuan in [("ek_garam", p.garam_t_thn), ("ek_air", p.air_tawar_m3_thn), ("ek_cpt", p.biaya_per_t_rp),
                        ("ek_cnet", p.biaya_bersih_per_t_rp), ("ek_capex", p.capex_rp), ("ek_daya", p.daya_mw),
                        ("ek_panas", p.panas_mw), ("ek_co2", p.co2_t_thn), ("b_N", p.jumlah_train), ("b_Qplant", p.debit_air_laut_m3_jam),
                        ("kr_pur", p.kemurnian_persen / 100)]:
        x = nilai_nama(data, nilai, nama)
        assert abs(x / acuan - 1) < toleransi, (nama, x, acuan)
    assert abs(nilai_nama(data, nilai, "bom_selisih")) < 1e-9          # BOM memuat semua komponen CAPEX


def test_excel_tidak_dibuat_untuk_kombinasi_lain():
    from core.excel_perhitungan import alasan_tidak_didukung

    model = {"pretreatment": "LEWATI_PRE", "desal": "RO_PX", "pemekatan": "LSRRO", "termal": "MVC", "kristal": "TAMBAK_SURYA"}
    tahap = [rn.HasilTahap(t, mid, rn.MODEL[mid].nama, True, "") for t, mid in model.items()]
    alasan = alasan_tidak_didukung(rn.HasilRantai(tahap, True, "", rn.aliran_air_laut(500, LAUT)))
    assert alasan and "Tanpa pretreatment" in alasan and "Tambak" in alasan


def test_excel_perhitungan_kasus_default(hasil_default):
    import io

    import openpyxl

    from core.excel_perhitungan import alasan_tidak_didukung, buat_excel

    s, r = hasil_default
    assert alasan_tidak_didukung(r) is None
    data = buat_excel(r, s, "uji", "uji")
    assert openpyxl.load_workbook(io.BytesIO(data)).sheetnames == [
        "Petunjuk", "0 Basis", "1 NF", "2 SWRO", "3 LSRRO", "4 MVC", "5 Kristalisasi", "6 Ekonomi", "7 Ringkasan", "8 BOM",
        "9 Sumber harga"]
    _cek_excel(data, r, s, 0.01)


def test_tombol_excel_di_halaman_rantai(hasil_default):
    from streamlit.testing.v1 import AppTest

    s, r = hasil_default
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"), default_timeout=300)
    at.secrets["APP_PASSWORD"] = "uji"
    at.run()
    at.text_input(key="input_password").input("uji")
    at.button[0].click().run()
    at.switch_page("halaman/rantai.py").run()
    keadaan = at.session_state["rantai"]
    keadaan["hasil"] = [("NF → RO-PX → LSRRO → MVC → Kristalisator", s.konfig.model, r)]
    at.session_state["rantai"] = keadaan
    at.run()
    next(b for b in at.button if b.label == "Buat Excel perhitungan").click().run()
    assert not at.exception, at.exception
    data, nama, _ = at.session_state["rantai"]["excel"]
    assert data[:2] == b"PK" and nama.startswith("Perhitungan_Equipment_")


def test_excel_perhitungan_kasus_berubah(pelari_default):
    """Recovery, jumlah tahap LSRRO, yield, target, dan jam operasi berubah → Excel tetap sama dengan aplikasi."""
    import json

    from core.excel_perhitungan import buat_excel

    s, _, pel = pelari_default
    d = json.loads(ke_json(s))
    d["target_nacl_t_thn"] = 300_000
    d["opsi_pengguna"]["LSRRO"]["NumberOfStages"] = 2
    d["input_pengguna"]["NF_LAUT"]["fs.NF.nfUnit.recovery_vol_phase[0.0,Liq]"]["value"] = 0.6
    d["input_pengguna"]["RO_PX"]["fs.RO.recovery_mass_phase_comp[0.0,Liq,H2O]"]["value"] = 0.55
    d["param"]["yield_nacl"] = 0.85
    d["ekonomi"]["jam_operasi"] = 8200
    s2 = dari_json(json.dumps(d))
    r2 = rn.jalankan_rantai(s2.konfig, jalankan=pel)
    assert r2.sukses, r2.pesan
    _cek_excel(buat_excel(r2, s2), r2, s2, 0.015)
