"""State sesi studi kelayakan (FS): data Excel, skenario bernama, versi aktif, dan hasil run.

st.session_state["fs"] = {
    "excel": DataExcelFS | None,
    "dasar": {"v1": AsumsiFS, "v2": AsumsiFS},       # dari Excel atau asumsi umum (dipakai skenario baru)
    "skenario": {nama: {"v1": AsumsiFS, "v2": AsumsiFS, "rantai": dict | None, "dibuat": str}},
    "aktif": nama | None,
    "versi": 1 | 2,
    "hasil": {nama: {"waktu": str, "tanda": str, 1: HasilFS, 2: HasilFS | None, "catatan_v2": str}},
}

Versi 2 dihitung dari `v2` skenario (Excel V2/asumsi dasar) yang pos teknologinya diganti BOM
hasil simulasi WaterTAP skenario itu (core.fs_bom.asumsi_v2_bom). Bila simulasi belum ada, V2
memakai data Lampiran Excel apa adanya (atau tidak tersedia tanpa Excel).
"""
from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime

import streamlit as st

from core import fs_bom
from core import fs_model as fm

KUNCI = "fs"


def keadaan() -> dict:
    if KUNCI not in st.session_state:
        d = fs_bom.asumsi_default()
        st.session_state[KUNCI] = {
            "excel": None,
            "dasar": {"v1": d.salin(nama="Asumsi umum – Versi 1", versi=1), "v2": d.salin(nama="Asumsi umum – Versi 2", versi=2)},
            "skenario": {},
            "aktif": None,
            "versi": 1,
            "hasil": {},
        }
    s = st.session_state[KUNCI]
    # Skenario aktif = rantai yang sedang terbuka di langkah 3 (mis. setelah muat preset/berkas).
    sk = s["skenario"].get(s["aktif"]) if s["aktif"] else None
    if sk is not None and "rantai" in st.session_state and sk.get("rantai") is not st.session_state["rantai"]:
        sk["rantai"] = st.session_state["rantai"]
    return s


def _generasi_baru() -> None:
    """Widget input memakai key ber-generasi agar nilai baru (Excel/JSON) tidak ditimpa state widget lama."""
    st.session_state["fs_gen"] = st.session_state.get("fs_gen", 0) + 1


def kunci_widget() -> str:
    s = keadaan()
    return f"{s['aktif'] or 'dasar'}_{st.session_state.get('fs_gen', 0)}"


# ---------------------------------------------------------------- Excel
def dengan_katalog(a: fm.AsumsiFS, data) -> fm.AsumsiFS:
    """Salinan asumsi Excel dengan produk digabung ke katalog langkah 2 (produk katalog lain tidak dicentang)."""
    from core import fs_produk

    b = copy.deepcopy(a)
    b.produk = fs_produk.gabung(b.produk, data.spesifikasi)
    return b


def pasang_excel(data) -> None:
    """Pakai data Excel sebagai dasar; skenario yang sudah ada ikut diganti nilai Excel-nya."""
    _generasi_baru()
    s = keadaan()
    s["excel"] = data
    s["dasar"] = {"v1": dengan_katalog(data.v1, data), "v2": dengan_katalog(data.v2, data)}
    s["versi"] = data.versi_aktif if data.versi_aktif in (1, 2) else 1
    for sk in s["skenario"].values():
        sk["v1"] = dengan_katalog(data.v1, data)
        sk["v2"] = dengan_katalog(data.v2, data)
    s["hasil"] = {}


def lepas_excel() -> None:
    _generasi_baru()
    st.session_state.pop(KUNCI, None)


def sumber_data() -> str:
    s = keadaan()
    return f"Excel: {s['excel'].nama_berkas or 'kertas kerja FS'}" if s["excel"] else "Asumsi umum aplikasi (Excel belum diunggah)"


# ---------------------------------------------------------------- skenario
def skenario_aktif() -> dict | None:
    s = keadaan()
    return s["skenario"].get(s["aktif"]) if s["aktif"] else None


def target() -> dict:
    """Tempat menyimpan perubahan input: skenario aktif, atau dasar bila belum ada skenario."""
    return skenario_aktif() or keadaan()["dasar"]


