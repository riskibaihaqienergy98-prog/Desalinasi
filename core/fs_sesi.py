"""Keadaan sesi FS (langkah 1–9): data Desember 26 yang bisa diubah, isian halaman, cache hasil, format angka."""
from __future__ import annotations

import copy
import json

import streamlit as st

from core import fs_desember as fd
from core import fs_hitung as fh
from core import fs_komponen as fk
from core import ui

KUNCI, CACHE, AWAL = "fs_data", "fs_cache", "fsi-"
JEJAK = "Proyek / Studi kelayakan desalinasi → NaCl"
VERSI = {1: "Versi 1 · Referensi", 2: "Versi 2 · WaterTAP BOM"}


# ---------------------------------------------------------------- data & hasil
META = "fs_meta"


def data() -> dict:
    if KUNCI not in st.session_state:
        st.session_state[KUNCI] = fd.muat_data()
    d = st.session_state[KUNCI]
    _sinkron(d)
    return d


def _sinkron(d: dict) -> None:
    """Nilai isian terbaru (sudah ada di session_state sebelum widget digambar) → data, agar KPI & spanduk di atas halaman
    langsung memakai nilai baru pada run yang sama."""
    for k, (jalur, persen, bulat) in st.session_state.get(META, {}).items():
        if k not in st.session_state:
            continue
        v = st.session_state[k]
        baru = v / 100 if persen else v
        baru = int(baru) if bulat else baru
        try:
            if _beda(_ambil(d, jalur), baru):
                _taruh(d, jalur, baru)
        except (KeyError, IndexError, TypeError):
            pass


def _beda(a, b) -> bool:
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(a - b) > 1e-12 * max(1.0, abs(a))
    return a != b


def _daftar(k: str, jalur: tuple, persen: bool = False, bulat: bool = False) -> None:
    st.session_state.setdefault(META, {})[k] = (tuple(jalur), persen, bulat)


def ganti_data(d: dict) -> None:
    """Ganti seluruh data (muat skenario .json / reset). Isian widget lama dibuang agar membaca nilai baru."""
    st.session_state[KUNCI] = d
    for k in [k for k in st.session_state if str(k).startswith((AWAL, "fs-"))]:     # isian & tabel editor (fs-…) ikut dibuang
        del st.session_state[k]
    st.session_state.pop(CACHE, None)


def reset() -> None:
    ganti_data(fd.muat_data())


def sim_langkah3():
    """HasilRantai dari langkah 3 bila ada dan menghasilkan NaCl, selain itu None."""
    s = st.session_state.get("rantai")
    if not s or not s.get("hasil"):
        return None
    try:
        from core import rantai as rn
        from core import sesi_rantai as sr

        _, _, r = sr.hasil_terpilih(s)
        return r if r.sukses and rn.kristal_kg_jam(r) > 0 else None
    except Exception:
        return None


def sumber_sim(d: dict):
    """(objek simulasi atau None = acuan, label)."""
    if d["pil2"].get("sumber_sim") == "langkah3":
        r = sim_langkah3()
        if r is not None:
            return r, "hasil simulasi langkah 3 (sesi ini)"
    return None, f"simulasi acuan kertas kerja · alur {d['pil2']['alur']} ({fh.NAMA_ALUR[d['pil2']['alur']]})"


def hasil() -> fh.HasilFS:
    d = data()
    sim, label = sumber_sim(d)
    kunci = json.dumps(d, sort_keys=True, default=str) + label + str(id(sim))
    c = st.session_state.get(CACHE)
    if not c or c[0] != kunci:
        st.session_state[CACHE] = (kunci, fh.hitung(copy.deepcopy(d), sim))
    return st.session_state[CACHE][1]


def jumlah_ubahan() -> int:
    """Jumlah nilai daun yang berbeda dari kertas kerja Excel."""
    def daun(x, awal=""):
        if isinstance(x, dict):
            for k, v in x.items():
                yield from daun(v, f"{awal}/{k}")
        elif isinstance(x, list):
            for i, v in enumerate(x):
                yield from daun(v, f"{awal}/{i}")
        else:
            yield awal, x
    d = data()
    asli = dict(daun(fd.muat_data()))
    beda = sum(1 for k, v in daun({x: y for x, y in d.items() if x not in ("custom", "produk", "pasar", "laporan")}) if k in asli and asli[k] != v)
    beda += sum(1 for k, v in daun(d.get("custom", {})) if v is not None)
    return beda


