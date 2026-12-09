"""Tes asap: setiap halaman aplikasi dapat dibuka tanpa error setelah login."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")
HALAMAN = ["beranda", "rantai", "analisis", "model_tunggal", "metodologi", "uji_ro"]
LANGKAH_KOSONG = ["pasar"]
LANGKAH_FS = ["produk", "capex", "opex", "pendanaan", "fs_sensitivitas", "laporan", "asumsi"]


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
    """Langkah FS yang belum punya logika (Pasar): halaman putih kosong berlabel 'Belum diisi'."""
    at = AppTest.from_file(APP, default_timeout=300)
    at.secrets["APP_PASSWORD"] = "uji"
    at.run()
    at.text_input(key="input_password").input("uji")
    at.button[0].click().run()
    at.switch_page(f"halaman/fs/{nama}.py").run()
    assert not at.exception, at.exception
    assert len(at.title) == 1 and any("Belum diisi" in h.proto.body for h in at.get("html"))
    assert not at.number_input and not at.button[1:]          # tidak ada input/aksi (hanya tombol Keluar di sidebar)


def _masuk_fs(halaman: str) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=300)
    at.secrets["APP_PASSWORD"] = "uji"
    at.run()
    at.text_input(key="input_password").input("uji")
    at.button[0].click().run()
    at.switch_page(halaman).run()
    return at


@pytest.mark.parametrize("nama", LANGKAH_FS)
def test_langkah_fs_terbuka_dengan_asumsi_umum(nama):
    """Tanpa Excel & skenario, setiap langkah FS tetap terbuka (memakai asumsi umum aplikasi)."""
    at = _masuk_fs(f"halaman/fs/{nama}.py")
    assert not at.exception, at.exception
    assert len(at.title) >= 1
    assert not any("Belum diisi" in h.proto.body for h in at.get("html"))



@pytest.mark.parametrize("nama", ["produk", "capex", "opex"])
def test_produk_capex_opex_input_lalu_hasil(nama):
    """Halaman Produk/CAPEX/OPEX tersusun: bagian INPUT di atas, bagian HASIL di bawah."""
    at = _masuk_fs(f"halaman/fs/{nama}.py")
    assert not at.exception, at.exception
    html = " ".join(h.proto.body for h in at.get("html"))
    assert 0 <= html.index(">INPUT<") < html.index(">HASIL<")

def test_produk_katalog_dan_produk_custom():
    """Langkah 2: katalog A–D tampil; form produk custom menambah produk + kolom offtaker matriks spesifikasi."""
    at = _masuk_fs("halaman/fs/produk.py")
    assert not at.exception, at.exception
    html = " ".join(h.proto.body for h in at.get("html"))
    for teks in ("A · GARAM EXISTING", "B · GARAM TRENDING", "D · TABEL CUSTOM"):
        assert teks in html
    nama = next(t for t in at.text_input if t.label == "Nama produk")
    nama.input("Garam Uji Offtaker")
    next(t for t in at.text_input if t.label == "Offtaker").input("Pembeli Uji")
    next(b for b in at.button if b.label == "+ Kolom matriks").click().run()
    assert not at.exception, at.exception
    v1 = at.session_state["fs"]["dasar"]["v1"]
    p = next(x for x in v1.produk if x.nama == "Garam Uji Offtaker")
    assert p.kelompok == "D" and p.basis == "Custom" and p.aktif
    assert v1.spek_offtaker["Pembeli Uji"]["NaCl, adbk (min %)"] == "99"
    html = " ".join(h.proto.body for h in at.get("html"))
    assert "Pembeli Uji" in html and "OFFTAKER" in html


def test_alur_fs_jalankan_laporan_asumsi():
    """Langkah 7: Jalankan FS (V1 asumsi umum) → indikator & pivot; langkah 8 laporan + PDF; langkah 9 unduh JSON."""
    at = _masuk_fs("halaman/fs/fs_sensitivitas.py")
    next(b for b in at.button if b.label == "Jalankan FS").click().run()
    assert not at.exception, at.exception
    html = " ".join(h.proto.body for h in at.get("html"))
    assert "LAYAK" in html and "NPV" in html
    at.switch_page("halaman/fs/laporan.py").run()
    assert not at.exception, at.exception
    html = " ".join(h.proto.body for h in at.get("html"))
    assert "Ringkasan eksekutif" in html and "Kesimpulan &amp; rekomendasi" in html
    next(b for b in at.button if b.label == "Buat PDF").click().run()
    assert not at.exception, at.exception
    assert at.session_state["fs_laporan_pdf"][0][:5] == b"%PDF-"
    at.switch_page("halaman/fs/asumsi.py").run()
    assert not at.exception, at.exception
    assert any(b.proto.label == "Unduh skenario FS (.json)" for b in at.get("download_button"))


def test_simulasi_terkunci_sampai_skenario_dibuat():
    at = _masuk_fs("halaman/rantai.py")
    assert not at.exception, at.exception
    jalan = next(b for b in at.button if b.label.startswith("Jalankan"))
    assert jalan.disabled
    at.text_input(key="fs_nama_baru").input("Skenario A")
    at.button(key="fs_buat").click().run()
    assert not at.exception, at.exception
    assert at.session_state["fs"]["aktif"] == "Skenario A"
    assert not next(b for b in at.button if b.label.startswith("Jalankan")).disabled


def test_tanpa_login_halaman_tidak_tampil():
    at = AppTest.from_file(APP, default_timeout=300)
    at.secrets["APP_PASSWORD"] = "uji"
    at.run()
    assert not at.exception
    assert [t.value for t in at.title] == ["Desalination Plant Simulator"]
    assert not any("Rantai" in t.value for t in at.title)
