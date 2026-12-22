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


def test_password_di_bawah_judul_bagian_atau_huruf_kecil_tetap_terbaca():
    at = AppTest.from_file(APP, default_timeout=300)
    at.secrets["general"] = {"app_password": PASSWORD_UJI}       # mis. pengguna menulis [general]
    at.run()
    at.text_input(key="input_password").input(f" {PASSWORD_UJI} ")
    at.button[0].click().run()
    assert not at.exception, at.exception
    assert at.session_state["sudah_masuk"] is True


def test_secrets_tanpa_password_menampilkan_diagnosis_tanpa_nilai(tmp_path, monkeypatch):
    from streamlit import config

    from core import auth

    # Abaikan .streamlit/secrets.toml milik pengembang dan data/akses.toml (fallback di core/auth.py).
    monkeypatch.setattr(auth, "FILE_AKSES", tmp_path / "akses_tidak_ada.toml")
    lama = config.get_option("secrets.files")
    config.set_option("secrets.files", [str(tmp_path / "tidak_ada.toml")])
    try:
        at = AppTest.from_file(APP, default_timeout=300)
        at.secrets["PASSWORD_LAIN"] = "rahasia-jangan-tampil"
        at.run()
    finally:
        config.set_option("secrets.files", lama)
    assert not at.exception
    assert any("belum diatur" in e.value for e in at.error)
    detail = " ".join(c.value for c in at.caption)
    assert "PASSWORD_LAIN" in detail and "rahasia-jangan-tampil" not in detail


def test_password_benar_membuka_simulasi_dan_panduan():
    at = _masuk(_aplikasi())
    assert not at.exception, at.exception
    assert at.session_state["sudah_masuk"] is True
    # halaman awal = langkah 3 (Teknologi & Kapasitas): simulasi rantai proses
    assert any("Simulasi Teknologi & Kapasitas" in t.value for t in at.title)
    tautan = [x.proto.label for x in at.sidebar.get("page_link")]
    langkah = ["Pasar", "Produk", "Teknologi & Kapasitas", "CAPEX", "OPEX", "Modal kerja & Pendanaan",
               "FS & Sensitivitas", "Laporan", "Asumsi"]
    assert [x for x in tautan if x in langkah] == langkah and "Metodologi" in tautan
    assert tautan[3:9] == ["1. Umpan & target", "2. Susunan & parameter", "3. Ekonomi & lingkungan", "4. Hasil simulasi",
                           "5. Flowchart", "6. BOM (CAPEX & OPEX)"]                      # tab simulasi langkah 3 (mock-up)
    assert "Sensitivitas proses" in tautan and "Model tunggal" in tautan
    at.switch_page("halaman/beranda.py").run()
    assert not at.exception, at.exception
    assert any("Panduan" in t.value for t in at.title)
    assert any("Solver siap" in s.value for s in at.success)


def _tombol(at: AppTest, label: str):
    return next(b for b in at.button if b.label == label)


def test_model_tunggal_bangun_dan_jalankan_ro():
    at = _masuk(_aplikasi())
    at.switch_page("halaman/model_tunggal.py").run()
    assert not at.exception, at.exception
    assert at.selectbox(key="mt_pilih").value == "RO"
    _tombol(at, "Bangun model").click().run()
    assert not at.exception, at.exception
    assert any("Hasil awal" in s.value for s in at.success)
    # Tepat setelah build tidak boleh ada peringatan "opsi berubah"
    assert not any("Opsi konfigurasi berubah" in w.value for w in at.warning)
    # Input Ringkas dalam Bahasa Indonesia
    label_input = [n.label for n in at.number_input]
    assert any("Laju alir massa air umpan" in lbl for lbl in label_input), label_input
    _tombol(at, "Jalankan simulasi").click().run()
    assert not at.exception, at.exception
    assert any("Solusi optimal" in s.value for s in at.success)
    assert {m.label for m in at.metric} >= {"LCOW", "SEC"}


def test_model_tunggal_mode_lengkap():
    at = _masuk(_aplikasi())
    at.switch_page("halaman/model_tunggal.py").run()
    _tombol(at, "Bangun model").click().run()
    at.get("button_group")[0].set_value("Lengkap").run()
    assert not at.exception, at.exception
    label = [e.label for e in at.expander]
    assert any(lbl.startswith("Umpan") for lbl in label), label
    assert any(lbl.startswith("Biaya sistem") for lbl in label), label
    _tombol(at, "Jalankan simulasi").click().run()
    assert not at.exception, at.exception
    assert any("Solusi optimal" in s.value for s in at.success)


def test_model_tunggal_opsi_semua_flowsheet_tampil():
    """Widget opsi konfigurasi tiap flowsheet (int/float/pilihan) dapat dirender tanpa error."""
    from core.flowsheet_ui import DAFTAR_FLOWSHEET

    at = _masuk(_aplikasi())
    at.switch_page("halaman/model_tunggal.py").run()
    for fid in DAFTAR_FLOWSHEET:
        at.selectbox(key="mt_pilih").set_value(fid).run()
        assert not at.exception, (fid, at.exception)
        assert any(b.label == "Bangun model" for b in at.button), fid


