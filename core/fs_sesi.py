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
HAL_VERSI = {  # langkah -> [(halaman, label segmen versi)]
    4: [("halaman/fs/capex.py", "Versi 1 · Referensi"), ("halaman/fs/capex_v2.py", "Versi 2 · WaterTAP BOM")],
    5: [("halaman/fs/opex.py", "Versi 1 · Referensi"), ("halaman/fs/opex_v2.py", "Versi 2 · WaterTAP BOM")],
    6: [("halaman/fs/pendanaan.py", "Versi 1 · Referensi"), ("halaman/fs/pendanaan_v2.py", "Versi 2 · membran rata-rata"),
        ("halaman/fs/pendanaan_v2n.py", "Versi 2 · membran per N tahun")],
    7: [("halaman/fs/fs_sensitivitas.py", "Versi 1 · Referensi"), ("halaman/fs/fs_sensitivitas_v2.py", "Versi 2 · WaterTAP BOM")],
}


def kepala(no: int, judul: str, sub: str, versi: int | None = None, *, pola: int | None = None, tombol_reset: bool = True,
           skenario: bool = False):
    """Header hero langkah FS (mock-up): breadcrumb, judul (+ versi), keterangan, segmen versi, tombol Reset.
    `skenario` (langkah 1–2): chip skenario aktif + tombol Simpan skenario. Kembalikan baris aksi di dalam hero."""
    fk.pasang()
    k = jumlah_ubahan()
    akhiran = ""
    if versi and no != 7:
        akhiran = f" · {VERSI[versi]}"
    aksi = ui.kepala(judul + akhiran, sub, jejak=f"{JEJAK} / Langkah {no} dari 9", aksi=True, kunci=f"fs{no}")
    with aksi:
        if skenario:
            aktif = (st.session_state.get("skenario") or {}).get("aktif")
            teks = (f"SKENARIO {aktif}" if aktif else "BELUM ADA SKENARIO") + " · " + ("NILAI DASAR" if k == 0 else f"{k} ISIAN DIUBAH")
            st.html(f'<span class="hr-status ui-warn">{ui.esc(teks)}</span>')
            st.download_button("Simpan skenario", json.dumps(data(), ensure_ascii=False, indent=1, default=str),
                               file_name="skenario FS.json", mime="application/json", key=f"simpan-skenario-{no}",
                               help="Unduh seluruh isian FS (.json); muat kembali di langkah 9 · Asumsi.")
        if no in HAL_VERSI and versi:
            aktif_v = 0 if versi == 1 else (pola or 1)
            with st.container(horizontal=True, gap=None, key=f"versi-{no}", width="content"):
                for i, (hal, lab) in enumerate(HAL_VERSI[no]):
                    with st.container(key=f"va-{no}-{i}" if i == aktif_v else f"vn-{no}-{i}", width="content"):
                        st.page_link(hal, label=lab)
        if tombol_reset:
            if st.button("Reset ke nilai model", key=f"reset-{no}-{versi}", disabled=k == 0,
                         help="Kembalikan semua isian ke nilai kertas kerja Excel Desember 26"):
                reset()
                st.rerun()
    return aksi


def catatan_status(teks_sama: str = "", teks_beda: str | None = None) -> None:
    """Bar status selebar halaman di bawah KPI (mock-up CAPEX): hijau bila semua nilai = Excel, kuning bila ada isian diubah."""
    k = jumlah_ubahan()
    if k == 0:
        ui.status("Semua nilai sama dengan model Excel." + (f" {teks_sama}" if teks_sama else ""), "ok")
    else:
        ui.status(teks_beda or f"{k} isian berbeda dari model Excel (kertas kerja Desember 26); angka di halaman ini mengikuti isian Anda. "
                               "Tekan **Reset ke nilai model** untuk kembali.", "warn")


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
          minimum: float | None = None, maksimum: float | None = None, langkah: float | None = None, kunci: str = "", **kw) -> float:
    """number_input yang membaca & menulis data FS di `jalur` (persen: tampil %, simpan fraksi). `kw` diteruskan ke
    st.number_input (mis. label_visibility, width)."""
    d = data()
    cur = _ambil(d, jalur)
    tampil = (cur or 0) * 100 if persen else (cur or 0)
    k = AWAL + (kunci or "-".join(map(str, jalur)))
    _daftar(k, jalur, persen, bulat)
    if bulat:
        v = st.number_input(f"{label}{f' ({satuan})' if satuan else ''}", value=int(round(tampil)), step=int(langkah or 1),
                            min_value=None if minimum is None else int(minimum),
                            max_value=None if maksimum is None else int(maksimum), help=bantuan, key=k, **kw)
    else:
        v = st.number_input(f"{label}{f' ({satuan})' if satuan else ''}", value=float(tampil), step=langkah,
                            min_value=minimum, max_value=maksimum, help=bantuan, key=k, format=kw.pop("format", "%.4g" if not persen else "%.6g"),
                            **kw)
    baru = v / 100 if persen else v
    if _beda(cur, baru) and not (cur is None and baru == 0):
        _taruh(d, jalur, int(baru) if bulat else baru)
    return baru


def pilih(label: str, jalur: tuple, opsi: dict, *, kunci: str = "", horizontal: bool = True, bantuan: str | None = None, **kw):
    d = data()
    cur = _ambil(d, jalur)
    kunci_opsi = list(opsi)
    _daftar(AWAL + (kunci or "-".join(map(str, jalur))), jalur)
    v = st.radio(label, kunci_opsi, index=kunci_opsi.index(cur) if cur in kunci_opsi else 0, format_func=lambda x: opsi[x],
                 horizontal=horizontal, key=AWAL + (kunci or "-".join(map(str, jalur))), help=bantuan, **kw)
    if v != cur:
        _taruh(d, jalur, v)
    return v


def custom(nama: str) -> dict:
    return data().setdefault("custom", {}).setdefault(nama, {})
