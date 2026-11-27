"""Komponen form gaya WaterTAP (opsi konfigurasi, input Ringkas / Lengkap) untuk dipakai ulang antarhalaman."""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Callable

import pandas as pd
import streamlit as st

from core.flowsheet_ui import BATAS_MIN_OPSI, OPSI_TIDAK_DIDUKUNG
from core.tampilan import format_angka
from core.terjemahan import t

FILE_RINGKAS = Path(__file__).resolve().parent.parent / "data" / "ringkas.json"


def langkah_desimal(nilai: float) -> float:
    """Langkah tombol +/- sesuai orde nilai (mis. 3,5e-6 -> 1e-7; 70 -> 1)."""
    return 10.0 ** (math.floor(math.log10(abs(nilai))) - 1) if nilai else 0.01


def form_opsi(fid: str, opsi_def: dict[str, dict], awal: dict[str, Any],
              kunci: Callable[[str], str]) -> dict[str, Any]:
    """Widget opsi konfigurasi (build options) gaya WaterTAP; kembalikan {nama: nilai terpilih}.

    `opsi_def`: nama -> {display_name, description, values_allowed, display_values, value, min_val, max_val}
    (format ModelOption WaterTAP / katalog). Pilihan yang diketahui gagal karena bug WaterTAP
    disembunyikan dan alasannya ditampilkan.
    """
    dipilih: dict[str, Any] = {}
    catatan: list[str] = []
    if not opsi_def:
        return dipilih
    kolom = st.columns(min(3, len(opsi_def)))
    for i, (nama, o) in enumerate(opsi_def.items()):
        nilai = awal.get(nama, o.get("value"))
        label = t(o.get("display_name")) or nama
        bantuan = t(o.get("description"))
        izin = o["values_allowed"]
        with kolom[i % len(kolom)]:
            if isinstance(izin, list):
                tidak = OPSI_TIDAK_DIDUKUNG.get(fid, {}).get(nama, {})
                peta = dict(zip(izin, list(o.get("display_values") or []) or izin))
                ok = [x for x in izin if x not in tidak]
                catatan += [f"**{label}** = *{t(str(peta.get(x, x)))}* tidak tersedia: {alasan}."
                            for x, alasan in tidak.items()]
                dipilih[nama] = st.selectbox(
                    label, ok, index=ok.index(nilai) if nilai in ok else 0, key=kunci(nama),
                    disabled=len(ok) == 1, format_func=lambda x, p=peta: t(str(p.get(x, x))), help=bantuan)
            elif izin == "int":
                minimum, alasan = BATAS_MIN_OPSI.get((fid, nama), (o.get("min_val"), None))
                if alasan:
                    catatan.append(f"**{label}** minimal {minimum}: {alasan}.")
                nilai = int(nilai) if minimum is None else max(int(nilai), int(minimum))
                dipilih[nama] = int(st.number_input(
                    label, value=nilai, step=1, key=kunci(nama), help=bantuan,
                    min_value=None if minimum is None else int(minimum),
                    max_value=None if o.get("max_val") is None else int(o["max_val"])))
            elif izin == "float":
                dipilih[nama] = float(st.number_input(
                    label, value=float(nilai), format="%g", step=langkah_desimal(float(nilai)), key=kunci(nama),
                    help=bantuan, min_value=None if o.get("min_val") is None else float(o["min_val"]),
                    max_value=None if o.get("max_val") is None else float(o["max_val"])))
            else:
                dipilih[nama] = st.text_input(label, value=str(nilai), key=kunci(nama), help=bantuan)
    if catatan:
        st.caption("Keterbatasan WaterTAP 1.8.0 — " + " ".join(catatan))
    return dipilih


def daftar_ringkas(katalog_id: str) -> list[str]:
    try:
        return json.loads(FILE_RINGKAS.read_text(encoding="utf-8")).get(katalog_id, [])
    except (OSError, ValueError):
        return []


def angka_teks(nilai, pembulatan) -> str:
    if nilai is None:
        return "–"
    d = max(0, int(pembulatan or 0))
    if nilai != 0 and abs(nilai) < 10 ** (-d):
        return f"{nilai:.3e}".replace(".", ",")
    return format_angka(nilai, d)


def format_input(nilai, pembulatan) -> str:
    d = max(0, int(pembulatan or 0))
    if nilai and abs(nilai) < 10 ** (-max(d, 1)):
        return "%.3e"
    return f"%.{max(d, 2)}f"


