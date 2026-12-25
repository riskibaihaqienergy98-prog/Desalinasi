"""Tes Mode Rantai Proses: kimia aliran, kristalisasi, ekonomi, dan rantai penuh."""
from dataclasses import replace
from pathlib import Path

import pytest

from core import rantai as rn
from core.ekonomi import ParameterEkonomi, faktor_pemulihan_modal, hitung_plant
from core.preset import PRESET_DEFAULT, dari_dict, dari_json, ke_json, muat_preset
from core.solver import pastikan_solver

LAUT = {"Na_+": 7106, "K_+": 272, "Ca_2+": 316, "Mg_2+": 1013, "SO4_2-": 2395, "HCO3_-": 154, "Cl_-": 12861}
URUTAN_DEFAULT = ("KOAG_ZO", "CLARIFIER_ZO", "UF_ZO", "ANTISKALAN_ZO", "NF_LAUT", "RO_PX", "LSRRO", "MVC", "KRISTAL_WT")


def _ganti_model(konfig, lama: str, baru: str):
    """Konfigurasi dengan tahap ber-model `lama` diganti `baru` (input & opsi model baru = bawaan)."""
    return replace(konfig, tahap=[rn.SpesifikasiTahap(baru) if t.model == lama else t for t in konfig.tahap])


def _per_model(r) -> dict:
    return {h.model_id: h for h in r.tahap}


def _masalah_tata(t) -> list[str]:
    """Pelanggaran geometri gambar proses: garis miring, ujung lepas dari port, garis menembus simbol, kotak bertumpuk."""
    out, S = [], t.simpul
    for g in t.garis:
        p = g.titik
        out += [f"miring {g.dari}->{g.ke}" for (a, b), (c, d) in zip(p, p[1:]) if abs(a - c) > 0.06 and abs(b - d) > 0.06]
        if max(abs(u - v) for u, v in zip(p[0], S[g.dari].port(g.k, True))) > 0.1 or \
                max(abs(u - v) for u, v in zip(p[-1], S[g.ke].port(g.k, False))) > 0.1:
            out.append(f"ujung {g.dari}->{g.ke}")
        for i, s in S.items():
            if s.ikon is None or i in (g.dari, g.ke):
                continue
            x0, y0 = s.x - s.ikon.w / 2 + 1, s.y - s.ikon.ay + 1
            x1, y1 = x0 + s.ikon.w - 2, y0 + s.ikon.h - 2
            if any(max(a, c) > x0 and min(a, c) < x1 and max(b, d) > y0 and min(b, d) < y1
                   for (a, b), (c, d) in zip(p, p[1:])):
                out.append(f"tembus {g.dari}->{g.ke} @ {i}")
    nyata = [s for s in S.values() if s.ikon is not None]
    for n, a in enumerate(nyata):
        for b in nyata[n + 1:]:
            ka, kb = a.kotak(), b.kotak()
            if ka[0] < kb[2] and kb[0] < ka[2] and ka[1] < kb[3] and kb[1] < ka[3]:
                out.append(f"tumpang {a.id} / {b.id}")
    return out


def _svg_sah(lb) -> str:
    import re
    import xml.etree.ElementTree as ET

    assert ET.fromstring(lb.svg).tag.endswith("svg") and lb.lebar > 300 and lb.tinggi > 200
    assert not re.search(r'="[^"]*\b(nan|inf)\b', lb.svg), "koordinat tidak valid"
    return lb.svg


def _h_palsu(model_id: str, topo: dict, posisi: int = 6):
    """HasilTahap tiruan (tanpa solver) untuk menguji gambar proses."""
    from types import SimpleNamespace

    umpan = rn.Aliran("Umpan", air_kg_jam=20000.0, tds_kg_jam=800.0)
    return SimpleNamespace(posisi=posisi, model_id=model_id, nama_model=rn.MODEL[model_id].nama, sukses=True, pesan="",
                           umpan=umpan, topologi=topo, kristal_kg_jam=0.0,
                           produk=rn.Aliran("Air tawar", air_kg_jam=9000.0, tds_kg_jam=2.0, jenis="air_tawar"),
                           konsentrat=rn.Aliran("Brine", air_kg_jam=11000.0, tds_kg_jam=798.0, jenis="brine"))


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