# ---------------------------------------------------------------- format angka (gaya Indonesia)
def n(x, d: int = 0) -> str:
    if x is None:
        return "–"
    s = f"{x:,.{d}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def pct(x, d: int = 1) -> str:
    return "–" if x is None else n(x * 100, d) + " %"


def thn(x) -> str:
    return "belum kembali" if x is None else n(x, 1) + " th"


# ---------------------------------------------------------------- kepala halaman & isian
def kepala(no: int, judul: str, sub: str, versi: int | None = None) -> None:
    fk.pasang()
    ui.kepala(judul + (f" · {VERSI[versi]}" if versi else ""), sub, jejak=f"{JEJAK} / Langkah {no} dari 9")
    k = jumlah_ubahan()
    kiri, kanan = st.columns([3, 1], vertical_alignment="center")
    with kiri:
        ui.spanduk("ok" if k == 0 else "warn", "NILAI KERTAS KERJA" if k == 0 else f"{k} ISIAN DIUBAH",
                   "Desember 26-kertas kerja ACWA manyar NBO" if k == 0 else "Berbeda dari kertas kerja Excel Desember 26",
                   "Semua angka sama dengan Excel." if k == 0 else "Angka mengikuti isian Anda; tekan Reset untuk kembali ke Excel.")
    with kanan:
        if st.button("Reset ke nilai Excel", key=f"reset-{no}-{versi}", icon=":material/restart_alt:", disabled=k == 0,
                     width="stretch"):
            reset()
            st.rerun()


def _ambil(d, jalur):
    x = d
    for j in jalur:
        x = x[j]
    return x


def _taruh(d, jalur, nilai):
    x = d
    for j in jalur[:-1]:
        x = x[j]
    x[jalur[-1]] = nilai


def angka(label: str, jalur: tuple, *, persen: bool = False, bulat: bool = False, satuan: str = "", bantuan: str | None = None,
          minimum: float | None = None, maksimum: float | None = None, langkah: float | None = None, kunci: str = "") -> float:
    """number_input yang membaca & menulis data FS di `jalur` (persen: tampil %, simpan fraksi)."""
    d = data()
    cur = _ambil(d, jalur)
    tampil = (cur or 0) * 100 if persen else (cur or 0)
    k = AWAL + (kunci or "-".join(map(str, jalur)))
    _daftar(k, jalur, persen, bulat)
    if bulat:
        v = st.number_input(f"{label}{f' ({satuan})' if satuan else ''}", value=int(round(tampil)), step=int(langkah or 1),
                            min_value=None if minimum is None else int(minimum),
                            max_value=None if maksimum is None else int(maksimum), help=bantuan, key=k)
    else:
        v = st.number_input(f"{label}{f' ({satuan})' if satuan else ''}", value=float(tampil), step=langkah,
                            min_value=minimum, max_value=maksimum, help=bantuan, key=k, format="%.4g" if not persen else "%.3f")
    baru = v / 100 if persen else v
    if _beda(cur, baru) and not (cur is None and baru == 0):
        _taruh(d, jalur, int(baru) if bulat else baru)
    return baru


def pilih(label: str, jalur: tuple, opsi: dict, *, kunci: str = "", horizontal: bool = True, bantuan: str | None = None):
    d = data()
    cur = _ambil(d, jalur)
    kunci_opsi = list(opsi)
    _daftar(AWAL + (kunci or "-".join(map(str, jalur))), jalur)
    v = st.radio(label, kunci_opsi, index=kunci_opsi.index(cur) if cur in kunci_opsi else 0, format_func=lambda x: opsi[x],
                 horizontal=horizontal, key=AWAL + (kunci or "-".join(map(str, jalur))), help=bantuan)
    if v != cur:
        _taruh(d, jalur, v)
    return v


def custom(nama: str) -> dict:
    return data().setdefault("custom", {}).setdefault(nama, {})