def buat_skenario(nama: str, salin_dari: str | None = None) -> None:
    """Skenario baru. Skenario pertama memakai hasil simulasi yang sedang terbuka; skenario berikutnya
    menyalin konfigurasi rantai (tanpa hasil) dan asumsi FS skenario aktif."""
    from core import sesi_rantai as sr

    s = keadaan()
    nama = nama.strip()
    if not nama:
        raise ValueError("Nama skenario wajib diisi.")
    if nama in s["skenario"]:
        raise ValueError(f"Skenario '{nama}' sudah ada.")
    asal = s["skenario"].get(salin_dari or s["aktif"]) if s["skenario"] else None
    sumber = asal or s["dasar"]
    rantai_kini = st.session_state.get("rantai")
    if not s["skenario"] or rantai_kini is None:
        rantai = sr.keadaan()                       # skenario pertama: pakai rantai yang sedang terbuka
    else:
        from dataclasses import replace

        rantai = sr.dari_skenario(replace(rantai_kini["skenario"], konfig=sr.konfigurasi_run(rantai_kini)))
    s["skenario"][nama] = {
        "v1": copy.deepcopy(sumber["v1"]),
        "v2": copy.deepcopy(sumber["v2"]),
        "rantai": rantai,
        "dibuat": datetime.now().strftime("%d-%m-%Y %H:%M"),
    }
    for v in ("v1", "v2"):
        s["skenario"][nama][v].nama = nama
    buka_skenario(nama)


def buka_skenario(nama: str) -> None:
    s = keadaan()
    sk = s["skenario"][nama]
    lama = st.session_state.get("rantai")
    if sk.get("rantai") is not None:
        if lama is not None and lama is not sk["rantai"] and lama.get("pelari") is not None:
            sk["rantai"]["pelari"] = lama["pelari"]          # warm start solver dipakai bersama
        st.session_state["rantai"] = sk["rantai"]
    s["aktif"] = nama


def hapus_skenario(nama: str) -> None:
    s = keadaan()
    s["skenario"].pop(nama, None)
    s["hasil"].pop(nama, None)
    if s["aktif"] == nama:
        s["aktif"] = next(iter(s["skenario"]), None)
        if s["aktif"]:
            buka_skenario(s["aktif"])


def ubah(fungsi, versi: tuple[str, ...] = ("v1", "v2")) -> None:
    """Terapkan perubahan input (fungsi(AsumsiFS)) ke versi skenario aktif/dasar."""
    t = target()
    for v in versi:
        fungsi(t[v])


# ---------------------------------------------------------------- BOM & versi 2
def _rantai_hasil(sk: dict | None):
    from core import sesi_rantai as sr

    rantai = (sk or {}).get("rantai") if sk else st.session_state.get("rantai")
    if not rantai or not rantai.get("hasil"):
        return None, None, None
    label, _, r = sr.hasil_terpilih(rantai)
    if not r.sukses:
        return None, None, None
    return label, r, rantai["skenario"].ekonomi.jam_operasi


def v2_pakai_bom() -> bool:
    """True bila skenario aktif punya hasil simulasi sukses (Versi 2 memakai BOM)."""
    return _rantai_hasil(skenario_aktif())[1] is not None


def hasil_bom(sk: dict | None, kapasitas_t: float):
    """HasilBOM pada kapasitas FS dari hasil simulasi skenario (parameter & harga BOM dari tab BOM)."""
    label, r, jam = _rantai_hasil(sk)
    if r is None:
        return None, None
    from core import bom, bom_ui

    try:
        hb = bom.hitung_bom(r, kapasitas_t, jam, bom_ui._parameter(), bom_ui._timpaan())
    except (ValueError, ZeroDivisionError):
        return None, label
    return hb, label