def test_rantai_opsi_memakai_form_bersama():
    """Halaman Rantai menyembunyikan pilihan opsi yang pasti gagal (sama dengan Model Tunggal)."""
    at = _masuk(_aplikasi())
    at.switch_page("halaman/rantai.py").run()
    assert not at.exception, at.exception
    uid_lsrro = next(sl["uid"] for sl in at.session_state["rantai"]["tahap"] if sl["pilihan"][0] == "LSRRO")
    next(r for r in at.radio if (r.key or "").startswith("segmen-tahap-")).set_value(uid_lsrro).run()
    assert not at.exception, at.exception
    pd_lsrro = next(s for s in at.selectbox if (s.key or "").startswith("op_LSRRO_ROPressureDrop"))
    assert len(pd_lsrro.options) == 1 and pd_lsrro.disabled
    assert any("Keterbatasan WaterTAP" in c.value for c in at.caption)


def test_rantai_susunan_tahap_bisa_diubah():
    """Tab Susunan tahap: geser, ganti model, tambah, dan hapus tahap; tab tahap ikut berubah."""
    at = _masuk(_aplikasi())
    at.switch_page("halaman/rantai.py").run()
    assert not at.exception, at.exception

    def urutan():
        return [slot["pilihan"][0] for slot in at.session_state["rantai"]["tahap"]]

    awal = urutan()
    assert awal == ["KOAG_ZO", "CLARIFIER_ZO", "UF_ZO", "ANTISKALAN_ZO", "NF_LAUT", "RO_PX", "LSRRO", "MVC", "KRISTAL_WT"]
    assert [tb.label for tb in at.tabs][:6] == ["Umpan & target", "Susunan & parameter", "Ekonomi & lingkungan", "Hasil",
                                                "Flowchart", "BOM (CAPEX & OPEX resmi)"]
    assert "Laporan & ekspor" not in [tb.label for tb in at.tabs]           # pindah ke langkah 8 · Laporan Teknis
    # geser tahap 1 ke bawah
    next(b for b in at.button if b.label == "↓").click().run()
    assert not at.exception, at.exception
    assert urutan()[:2] == ["CLARIFIER_ZO", "KOAG_ZO"]
    # ganti model tahap 1 menjadi SWRO
    next(s for s in at.selectbox if (s.key or "").startswith("slot_")).set_value("RO_PX").run()
    assert not at.exception, at.exception
    assert urutan()[0] == "RO_PX"
    # tambah tahap UF di posisi 2
    next(s for s in at.selectbox if (s.key or "").startswith("tambah_model_")).set_value("UF_ZO").run()
    next(n for n in at.number_input if (n.key or "").startswith("tambah_posisi_")).set_value(2).run()
    next(b for b in at.button if b.label == "Tambah tahap").click().run()
    assert not at.exception, at.exception
    assert urutan()[:2] == ["RO_PX", "UF_ZO"] and len(urutan()) == 10
    assert any(w.value.startswith("Tahap 2 (Ultrafiltrasi") or "pretreatment biasanya" in w.value for w in at.info)
    # hapus tahap 2 (UF yang baru)
    [b for b in at.button if b.label == "✕"][1].click().run()
    assert not at.exception, at.exception
    assert len(urutan()) == 9 and urutan()[1] == "KOAG_ZO"
    html = " ".join(h.proto.body for h in at.get("html"))
    assert "Diagram alir" in html and "Porsi ion terhadap TDS" in html and "Skenario FS" in html
    # tombol Lewati: tahap 2 jadi pass-through, Pulihkan mengembalikan model semula
    next(b for b in at.button if (b.key or "").startswith("lewati_") and b.label == "Lewati" and not b.disabled
         and b.key.split("_")[1] == str(at.session_state["rantai"]["tahap"][1]["uid"])).click().run()
    assert not at.exception, at.exception
    assert urutan()[1] == "LEWATI" and len(urutan()) == 9
    next(b for b in at.button if b.label == "Pulihkan").click().run()
    assert not at.exception, at.exception
    assert urutan()[1] == "KOAG_ZO"
    # tab Flowchart sebelum run: alur plant dari susunan sekarang
    assert any(tb.label == "Flowchart" for tb in at.tabs)
    assert at.radio(key="fc_tampilan").value == "Gambar proses (PFD)"     # tampilan baru = bawaan
    alur = at.get("graphviz_chart")
    assert len(alur) == 3 and "1 · RO-PX" in alur[0].proto.spec           # 9 tahap -> 3 baris


def test_model_tunggal_sweep_1d_lalu_2d():
    at = _masuk(_aplikasi())
    at.switch_page("halaman/model_tunggal.py").run()
    _tombol(at, "Bangun model").click().run()
    _tombol(at, "Jalankan sweep").click().run()
    assert not at.exception, at.exception
    assert len(at.get("plotly_chart")) == 1
    # Regresi: dulu toggle 2D crash (2 output terpilih, maksimum 1)
    at.toggle(key="mts_dua_RO").set_value(True).run()
    assert not at.exception, at.exception
    assert len(at.multiselect(key="mts_out_RO_2d").value) == 1
    at.toggle(key="mts_dua_RO").set_value(False).run()
    assert not at.exception, at.exception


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
