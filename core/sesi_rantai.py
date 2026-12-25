"""State sesi Mode Rantai yang dipakai bersama halaman Rantai Proses dan Analisis.

s["tahap"] = daftar slot berurutan (posisi 1..n). Setiap slot:
    {"uid": int unik (kunci widget, ikut berpindah saat slot digeser),
     "pilihan": [model utama, alternatif...]   (lebih dari satu -> skenario dibandingkan),
     "input": {model_id: {key export: {value, fixed, lb, ub}}},
     "opsi": {model_id: {opsi build: nilai}}}
"""
from __future__ import annotations

import hashlib
import itertools
import json
from dataclasses import asdict, replace

import streamlit as st

from core import flowsheet_ui as fu
from core import rantai as rn
from core.form_input import input_awal
from core.preset import Skenario, daftar_preset, muat_preset
from core.sweep import PelariHangat

BATAS_SKENARIO = 8
BATAS_TAHAP = 15


@st.cache_data(show_spinner=False)
def katalog(kid: str) -> dict | None:
    return fu.baca_katalog(kid)


def _input_model(mid: str, dari: dict | None = None) -> dict | None:
    """Status input lengkap model (bawaan katalog) ditimpa nilai `dari`; None bila tanpa katalog."""
    m = rn.MODEL[mid]
    k = katalog(m.katalog) if m.katalog else None
    if not k or k.get("status") != "ok":
        return None
    dasar = input_awal(k["exports"])
    for key, nilai in (dari or {}).items():
        if key in dasar:
            dasar[key].update(nilai)
    return dasar


def slot_baru(s: dict, mid: str, inp: dict | None = None, opsi: dict | None = None) -> dict:
    s["uid"] = s.get("uid", 0) + 1
    slot = {"uid": s["uid"], "pilihan": [mid], "input": {}, "opsi": {mid: dict(opsi or {})}}
    masukan = _input_model(mid, inp)
    if masukan is not None:
        slot["input"][mid] = masukan
    return slot


def pastikan_input(slot: dict, mid: str) -> dict | None:
    """Input model `mid` pada slot (dibuat dari katalog bila belum ada)."""
    slot["opsi"].setdefault(mid, {})
    if mid not in slot["input"]:
        masukan = _input_model(mid)
        if masukan is None:
            return None
        slot["input"][mid] = masukan
    return slot["input"][mid]


def dari_skenario(sk: Skenario) -> dict:
    lama = st.session_state.get("rantai", {})
    s = {"skenario": sk, "versi": lama.get("versi", 0) + 1, "uid": lama.get("uid", 0),
         "hasil": None, "tanda_hasil": None, "terpilih": 0, "pelari": lama.get("pelari") or PelariHangat()}
    s["tahap"] = [slot_baru(s, t.model, t.input, t.opsi) for t in sk.konfig.tahap]
    return s


def keadaan() -> dict:
    if "rantai" not in st.session_state:
        st.session_state["rantai"] = dari_skenario(muat_preset(next(iter(daftar_preset()))))
    return st.session_state["rantai"]


def model_utama(s: dict) -> tuple[str, ...]:
    return tuple(slot["pilihan"][0] for slot in s["tahap"])


def daftar_kombinasi(s: dict) -> list[tuple[str, ...]]:
    """Semua kombinasi model (satu per posisi) dari pilihan tiap slot."""
    return [tuple(k) for k in itertools.product(*[slot["pilihan"] for slot in s["tahap"]])]


def _spesifikasi(slot: dict, mid: str) -> rn.SpesifikasiTahap:
    m = rn.MODEL[mid]
    masukan = pastikan_input(slot, mid) or {}
    if masukan:
        nama = {e["key"]: e["name"] for e in katalog(m.katalog)["exports"]}
        masukan = {key: dict(v) for key, v in masukan.items() if nama.get(key) not in m.terkunci}
    return rn.SpesifikasiTahap(mid, masukan, dict(slot["opsi"].get(mid, {})))