def test_flowchart_model_tanpa_flowsheet_dan_sebelum_run():
    """Tambak & kristalisasi sederhana: flowchart dari logika neraca; ikhtisar bisa dibuat sebelum run."""
    from core import flowchart as fc

    umpan = rn.Aliran("Brine MVC", air_kg_jam=7400.0, tds_kg_jam=2600.0, komposisi=(("Na_+", 0.39), ("Cl_-", 0.61)))
    for mid in ("TAMBAK_SURYA", "KRISTAL_SEDERHANA"):
        h = replace(rn.jalankan_tahap(mid, umpan), posisi=1)
        topo = fc.topologi_tahap(h)
        assert topo["logika"] and {u["peran"] for u in topo["unit"] if u["jenis"] == "keluar"} == {
            "produk", "konsentrat", "kristal"}
        kristal = next(p for p in topo["panah"] if p["aliran"]["fase"] == "padat")
        assert kristal["aliran"]["t_jam"] == pytest.approx(h.kristal_kg_jam / 1000)
        dot = fc.dot_tahap(rn.HasilRantai([h], True, "", umpan), 0, fc.Konteks(F=2.5, N=3, ada_plant=True))
        assert dot.startswith("digraph") and "NaCl kristal" in dot and "Train 3" in dot and "Air laut (intake)" in dot
        from core import gambar_proses as gp

        ktx = fc.Konteks(F=2.5, N=3, ada_plant=True)
        assert _masalah_tata(gp._bangun(topo, h, ktx, gp.PFD, None).tata) == []
        svg = _svg_sah(gp.lembar_tahap(rn.HasilRantai([h], True, "", umpan), 0, ktx))
        assert "NaCl KRISTAL" in svg and "BITTERN" in svg and "logika neraca massa" in svg
        assert "NaCl KRISTAL → GUDANG" in _svg_sah(gp.lembar_plant(rn.HasilRantai([h], True, "", umpan), ktx))
    baris = fc.dot_ikhtisar([fc.TahapIkhtisar(i + 1, m) for i, m in enumerate(URUTAN_DEFAULT)])
    awal = "\n".join(baris)
    assert len(baris) == 3 and all(b.startswith("digraph") for b in baris)       # 9 tahap -> 3 baris × 3 tahap
    assert "× N train" in awal and "Train N" in awal and "lumpur / backwash" in awal and '"nacl"' in baris[-1]
    assert "ke Tahap 4" in baris[0] and "dari Tahap 3" in baris[1]
    assert fc.baris_ikhtisar(9) == [3, 3, 3] and fc.baris_ikhtisar(5) == [3, 2] and fc.baris_ikhtisar(4) == [4]
    assert fc._train_tampil(3) == [1, 2, 3] and fc._train_tampil(20) == [1, 2, 3, None, 20]


def test_gambar_proses_tanpa_solver():
    """Gambar proses (PFD): simbol, garis ortogonal tanpa tabrakan, aliran balik, garis energi ERD → pompa."""
    from core import gambar_proses as gp
    from core.flowchart import Konteks

    ktx = Konteks(F=2.5, N=3, ada_plant=True)

    def U(i, j, peran=None, **k):
        return {"id": i, "label": i, "jenis": j, "peran": peran, **k}

    def P(d, k, port="outlet", t=10.0, gl=40.0):
        return {"dari": d, "ke": k, "port_dari": port, "port_ke": "inlet",
                "aliran": {"t_jam": t, "fase": "cair", "m3_jam": t, "g_L": gl, "bar": 60.0}}

    ro_pat = {"unit": [U("feed", "umpan", "umpan"), U("P1", "pompa", kw=50.0), U("RO", "ro", luas_m2=500.0),
                       U("ERD", "erd", kw=-20.0), U("product", "keluar", "produk"), U("disposal", "keluar", "konsentrat")],
              "panah": [P("feed", "P1", t=20), P("P1", "RO", t=20), P("RO", "product", "permeate", 9, 0.2),
                        P("RO", "ERD", "retentate", 11, 70), P("ERD", "disposal", t=11, gl=70)], "k": 1.0}
    ed = {"unit": [U("feed", "umpan", "umpan"), U("sepa0", "splitter"), U("mix0", "mixer"), U("pump0", "pompa"),
                   U("pump1", "pompa"), U("EDstack", "ed"), U("sepa1", "splitter"), U("prod", "keluar", "produk"),
                   U("disp", "keluar", "konsentrat")],
          "panah": [P("feed", "sepa0", t=20), P("sepa0", "pump1", "to_dil_in", 12), P("pump1", "EDstack", t=12),
                    P("sepa0", "mix0", "to_conc_in0", 8), P("mix0", "pump0", t=30), P("pump0", "EDstack", t=30),
                    P("EDstack", "prod", "outlet_diluate", 11, 20), P("EDstack", "sepa1", "outlet_concentrate", 31, 60),
                    P("sepa1", "disp", "to_disp", 9, 60), P("sepa1", "mix0", "to_conc_in1", 22, 60)], "k": 1.0}

    h = _h_palsu("RO_PAT", ro_pat)
    for gaya in (gp.PFD, gp.GAMBAR):
        b = gp._bangun(ro_pat, h, ktx, gaya, None)
        assert _masalah_tata(b.tata) == []
    t, jenis = b.tata, {(g.dari, g.ke): g.jenis for g in b.tata.garis}
    assert b.tag == {"P1": "P-601", "RO": "RO-601", "ERD": "HT-601"}
    assert jenis[("RO", "product")] == "tawar" and jenis[("ERD", "disposal")] == jenis[("RO", "ERD")] == "buang"
    perm, ret = (next(g for g in t.garis if g.port_dari == p) for p in ("permeate", "retentate"))
    assert t.simpul["RO"].port(perm.k, True)[1] < t.simpul["RO"].port(ret.k, True)[1]      # permeat di atas
    assert t.simpul["RO"].tumpuk == _pv_ro(500.0, ktx)                                         # PV bertumpuk (×n)
    assert len(t.energi) == 1 and t.energi[0]["titik"] and t.energi[0]["jenis"] == "energi"  # turbin → pompa HP
    svg = _svg_sah(gp.lembar_tahap(rn.HasilRantai([h], True, "", h.umpan), 0, ktx))
    assert "P-601 A/B/C" in svg and "TRAIN C (3)" in svg and "INTAKE AIR LAUT" in svg and "energi dipulihkan" in svg

    h = _h_palsu("ED_PEM", ed, 7)
    b = gp._bangun(ed, h, ktx, gp.PFD, None)
    assert _masalah_tata(b.tata) == []
    assert [(g.dari, g.ke) for g in b.tata.garis if g.balik] == [("sepa1", "mix0")]         # resirkulasi konsentrat
    assert gp.huruf_train(1) == "" and gp.huruf_train(2) == "A/B" and gp.huruf_train(20) == "A~T"
    assert gp.huruf_train(27) == "A~AA" and gp.huruf_ke(26) == "Z"


