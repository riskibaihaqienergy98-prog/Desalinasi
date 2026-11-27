"""Mesin Mode Model Tunggal: menjalankan flowsheet WaterTAP lewat definisi `_ui.py`.

Alurnya sama dengan aplikasi resmi WaterTAP (Flowsheet Processor):
  pilih flowsheet -> opsi konfigurasi -> bangun -> ubah input -> solve -> output
Modul ini tidak bergantung pada Streamlit agar bisa dites langsung.
"""
from __future__ import annotations

import copy
import io
import json
import logging
import time
from dataclasses import dataclass, field
from importlib import import_module
from pathlib import Path
from typing import Any

AKAR = Path(__file__).resolve().parent.parent
FOLDER_KATALOG = AKAR / "data" / "katalog"


@dataclass(frozen=True)
class InfoFlowsheet:
    id: str
    modul: str
    nama: str
    kelompok: str
    ringkasan: str


# Urutan = urutan tampil di aplikasi.
DAFTAR_FLOWSHEET: dict[str, InfoFlowsheet] = {
    f.id: f
    for f in [
        InfoFlowsheet("RO", "watertap.flowsheets.RO_with_energy_recovery.RO_with_energy_recovery_ui",
                      "RO dengan energy recovery", "Desalinasi & garam",
                      "Reverse osmosis air laut (NaCl) dengan pilihan pressure exchanger, pompa-turbin, atau tanpa ERD."),
        InfoFlowsheet("SWRO", "watertap.flowsheets.seawater_RO_desalination.seawater_RO_desalination_ui",
                      "SWRO lengkap (pretreatment–RO–posttreatment)", "Desalinasi & garam",
                      "Plant desalinasi air laut lengkap: pretreatment, RO, energy recovery, dan posttreatment."),
        InfoFlowsheet("NF", "watertap.flowsheets.nf_dspmde.nf_ui",
                      "Nanofiltrasi (NF-DSPM-DE)", "Desalinasi & garam",
                      "Nanofiltrasi multi-ion untuk softening: menahan Ca, Mg, SO₄ dan meloloskan sebagian NaCl."),
        InfoFlowsheet("LSRRO", "watertap.flowsheets.lsrro.lsrro_ui",
                      "Low-Salt-Rejection RO (LSRRO)", "Desalinasi & garam",
                      "RO bertingkat dengan membran rejeksi rendah untuk memekatkan brine di atas batas RO biasa."),
        InfoFlowsheet("OARO", "watertap.flowsheets.oaro.oaro_multi_ui",
                      "Osmotically Assisted RO (OARO)", "Desalinasi & garam",
                      "RO berbantuan osmotik bertingkat untuk pemekatan brine salinitas tinggi."),
        InfoFlowsheet("MVC", "watertap.flowsheets.mvc.mvc_single_stage_ui",
                      "Mechanical Vapor Compression (MVC)", "Desalinasi & garam",
                      "Evaporator kompresi uap mekanis satu tahap untuk pemekatan brine/kristalisasi."),
        InfoFlowsheet("ED", "watertap.flowsheets.electrodialysis.electrodialysis_1stack_conc_recirc_ui",
                      "Elektrodialisis (resirkulasi konsentrat)", "Desalinasi & garam",
                      "Elektrodialisis satu stack dengan resirkulasi konsentrat."),
        InfoFlowsheet("GENERIC", "watertap.flowsheets.generic_desalination_train.generic_train_ui",
                      "Generic desalination train", "Desalinasi & garam",
                      "Rantai desalinasi generik (black-box): pretreatment, desalter 1–3, valorizer."),
        InfoFlowsheet("KRISTAL_WT", "core.model_kristal",
                      "Crystallizer NaCl", "Desalinasi & garam",
                      "Kristalisator NaCl WaterTAP (pemanas uap). Definisi input dibuat oleh aplikasi ini karena "
                      "WaterTAP tidak menyediakan file _ui.py untuk model ini."),
        InfoFlowsheet("MD_PEM", "core.model_md",
                      "Membrane distillation (MD)", "Desalinasi & garam",
                      "Distilasi membran dengan resirkulasi dan pemanas listrik. Definisi input dibuat oleh aplikasi "
                      "ini karena WaterTAP tidak menyediakan file _ui.py untuk model ini."),
        InfoFlowsheet("GAC", "watertap.flowsheets.gac.gac_ui",
                      "Granular Activated Carbon (GAC)", "Pengolahan air lainnya",
                      "Adsorpsi karbon aktif granular untuk menghilangkan kontaminan organik."),
        InfoFlowsheet("DYE", "watertap.flowsheets.dye_desalination.dye_desalination_ui",
                      "Desalinasi limbah zat warna", "Pengolahan air lainnya",
                      "Pengolahan limbah tekstil: pemisahan zat warna dan desalinasi."),
        InfoFlowsheet("BSM2", "watertap.flowsheets.full_water_resource_recovery_facility.BSM2_ui",
                      "IPAL lengkap BSM2", "Air limbah (biologis)",
                      "Benchmark Simulation Model 2: lumpur aktif + digester anaerobik."),
        InfoFlowsheet("BSM2P", "watertap.flowsheets.full_water_resource_recovery_facility.BSM2_P_extension_ui",
                      "IPAL BSM2 + penyisihan fosfor", "Air limbah (biologis)",
                      "BSM2 dengan ekstensi penyisihan fosfor biologis."),
    ]
}


