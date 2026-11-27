"""State sesi Mode Rantai yang dipakai bersama halaman Rantai Proses dan Analisis."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, replace

import streamlit as st

from core import flowsheet_ui as fu
from core import rantai as rn
from core.form_input import input_awal
from core.preset import Skenario, daftar_preset, muat_preset
from core.sweep import PelariHangat

BATAS_SKENARIO = 8


@st.cache_data(show_spinner=False)
def katalog(kid: str) -> dict | None:
    return fu.baca_katalog(kid)


def dari_skenario(sk: Skenario) -> dict:
    masukan = {}
    for mid, m in rn.MODEL.items():
        k = katalog(m.katalog) if m.katalog else None
        if not k or k.get("status") != "ok":
            continue
        dasar = input_awal(k["exports"])
        for key, nilai in sk.konfig.input_pengguna.get(mid, {}).items():
            if key in dasar:
                dasar[key].update(nilai)
        masukan[mid] = dasar
    lama = st.session_state.get("rantai", {})
    return {
        "skenario": sk, "input": masukan, "versi": lama.get("versi", 0) + 1,
        "pilihan": {kunci: [sk.konfig.model.get(kunci) or rn.model_untuk_tahap(kunci)[0].id] for kunci, _ in rn.TAHAP},
        "hasil": None, "tanda_hasil": None, "terpilih": 0,
        "pelari": lama.get("pelari") or PelariHangat(),
    }


def keadaan() -> dict:
    if "rantai" not in st.session_state:
        st.session_state["rantai"] = dari_skenario(muat_preset(next(iter(daftar_preset()))))
    return st.session_state["rantai"]


def konfigurasi_run(s: dict, model: dict[str, str] | None = None) -> rn.KonfigurasiRantai:
    """KonfigurasiRantai untuk satu kombinasi model (default: model pertama tiap tahap)."""
    sk: Skenario = s["skenario"]
    model = model or {k: v[0] for k, v in s["pilihan"].items()}
    masukan = {}
    for mid in set(sum(s["pilihan"].values(), [])) | set(model.values()):
        m = rn.MODEL[mid]
        if mid not in s["input"]:
            continue
        nama = {e["key"]: e["name"] for e in katalog(m.katalog)["exports"]}
        masukan[mid] = {key: v for key, v in s["input"][mid].items() if nama.get(key) not in m.terkunci}
    return replace(sk.konfig, model=dict(model), input_pengguna=masukan)


def tanda(s: dict) -> str:
    k = konfigurasi_run(s)
    data = json.dumps({"ion": k.ion_mg_L, "basis": k.debit_basis_m3_jam, "pilihan": s["pilihan"],
                       "inp": k.input_pengguna, "opsi": k.opsi_pengguna, "param": asdict(k.param)},
                      sort_keys=True, default=str)
    return hashlib.sha256(data.encode()).hexdigest()


def hasil_terpilih(s: dict):
    """(label, model, HasilRantai) skenario terpilih, atau None."""
    daftar = s.get("hasil")
    if not daftar:
        return None
    return daftar[min(s.get("terpilih", 0), len(daftar) - 1)]