def konfigurasi_run(s: dict, model: tuple[str, ...] | None = None) -> rn.KonfigurasiRantai:
    """KonfigurasiRantai untuk satu kombinasi model (default: model utama tiap slot)."""
    sk: Skenario = s["skenario"]
    model = tuple(model or model_utama(s))
    if len(model) != len(s["tahap"]):
        model = model_utama(s)
    return replace(sk.konfig, tahap=[_spesifikasi(slot, mid) for slot, mid in zip(s["tahap"], model)])


def tanda(s: dict) -> str:
    k = s["skenario"].konfig
    tahap = [{"pilihan": slot["pilihan"],
              "spes": [asdict(_spesifikasi(slot, mid)) for mid in slot["pilihan"]]} for slot in s["tahap"]]
    data = json.dumps({"ion": k.ion_mg_L, "tss": k.tss_mg_L, "basis": k.debit_basis_m3_jam, "tahap": tahap,
                       "param": asdict(k.param)}, sort_keys=True, default=str)
    return hashlib.sha256(data.encode()).hexdigest()


# Pretreatment yang di BOM Desember dihitung sebagai satu sistem bersama seluruh plant (bom_desember.PRE_BERSAMA),
# bukan per train: digambar 1 unit di lab 3D. UF tetap per train.
PRE_BERSAMA_LAB = {"KOAG_ZO", "CLARIFIER_ZO", "ANTISKALAN_ZO"}
# Teks panel info lab 3D untuk model yang bentuk/teks bawaannya kurang tepat (tanpa angka desain).
TEKS_LAB = {
    "RO_PAT": {"fn": "Osmosis balik air laut menghasilkan air tawar, sisanya menjadi brine yang lebih pekat. Energi tekanan brine "
                     "dipulihkan oleh pompa yang dijalankan terbalik sebagai turbin (PAT) untuk membantu pompa tekanan tinggi.",
               "chips": ["Bejana tekan SWRO", "Pompa sebagai turbin (PAT)", "Header air tawar"]},
    "RO_NOERD": {"fn": "Osmosis balik air laut menghasilkan air tawar, sisanya menjadi brine yang lebih pekat. Varian ini tanpa "
                       "pemulih energi, sehingga energi tekanan brine terbuang dan pompa tekanan tinggi bekerja lebih berat.",
                 "chips": ["Bejana tekan SWRO", "Pompa tekanan tinggi", "Header air tawar"]},
    "ED_PEM": {"fn": "Elektrodialisis memindahkan ion garam melewati membran penukar ion dengan arus listrik searah, sehingga brine "
                     "makin pekat tanpa tekanan tinggi.",
               "note": "Bentuk 3D khusus elektrodialisis belum tersedia, sehingga digambar sebagai kotak berlabel. Kebutuhan "
                       "listrik naik tajam pada brine yang sangat pekat; bandingkan dengan LSRRO atau OARO.",
               "chips": ["Stack membran penukar ion", "Elektroda & penyearah", "Pompa sirkulasi"]},
    "MD_PEM": {"fn": "Membrane distillation menguapkan air dari brine hangat melalui membran hidrofobik berpori. Uap mengembun di "
                     "sisi dingin sebagai air tawar, garam tertahan di sisi brine.",
               "note": "Bentuk 3D khusus belum tersedia, sehingga digambar sebagai kotak berlabel. Di model ini pemanasnya "
                       "memakai listrik, sehingga biaya energi menjadi penentu utama kelayakan.",
               "chips": ["Modul membran hidrofobik", "Pemanas listrik", "Kondensor"]},
    "TAMBAK_SURYA": {"fn": "Brine pekat dialirkan ke petak tambak terbuka dan diuapkan oleh panas matahari dan angin sampai garam "
                           "mengkristal, lalu dipanen. Pekerja menyerok garam ke hopper konveyor pengantongan.",
                     "note": "Model buatan sendiri (bukan WaterTAP): hasilnya sangat dipengaruhi cuaca dan musim, dan perlu "
                             "lahan luas.",
                     "chips": ["Petak penguapan", "Petak kristalisasi", "Pekerja penyerok garam", "Hopper konveyor"]},
    "KRISTAL_SEDERHANA": {"note": "Model neraca massa sederhana (bukan WaterTAP): hanya membagi garam, air, dan bittern tanpa "
                                  "merancang alat. Kemurnian garam masih perlu dibuktikan di pilot."},
}


