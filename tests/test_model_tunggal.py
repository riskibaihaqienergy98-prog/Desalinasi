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


def test_kpi_memilih_metrik_tingkat_sistem():
    pilih = {}
    for fid in fu.DAFTAR_FLOWSHEET:
        ex = fu.baca_katalog(fid)["exports"]
        pilih[fid] = {label: e["name"] for label, e in fu.pilih_kpi(ex)}
    assert pilih["GENERIC"]["Recovery"] == "System water recovery"        # bukan "Desal 1 ..."
    assert pilih["DYE"]["Recovery"] == "Volumetric recovery of product water"  # bukan "... revenue"
    assert pilih["MVC"]["Recovery"] == "Volumetric recovery"
    assert pilih["MD_PEM"]["Recovery"] == "MD overall water recovery"
    assert pilih["RO"] == {"LCOW": "Levelized cost of water", "SEC": "Specific energy consumption",
                           "Recovery": "RO water mass recovery"}
    assert pilih["LSRRO"]["LCOW"] == "Levelized cost of water"
    assert "Recovery" not in pilih["BSM2"]


def test_koreksi_label_satuan_lcow_gac():
    assert fu.KOREKSI_SATUAN[("LCOW", "$/yr")] == "$/m3"


def test_opsi_string_boolean_dibaca_sebagai_bool():
    """Regresi bug WaterTAP 1.8.0 (LSRRO/BSM2P): opsi "False" dulu selalu terbaca benar."""
    import pyomo.environ as pyo
    from idaes_flowsheet_processor.api import FlowsheetInterface

    tercatat = {}

    def build(build_options=None, **kw):
        # pola LSRRO (.value ke argumen bool) dan BSM2P (`if build_options[...]`)
        tercatat["value"] = build_options["Flag"].value
        tercatat["truthy"] = bool(build_options["Flag"])
        m = pyo.ConcreteModel()
        m.fs = pyo.Block()
        m.fs.x = pyo.Var(initialize=1.0)
        m.fs.x.fix()
        return m

    def export(flowsheet=None, exports=None, build_options=None, **kw):
        tercatat["export_truthy"] = bool(build_options["Flag"])
        exports.add(obj=flowsheet.x, name="x", ui_units=pyo.units.dimensionless, display_units="-",
                    rounding=1, description="x", is_input=True, input_category="A", is_output=False)

    fsi = FlowsheetInterface(name="uji", do_build=build, do_export=export, do_solve=lambda flowsheet=None: None,
                             build_options={"Flag": {"name": "Flag", "values_allowed": ["False", "True"], "value": "True"}})
    assert fu.bangun(fsi, {"Flag": "False"}).sukses
    assert tercatat == {"value": False, "truthy": False, "export_truthy": False}
    assert fu.bangun(fsi, {"Flag": "True"}).sukses
    assert tercatat == {"value": True, "truthy": True, "export_truthy": True}
    # setelah build, opsi asli (string) dikembalikan agar UI & simpan konfigurasi tetap benar
    assert type(fsi.fs_exp.build_options["Flag"]).__name__ == "ModelOption"
    assert fsi.fs_exp.build_options["Flag"].value == "True"


def test_input_berubah_hanya_yang_diubah(ro):
    masukan = fu.baca_input(ro)
    assert fu.input_berubah(ro, masukan) == {}
    key = _cari(ro, "Electricity cost")["key"]
    masukan[key] = dict(masukan[key], value=masukan[key]["value"] * 1.5)
    assert list(fu.input_berubah(ro, masukan)) == [key]
    assert set(fu.input_berubah(ro, masukan)[key]) == {"value"}


def test_jalankan_gagal_mengembalikan_model(ro):
    lcow = _cari(ro, "Levelized cost of water")["value"]
    masukan = fu.baca_input(ro)
    key = _cari(ro, "RO water mass recovery")["key"]
    masukan[key] = dict(masukan[key], value=0.995)          # mustahil secara fisik
    hasil, _ = fu.jalankan(ro, masukan)
    assert not hasil.sukses and "dikembalikan" in hasil.pesan
    assert _cari(ro, "Levelized cost of water")["value"] == pytest.approx(lcow, rel=1e-9)
    assert _cari(ro, "RO water mass recovery")["value"] == pytest.approx(0.5)
    hasil, _ = fu.jalankan(ro, fu.baca_input(ro))            # model masih sehat
    assert hasil.sukses, hasil.pesan


def test_solve_cadangan_berskala_bila_solve_flowsheet_gagal(ro, monkeypatch):
    lcow = _cari(ro, "Levelized cost of water")["value"]

    def gagal(*a, **k):
        raise RuntimeError("Solving flowsheet: paksa gagal (tiruan Restoration Failed)")

    monkeypatch.setattr(ro, "solve", gagal)
    hasil = fu.selesaikan(ro)
    assert hasil.sukses and "berskala" in hasil.pesan, hasil.pesan
    assert _cari(ro, "Levelized cost of water")["value"] == pytest.approx(lcow, rel=1e-6)
    # GENERIC: fungsi solve-nya memperbarui umpan dulu -> cadangan tidak setara, tidak dipakai
    monkeypatch.setattr(ro, "fid_aplikasi", "GENERIC")
    assert not fu.selesaikan(ro).sukses


def test_bsm2_jalankan_input_bawaan_dan_kontinuasi():
    """BSM2 gagal solve bila electricity cost bergeser sedikit saja (bahkan 1 ulp)."""
    fsi = fu.buat_interface("BSM2")
    assert fu.bangun(fsi, {}).sukses
    hasil, _ = fu.jalankan(fsi, fu.baca_input(fsi))         # input bawaan tanpa perubahan
    assert hasil.sukses, hasil.pesan
    masukan = fu.baca_input(fsi)
    key = _cari(fsi, "Electricity cost")["key"]
    masukan[key] = dict(masukan[key], value=masukan[key]["value"] * 1.01)
    hasil, _ = fu.jalankan(fsi, masukan)                     # solve langsung gagal -> kontinuasi
    assert hasil.sukses, hasil.pesan
    assert _cari(fsi, "Electricity cost")["value"] == pytest.approx(masukan[key]["value"])


def test_diagram_tersedia_untuk_flowsheet_yang_punya_gambar():
    ada = {fid for fid in fu.DAFTAR_FLOWSHEET if fu.path_diagram(fid, fu.buat_interface(fid))}
    assert ada == {"RO", "SWRO", "NF", "LSRRO", "OARO", "GENERIC", "GAC", "DYE", "BSM2", "BSM2P"}
    nf = fu.buat_interface("NF")
    nf.fs_exp.build_options["Bypass"].value = "true"
    assert fu.path_diagram("NF", nf).name == "nf_with_bypass_ui.png"


def test_opsi_tidak_didukung_merujuk_opsi_yang_ada():
    for fid, opsi in fu.OPSI_TIDAK_DIDUKUNG.items():
        bo = fu.buat_interface(fid).fs_exp.build_options
        for nama, nilai in opsi.items():
            assert set(nilai) < set(bo[nama].values_allowed), (fid, nama)   # minimal 1 pilihan tersisa
    for (fid, nama), (minimum, _) in fu.BATAS_MIN_OPSI.items():
        assert fu.buat_interface(fid).fs_exp.build_options[nama].values_allowed == "int"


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