def _pv_ro(luas: float, ktx) -> int:
    from core.flowchart import jumlah_pv

    return jumlah_pv(luas, "ro", ktx)[0]


def test_faktor_pemulihan_modal():
    assert faktor_pemulihan_modal(0.10, 20) == pytest.approx(0.11746, rel=1e-4)
    assert faktor_pemulihan_modal(0.0, 10) == pytest.approx(0.1)


def test_preset_json_bolak_balik():
    s = muat_preset(PRESET_DEFAULT)
    assert s.konfig.model == URUTAN_DEFAULT and s.konfig.tss_mg_L > 0
    s2 = dari_json(ke_json(s))
    assert s2.konfig.ion_mg_L == s.konfig.ion_mg_L
    assert s2.konfig == s.konfig                          # urutan, input & opsi per posisi
    assert s2.ekonomi == s.ekonomi and s2.konfig.param == s.konfig.param
    with pytest.raises(ValueError):
        dari_json('{"jenis": "model_tunggal"}')


def test_preset_dari_versi_lain_tetap_bisa_dimuat():
    import json

    d = json.loads(ke_json(muat_preset(PRESET_DEFAULT)))
    d["param"]["parameter_versi_baru"] = 1.0           # kunci tak dikenal diabaikan
    d["ekonomi"]["pajak_karbon"] = 50.0
    del d["ekonomi"]["kurs_rp_per_usd"]                  # kunci hilang memakai nilai bawaan
    s = dari_json(json.dumps(d))
    assert s.ekonomi.kurs_rp_per_usd == ParameterEkonomi().kurs_rp_per_usd


def test_konfigurasi_format_lama_v1_tetap_bisa_dimuat():
    """File JSON v1.0–v1.2 (model per kelompok tetap) menjadi urutan 5 tahap dengan input per posisi."""
    lama = {"nama": "lama", "ion_mg_L": LAUT, "model": {"pretreatment": "LEWATI_PRE", "desal": "RO_PAT", "pemekatan": "LSRRO",
                                                        "termal": "MVC", "kristal": "TAMBAK_SURYA"},
            "opsi_pengguna": {"LSRRO": {"NumberOfStages": 2}},
            "input_pengguna": {"RO_PAT": {"fs.RO.recovery_mass_phase_comp[0.0,Liq,H2O]": {"value": 0.5, "fixed": True}}}}
    s = dari_dict(lama)
    assert s.konfig.model == ("RO_PAT", "LSRRO", "MVC", "TAMBAK_SURYA")     # tahap 'lewati' dihapus
    assert s.konfig.tahap[0].input["fs.RO.recovery_mass_phase_comp[0.0,Liq,H2O]"]["value"] == 0.5
    assert s.konfig.tahap[1].opsi == {"NumberOfStages": 2} and s.konfig.tss_mg_L == 0


def test_periksa_urutan():
    assert rn.periksa_urutan(())[0][0] == "error"
    assert rn.periksa_urutan(URUTAN_DEFAULT) == []
    tingkat = [t for t, _ in rn.periksa_urutan(("RO_PX", "NF_LAUT", "MVC"))]
    assert "warning" in tingkat                                    # NF setelah brine dipekatkan & tanpa kristalisasi
    assert any("pretreatment" in m for _, m in rn.periksa_urutan(("RO_PX", "UF_ZO", "KRISTAL_WT")))


@pytest.mark.parametrize("mid", ["KOAG_ZO", "CLARIFIER_ZO", "UF_ZO", "ANTISKALAN_ZO"])
def test_unit_zero_order_neraca_tds_lolos_tss_turun(mid):
    if not pastikan_solver(boleh_unduh=False).tersedia:
        pytest.skip("IPOPT tidak tersedia")
    umpan = rn.aliran_air_laut(500, LAUT, tss_mg_L=20)
    h = rn.jalankan_tahap(mid, umpan)
    assert h.sukses, h.pesan
    assert h.faktor_skala == pytest.approx(1.0)               # disolve langsung pada debit train
    keluar = [a for a in (h.produk, h.konsentrat) if a is not None]
    assert sum(a.air_kg_jam for a in keluar) == pytest.approx(umpan.air_kg_jam, rel=1e-9)
    assert sum(a.tds_kg_jam for a in keluar) == pytest.approx(umpan.tds_kg_jam, rel=1e-9)
    assert sum(a.tss_kg_jam for a in keluar) == pytest.approx(umpan.tss_kg_jam, rel=1e-6)
    assert h.produk.fraksi_massa == pytest.approx(umpan.fraksi_massa, rel=1e-9)   # garam terlarut lolos
    assert h.capex_usd > 0 and h.opex_lain_usd_thn > 0 and h.detail is not None
    assert rn.aliran_ke_tahap_berikut(h) is h.produk                              # air terolah diteruskan
    if mid == "KOAG_ZO":
        assert h.konsentrat is None and h.opex_aliran_usd_jam > 0                 # alum & polimer
    else:
        assert h.konsentrat.jenis == "limbah" and h.produk.tss_mg_L < 0.5 * umpan.tss_mg_L


