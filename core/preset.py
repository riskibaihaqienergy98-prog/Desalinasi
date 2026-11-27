"""Preset skenario rantai: bawaan (data/preset/*.json) dan buatan pengguna (unggah/unduh JSON)."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from core.ekonomi import ParameterEkonomi
from core.rantai import MODEL, TAHAP, KonfigurasiRantai, ParameterRantai

FOLDER = Path(__file__).resolve().parent.parent / "data" / "preset"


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
    hasil = {}
    for f in sorted(FOLDER.glob("*.json")):
        try:
            hasil[json.loads(f.read_text(encoding="utf-8"))["nama"]] = f
        except (OSError, ValueError, KeyError):
            continue
    return hasil


def _saring(cls, d: dict) -> dict:
    """Hanya kunci yang dikenal dataclass `cls` (file dari versi aplikasi lain tetap bisa dimuat)."""
    kenal = {f.name for f in fields(cls)}
    return {k: v for k, v in (d or {}).items() if k in kenal}


def dari_dict(d: dict) -> Skenario:
    model = {k: v for k, v in d.get("model", {}).items() if v in MODEL}
    for kunci, _ in TAHAP:
        model.setdefault(kunci, next(m.id for m in MODEL.values() if m.tahap == kunci))
    konfig = KonfigurasiRantai(
        ion_mg_L={k: float(v) for k, v in d["ion_mg_L"].items()},
        debit_basis_m3_jam=float(d.get("kapasitas_train_m3_jam", 500)),
        model=model,
        input_pengguna=d.get("input_pengguna", {}),
        opsi_pengguna=d.get("opsi_pengguna", {}),
        param=ParameterRantai(**_saring(ParameterRantai, d.get("param", {}))),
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


def ke_json(s: Skenario) -> str:
    k = s.konfig
    return json.dumps({
        "aplikasi": "Desalination Plant Simulator", "jenis": "rantai",
        "nama": s.nama, "deskripsi": s.deskripsi, "ion_mg_L": k.ion_mg_L,
        "tds_terukur_mg_L": s.tds_terukur_mg_L, "target_nacl_t_thn": s.target_nacl_t_thn,
        "kapasitas_train_m3_jam": k.debit_basis_m3_jam, "model": k.model,
        "opsi_pengguna": k.opsi_pengguna, "input_pengguna": k.input_pengguna,
        "param": asdict(k.param), "ekonomi": asdict(s.ekonomi), "asumsi": s.asumsi,
    }, indent=1, ensure_ascii=False)


def dari_json(teks: str) -> Skenario:
    d = json.loads(teks)
    if d.get("jenis", "rantai") != "rantai" or "ion_mg_L" not in d:
        raise ValueError("File bukan konfigurasi Rantai Proses yang valid.")
    return dari_dict(d)
