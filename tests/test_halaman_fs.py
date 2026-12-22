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


def test_tim_occ_masuk_capex_lalu_reset():
    at = _masuk("capex")
    at.toggle(key="fs-occ-1").set_value(True).run()
    assert not at.exception, at.exception
    teks = _teks(at)
    assert "ISIAN DIUBAH" in teks
    assert "125.434" in teks                       # pra-proyek Excel 125.034 + tim OCC & dinas 400 (Rp juta)
    at.button(key="reset-4-1").click().run()
    assert "NILAI KERTAS KERJA" in _teks(at)
    assert at.toggle(key="fs-occ-1").value is False


def test_tambah_produk_custom():
    at = _masuk("produk")
    [x for x in at.text_input if x.label == "Nama produk"][0].input("Garam uji")
    [x for x in at.number_input if x.label.startswith("Harga (Rp/kg)")][0].set_value(2000.0)
    [x for x in at.number_input if x.label.startswith("Volume (t/th)")][0].set_value(10000.0)
    [b for b in at.button if b.label == "Simpan produk"][0].click().run()
    assert not at.exception, at.exception
    kat = at.session_state["fs_data"]["produk"]
    assert kat[-1]["nama"] == "Garam uji" and kat[-1]["cek"] and kat[-1]["basis"] == "Custom"
    assert "ISIAN DIUBAH" in _teks(at)


def test_laporan_fs_pdf_a4_24_halaman():
    """Laporan FS A4: 24 halaman bila semua bagian dipilih; bagian yang tidak dipilih ikut hilang dari PDF."""
    import re

    from core import fs_desember as fd
    from core import fs_hitung as fh
    from core import laporan_fs_a4 as la

    d = fd.muat_data()
    h = fh.hitung(d)
    sens = la.sensitivitas(d)
    meta = dict(penyusun="Uji", tanggal="22 Desember 2026", status="Internal", sumber_sim="simulasi acuan")
    semua = la.susun(h, d, meta, sens)
    assert len(semua) == sum(j for _, _, j in la.BAGIAN) == 24
    pdf = la.buat_pdf(semua, "Uji laporan")

    def jumlah_halaman(b: bytes) -> int:
        return len(re.findall(rb"/Type\s*/Page(?![s\w])", b))

    assert pdf[:5] == b"%PDF-" and jumlah_halaman(pdf) == 24
    kotak = [list(map(float, m.split())) for m in re.findall(rb"/MediaBox\s*\[([^\]]+)\]", pdf)]
    assert kotak and all(abs(k[2] - 595.28) < 1 and abs(k[3] - 841.89) < 1 for k in kotak)   # A4 potret (pt)
    sebagian = la.susun(h, d, meta, sens, ["sampul", "ringkasan", "b10"])
    assert jumlah_halaman(la.buat_pdf(sebagian, "Uji")) == 5
    assert "<div" in la.html_pratinjau(sebagian, "Uji")
