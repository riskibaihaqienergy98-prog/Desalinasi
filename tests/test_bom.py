"""Tes BOM (estimasi CAPEX & OPEX bersumber) — tanpa solver; versi rantai WaterTAP penuh ada di test_rantai.py."""
import math

import pytest

from core import bom
from core import rantai as rn


def test_setiap_harga_punya_sumber_dan_jenis():
    kode = [h.kode for h in bom.HARGA]
    assert len(kode) == len(set(kode))
    for h in bom.HARGA:
        assert h.jenis in bom.JENIS, h.kode
        assert h.sumber, h.kode
        assert h.nilai is None or h.nilai > 0, h.kode
        if h.jenis in ("vendor", "resmi", "indeks", "korelasi"):     # bukan ASUMSI/data pengguna → wajib tautan
            assert h.url.startswith("https://"), h.kode


def _rantai_sederhana() -> rn.HasilRantai:
    komp = (("Na_+", 0.39), ("Cl_-", 0.61))
    umpan = rn.Aliran("Brine", air_kg_jam=7400.0, tds_kg_jam=2600.0, komposisi=komp)
    h = rn.jalankan_tahap("KRISTAL_SEDERHANA", umpan, param=rn.ParameterRantai(capex_kristal_usd_per_t_thn=50.0))
    h.posisi = 1
    h.panas_kw = h.panas_kw or 1_500.0       # kristalisator sederhana: beri beban panas agar uap ikut dihitung
    return rn.HasilRantai([h], True, "", umpan)


def test_bom_rantai_tanpa_detail_tetap_lengkap_dan_berskala():
    r = _rantai_sederhana()
    semua = bom.ringkasan_kapasitas(r, 8000)
    assert [x.kapasitas_t for x in semua] == list(bom.KAPASITAS)
    for a, b in zip(semua, semua[1:]):
        assert b.jumlah_train >= a.jumlah_train and b.capex_rp > a.capex_rp and b.opex_rp_thn > a.opex_rp_thn
    x = semua[-1]
    assert x.jumlah_train == math.ceil(x.faktor - 1e-9)
    assert any(c.kode == "wt_paket" for c in x.capex)              # model tanpa rincian → paket WaterTAP
    assert {"wt_intake", "gudang", "bagging"} <= {c.kode for c in x.capex}
    kelompok = {o.kelompok for o in x.opex}
    assert kelompok == {"Variabel", "Tetap"}
    assert x.opex_rp_thn == pytest.approx(x.total_opex("Variabel") + x.total_opex("Tetap"))
    assert x.biaya_total_rp_t > x.opex_rp_t > 0
    # pra-operasi dipisah dari CAPEX fisik tetapi ikut total investasi; tidak di OPEX
    assert x.praoperasi_rp > 0 and x.capex_kategori(bom.KAT_KOMISI) == 0
    assert x.modal_rp == pytest.approx(x.capex_rp + x.praoperasi_rp)
    # bahan baku & utilitas format lampiran
    assert {"air_laut", "uap", "listrik", "air_makeup", "packing"} <= {u["kode"] for u in x.utilitas}
    uap = next(u for u in x.utilitas if u["kode"] == "uap")
    assert uap["harga_rp"] == 5_000 and uap["jumlah"] == pytest.approx(x.uap_t_thn)
    # biaya variabel per ton (packing bag, angkutan) tidak bergantung kapasitas
    pak = [next(o.rp_thn for o in y.opex if o.kode == "packing") / y.kapasitas_t for y in semua]
    assert max(pak) == pytest.approx(min(pak)) == pytest.approx(3_800)


