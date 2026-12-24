"""Laboratorium Virtual SaltSim (tab Flowchart): susunan tahap sesi → konfigurasi 3D, tanpa pustaka dari internet."""
import re

from core import rantai as rn
from core import saltsim_lab as sl
from core import sesi_rantai as sr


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
    assert cfg["editor"] is False
    assert [(x["id"], x["type"], x["skip"], x["trains"]) for x in cfg["stages"]] == [
        ("t1", "coag", False, 7), ("t2", "uf", True, 7), ("t4", "swro", False, 7), ("t3", "nf", False, 7),
        ("t5", "generic", False, 7)]
    assert cfg["stages"][4]["name"] == rn.MODEL["TAMBAK_SURYA"].nama      # nama tak dikenal tetap jadi label
    assert sr.build_lab_config({"tahap": []}, 0)["stages"] == []


def test_html_tertanam_stabil_dan_tanpa_pustaka_luar():
    cfg = sr.build_lab_config(_sesi(["NF_LAUT", "RO_PX"]), 3)
    html = sl.build_html(cfg)
    assert html == sl.build_html(sr.build_lab_config(_sesi(["NF_LAUT", "RO_PX"]), 3))   # sama → iframe tidak dimuat ulang
    assert '"trains": 3' in html and "/*__CONFIG__*/" not in html
    luar = set(re.findall(r"https?://([^/\"' ]+)", html))
    assert luar <= {"fonts.googleapis.com"}, luar
    assert "<script src" not in html
