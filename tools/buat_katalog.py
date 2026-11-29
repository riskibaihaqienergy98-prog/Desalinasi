"""Membangun setiap flowsheet UI WaterTAP sekali dan menyimpan definisi export-nya.

Hasil: data/katalog/<id>.json — dipakai untuk kamus terjemahan, daftar input
Ringkas, dan info waktu build/solve. Setiap flowsheet dijalankan di proses
terpisah agar kegagalan/timeout satu model tidak menghentikan yang lain.

Pakai:  python tools/buat_katalog.py            (semua)
        python tools/buat_katalog.py RO LSRRO   (sebagian)
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from importlib import import_module
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
FOLDER = AKAR / "data" / "katalog"
BATAS_WAKTU_DETIK = 1800

FLOWSHEET = {
    "RO": "watertap.flowsheets.RO_with_energy_recovery.RO_with_energy_recovery_ui",
    "SWRO": "watertap.flowsheets.seawater_RO_desalination.seawater_RO_desalination_ui",
    "LSRRO": "watertap.flowsheets.lsrro.lsrro_ui",
    "OARO": "watertap.flowsheets.oaro.oaro_multi_ui",
    "NF": "watertap.flowsheets.nf_dspmde.nf_ui",
    "MVC": "watertap.flowsheets.mvc.mvc_single_stage_ui",
    "ED": "watertap.flowsheets.electrodialysis.electrodialysis_1stack_conc_recirc_ui",
    "GAC": "watertap.flowsheets.gac.gac_ui",
    "GENERIC": "watertap.flowsheets.generic_desalination_train.generic_train_ui",
    "DYE": "watertap.flowsheets.dye_desalination.dye_desalination_ui",
    "BSM2": "watertap.flowsheets.full_water_resource_recovery_facility.BSM2_ui",
    "BSM2P": "watertap.flowsheets.full_water_resource_recovery_facility.BSM2_P_extension_ui",
}


# Varian untuk Mode Rantai: id -> (id flowsheet, opsi build). NF_LAUT dibuat lewat core.rantai.
VARIAN = {"RO_PX": ("RO", {"ERD_type": "pressure_exchanger"}), "RO_NOERD": ("RO", {"ERD_type": "no_ERD"})}
RANTAI = ("NF_LAUT",)
# Model tanpa `_ui.py` WaterTAP: FlowsheetInterface buatan sendiri.
KUSTOM = {"KRISTAL_WT": "core.model_kristal", "MD_PEM": "core.model_md"}
# Unit zero-order pretreatment (core.model_zo.buat_interface(id)).
ZO = ("KOAG_ZO", "CLARIFIER_ZO", "UF_ZO", "ANTISKALAN_ZO")


def katalog_rantai(mid: str) -> dict:
    """Katalog model rantai setelah digeser ke kondisi preset Skema 3 (air laut)."""
    sys.path.insert(0, str(AKAR))
    from core.preset import PRESET_DEFAULT, muat_preset
    from core.rantai import MODEL, aliran_air_laut, jalankan_tahap

    s = muat_preset(PRESET_DEFAULT)
    spes = next(t for t in s.konfig.tahap if t.model == mid)
    umpan = aliran_air_laut(s.konfig.debit_basis_m3_jam, s.konfig.ion_mg_L)
    t0 = time.perf_counter()
    h = jalankan_tahap(mid, umpan, spes.input, spes.opsi, s.konfig.param)
    if not h.sukses:
        raise RuntimeError(h.pesan)
    return {"id": mid, "modul": f"core.rantai:{mid}", "nama": MODEL[mid].nama, "deskripsi": MODEL[mid].keterangan,
            "build_options": {}, "waktu_build_detik": round(time.perf_counter() - t0, 2), "diagram": None,
            "exports": [{k: (_angka(v) if k in ("value", "lb", "ub") else v) for k, v in e.items()} for e in h.keluaran],
            "status_solve": "optimal", "waktu_solve_detik": 0.0}


def _angka(x):
    try:
        return None if x is None else float(x)
    except (TypeError, ValueError):
        return None


def katalog_satu(fid: str) -> dict:
    import logging

    for nama in ("idaes", "pyomo", "watertap"):
        logging.getLogger(nama).setLevel(logging.ERROR)

    if fid in RANTAI:
        return katalog_rantai(fid)
    if fid in KUSTOM:
        sys.path.insert(0, str(AKAR))
        induk, nama_modul = fid, KUSTOM[fid]
        fsi = import_module(nama_modul).buat_interface()
    elif fid in ZO:
        sys.path.insert(0, str(AKAR))
        induk, nama_modul = fid, f"core.model_zo:{fid}"
        fsi = import_module("core.model_zo").buat_interface(fid)
    else:
        induk, opsi_varian = VARIAN.get(fid, (fid, {}))
        nama_modul = FLOWSHEET[induk]
        fsi = import_module(nama_modul).export_to_ui()
        for k, v in opsi_varian.items():
            fsi.fs_exp.build_options[k].value = v
    hasil: dict = {"id": fid, "modul": nama_modul, "nama": fsi.fs_exp.name}
    hasil["deskripsi"] = fsi.fs_exp.description
    hasil["build_options"] = {
        k: {
            "display_name": o.display_name,
            "description": o.description,
            "category": o.category,
            "values_allowed": o.values_allowed,
            "display_values": list(o.display_values or []),
            "value": o.value,
            "min_val": _angka(o.min_val),
            "max_val": _angka(o.max_val),
        }
        for k, o in fsi.fs_exp.build_options.items()
    }

    sys.path.insert(0, str(AKAR))
    from core.flowsheet_ui import bangun   # jalur build yang sama dengan aplikasi

    b = bangun(fsi, {})
    if not b.sukses:
        raise RuntimeError(b.pesan)
    hasil["waktu_build_detik"] = round(b.waktu_detik, 2)

    try:
        diagram = fsi.get_diagram(build_options=fsi.fs_exp.build_options)
    except Exception:
        diagram = None
    hasil["diagram"] = diagram

    hasil["exports"] = [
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
            "fixed": e.fixed,
            "has_bounds": e.has_bounds,
            "lb": _angka(e.lb),
            "ub": _angka(e.ub),
            "value": _angka(e.value),
        }
        for key, e in fsi.fs_exp.exports.items()
    ]

    t1 = time.perf_counter()
    try:
        fsi.solve()
        hasil["status_solve"] = "optimal"
    except Exception as exc:
        hasil["status_solve"] = f"gagal: {exc}"[:300]
    hasil["waktu_solve_detik"] = round(time.perf_counter() - t1, 2)
    return hasil


def main(argv: list[str]) -> int:
    if argv and argv[0] == "--satu":
        fid = argv[1]
        try:
            data = katalog_satu(fid)
            data["status"] = "ok"
        except Exception as exc:
            data = {"id": fid, "status": "gagal", "pesan": f"{type(exc).__name__}: {exc}"[:500]}
        FOLDER.mkdir(parents=True, exist_ok=True)
        (FOLDER / f"{fid}.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        return 0

    daftar = argv or list(FLOWSHEET)
    for fid in daftar:
        t0 = time.perf_counter()
        try:
            subprocess.run(
                [sys.executable, __file__, "--satu", fid],
                cwd=AKAR, timeout=BATAS_WAKTU_DETIK,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        except subprocess.TimeoutExpired:
            FOLDER.mkdir(parents=True, exist_ok=True)
            (FOLDER / f"{fid}.json").write_text(
                json.dumps({"id": fid, "status": "timeout"}), encoding="utf-8"
            )
        f = FOLDER / f"{fid}.json"
        info = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"status": "tidak ada keluaran"}
        print(
            f"{fid:8s} {info.get('status'):8s} build={info.get('waktu_build_detik')}s "
            f"solve={info.get('status_solve', '-')[:40]} ({info.get('waktu_solve_detik')}s) "
            f"exports={len(info.get('exports', []))} total={time.perf_counter() - t0:.0f}s "
            f"{info.get('pesan', '')[:120]}",
            flush=True,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
