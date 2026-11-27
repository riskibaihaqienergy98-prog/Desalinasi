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


# --------------------------------------------------- integrasi (rantai penuh)
@pytest.fixture(scope="module")
def hasil_default():
    if not pastikan_solver(boleh_unduh=False).tersedia:
        pytest.skip("IPOPT tidak tersedia")
    s = muat_preset("Skema 3 (default)")
    return s, rn.jalankan_rantai(s.konfig)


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

    _, r = hasil_default
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"), default_timeout=300)
    at.secrets["APP_PASSWORD"] = "uji"
    at.run()
    at.text_input(key="input_password").input("uji")
    at.button[0].click().run()
    at.switch_page("halaman/rantai.py").run()
    assert not at.exception, at.exception
    keadaan = at.session_state["rantai"]
    keadaan["hasil"] = r
    at.session_state["rantai"] = keadaan
    at.run()
    assert not at.exception, at.exception
    label = {m.label for m in at.metric}
    assert {"Produksi NaCl", "Biaya per ton NaCl", "Energi spesifik", "Emisi CO₂"} <= label
    assert any("Neraca massa tertutup" in x.value for x in at.success)