# --------------------------------------------------- integrasi (rantai penuh)
@pytest.fixture(scope="module")
def pelari_default():
    if not pastikan_solver(boleh_unduh=False).tersedia:
        pytest.skip("IPOPT tidak tersedia")
    from core.sweep import PelariHangat

    s = muat_preset(PRESET_DEFAULT)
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
    assert tuple(h.model_id for h in r.tahap) == URUTAN_DEFAULT
    assert [h.posisi for h in r.tahap] == list(range(1, 10))
    h = _per_model(r)
    sec = {mid: x.sec_kwh_m3 for mid, x in h.items()}
    assert 2.0 < sec["RO_PX"] < 4.0
    assert 3.0 < sec["LSRRO"] < 12.0
    assert 15.0 < sec["MVC"] < 35.0
    rej_na = next(e["value"] for e in h["NF_LAUT"].keluaran if e["name"] == "Na_+ obs. rejection")
    rej_so4 = next(e["value"] for e in h["NF_LAUT"].keluaran if e["name"] == "SO4_2- obs. rejection")
    assert rej_so4 > 0.9 and rej_na < 0.3                 # NF: divalen tertahan, NaCl lolos
    brine_mvc = h["MVC"].konsentrat.fraksi_massa
    assert brine_mvc == pytest.approx(s.konfig.param.target_brine_mvc, abs=0.005)
    # pretreatment: TSS turun bertahap sampai < 1 mg/L sebelum NF, tanpa peringatan TSS di membran
    tss = [x.produk.tss_mg_L for x in r.tahap[:4]]
    assert tss[0] > 10 and tss[1] < 1 and tss[-1] < 0.01 and h["NF_LAUT"].umpan is r.tahap[3].produk
    assert not any("TSS" in w for x in r.tahap for w in x.peringatan)
    p = hitung_plant(r, 500_000, 500, s.ekonomi)
    assert p.limbah_pretreatment_m3_thn > 0 and p.brine_buang_m3_thn == 0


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


def test_bom_default_dari_simulasi(hasil_default):
    from core import bom, bom_ui

    s, r = hasil_default
    semua = bom.ringkasan_kapasitas(r, s.ekonomi.jam_operasi, suku_bunga=s.ekonomi.suku_bunga, umur=s.ekonomi.umur_tahun)
    kecil, besar = semua[0], semua[-1]
    p = hitung_plant(r, 500_000, s.konfig.debit_basis_m3_jam, s.ekonomi)
    assert besar.jumlah_train == p.jumlah_train and besar.debit_m3_jam == pytest.approx(p.debit_air_laut_m3_jam)
    assert {"tawas", "pam", "antiskalan", "naocl", "smbs", "dbnpa", "sitrat", "naoh", "hcl", "defoamer"} <= {
        k.kode for k in besar.kimia}
    assert {"Elemen NF", "Elemen SWRO", "Modul UF"} <= {m["nama"] for m in besar.membran}

    def elemen(x, nama):
        return next(m["jumlah"] for m in x.membran if m["nama"] == nama)

    assert elemen(besar, "Elemen SWRO") == pytest.approx(5 * elemen(kecil, "Elemen SWRO"), rel=0.01)
    # rincian equipment + membran WaterTAP + sisa = CAPEX WaterTAP tiap tahap
    for h in r.tahap:
        item, mem = bom._equipment_train(h)
        if item:
            sisa = max(0.0, h.capex_usd - sum(c for _, c, _, _ in item) - mem)
            assert sum(c for _, c, _, _ in item) + mem + sisa == pytest.approx(h.capex_usd, rel=1e-6)
    assert besar.modal_rp > 0.8 * besar.capex_watertap_rp
    assert any(o.kode == "uap" for o in besar.opex) and besar.uap_t_thn > 0 and besar.opex_rp_t > 0
    assert besar.capex_kategori(bom.KAT_ISI_AWAL) > 0 and besar.praoperasi_rp > 0
    assert {c.tahap for c in besar.praoperasi} == set(bom.FASE_PRA)         # rantai dengan membran → semua fase terisi
    assert 0.005 < besar.praoperasi_rp / besar.capex_rp < 0.10
    # validasi: fluks SWRO model jauh di atas pedoman FilmTec → ditandai; MVC & kristalisator dicek
    fluks = {v["objek"]: v for v in besar.validasi if v["aspek"] == "Fluks membran"}
    assert any("SWRO" in k and v["status"] == "warn" for k, v in fluks.items())
    assert {"Fluks membran", "Porsi CAPEX", "Energi spesifik"} <= {v["aspek"] for v in besar.validasi}
    assert besar.capex_rp / besar.kapasitas_t <= kecil.capex_rp / kecil.kapasitas_t      # skala ekonomi fasilitas
    xlsx = bom_ui.excel_bom(semua, besar, r, 18_392, {})
    assert xlsx[:2] == b"PK"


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
    keadaan["hasil"] = [("9 tahap", s.konfig.model, r)]
    at.session_state["rantai"] = keadaan
    at.run()
    assert not at.exception, at.exception
    html = " ".join(h.proto.body for h in at.get("html"))
    assert all(x in html for x in ("Produksi NaCl", "Biaya bersih per ton NaCl", "Energi spesifik", "Emisi CO₂",
                                   "Ringkasan eksekutif", "Kesimpulan", "Hasil simulasi"))
    assert {"Air tawar", "Biaya per ton NaCl", "CAPEX", "Daya listrik"} <= {m.label for m in at.metric}
    assert any("Neraca massa tertutup" in x.value for x in at.success)
    # tab BOM: estimasi CAPEX & OPEX bersumber + unduhan Excel
    assert "BOM — Estimasi CAPEX dan OPEX Resmi" in html and "Daftar harga &amp; sumber" in html
    assert any(b.proto.label == "Unduh BOM (.xlsx)" for b in at.get("download_button"))
    # tab Flowchart (bawaan: gambar proses): rangkaian sistem plant + 1 PFD per tahap, masing-masing bisa diunduh
    from core.flowchart import TAMPILAN, baris_ikhtisar

    lab = [g for g in at.get("iframe") if "window.SALTSIM_CONFIG" in g.proto.srcdoc]   # Laboratorium Virtual SaltSim 3D
    gambar = [g for g in at.get("iframe") if g not in lab]
    n_train = hitung_plant(r, s.target_nacl_t_thn, s.konfig.debit_basis_m3_jam, s.ekonomi).jumlah_train
    from core.sesi_rantai import PRE_BERSAMA_LAB

    per_train = sum(1 for h in r.tahap if h.model_id not in PRE_BERSAMA_LAB)        # pretreatment bersama = 1 sistem
    assert len(lab) == 1 and lab[0].proto.srcdoc.count(f'"trains": {n_train}') == per_train
    assert len(gambar) == 1 + len(r.tahap) and all("<svg" in g.proto.srcdoc for g in gambar)
    assert "RANGKAIAN SISTEM PLANT" in gambar[0].proto.srcdoc and "PROCESS FLOW DIAGRAM" in gambar[1].proto.srcdoc
    assert len([b for b in at.get("download_button") if b.proto.label == "Unduh gambar (SVG)"]) == 1 + len(r.tahap)
    assert not at.get("graphviz_chart")
    # tampilan lama (diagram blok v1.4) tetap tersedia: alur plant (per baris) + 1 flowchart rinci per tahap
    at.radio(key="fc_tampilan").set_value(TAMPILAN[1]).run()
    assert not at.exception, at.exception
    assert len(at.get("graphviz_chart")) == len(baris_ikhtisar(len(r.tahap))) + len(r.tahap)
    assert [g for g in at.get("iframe") if "window.SALTSIM_CONFIG" not in g.proto.srcdoc] == []   # hanya lab 3D


