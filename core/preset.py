"""Preset skenario rantai: bawaan (data/preset/*.json) dan buatan pengguna (unggah/unduh JSON).

Format sejak v1.3.0: "tahap" = daftar berurutan {"model", "input", "opsi"} (urutan bebas).
Format lama (v1.0–v1.2: "model" per kelompok tetap + "input_pengguna"/"opsi_pengguna" per model)
tetap bisa dimuat dan diubah ke urutan NF → desal → pemekatan → termal → kristal.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from core.ekonomi import ParameterEkonomi
from core.rantai import ID_LAMA, MODEL, KonfigurasiRantai, ParameterRantai, SpesifikasiTahap

FOLDER = Path(__file__).resolve().parent.parent / "data" / "preset"
PRESET_DEFAULT = "Skema 3 · 9 tahap dengan pretreatment (default)"
URUTAN_LAMA = ("pretreatment", "desal", "pemekatan", "termal", "kristal")
MODEL_LAMA_BAWAAN = {"pretreatment": "NF_LAUT", "desal": "RO_PX", "pemekatan": "LSRRO", "termal": "MVC",
                     "kristal": "KRISTAL_WT"}


@dataclass
class Skenario:
    nama: str
    konfig: KonfigurasiRantai
    target_nacl_t_thn: float
    ekonomi: ParameterEkonomi
    deskripsi: str = ""
    tds_terukur_mg_L: float | None = None
    asumsi: list[str] = field(default_factory=list)


def daftar_preset() -> dict[str, Path]:
    """Nama preset -> file, preset default di urutan pertama."""
    hasil = {}
    for f in sorted(FOLDER.glob("*.json")):
        try:
            hasil[json.loads(f.read_text(encoding="utf-8"))["nama"]] = f
        except (OSError, ValueError, KeyError):
            continue
    if PRESET_DEFAULT in hasil:
        hasil = {PRESET_DEFAULT: hasil.pop(PRESET_DEFAULT), **hasil}
    return hasil


def _saring(cls, d: dict) -> dict:
    """Hanya kunci yang dikenal dataclass `cls` (file dari versi aplikasi lain tetap bisa dimuat)."""
    kenal = {f.name for f in fields(cls)}
    return {k: v for k, v in (d or {}).items() if k in kenal}


def _tahap_dari_dict(d: dict) -> list[SpesifikasiTahap]:
    if "tahap" in d:
        hasil = []
        for t in d["tahap"]:
            mid = ID_LAMA.get(t["model"], t["model"])
            if mid is None:
                continue
            if mid not in MODEL:
                raise ValueError(f"Model tahap tidak dikenal: {t['model']}")
            hasil.append(SpesifikasiTahap(mid, dict(t.get("input") or {}), dict(t.get("opsi") or {})))
        return hasil
    # format lama: satu model per kelompok tetap, input & opsi per model
    model = d.get("model", {})
    hasil = []
    for kunci in URUTAN_LAMA:
        mid = model.get(kunci, MODEL_LAMA_BAWAAN[kunci])
        mid = ID_LAMA.get(mid, mid)
        if mid is None or mid not in MODEL:
            continue
        hasil.append(SpesifikasiTahap(mid, dict(d.get("input_pengguna", {}).get(mid, {})),
                                      dict(d.get("opsi_pengguna", {}).get(mid, {}))))
    return hasil


def dari_dict(d: dict) -> Skenario:
    konfig = KonfigurasiRantai(
        ion_mg_L={k: float(v) for k, v in d["ion_mg_L"].items()},
        debit_basis_m3_jam=float(d.get("kapasitas_train_m3_jam", 500)),
        tahap=_tahap_dari_dict(d),
        param=ParameterRantai(**_saring(ParameterRantai, d.get("param", {}))),
        tss_mg_L=float(d.get("tss_mg_L") or 0.0),
    )
    return Skenario(
        nama=d.get("nama", "Skenario"), konfig=konfig,
        target_nacl_t_thn=float(d.get("target_nacl_t_thn", 500_000)),
        ekonomi=ParameterEkonomi(**_saring(ParameterEkonomi, d.get("ekonomi", {}))),
        deskripsi=d.get("deskripsi", ""), tds_terukur_mg_L=d.get("tds_terukur_mg_L"),
        asumsi=list(d.get("asumsi", [])),
    )


def muat_preset(nama: str) -> Skenario:
    return dari_dict(json.loads(daftar_preset()[nama].read_text(encoding="utf-8")))


def ke_dict(s: Skenario) -> dict:
    k = s.konfig
    return {
        "aplikasi": "Desalination Plant Simulator", "jenis": "rantai", "format": 2,
        "nama": s.nama, "deskripsi": s.deskripsi, "ion_mg_L": k.ion_mg_L,
        "tds_terukur_mg_L": s.tds_terukur_mg_L, "tss_mg_L": k.tss_mg_L, "target_nacl_t_thn": s.target_nacl_t_thn,
        "kapasitas_train_m3_jam": k.debit_basis_m3_jam,
        "tahap": [{"model": t.model, "opsi": t.opsi, "input": t.input} for t in k.tahap],
        "param": asdict(k.param), "ekonomi": asdict(s.ekonomi), "asumsi": s.asumsi,
    }


def ke_json(s: Skenario) -> str:
    return json.dumps(ke_dict(s), indent=1, ensure_ascii=False)


def dari_json(teks: str) -> Skenario:
    d = json.loads(teks)
    if d.get("jenis", "rantai") != "rantai" or "ion_mg_L" not in d:
        raise ValueError("File bukan konfigurasi Rantai Proses yang valid.")
    return dari_dict(d)
