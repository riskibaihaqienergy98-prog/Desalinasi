"""Mesin FS (lini masa Panduan NPV-IRR-PP) harus identik dengan kertas kerja Excel "Desember 26".

Acuan = nilai hasil hitungan Excel (tests/data/acuan_desember26.json, dibuat tools/ekstrak_desember.py;
skenario dihitung Excel lewat otomasi). Parameter BOM pil 2 diambil dari acuan agar lini masa diuji
terpisah dari mesin BOM.
"""
import json
from pathlib import Path

import pytest

from core import fs_desember as fd
from core.fs_lini import hitung_lini, irr, npv_excel

ACUAN = json.loads((Path(__file__).parent / "data" / "acuan_desember26.json").read_text(encoding="utf-8"))
INDIKATOR = ["npv", "irr", "pot", "payback", "payback_diskonto", "pi", "bcr"]


def _bom(**ubah) -> fd.ParamBOM:
    b = dict(ACUAN["pil2"]["bom"], **ubah)
    return fd.ParamBOM(**{k: b[k] for k in fd.ParamBOM.__dataclass_fields__})


def _cocok(h, harapan: dict, rel=1e-9):
    for k in INDIKATOR:
        if harapan[k] == "Belum kembali":                     # Excel menulis teks bila payback tidak tercapai
            assert getattr(h, k) is None, k
        else:
            assert getattr(h, k) == pytest.approx(harapan[k], rel=rel, abs=1e-6), k


@pytest.mark.parametrize("pil", ["pil1", "pil2"])
def test_lini_masa_identik_dengan_excel(pil):
    h = hitung_lini(fd.input_pil1() if pil == "pil1" else fd.input_pil2(_bom()).input)
    a = ACUAN[pil]
    for nama, nilai in a["lini"].items():
        assert h.baris[nama] == pytest.approx(nilai, rel=1e-9, abs=1e-6), nama
    _cocok(h, a["hasil"])
    assert h.investasi == pytest.approx(a["turunan"]["investasi"], rel=1e-12)
    assert h.kredit_ki == pytest.approx(a["turunan"]["kredit"], rel=1e-12)


def test_turunan_pil2_sama_dengan_panduan():
    p = fd.input_pil2(_bom())
    t = ACUAN["pil2"]["turunan"]
    assert p.capex_rp == pytest.approx(t["capex_rp"], rel=1e-12)
    assert p.input.pra_proyek == pytest.approx(t["pra_proyek"], rel=1e-12)
    assert p.input.rm_pct == pytest.approx(t["rm_pct"], rel=1e-12)
    assert p.input.jumlah_tk == t["jumlah_tk"]
    assert [b.konsumsi for b in p.input.bahan] == pytest.approx(ACUAN["pil2"]["bom"]["konsumsi"], rel=1e-12)


UBAH = {  # nama skenario → (perubahan data, perubahan pil2)
    "pola2": ({}, {"pola_membran": 2}),
    "pola2_umur334": ({}, {"pola_membran": 2, "umur_membran": [3, 3, 4]}),
    "rm2": ({}, {"pilihan_rm": 2}),
    "rm3": ({}, {"pilihan_rm": 3}),
    "rm3_pola2": ({}, {"pilihan_rm": 3, "pola_membran": 2}),
    "wacc2": ({"umum": {"metode_wacc": 2}}, {}),
    "sensitivitas": ({"umum": {"f_harga_salt": 0.9, "f_harga_air": 1.1, "f_pendapatan": 0.95, "f_utilisasi": 0.9,
                               "f_listrik": 1.2, "f_investasi": 1.1}}, {}),
    "umur20": ({"umum": {"umur": 20}}, {}),
}


@pytest.mark.parametrize("nama", list(UBAH))
def test_skenario_identik_dengan_excel(nama):
    sk = ACUAN["skenario"][nama]
    d = fd.muat_data()
    ubah_data, ubah_p2 = UBAH[nama]
    for bagian, isi in ubah_data.items():
        d[bagian].update(isi)
    d["pil2"].update(ubah_p2)
    _cocok(hitung_lini(fd.input_pil1(d)), sk["pil1"])
    harga = list(ACUAN["pil2"]["bom"]["harga"])
    harga[-1] = sk["harga_bom"]                               # R&M pilihan 2: membran & cartridge masuk Q190
    bom = _bom(rm_pct_bom=sk["rm_pct_bom"], rm_pct_bom_mem=sk["rm_pct_bom_mem"], harga=harga)
    _cocok(hitung_lini(fd.input_pil2(bom, d).input), sk["pil2"])


def test_fungsi_keuangan_setara_excel():
    arus = [-1000.0, 300.0, 400.0, 500.0]
    assert npv_excel(0.1, arus[1:]) + arus[0] == pytest.approx(-1000 + 300 / 1.1 + 400 / 1.21 + 500 / 1.331)
    r = irr(arus)
    assert sum(x / (1 + r) ** i for i, x in enumerate(arus)) == pytest.approx(0, abs=1e-9)
    assert fd.round_excel(2.5) == 3 and fd.round_excel(-2.5) == -3 and fd.round_excel(179.49) == 179