def baca_katalog(fid: str) -> dict | None:
    f = FOLDER_KATALOG / f"{fid}.json"
    if not f.exists():
        return None
    return json.loads(f.read_text(encoding="utf-8"))


def senyapkan_log() -> None:
    for nama in ("idaes", "pyomo", "watertap", "idaes_flowsheet_processor",
                 "idaes.idaes_flowsheet_processor", "idaes.idaes_flowsheet_processor.api"):
        logging.getLogger(nama).setLevel(logging.ERROR)


def buat_interface(fid: str):
    """Kembalikan objek FlowsheetInterface baru (belum dibangun)."""
    senyapkan_log()
    return import_module(DAFTAR_FLOWSHEET[fid].modul).export_to_ui()


def opsi_bawaan(fsi) -> dict[str, Any]:
    return {k: o.value for k, o in fsi.fs_exp.build_options.items()}


@dataclass
class HasilLangkah:
    sukses: bool
    pesan: str
    waktu_detik: float


def bangun(fsi, opsi: dict[str, Any]) -> HasilLangkah:
    """Set opsi konfigurasi lalu bangun model (termasuk solve awal di _ui.py)."""
    t0 = time.perf_counter()
    try:
        for nama, nilai in opsi.items():
            if nama in fsi.fs_exp.build_options:
                fsi.fs_exp.build_options[nama].value = nilai
        fsi.build(quiet=True, build_options=fsi.fs_exp.build_options)
    except Exception as exc:
        return HasilLangkah(False, _ringkas_galat(exc), time.perf_counter() - t0)
    return HasilLangkah(True, "Model berhasil dibangun.", time.perf_counter() - t0)


def baca_input(fsi) -> dict[str, dict]:
    """Status input saat ini (nilai dalam satuan tampilan)."""
    hasil = {}
    for key, e in fsi.fs_exp.exports.items():
        if e.is_input and not e.is_readonly:
            hasil[key] = {"value": e.value, "fixed": bool(e.fixed), "lb": e.lb, "ub": e.ub}
    return hasil


