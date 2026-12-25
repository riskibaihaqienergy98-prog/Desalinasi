"""Laboratorium Virtual SaltSim (tab Flowchart): susunan tahap sesi → konfigurasi 3D, tanpa pustaka dari internet."""
import re

from core import rantai as rn
from core import saltsim_lab as sl
from core import sesi_rantai as sr


def _ada_angka(teks: str) -> bool:
    return bool(re.search(r"\d", teks.replace("3D", "")))                 # "bentuk 3D" bukan angka desain


def _sesi(model: list[str]) -> dict:
    return {"tahap": [{"uid": i + 1, "pilihan": [m]} for i, m in enumerate(model)]}


def test_semua_model_aplikasi_punya_jenis_3d_yang_tepat():
    harap = {"KOAG_ZO": "coag", "CLARIFIER_ZO": "clarifier", "UF_ZO": "uf", "ANTISKALAN_ZO": "cartridge", "NF_LAUT": "nf",
             "RO_PX": "swro", "RO_PAT": "swro", "RO_NOERD": "swro", "LSRRO": "lsrro", "OARO": "oaro", "MVC": "mvc",
             "KRISTAL_WT": "crystallizer", "KRISTAL_SEDERHANA": "crystallizer", "TAMBAK_SURYA": "generic",
             "ED_PEM": "generic", "MD_PEM": "generic"}
    for mid, m in rn.MODEL.items():
        if not rn.lewati(mid):
            assert sl.guess_type(m.nama) == harap[mid], mid


def test_urutan_lewati_train_dan_id_mengikuti_sesi():
    s = _sesi(["KOAG_ZO", "UF_ZO", "NF_LAUT", "RO_PX", "TAMBAK_SURYA"])
    s["tahap"][1] = {"uid": 2, "pilihan": ["LEWATI"], "_sebelum": "UF_ZO"}
    s["tahap"][2], s["tahap"][3] = s["tahap"][3], s["tahap"][2]          # geser
    cfg = sr.build_lab_config(s, 7)
    assert cfg["editor"] is False and cfg["total"] == 5
    # nomor = posisi di tab Susunan (tahap dilewati tetap terhitung); koagulasi = sistem bersama plant (1 unit)
    assert [(x["id"], x["num"], x["type"], x["skip"], x["trains"], x.get("shared", False)) for x in cfg["stages"]] == [
        ("t1", 1, "coag", False, 1, True), ("t2", 2, "uf", True, 7, False), ("t4", 3, "swro", False, 7, False),
        ("t3", 4, "nf", False, 7, False), ("t5", 5, "generic", False, 7, False)]
    tambak = cfg["stages"][4]
    assert tambak["name"] == rn.MODEL["TAMBAK_SURYA"].nama                # nama tak dikenal tetap jadi label
    assert "tambak" in tambak["fn"] and tambak["chips"] and "Beri tahu pengembang" not in tambak["note"]
    assert not _ada_angka(tambak["fn"] + tambak["note"])                  # teks info tanpa angka desain
    assert sr.build_lab_config({"tahap": []}, 0)["stages"] == []


def test_teks_info_khusus_tanpa_angka_dan_model_dikenal():
    assert set(sr.TEKS_LAB) <= set(rn.MODEL) and sr.PRE_BERSAMA_LAB <= set(rn.MODEL)
    for mid, t in sr.TEKS_LAB.items():
        assert set(t) <= {"fn", "note", "chips"}, mid
        assert not _ada_angka(" ".join([t.get("fn", ""), t.get("note", "")] + t.get("chips", []))), mid
    cfg = sr.build_lab_config(_sesi(["RO_NOERD"]), 2)
    assert "Pressure exchanger" not in cfg["stages"][0]["chips"] and "tanpa pemulih energi" in cfg["stages"][0]["fn"]


def test_html_tertanam_stabil_dan_tanpa_pustaka_luar():
    cfg = sr.build_lab_config(_sesi(["NF_LAUT", "RO_PX"]), 3)
    html = sl.build_html(cfg)
    assert html == sl.build_html(sr.build_lab_config(_sesi(["NF_LAUT", "RO_PX"]), 3))   # sama → iframe tidak dimuat ulang
    assert '"trains": 3' in html and "/*__CONFIG__*/" not in html
    luar = set(re.findall(r"https?://([^/\"' ]+)", html))
    assert luar <= {"fonts.googleapis.com"}, luar
    assert "<script src" not in html