def test_timpa_harga_dan_parameter_mengubah_hasil():
    r = _rantai_sederhana()
    dasar = bom.hitung_bom(r, 200_000, 8000)
    mahal = bom.hitung_bom(r, 200_000, 8000, timpa={"packing": 38_000})
    selisih = mahal.opex_rp_thn - dasar.opex_rp_thn
    assert selisih == pytest.approx(200_000 * 34_200, rel=1e-9)
    jauh = bom.hitung_bom(r, 200_000, 8000, bom.ParameterBOM(jarak_km=300))
    assert jauh.opex_rp_thn > dasar.opex_rp_thn
    kurs = bom.hitung_bom(r, 200_000, 8000, timpa={"kurs": 2 * 18_392})
    assert kurs.capex_watertap_rp == pytest.approx(2 * dasar.capex_watertap_rp)


def test_sumber_uap_dan_listrik_dapat_dipilih():
    r = _rantai_sederhana()
    jiipe = bom.hitung_bom(r, 300_000, 8000)
    boiler = bom.hitung_bom(r, 300_000, 8000, bom.ParameterBOM(sumber_uap="boiler"))
    assert "uap" in {u["kode"] for u in jiipe.utilitas} and "cng" in {u["kode"] for u in boiler.utilitas}
    cng = next(u for u in boiler.utilitas if u["kode"] == "cng")
    assert cng["rp_thn"] == pytest.approx(boiler.uap_t_thn * boiler.biaya_uap_cng_rp_t, rel=1e-9)
    assert jiipe.golongan_listrik.startswith("Kawasan")
    listrik = [o for o in jiipe.opex if o.sub == "Listrik"]
    assert listrik and all(o.kode == "listrik" for o in listrik)


def test_praoperasi_dirinci_per_fase_dan_mengikuti_parameter():
    r = _rantai_sederhana()
    x = bom.hitung_bom(r, 300_000, 8000)
    fase = {c.tahap for c in x.praoperasi}
    assert set(bom.FASE_PRA) - fase <= {bom.FASE_PRA[2]}        # tanpa membran → fase persiapan membran boleh kosong
    assert all(c.total_rp >= 0 and c.kategori == bom.KAT_KOMISI for c in x.praoperasi)
    # utilitas commissioning = pemakaian per jam OPEX × 24 × hari ekuivalen beban penuh
    p = bom.ParameterBOM()
    hari = p.hari_komisi * p.beban_komisi + p.hari_uji
    uap_opex = next(u for u in x.utilitas if u["kode"] == "uap")
    uap_komisi = next(c for c in x.praoperasi if c.kode == "uap")
    assert uap_komisi.total_rp == pytest.approx(uap_opex["rp_thn"] / 8000 * 24 * hari)
    # uji kinerja lebih lama & suku cadang lebih besar → pra-operasi naik; CAPEX fisik tetap
    lama = bom.hitung_bom(r, 300_000, 8000, bom.ParameterBOM(hari_uji=30, suku_cadang_komisi=0.02))
    assert lama.praoperasi_rp > x.praoperasi_rp and lama.capex_rp == pytest.approx(x.capex_rp)
    cadang = next(c for c in x.praoperasi if c.item.startswith("Suku cadang"))
    assert cadang.total_rp == pytest.approx(0.01 * sum(c.total_rp for c in x.capex if c.kategori != bom.KAT_ISI_AWAL))


def test_golongan_listrik_mengikuti_beban_plant():
    r = _rantai_sederhana()
    r.tahap[0].daya_kw *= 400          # beban besar → ≥ 30 MVA pada kapasitas tinggi
    pln = bom.ParameterBOM(sumber_listrik="pln")
    kecil, besar = bom.hitung_bom(r, 100_000, 8000, pln), bom.hitung_bom(r, 500_000, 8000, pln)
    assert kecil.golongan_listrik != besar.golongan_listrik or besar.daya_mw / 0.85 >= 30
    assert "I-4" in besar.golongan_listrik


def test_rantai_tanpa_nacl_ditolak():
    r = _rantai_sederhana()
    r.tahap[0].kristal_kg_jam = 0.0
    with pytest.raises(ValueError):
        bom.hitung_bom(r, 100_000, 8000)
