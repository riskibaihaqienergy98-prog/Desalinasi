"""Tes model RO WaterTAP (butuh solver IPOPT)."""
import pytest

from core.solver import pastikan_solver
from models.ro_erd import InputRO, jalankan_ro


@pytest.fixture(scope="module", autouse=True)
def solver_tersedia():
    status = pastikan_solver(boleh_unduh=False)
    if not status.tersedia:
        pytest.skip("IPOPT tidak tersedia")


@pytest.mark.parametrize(
    "tipe_erd, sec_min, sec_max",
    [
        ("pressure_exchanger", 2.5, 3.1),
        ("pump_as_turbine", 3.0, 3.6),
        ("no_ERD", 4.8, 5.6),
    ],
)
def test_ro_default_konvergen(tipe_erd, sec_min, sec_max):
    hasil = jalankan_ro(InputRO(tipe_erd=tipe_erd))
    assert hasil.sukses, hasil.pesan
    sec = hasil.nilai("Konsumsi energi spesifik (SEC)")
    assert sec_min <= sec <= sec_max


def test_neraca_massa_air():
    inp = InputRO(debit_umpan_m3_jam=10.0, recovery_persen=45.0)
    hasil = jalankan_ro(inp)
    assert hasil.sukses, hasil.pesan
    umpan = hasil.nilai("Debit umpan")
    produk = hasil.nilai("Debit produk")
    brine = hasil.nilai("Debit brine")
    assert umpan == pytest.approx(10.0, rel=1e-3)
    # Debit volumetrik tidak kekal persis (densitas berubah), toleransi 3%.
    assert produk + brine == pytest.approx(umpan, rel=0.03)
    assert hasil.nilai("Recovery air (massa)") == pytest.approx(45.0, rel=1e-3)
    assert hasil.nilai("Rejeksi garam") > 98.0


def test_debit_skala_plant_konsisten_dengan_acuan():
    acuan = jalankan_ro(InputRO())
    besar = jalankan_ro(InputRO(debit_umpan_m3_jam=4500.0))
    assert acuan.sukses and besar.sukses, (acuan.pesan, besar.pesan)
    k = 4500.0 / 3.6
    for intensif in ("Konsumsi energi spesifik (SEC)", "Biaya air terlevelisasi (LCOW)", "Tekanan operasi"):
        assert besar.nilai(intensif) == pytest.approx(acuan.nilai(intensif), rel=1e-9)
    for ekstensif in ("Luas membran", "Daya pompa", "Debit produk"):
        assert besar.nilai(ekstensif) == pytest.approx(acuan.nilai(ekstensif) * k, rel=1e-9)


def test_input_di_luar_batas_ditolak_tanpa_solve():
    hasil = jalankan_ro(InputRO(recovery_persen=95.0))
    assert not hasil.sukses
    assert "recovery_persen" in hasil.pesan
