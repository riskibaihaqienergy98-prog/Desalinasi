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
        if h.jenis in ("vendor", "resmi", "indeks", "korelasi"):     # bukan ASUMSI → wajib tautan
            assert h.url.startswith("https://"), h.kode


def _rantai_sederhana() -> rn.HasilRantai:
    komp = (("Na_+", 0.39), ("Cl_-", 0.61))
    umpan = rn.Aliran("Brine", air_kg_jam=7400.0, tds_kg_jam=2600.0, komposisi=komp)
    h = rn.jalankan_tahap("KRISTAL_SEDERHANA", umpan, param=rn.ParameterRantai(capex_kristal_usd_per_t_thn=50.0))
    h.posisi = 1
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
    assert kelompok == {"Commissioning", "Variabel", "Tetap"}
    assert x.opex_rp_thn == pytest.approx(x.total_opex("Variabel") + x.total_opex("Tetap"))
    assert x.biaya_total_rp_t > x.opex_rp_t > 0
    # biaya variabel per ton (karung, angkutan) tidak bergantung kapasitas
    karung = [next(o.rp_thn for o in y.opex if o.kode == "karung") / y.kapasitas_t for y in semua]
    assert max(karung) == pytest.approx(min(karung))


def test_timpa_harga_dan_parameter_mengubah_hasil():
    r = _rantai_sederhana()
    dasar = bom.hitung_bom(r, 200_000, 8000)
    mahal = bom.hitung_bom(r, 200_000, 8000, timpa={"karung": 3_800})
    selisih = mahal.opex_rp_thn - dasar.opex_rp_thn
    assert selisih == pytest.approx(200_000 * 20 * 1_900, rel=1e-9)
    jauh = bom.hitung_bom(r, 200_000, 8000, bom.ParameterBOM(jarak_km=300))
    assert jauh.opex_rp_thn > dasar.opex_rp_thn
    kurs = bom.hitung_bom(r, 200_000, 8000, timpa={"kurs": 2 * 18_392})
    assert kurs.capex_watertap_rp == pytest.approx(2 * dasar.capex_watertap_rp)


def test_golongan_listrik_mengikuti_beban_plant():
    r = _rantai_sederhana()
    r.tahap[0].daya_kw *= 400          # beban besar → ≥ 30 MVA pada kapasitas tinggi
    kecil, besar = bom.hitung_bom(r, 100_000, 8000), bom.hitung_bom(r, 500_000, 8000)
    assert kecil.golongan_listrik != besar.golongan_listrik or besar.daya_mw / 0.85 >= 30
    assert "I-4" in besar.golongan_listrik


def test_rantai_tanpa_nacl_ditolak():
    r = _rantai_sederhana()
    r.tahap[0].kristal_kg_jam = 0.0
    with pytest.raises(ValueError):
        bom.hitung_bom(r, 100_000, 8000)
