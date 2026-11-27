"""Regresi login di Streamlit Cloud: Secrets diisi SETELAH aplikasi menyala.

`st.secrets` mem-parse file secrets sekali lalu menyimpan hasilnya; bila saat itu file masih
kosong, password yang baru disimpan tidak terbaca sampai aplikasi di-restart.
"""
import pytest
import streamlit as st
from streamlit import config

from core import auth


@pytest.fixture
def file_secrets(tmp_path):
    f = tmp_path / "secrets.toml"
    f.write_text("", encoding="utf-8")                  # Secrets kosong saat aplikasi menyala
    lama = config.get_option("secrets.files")
    watcher_lama = st.secrets._file_watchers_installed
    config.set_option("secrets.files", [str(f)])
    st.secrets._file_watchers_installed = True           # tanpa pemantau file di tes
    st.secrets._reset()
    yield f
    config.set_option("secrets.files", lama)
    st.secrets._file_watchers_installed = watcher_lama
    st.secrets._reset()


def test_password_disimpan_setelah_aplikasi_menyala_tetap_terbaca(file_secrets):
    assert st.secrets.to_dict() == {}                     # cache st.secrets kini kosong
    file_secrets.write_text('APP_PASSWORD = "abc-123"\n', encoding="utf-8")   # pengguna klik Save
    nilai, keterangan = auth._password_tersimpan()
    assert nilai == "abc-123", keterangan


def test_diagnosis_menyebut_file_dan_jumlah_kunci_tanpa_nilai(file_secrets):
    file_secrets.write_text('KUNCI_LAIN = "rahasia"\n', encoding="utf-8")
    nilai, keterangan = auth._password_tersimpan()
    assert nilai is None
    assert "KUNCI_LAIN" in keterangan and "1 kunci" in keterangan and "rahasia" not in keterangan