def input_awal(exports: list[dict]) -> dict[str, dict]:
    """Status input bawaan dari daftar export katalog."""
    return {
        e["key"]: {"value": e["value"], "fixed": bool(e["fixed"]), "lb": e["lb"], "ub": e["ub"]}
        for e in exports if e["is_input"] and not e["is_readonly"]
    }


def form_input(prefix: str, katalog_id: str, exports: list[dict], src: dict[str, dict],
               versi: int, terkunci: set[str] = frozenset(), mode: str = "Ringkas",
               nilai_bebas: bool = False) -> None:
    """Render input; perubahan ditulis langsung ke `src` (key -> {value, fixed, lb, ub}).

    `nilai_bebas=True`: nilai variabel bebas di `src` adalah hasil solve terakhir dan ikut ditampilkan.
    """
    semua = [e for e in exports if e["is_input"] and not e["is_readonly"] and e["key"] in src]
    kunci = [e for e in semua if e["name"] in terkunci]
    bebas = [e for e in semua if e["name"] not in terkunci]

    if kunci:
        st.caption(
            "🔒 Diisi otomatis dari tahap sebelumnya: "
            + ", ".join(t(e["name"]) for e in kunci)
        )

    if mode == "Lengkap":
        st.caption(
            "Centang **Fixed** agar nilai dikunci; hilangkan centang agar variabel dihitung/"
            "dioptimasi model di antara batas bawah–atas (seperti aplikasi WaterTAP)."
        )
        kategori: dict[str, list] = {}
        for e in bebas:
            kategori.setdefault(e["input_category"] or "Lainnya", []).append(e)
        for i, (kat, isi) in enumerate(kategori.items()):
            with st.expander(f"{t(kat)} ({len(isi)})", expanded=(i == 0)):
                df = pd.DataFrame([
                    {"key": e["key"], "Parameter": t(e["name"]), "Nilai": src[e["key"]]["value"],
                     "Satuan": t(e["display_units"]), "Fixed": src[e["key"]]["fixed"],
                     "Batas bawah": src[e["key"]]["lb"], "Batas atas": src[e["key"]]["ub"],
                     "Keterangan": t(e["description"])}
                    for e in isi
                ])
                hasil = st.data_editor(
                    df, key=f"{prefix}_de_{versi}_{i}", hide_index=True, width="stretch",
                    disabled=["key", "Parameter", "Satuan", "Keterangan"],
                    column_config={
                        "key": None,
                        "Nilai": st.column_config.NumberColumn(format="%.6g"),
                        "Batas bawah": st.column_config.NumberColumn(format="%.6g"),
                        "Batas atas": st.column_config.NumberColumn(format="%.6g"),
                    },
                )
                for _, r in hasil.iterrows():
                    s = src[r["key"]]
                    s["value"] = None if pd.isna(r["Nilai"]) else float(r["Nilai"])
                    s["fixed"] = bool(r["Fixed"])
                    s["lb"] = None if pd.isna(r["Batas bawah"]) else float(r["Batas bawah"])
                    s["ub"] = None if pd.isna(r["Batas atas"]) else float(r["Batas atas"])
        return

    nama_ringkas = daftar_ringkas(katalog_id)
    terpilih = [e for e in bebas if e["name"] in nama_ringkas] or bebas[:10]
    st.caption(f"Menampilkan {len(terpilih)} input utama dari {len(bebas)}. Pilih **Lengkap** untuk semua input.")
    kolom = st.columns(2)
    for i, e in enumerate(terpilih):
        v = src[e["key"]]
        label = f"{t(e['name'])} ({t(e['display_units'])})"
        with kolom[i % 2]:
            if not v["fixed"]:
                batas = f"batas {angka_teks(v['lb'], e['rounding'])} … {angka_teks(v['ub'], e['rounding'])}"
                teks = (f"bebas, hasil model: {angka_teks(v['value'], e['rounding'])} ({batas})" if nilai_bebas
                        else f"tidak di-fix — dihitung/dioptimasi model ({batas})")
                st.text_input(label, value=teks, disabled=True, key=f"{prefix}_rk_{versi}_{i}",
                              help=t(e["description"]))
            else:
                v["value"] = st.number_input(
                    label, value=float(v["value"] or 0.0), key=f"{prefix}_rk_{versi}_{i}",
                    format=format_input(v["value"], e["rounding"]), help=t(e["description"]),
                )