def test_flowchart_dari_topologi_model_watertap(hasil_default):
    from core import flowchart as fc

    s, r = hasil_default
    p = hitung_plant(r, s.target_nacl_t_thn, s.konfig.debit_basis_m3_jam, s.ekonomi)
    ktx = fc.konteks_plant(p)
    for i, h in enumerate(r.tahap):
        topo = h.topologi
        assert topo and topo["panah"], h.model_id
        jenis = {u["jenis"] for u in topo["unit"]}
        assert "lewat" not in jenis and {"umpan", "keluar"} <= jenis, (h.model_id, jenis)
        # panah umpan membawa aliran yang sama dengan umpan tahap (= keluaran tahap sebelumnya)
        umpan = {u["id"] for u in topo["unit"] if u["jenis"] == "umpan"}
        masuk = next(x["aliran"] for x in topo["panah"] if x["dari"] in umpan)
        assert masuk["t_jam"] == pytest.approx(h.umpan.massa_kg_jam / 1000, rel=1e-3), h.model_id
        dot = fc.dot_tahap(r, i, ktx)
        assert dot.startswith("digraph") and f"Train {p.jumlah_train}" in dot and "header umpan" in dot
        if i + 1 < len(r.tahap):                               # panah keluar menuju equipment input tahap berikut
            assert f"Ke Tahap {i + 2}" in dot and fc.unit_pertama(r.tahap[i + 1].topologi) in dot
        # gambar proses (PFD): geometri bersih, tag berakhiran A~T, konektor ke equipment input tahap berikut
        from core import gambar_proses as gp

        for gaya in (gp.PFD, gp.GAMBAR):
            b = gp._bangun(topo, h, ktx, gaya, r.tahap[i + 1] if i + 1 < len(r.tahap) else None)
            assert _masalah_tata(b.tata) == [], (h.model_id, gaya.rinci)
        svg = _svg_sah(gp.lembar_tahap(r, i, ktx))
        assert f"TAHAP {h.posisi} · " in svg and f"A~{gp.huruf_ke(p.jumlah_train)}" in svg
        assert f"TRAIN {gp.huruf_ke(p.jumlah_train)} ({p.jumlah_train})" in svg and "Tabel aliran (per train)" in svg
        if i + 1 < len(r.tahap):
            nx = r.tahap[i + 1]
            tag = gp.tag_unit(nx.topologi["unit"], nx.posisi)[gp._id_pertama(nx.topologi)]
            assert f"KE TAHAP {i + 2} · " in svg and f"({tag} A~" in svg, h.model_id
    h = _per_model(r)
    ro = {u["label"]: u for u in h["RO_PX"].topologi["unit"]}
    assert {"Pompa tekanan tinggi", "Pressure exchanger", "Membran RO", "Pompa booster PX", "Splitter umpan"} <= set(ro)
    d = h["RO_PX"].detail
    assert ro["Membran RO"]["luas_m2"] == pytest.approx(d["area"] * h["RO_PX"].faktor_skala, rel=1e-6)
    pv, n_el = fc.jumlah_pv(ro["Membran RO"]["luas_m2"], "ro", ktx)       # rumus sama dengan Excel (ro_PVtr)
    import math
    assert n_el == 7 and pv == math.ceil(math.ceil(math.ceil(d["area"] * h["RO_PX"].faktor_skala * p.faktor / 37) / 7)
                                         / p.jumlah_train)
    assert len([u for u in h["LSRRO"].topologi["unit"] if u["jenis"] == "ro"]) == h["LSRRO"].detail["n"]
    kr = h["KRISTAL_WT"].topologi                              # satu unit: simpul batas dari port
    assert {u["peran"] for u in kr["unit"] if u["jenis"] == "keluar"} == {"produk", "konsentrat", "kristal"}
    assert {u["label"] for u in h["MVC"].topologi["unit"]} >= {"Evaporator", "Kompresor uap", "HX distilat", "HX brine"}
    assert any(u.get("dosis") for u in h["KOAG_ZO"].topologi["unit"])
    jml = dict(fc.jumlah_equipment(h["RO_PX"].topologi, ktx))
    assert jml["pompa"] == 2 and jml["unit PX"] >= 1 and jml["PV RO"] == pv
    ikh = "\n".join(fc.dot_ikhtisar([fc.TahapIkhtisar(x.posisi, x.model_id, x) for x in r.tahap], r.umpan, ktx))
    assert f"× {p.jumlah_train} train" in ikh and "→ Pompa primer 1" in ikh and '"nacl"' in ikh
    # gambar proses: lembar plant & ciri khas tiap model
    from core import gambar_proses as gp

    plant = _svg_sah(gp.lembar_plant(r, ktx))
    assert all(f"TAHAP {x.posisi} · " in plant for x in r.tahap) and "INTAKE AIR LAUT" in plant
    assert f"×{p.jumlah_train} TRAIN" in plant and "NaCl KRISTAL → GUDANG" in plant and "DOSING ALUM" in plant
    ro_px = gp._bangun(h["RO_PX"].topologi, h["RO_PX"], ktx, gp.PFD, h["LSRRO"]).tata
    assert [(g.dari, g.ke) for g in ro_px.garis if g.balik] == [("RO", "PXR")]      # brine RO kembali ke PX
    assert ro_px.simpul["RO"].tumpuk == pv and ro_px.simpul["PXR"].tumpuk == jml["unit PX"]
    lsrro = gp._bangun(h["LSRRO"].topologi, h["LSRRO"], ktx, gp.PFD, h["MVC"]).tata
    assert len(lsrro.energi) == 2 and {e["jenis"] for e in lsrro.energi} == {"energi"}    # ERD i → pompa primer i
    mvc = gp._bangun(h["MVC"].topologi, h["MVC"], ktx, gp.PFD, h["KRISTAL_WT"]).tata
    assert {g.jenis for g in mvc.garis} >= {"uap", "tawar", "proses"} and mvc.energi[0]["jenis"] == "uap"


