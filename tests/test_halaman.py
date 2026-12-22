"""Tes asap: setiap halaman aplikasi dapat dibuka tanpa error setelah login."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")
HALAMAN = ["beranda", "rantai", "analisis", "model_tunggal", "metodologi", "uji_ro"]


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


def _masuk(halaman: str) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=300)
    at.secrets["APP_PASSWORD"] = "uji"
    at.run()
    at.text_input(key="input_password").input("uji")
    at.button[0].click().run()
    at.switch_page(halaman).run()
    return at


def test_simulasi_terkunci_sampai_skenario_dibuat():
    at = _masuk("halaman/rantai.py")
    assert not at.exception, at.exception
    jalan = next(b for b in at.button if b.label.startswith("Jalankan"))
    assert jalan.disabled
    at.text_input(key="sken_nama_baru").input("Skenario A")
    at.button(key="sken_buat").click().run()
    assert not at.exception, at.exception
    assert at.session_state["skenario"]["aktif"] == "Skenario A"
    assert not next(b for b in at.button if b.label.startswith("Jalankan")).disabled


def test_skenario_buat_buka_hapus():
    """Skenario kedua menyalin susunan tahap; membuka kembali mengembalikan rantai semula; hapus berpindah ke yang tersisa."""
    at = _masuk("halaman/rantai.py")

    def urutan():
        return [t["pilihan"][0] for t in at.session_state["rantai"]["tahap"]]

    for nama in ("A", "B"):
        at.text_input(key="sken_nama_baru").input(nama)
        at.button(key="sken_buat").click().run()
        assert not at.exception, at.exception
    awal = urutan()
    next(b for b in at.button if b.label == "↓").click().run()
    diubah = urutan()
    assert diubah != awal and at.session_state["skenario"]["aktif"] == "B"
    at.selectbox(key="sken_pilih").set_value("A").run()
    at.button(key="sken_buka").click().run()
    assert not at.exception, at.exception
    assert at.session_state["skenario"]["aktif"] == "A" and urutan() == awal
    at.selectbox(key="sken_pilih").set_value("A").run()
    at.button(key="sken_hapus").click().run()
    assert not at.exception, at.exception
    assert at.session_state["skenario"]["aktif"] == "B" and urutan() == diubah


def test_tanpa_login_halaman_tidak_tampil():
    at = AppTest.from_file(APP, default_timeout=300)
    at.secrets["APP_PASSWORD"] = "uji"
    at.run()
    assert not at.exception
    assert [t.value for t in at.title] == ["Desalination Plant Simulator"]
    assert not any("Rantai" in t.value for t in at.title)
