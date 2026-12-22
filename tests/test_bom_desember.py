"""Mesin BOM pil 2 (core.bom_desember) harus identik dengan sheet Detail BOM kertas kerja Excel "Desember 26".

Masukan = hasil simulasi WaterTAP yang sama dengan yang dipakai Excel (data/fs/simulasi_alur{1,2}.pkl,
salinan Excel BOM-FS/hasil_simulasi*.pkl). Acuan = nilai cache Excel (tests/data/acuan_desember26.json).
Uji rantai penuh: simulasi → BOM → lini masa FS → indikator kelayakan pil 2, termasuk skenario what-if Excel.
"""
import json
import pickle
from pathlib import Path

import pytest

from core import bom_desember as bd
from core import fs_desember as fd
from core.fs_lini import hitung_lini

DATA = Path(__file__).parent / "data"
ACUAN = json.loads((DATA / "acuan_desember26.json").read_text(encoding="utf-8"))
SIM = {a: pickle.loads((DATA.parents[1] / "data" / "fs" / f"simulasi_alur{a}.pkl").read_bytes()) for a in (1, 2)}


def _sama(nilai, harapan, nama, rel=1e-9):
    if isinstance(harapan, list):
        assert nilai == pytest.approx(harapan, rel=rel, abs=1e-12), nama
    else:
        assert nilai == pytest.approx(harapan, rel=rel, abs=1e-12), nama


def test_alur1_lsrro_identik_dengan_excel():
    p = bd.hitung(SIM[1], bd.konteks_dari_data()).param
    for k, v in ACUAN["pil2"]["bom"].items():
        _sama(getattr(p, k), v, k)


def test_alur2_oaro_identik_dengan_excel():
    h = bd.hitung(SIM[2], bd.konteks_dari_data())
    a = ACUAN["pil2"]["bom_oaro"]
    for k, v in a.items():
        _sama(h.rm[k] if k in ("rm_tanpa", "rm_dengan") else getattr(h.param, k), v, k)
    assert h.param.konsumsi[3] > ACUAN["pil2"]["bom"]["konsumsi"][3]        # OARO lebih boros listrik dari LSRRO


def test_rekap_capex_konsisten():
    h = bd.hitung(SIM[1], bd.konteks_dari_data())
    rk = h.rekap
    tanpa_eng = rk["rp_mech"] + rk["rp_elec"] + rk["rp_inst"] + rk["rp_mech_inst"] + rk["rp_ei_inst"]
    assert tanpa_eng == pytest.approx(rk["cap_fisik"], rel=1e-12)          # cek "OK" sheet CAPEX
    assert h.N == 19 and len(h.membran) == 5


UBAH = {  # skenario what-if Excel: perubahan data / pil 2
    "dasar": ({}, {}),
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
def test_rantai_penuh_simulasi_ke_indikator(nama):
    sk = ACUAN["skenario"][nama]
    d = fd.muat_data()
    ubah_data, ubah_p2 = UBAH[nama]
    for bagian, isi in ubah_data.items():
        d[bagian].update(isi)
    d["pil2"].update(ubah_p2)
    bom = bd.hitung(SIM[1], bd.konteks_dari_data(d)).param
    assert bom.rm_pct_bom == pytest.approx(sk["rm_pct_bom"], rel=1e-9)
    assert bom.harga[-1] == pytest.approx(sk["harga_bom"], rel=1e-9)
    h = hitung_lini(fd.input_pil2(bom, d).input)
    for k in ("npv", "irr", "pot", "payback", "payback_diskonto", "pi", "bcr"):
        if sk["pil2"][k] == "Belum kembali":
            assert getattr(h, k) is None, k
        else:
            assert getattr(h, k) == pytest.approx(sk["pil2"][k], rel=1e-9, abs=1e-6), k


def test_faktor_instalasi_menaikkan_capex():
    d = fd.muat_data()
    dasar = bd.hitung(SIM[1], bd.konteks_dari_data(d)).param
    d["pil2"]["pilihan_instalasi"] = 2                                       # Peters 2,62
    tinggi = bd.hitung(SIM[1], bd.konteks_dari_data(d)).param
    assert tinggi.rp_mech == pytest.approx(dasar.rp_mech, rel=1e-12)         # harga beli tetap
    assert tinggi.rp_mech_inst > dasar.rp_mech_inst
    d["pil2"].update(pilihan_instalasi=6, faktor_instalasi_manual=2.0)       # manual = bawaan
    assert bd.hitung(SIM[1], bd.konteks_dari_data(d)).param.rp_mech_inst == pytest.approx(dasar.rp_mech_inst, rel=1e-12)


SEL_BOM = {"R67": "rp_mie", "R69": "rp_mech", "R71": "rp_elec", "R73": "rp_inst", "R76": "rp_mech_inst", "R77": "rp_ei_inst",
           "M51": "jumlah_train", "P192": "gas_m3_jam", "P195": "daya_kw", "P197": "steam_t_thn", "P200": "harga_gas_usd",
           "P239": "rm_pct_bom", "P240": "rm_pct_bom_mem"}
SEL_HASIL = {"AK422": "npv", "AK424": "irr", "AK425": "pot", "AK426": "payback", "AK427": "payback_diskonto", "AK428": "pi",
             "AK429": "bcr"}


@pytest.mark.parametrize("nama", list(ACUAN["skenario_bom"]))
def test_skenario_bom_excel(nama):
    """What-if Excel pada input BOM: kapasitas, kurs, faktor instalasi, alur 2 OARO, R&M & pola membran."""
    sk = ACUAN["skenario_bom"][nama]
    d = fd.muat_data()
    d["pil2"].update(sk["pil2"])
    b = bd.hitung(SIM[d["pil2"]["alur"]], bd.konteks_dari_data(d)).param
    p2 = fd.input_pil2(b, d)
    h = hitung_lini(p2.input)
    ex = sk["sel"]
    for sel, attr in SEL_BOM.items():
        _sama(getattr(b, attr), ex[sel], sel)
    for i, sel in enumerate(("U250", "U251", "U252")):
        _sama(b.set_membran[i], ex[sel], sel)
    _sama(p2.capex_rp, ex["M85"], "M85")
    _sama(p2.input.rm_pct, ex["P242"], "P242")
    for i, bh in enumerate(p2.input.bahan):
        _sama(bh.konsumsi, ex[f"P{181 + i}"], f"P{181 + i}")
        _sama(bh.harga, ex[f"Q{181 + i}"], f"Q{181 + i}")
    for sel, attr in SEL_HASIL.items():
        if ex[sel] == "Belum kembali":
            assert getattr(h, attr) is None, sel
        else:
            assert getattr(h, attr) == pytest.approx(ex[sel], rel=1e-9, abs=1e-6), sel
