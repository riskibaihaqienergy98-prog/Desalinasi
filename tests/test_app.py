"""Tes alur aplikasi Streamlit (tanpa browser) memakai AppTest."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

PASSWORD_UJI = "password-khusus-tes"
APP = str(Path(__file__).resolve().parent.parent / "app.py")


def _aplikasi() -> AppTest:
    at = AppTest.from_file(APP, default_timeout=300)
    at.secrets["APP_PASSWORD"] = PASSWORD_UJI
    return at


def _masuk(at: AppTest) -> AppTest:
    at.run()
    at.text_input(key="input_password").input(PASSWORD_UJI)
    at.button[0].click().run()
    return at


def test_halaman_login_tampil():
    at = _aplikasi().run()
    assert not at.exception
    assert at.text_input(key="input_password") is not None
    assert not at.session_state["sudah_masuk"] if "sudah_masuk" in at.session_state else True


def test_password_salah_ditolak():
    at = _aplikasi().run()
    at.text_input(key="input_password").input("salah")
    at.button[0].click().run()
    assert not at.exception
    assert any("Password salah" in e.value for e in at.error)
    assert "sudah_masuk" not in at.session_state


def test_password_benar_membuka_beranda():
    at = _masuk(_aplikasi())
    assert not at.exception, at.exception
    assert at.session_state["sudah_masuk"] is True
    assert any("Desalination Plant Simulator" in t.value for t in at.title)
    assert any("Solver siap" in s.value for s in at.success)


def test_uji_ro_menjalankan_model():
    at = _masuk(_aplikasi())
    at.switch_page("halaman/uji_ro.py").run()
    assert not at.exception, at.exception
    tombol = next(b for b in at.button if b.label == "Jalankan simulasi")
    tombol.click().run()
    assert not at.exception, at.exception
    assert any("Solusi optimal" in s.value for s in at.success)
    nilai_metrik = {m.label: m.value for m in at.metric}
    assert "SEC" in nilai_metrik and "kWh/m³" in nilai_metrik["SEC"]