def terapkan_input(fsi, nilai: dict[str, dict]) -> list[str]:
    """Tulis nilai/fixed/batas ke model Pyomo (konversi satuan otomatis).

    Mengembalikan daftar peringatan untuk input yang dilewati.
    """
    import pyomo.environ as pyo

    u = pyo.units
    peringatan = []

    def ke_satuan_model(angka, e):
        tmp = pyo.Var(initialize=angka, units=e.ui_units)
        tmp.construct()
        return pyo.value(u.convert(tmp, to_units=u.get_units(e.obj)))

    for key, baru in nilai.items():
        e = fsi.fs_exp.exports.get(key)
        if e is None or not e.is_input or e.is_readonly:
            peringatan.append(f"Input tidak dikenal/terkunci dilewati: {key}")
            continue
        try:
            if baru.get("value") is not None:
                e.obj.set_value(ke_satuan_model(float(baru["value"]), e))
                e.value = float(baru["value"])
            if e.obj.is_variable_type():
                if "fixed" in baru and bool(baru["fixed"]) != bool(e.obj.fixed):
                    e.obj.fix() if baru["fixed"] else e.obj.unfix()
                    e.fixed = bool(baru["fixed"])
                for sisi, setter in (("lb", e.obj.setlb), ("ub", e.obj.setub)):
                    if sisi in baru:
                        b = baru[sisi]
                        setter(None if b is None else ke_satuan_model(float(b), e))
                        setattr(e, sisi, b)
        except Exception as exc:
            peringatan.append(f"{e.name}: {_ringkas_galat(exc)}")
    return peringatan


def selesaikan(fsi) -> HasilLangkah:
    t0 = time.perf_counter()
    try:
        fsi.solve()
    except Exception as exc:
        # Pastikan nilai tampilan tetap sinkron dengan model meski gagal.
        try:
            fsi.export_values()
        except Exception:
            pass
        return HasilLangkah(False, _ringkas_galat(exc), time.perf_counter() - t0)
    return HasilLangkah(True, "Solusi optimal ditemukan.", time.perf_counter() - t0)


def daftar_export(fsi) -> list[dict]:
    """Semua export (input & output) sebagai list dict sederhana."""
    baris = []
    for key, e in fsi.fs_exp.exports.items():
        baris.append(
            {
                "key": key,
                "name": e.name,
                "description": e.description,
                "display_units": e.display_units,
                "rounding": e.rounding,
                "is_input": e.is_input,
                "is_output": e.is_output,
                "is_readonly": e.is_readonly,
                "input_category": e.input_category,
                "output_category": e.output_category,
                "value": e.value,
                "fixed": e.fixed,
                "lb": e.lb,
                "ub": e.ub,
                "has_bounds": e.has_bounds,
            }
        )
    return baris


def path_diagram(fid: str, fsi) -> Path | None:
    try:
        nama = fsi.get_diagram(build_options=fsi.fs_exp.build_options)
    except Exception:
        nama = None
    if not nama:
        return None
    folder = Path(import_module(DAFTAR_FLOWSHEET[fid].modul).__file__).parent
    f = folder / nama
    return f if f.exists() else None


def konfigurasi_ke_json(fid: str, opsi: dict, nilai: dict) -> str:
    return json.dumps(
        {"aplikasi": "Desalination Plant Simulator", "jenis": "model_tunggal",
         "flowsheet": fid, "opsi": opsi, "input": nilai},
        indent=1, ensure_ascii=False, default=str,
    )


def konfigurasi_dari_json(teks: str) -> tuple[str, dict, dict]:
    data = json.loads(teks)
    if data.get("jenis") != "model_tunggal" or data.get("flowsheet") not in DAFTAR_FLOWSHEET:
        raise ValueError("File bukan konfigurasi Model Tunggal yang valid.")
    return data["flowsheet"], dict(data.get("opsi", {})), copy.deepcopy(data.get("input", {}))


def _ringkas_galat(exc: Exception) -> str:
    teks = str(exc).strip().splitlines()
    pesan = teks[0] if teks else type(exc).__name__
    if "infeasible" in str(exc).lower():
        pesan += " — kombinasi input tidak memiliki solusi fisik (infeasible)."
    return f"{type(exc).__name__}: {pesan}"[:400]


def tabel_ke_csv(baris: list[dict]) -> bytes:
    import csv

    if not baris:
        return b""
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=list(baris[0]))
    w.writeheader()
    w.writerows(baris)
    return buf.getvalue().encode("utf-8-sig")