# Zona logistik lab 3D: muatan kontainer per buah (keputusan pengguna 2026-12-25), karung 50 kg, porsi awal lewat pelabuhan.
MUATAN_KONTAINER_T = (20, 40)
KARUNG_KG = 50
PORSI_PELABUHAN_AWAL = 0.5
MUATAN_KAPAL_T = 1500          # kapal berangkat setiap 1.500 t, lalu kapal berikutnya sandar


def hari_operasi_fs() -> float:
    """Hari operasi per tahun dari data FS (langkah 4–9, bisa diubah di sana); bawaan Excel Desember 26."""
    from core import fs_desember as fd
    from core.fs_sesi import KUNCI

    d = st.session_state.get(KUNCI) or fd.muat_data()
    return float(d["produksi"]["hari_operasi"])


def build_lab_config(s: dict, jumlah_train: int = 1, garam_t_thn: float | None = None,
                     hari_operasi: float = 330.0) -> dict:
    """Susunan tahap sesi → konfigurasi Laboratorium Virtual SaltSim 3D (core/saltsim_lab.py), hanya diagram alir.

    Urutan = urutan slot; nomor tahap = posisi slot (tahap Lewati tetap terhitung, seperti tab Susunan); tahap Lewati
    dikirim skip=True (jenis 3D dari model sebelum dilewati); model utama tiap slot yang digambar. Tahap memakai jumlah
    train plant (hitung_plant: satu angka per plant), kecuali pretreatment bersama (1 sistem, PRE_BERSAMA_LAB).
    id = uid slot agar tetap sama saat slot digeser; konfigurasi yang sama → HTML sama → kamera 3D tidak direset.
    logistik: produksi garam hasil run (None sebelum run) dan hari operasi → jumlah kontainer per hari di zona logistik."""
    from core.saltsim_lab import config_from_stages

    n = max(1, int(jumlah_train or 1))
    tahap = []
    for slot in s["tahap"]:
        mid = slot["pilihan"][0]
        skip = rn.lewati(mid)
        m = rn.MODEL.get(slot.get("_sebelum") if skip else mid) or rn.MODEL[mid]
        bersama = m.id in PRE_BERSAMA_LAB
        tahap.append({"id": f"t{slot['uid']}", "name": m.nama, "skip": skip, "trains": 1 if bersama else n, "_m": m.id,
                      "_bersama": bersama})
    cfg = config_from_stages(tahap, trains=n, editor=False)
    for no, (x, t) in enumerate(zip(cfg["stages"], tahap), start=1):
        x.update(name=t["name"], num=no, **TEKS_LAB.get(t["_m"], {}))     # label 3D = nama & posisi tahap di aplikasi
        if t["_bersama"]:
            x["shared"] = True
    cfg["total"] = len(tahap)
    cfg["logistik"] = {"garam_t_thn": float(garam_t_thn) if garam_t_thn else None, "hari_operasi": float(hari_operasi),
                       "muatan_t": list(MUATAN_KONTAINER_T), "karung_kg": KARUNG_KG,
                       "porsi_pelabuhan": PORSI_PELABUHAN_AWAL, "muatan_kapal_t": MUATAN_KAPAL_T}
    return cfg


def hasil_terpilih(s: dict):
    """(label, model, HasilRantai) skenario terpilih, atau None."""
    daftar = s.get("hasil")
    if not daftar:
        return None
    return daftar[min(s.get("terpilih", 0), len(daftar) - 1)]
