"""Tes mesin Mode Model Tunggal (core/flowsheet_ui.py)."""
import json

import pytest

from core import flowsheet_ui as fu
from core.solver import pastikan_solver


@pytest.fixture(scope="module", autouse=True)
def solver_tersedia():
    if not pastikan_solver(boleh_unduh=False).tersedia:
        pytest.skip("IPOPT tidak tersedia")


@pytest.fixture(scope="module")
def ro():
    fsi = fu.buat_interface("RO")
    hasil = fu.bangun(fsi, {"ERD_type": "pressure_exchanger"})
    assert hasil.sukses, hasil.pesan
    return fsi


def _cari(fsi, nama):
    return next(e for e in fu.daftar_export(fsi) if e["name"] == nama)


def test_daftar_flowsheet_12_resmi_plus_2_kustom():
    assert len(fu.DAFTAR_FLOWSHEET) == 14
    assert sum(1 for f in fu.DAFTAR_FLOWSHEET.values() if f.modul.startswith("watertap.")) == 12


def test_bangun_mengisi_input_dan_output(ro):
    masukan = fu.baca_input(ro)
    assert len(masukan) >= 10
    assert all({"value", "fixed", "lb", "ub"} <= set(v) for v in masukan.values())
    assert any(e["is_output"] for e in fu.daftar_export(ro))


def test_ubah_input_lalu_solve_mengubah_hasil(ro):
    lcow_awal = _cari(ro, "Levelized cost of water")["value"]
    key_listrik = _cari(ro, "Electricity cost")["key"]
    masukan = fu.baca_input(ro)
    masukan[key_listrik]["value"] = masukan[key_listrik]["value"] * 2
    assert fu.terapkan_input(ro, {key_listrik: masukan[key_listrik]}) == []
    hasil = fu.selesaikan(ro)
    assert hasil.sukses, hasil.pesan
    assert _cari(ro, "Levelized cost of water")["value"] > lcow_awal


def test_konversi_satuan_input(ro):
    # Debit air umpan di UI dalam kg/s; model juga kg/s -> nilai model sama.
    e = _cari(ro, "Feed water mass flowrate")
    fu.terapkan_input(ro, {e["key"]: {"value": 0.9}})
    import pyomo.environ as pyo
    assert pyo.value(ro.fs_exp.exports[e["key"]].obj) == pytest.approx(0.9)
    # Kembalikan dan pastikan masih bisa solve
    fu.terapkan_input(ro, {e["key"]: {"value": e["value"]}})
    assert fu.selesaikan(ro).sukses


def test_konfigurasi_json_bolak_balik(ro):
    teks = fu.konfigurasi_ke_json("RO", {"ERD_type": "pressure_exchanger"}, fu.baca_input(ro))
    fid, opsi, masukan = fu.konfigurasi_dari_json(teks)
    assert fid == "RO" and opsi == {"ERD_type": "pressure_exchanger"}
    assert masukan.keys() == fu.baca_input(ro).keys()
    with pytest.raises(ValueError):
        fu.konfigurasi_dari_json(json.dumps({"jenis": "lain"}))


def test_input_tak_dikenal_dilewati_dengan_peringatan(ro):
    peringatan = fu.terapkan_input(ro, {"fs.tidak_ada": {"value": 1}})
    assert peringatan and "dilewati" in peringatan[0]


def test_sweep_model_tunggal_dan_model_dipulihkan(ro):
    from core.sweep import sweep_model_tunggal

    lcow_awal = _cari(ro, "Levelized cost of water")["value"]
    e = _cari(ro, "RO water mass recovery")
    baris = sweep_model_tunggal(ro, (e["key"], (0.45, 0.5, 0.55)))
    assert [b["x"] for b in baris] == [0.45, 0.5, 0.55]
    assert all(b["sukses"] for b in baris)
    assert all("Levelized cost of water" in b for b in baris)
    assert _cari(ro, "Levelized cost of water")["value"] == pytest.approx(lcow_awal, rel=1e-6)