def asumsi(sk: dict | None, versi: int) -> tuple[fm.AsumsiFS | None, str]:
    """(AsumsiFS siap dihitung, keterangan sumber) untuk versi 1/2 skenario `sk` (None = dasar)."""
    t = sk or keadaan()["dasar"]
    if versi == 1:
        return t["v1"], "Versi 1 – nilai Excel" if keadaan()["excel"] else "Versi 1 – EPC manual (asumsi umum)"
    dasar = t["v2"]
    hb, label = hasil_bom(sk, dasar.volume_garam or 1.0)
    if hb is not None:
        return fs_bom.asumsi_v2_bom(dasar, hb, f"{dasar.nama} – V2 BOM"), f"Versi 2 – BOM simulasi ({label})"
    if keadaan()["excel"]:
        dasar = dasar.salin()
        dasar.sesuaikan_capex()  # pos CAPEX Excel diskalakan ke kapasitas FS
        return dasar, "Versi 2 – Lampiran Excel (simulasi belum dijalankan, BOM belum tersedia)"
    return None, "Versi 2 butuh hasil simulasi (BOM) — jalankan simulasi di langkah 3"


def tanda(a: fm.AsumsiFS | None) -> str:
    if a is None:
        return ""
    return hashlib.sha256(json.dumps(a.ke_dict(), sort_keys=True, default=str).encode()).hexdigest()


# ---------------------------------------------------------------- run
def jalankan(nama: str | None = None) -> dict:
    s = keadaan()
    nama = nama or s["aktif"]
    sk = s["skenario"].get(nama) if nama else None
    a1, _ = asumsi(sk, 1)
    a2, ket2 = asumsi(sk, 2)
    h = {
        "waktu": datetime.now().strftime("%d-%m-%Y %H:%M:%S"),
        "tanda": tanda(a1) + tanda(a2),
        1: fm.hitung_fs(a1),
        2: fm.hitung_fs(a2) if a2 is not None else None,
        "catatan_v2": ket2,
    }
    s["hasil"][nama or "(dasar)"] = h
    return h


def hasil(nama: str | None = None) -> dict | None:
    s = keadaan()
    return s["hasil"].get(nama or s["aktif"] or "(dasar)")


def status_hasil(nama: str | None = None) -> str:
    """ok = hasil sesuai input terkini, warn = input berubah, kosong = belum dijalankan."""
    s = keadaan()
    nama = nama or s["aktif"]
    h = hasil(nama)
    if not h:
        return "kosong"
    sk = s["skenario"].get(nama) if nama else None
    a1, _ = asumsi(sk, 1)
    a2, _ = asumsi(sk, 2)
    return "ok" if h["tanda"] == tanda(a1) + tanda(a2) else "warn"


def hitung_langsung(versi: int | None = None) -> tuple[fm.HasilFS | None, str]:
    """Hitung instan untuk ringkasan di halaman CAPEX/OPEX/Pendanaan (tanpa menyimpan)."""
    s = keadaan()
    a, ket = asumsi(skenario_aktif(), versi or s["versi"])
    return (fm.hitung_fs(a) if a is not None else None), ket


# ---------------------------------------------------------------- simpan/muat JSON
def ke_json() -> str:
    s = keadaan()
    data = {
        "aplikasi": "Desalinasi FS",
        "versi": s["versi"],
        "aktif": s["aktif"],
        "dasar": {k: v.ke_dict() for k, v in s["dasar"].items()},
        "skenario": {n: {"v1": sk["v1"].ke_dict(), "v2": sk["v2"].ke_dict(), "dibuat": sk["dibuat"]}
                     for n, sk in s["skenario"].items()},
    }
    return json.dumps(data, ensure_ascii=False, indent=1, default=str)


def dari_json(teks: str) -> None:
    data = json.loads(teks)
    if data.get("aplikasi") != "Desalinasi FS":
        raise ValueError("Bukan berkas skenario FS aplikasi ini.")
    _generasi_baru()
    s = keadaan()
    s["dasar"] = {k: fm.AsumsiFS.dari_dict(v) for k, v in data["dasar"].items()}
    for n, sk in data.get("skenario", {}).items():
        lama = s["skenario"].get(n, {})
        s["skenario"][n] = {"v1": fm.AsumsiFS.dari_dict(sk["v1"]), "v2": fm.AsumsiFS.dari_dict(sk["v2"]),
                            "rantai": lama.get("rantai"), "dibuat": sk.get("dibuat", "")}
    s["versi"] = int(data.get("versi", 1))
    if data.get("aktif") in s["skenario"]:
        buka_skenario(data["aktif"])
    s["hasil"] = {}
