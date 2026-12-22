"""Tes asap halaman FS langkah 1–9: terbuka tanpa error, angka = kertas kerja Excel, isian & reset bekerja."""
import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")
ACUAN = json.loads((Path(__file__).parent / "data" / "acuan_desember26.json").read_text(encoding="utf-8"))
HALAMAN_FS = ["pasar", "produk", "capex", "capex_v2", "opex", "opex_v2", "pendanaan", "pendanaan_v2", "pendanaan_v2n",
              "fs_sensitivitas", "fs_sensitivitas_v2", "laporan", "asumsi"]


def _masuk(halaman: str) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=300)
    at.secrets["APP_PASSWORD"] = "uji"
    at.run()
    at.text_input(key="input_password").input("uji")
    at.button[0].click().run()
    at.switch_page(f"halaman/fs/{halaman}.py").run()
    return at


def _teks(at) -> str:
    return " ".join(h.proto.body for h in at.get("html")) + " ".join(m.value for m in at.markdown)


@pytest.mark.parametrize("nama", HALAMAN_FS)
def test_halaman_fs_terbuka_tanpa_error(nama):
    at = _masuk(nama)
    assert not at.exception, at.exception
    assert len(at.title) == 1
    if nama != "pendanaan_v2n":                                   # halaman pola 2 sengaja mengubah pola membran
        assert "NILAI KERTAS KERJA" in _teks(at)


def test_fs_versi_sama_dengan_excel():
    at = _masuk("fs_sensitivitas_v2")
    teks = _teks(at)
    npv2 = f"{ACUAN['pil2']['hasil']['npv']:,.0f}".replace(",", ".")
    assert npv2 in teks
    df = at.dataframe[0].value
    npv1 = f"{ACUAN['pil1']['hasil']['npv']:,.0f}".replace(",", ".")
    assert npv1 in df.iloc[0].tolist()


def test_isian_diubah_lalu_reset():
    at = _masuk("pendanaan")
    at.number_input(key="fsi-investasi-bunga_ki").set_value(7.0).run()
    assert not at.exception
    assert "ISIAN DIUBAH" in _teks(at)
    at.button(key="reset-6-1").click().run()
    assert "NILAI KERTAS KERJA" in _teks(at)
    assert at.number_input(key="fsi-investasi-bunga_ki").value == pytest.approx(6.0)