# ------------------------------------------------------ tahap 4: skenario & sweep
def test_kombinasi_dan_label_skenario():
    from core.sesi_rantai import daftar_kombinasi
    from core.sweep import label_skenario, rentang, titik_ular

    s = {"tahap": [{"pilihan": ["NF_LAUT", "LEWATI"]}, {"pilihan": ["RO_PX", "RO_PAT", "RO_NOERD"]}, {"pilihan": ["LSRRO"]},
                   {"pilihan": ["MVC"]}, {"pilihan": ["KRISTAL_WT"]}]}
    komb = daftar_kombinasi(s)
    assert len(komb) == 6
    assert all(k[2:] == ("LSRRO", "MVC", "KRISTAL_WT") for k in komb)
    assert label_skenario(komb[0]) == "NF → RO-PX → LSRRO → MVC → Kristalisator"
    assert "NF" not in label_skenario(komb[-1])          # tahap dilewati tidak ditulis
    assert label_skenario(URUTAN_DEFAULT).startswith("Koag-flok → Clarifier → UF → Antiscalant+CF → NF")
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
    k = _ganti_model(s.konfig, "RO_PX", "RO_PAT")
    k.tahap[5].input = dict(s.konfig.tahap[5].input)                 # recovery SWRO sama
    r_pat = rn.jalankan_rantai(k, jalankan=pel)
    assert r_pat.sukses, r_pat.pesan
    sec = lambda r: next(h.sec_kwh_m3 for h in r.tahap if h.kelompok == "desal")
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
    k = _ganti_model(s.konfig, "LSRRO", mid)
    r = rn.jalankan_rantai(k, jalankan=pel)
    assert r.sukses, r.pesan
    for b in rn.neraca_massa(r):
        assert abs(b["Galat TDS (%)"]) < 1.0 and abs(b["Galat air (%)"]) < 1.0, b
    # gambar proses model bersiklus (resirkulasi): geometri tetap bersih
    from core import flowchart as fc
    from core import gambar_proses as gp

    ktx = fc.konteks_plant(hitung_plant(r, s.target_nacl_t_thn, k.debit_basis_m3_jam, s.ekonomi))
    i = next(n for n, h in enumerate(r.tahap) if h.model_id == mid)
    t = gp._bangun(r.tahap[i].topologi, r.tahap[i], ktx, gp.PFD, r.tahap[i + 1]).tata
    assert _masalah_tata(t) == [] and any(g.balik for g in t.garis)
    assert f"TAHAP {i + 1} · " in _svg_sah(gp.lembar_tahap(r, i, ktx)) and _svg_sah(gp.lembar_plant(r, ktx))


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
        skenario=s, label="9 tahap", hasil=r, plant=p, versi_aplikasi="uji",
        versi_watertap="1.8.0", disusun_oleh="Penguji", judul_proyek="Uji",
        sweep={"baris": baris, "s1": sb, "s2": None, "metrik": "biaya_bersih_per_t_rp"},
        tornado={"dasar": dasar, "baris": tor, "metrik": "biaya_bersih_per_t_rp", "persen": 0.2}))
    assert pdf[:5] == b"%PDF-" and len(pdf) > 50_000
    assert pdf.count(b"/Type /Page\n") + pdf.count(b"/Type /Page ") + pdf.count(b"/Type/Page") >= 6


