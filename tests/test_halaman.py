"""Tes asap: setiap halaman aplikasi dapat dibuka tanpa error setelah login."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")
HALAMAN = ["beranda", "rantai", "analisis", "model_tunggal", "metodologi", "uji_ro"]
LANGKAH_KOSONG = ["produk_pasar", "capex", "opex", "pendanaan", "hasil_fs", "sensitivitas_fs", "laporan"]


@pytest.mark.parametrize("nama", HALAMAN)
def test_halaman_terbuka_tanpa_error(nama):
    at = AppTest.from_file(APP, default_timeout=300)
    at.secrets["APP_PASSWORD"] = "uji"
    at.run()
    at.text_input(key="input_password").input("uji")
    at.button[0].click().run()
    at.switch_page(f"halaman/{nama}.py").run()
    assert not at.exception, at.exception
    assert len(at.title) >= 1


@pytest.mark.parametrize("nama", LANGKAH_KOSONG)
def test_langkah_fs_belum_aktif_tampil_kosong(nama):
    """Langkah FS selain Teknologi & Kapasitas belum punya logika: halaman putih kosong berlabel 'Belum diisi'."""
    at = AppTest.from_file(APP, default_timeout=300)
    at.secrets["APP_PASSWORD"] = "uji"
    at.run()
    at.text_input(key="input_password").input("uji")
    at.button[0].click().run()
    at.switch_page(f"halaman/fs/{nama}.py").run()
    assert not at.exception, at.exception
    assert len(at.title) == 1 and any("Belum diisi" in h.proto.body for h in at.get("html"))
    assert not at.number_input and not at.button[1:]          # tidak ada input/aksi (hanya tombol Keluar di sidebar)


def test_tanpa_login_halaman_tidak_tampil():
    at = AppTest.from_file(APP, default_timeout=300)
    at.secrets["APP_PASSWORD"] = "uji"
    at.run()
    assert not at.exception
    assert [t.value for t in at.title] == ["Desalination Plant Simulator"]
    assert not any("Rantai" in t.value for t in at.title)