def test_laporan_teknis_a4_8_halaman(hasil_default):
    """Laporan Teknis (mock-up langkah 8): 8 bagian = 8 halaman A4; PDF, pratinjau HTML, dan Word dari model isi yang sama."""
    import io
    import re
    import zipfile
    from xml.dom import minidom

    from core import laporan_fs_a4 as la
    from core import laporan_teknis as lt
    from core import word_a4 as wa

    s, r = hasil_default
    p = hitung_plant(r, s.target_nacl_t_thn, s.konfig.debit_basis_m3_jam, s.ekonomi)
    hal = lt.susun(s, "9 tahap", r, p, {"penyusun": "Penguji", "tanggal": "1 Januari 2027"})
    assert [h.bagian for h in hal] == [nama for _, nama, _ in lt.BAGIAN]
    pdf = la.buat_pdf(hal, "Uji laporan teknis", "Internal")
    assert pdf[:5] == b"%PDF-" and len(re.findall(rb"/Type\s*/Page(?![s\w])", pdf)) == 8
    assert len(re.findall(r'<div class="a4[ "]', la.html_pratinjau(hal, "Uji"))) == 8      # tanpa pembungkus .a4w
    sebagian = lt.susun(s, "9 tahap", r, p, {}, ["sampul", "ringkasan", "ekonomi"])
    assert len(sebagian) == 3
    z = zipfile.ZipFile(io.BytesIO(wa.buat_docx(hal, "Uji")))
    assert {"[Content_Types].xml", "word/document.xml", "word/footer1.xml"} <= set(z.namelist())
    dok = minidom.parseString(z.read("word/document.xml"))
    assert len(dok.getElementsByTagName("w:pageBreakBefore")) == 7
    kn = lt.keuangan(p, s.ekonomi)
    assert abs(kn["impas_garam"] - p.biaya_bersih_per_t_rp) < 1e-6


def test_laporan_teknis_di_halaman_laporan(hasil_default):
    """Hasil simulasi langkah 3 muncul sebagai Laporan Teknis di langkah 8 (dulu tab Laporan & ekspor di langkah 3)."""
    from streamlit.testing.v1 import AppTest

    s, r = hasil_default
    at = AppTest.from_file(str(Path(__file__).resolve().parent.parent / "app.py"), default_timeout=300)
    at.secrets["APP_PASSWORD"] = "uji"
    at.run()
    at.text_input(key="input_password").input("uji")
    at.button[0].click().run()
    at.switch_page("halaman/rantai.py").run()
    keadaan = at.session_state["rantai"]
    keadaan["hasil"] = [("9 tahap", s.konfig.model, r)]
    at.session_state["rantai"] = keadaan
    at.switch_page("halaman/fs/laporan.py").run()
    assert not at.exception, at.exception
    at.button(key="fs-lap-pilih-teknis").click().run()
    assert not at.exception, at.exception
    teks = " ".join(h.proto.body for h in at.get("html"))
    assert "LAPORAN TEKNIS" in teks and "Ringkasan eksekutif" in teks and "8 halaman" in teks
    label = [b.proto.label for b in at.get("download_button")]
    assert label == ["Ekspor Excel", "Ekspor Word", "Ekspor PDF"]
    assert not any(b.proto.disabled for b in at.get("download_button"))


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
                        ("kr_pur", p.kemurnian_persen / 100)] + (
                       [("ek_lpt", p.limbah_pretreatment_m3_thn)] if p.limbah_pretreatment_m3_thn else []):
        x = nilai_nama(data, nilai, nama)
        assert abs(x / acuan - 1) < toleransi, (nama, x, acuan)
    assert abs(nilai_nama(data, nilai, "bom_selisih")) < 1e-9          # BOM memuat semua komponen CAPEX


def test_excel_tidak_dibuat_untuk_kombinasi_lain():
    from core.excel_perhitungan import alasan_tidak_didukung

    def hasil(*model):
        tahap = [rn.HasilTahap(rn.MODEL[m].kelompok, m, rn.MODEL[m].nama, True, "", posisi=i) for i, m in enumerate(model, 1)]
        return rn.HasilRantai(tahap, True, "", rn.aliran_air_laut(500, LAUT))

    alasan = alasan_tidak_didukung(hasil("RO_PX", "LSRRO", "MVC", "TAMBAK_SURYA"))
    assert alasan and "1. RO-PX" in alasan and "Tambak" in alasan
    # pretreatment setelah NF tidak didukung; pretreatment di depan (urutan bebas) didukung -> hanya kurang detail
    assert "Susunan" in alasan_tidak_didukung(hasil("NF_LAUT", "UF_ZO", "RO_PX", "LSRRO", "MVC", "KRISTAL_WT"))
    assert "Detail" in alasan_tidak_didukung(hasil("UF_ZO", "KOAG_ZO", "NF_LAUT", "RO_PX", "LSRRO", "MVC", "KRISTAL_WT"))


def test_excel_perhitungan_kasus_default(hasil_default):
    import io

    import openpyxl

    from core.excel_perhitungan import alasan_tidak_didukung, buat_excel

    s, r = hasil_default
    assert alasan_tidak_didukung(r) is None
    data = buat_excel(r, s, "uji", "uji")
    assert openpyxl.load_workbook(io.BytesIO(data)).sheetnames == [
        "Petunjuk", "0 Basis", "1-4 Pretreatment", "5 NF", "6 SWRO", "7 LSRRO", "8 MVC", "9 Kristalisasi", "10 Ekonomi",
        "11 Ringkasan", "12 BOM", "13 Sumber harga"]
    _cek_excel(data, r, s, 0.01)


def test_excel_perhitungan_kasus_berubah(pelari_default):
    """Urutan & jumlah tahap pretreatment, TSS, recovery UF/NF/SWRO, jumlah tahap LSRRO, yield, target, dan jam operasi
    berubah → Excel tetap sama dengan aplikasi."""
    import io
    import json

    import openpyxl

    from core.excel_perhitungan import buat_excel

    s, _, pel = pelari_default
    d = json.loads(ke_json(s))
    t = {x["model"]: x for x in d["tahap"]}
    d["tahap"] = [t[m] for m in ("CLARIFIER_ZO", "KOAG_ZO", "UF_ZO", "NF_LAUT", "RO_PX", "LSRRO", "MVC", "KRISTAL_WT")]
    d["tss_mg_L"] = 35.0
    d["target_nacl_t_thn"] = 300_000
    t["UF_ZO"]["input"]["fs.uf.recovery_frac_mass_H2O[0.0]"] = {"value": 0.9, "fixed": True}
    t["LSRRO"]["opsi"]["NumberOfStages"] = 2
    t["NF_LAUT"]["input"]["fs.NF.nfUnit.recovery_vol_phase[0.0,Liq]"]["value"] = 0.6
    t["RO_PX"]["input"]["fs.RO.recovery_mass_phase_comp[0.0,Liq,H2O]"]["value"] = 0.55
    d["param"]["yield_nacl"] = 0.85
    d["ekonomi"]["jam_operasi"] = 8200
    s2 = dari_json(json.dumps(d))
    r2 = rn.jalankan_rantai(s2.konfig, jalankan=pel)
    assert r2.sukses, r2.pesan
    uf = _per_model(r2)["UF_ZO"]
    assert uf.konsentrat.air_kg_jam == pytest.approx(0.1 * uf.umpan.air_kg_jam, rel=1e-6)
    data = buat_excel(r2, s2)
    _cek_excel(data, r2, s2, 0.015)
    assert openpyxl.load_workbook(io.BytesIO(data)).sheetnames[2:4] == ["1-3 Pretreatment", "4 NF"]


def test_urutan_bebas_swro_di_posisi_pertama(pelari_default):
    """Tahap 1 boleh diisi SWRO langsung dari air laut; tahap membran tanpa pretreatment diberi peringatan TSS."""
    s, _, pel = pelari_default
    k = replace(s.konfig, tahap=[t for t in s.konfig.tahap if t.model in ("RO_PX", "LSRRO", "MVC", "KRISTAL_WT")])
    r = rn.jalankan_rantai(k, jalankan=pel)
    assert r.sukses, r.pesan
    assert r.tahap[0].model_id == "RO_PX" and r.tahap[0].umpan.nama == "Air laut"
    assert any("TSS" in w for w in r.tahap[0].peringatan)
    for b in rn.neraca_massa(r):
        assert abs(b["Galat TDS (%)"]) < 1.0 and abs(b["Galat air (%)"]) < 1.0, b
    p = hitung_plant(r, 500_000, 500, s.ekonomi)
    assert p.konsentrat_nf_m3_thn == 0 and p.garam_t_thn == pytest.approx(500_000)


def test_tahap_sama_dua_kali_dengan_input_berbeda(pelari_default):
    """Model yang sama boleh dipakai di dua posisi dengan input masing-masing (mis. RO dua kali)."""
    s, _, pel = pelari_default
    ro = next(t for t in s.konfig.tahap if t.model == "RO_PX")
    kunci = "fs.RO.recovery_mass_phase_comp[0.0,Liq,H2O]"
    ro1 = rn.SpesifikasiTahap("RO_PX", {**ro.input, kunci: {"value": 0.4, "fixed": True}})
    ro2 = rn.SpesifikasiTahap("RO_PX", {**ro.input, kunci: {"value": 0.3, "fixed": True}})
    k = replace(s.konfig, tahap=[ro1, ro2, rn.SpesifikasiTahap("KRISTAL_SEDERHANA")])
    r = rn.jalankan_rantai(k, jalankan=pel)
    assert r.sukses, r.pesan
    h1, h2 = r.tahap[0], r.tahap[1]
    assert h2.umpan is h1.konsentrat
    assert h1.produk.air_kg_jam / h1.umpan.air_kg_jam == pytest.approx(0.4, abs=1e-3)
    assert h2.produk.air_kg_jam / h2.umpan.air_kg_jam == pytest.approx(0.3, abs=1e-3)
