"""Mesin Mode Model Tunggal: menjalankan flowsheet WaterTAP lewat definisi `_ui.py`.

Alurnya sama dengan aplikasi resmi WaterTAP (Flowsheet Processor):
  pilih flowsheet -> opsi konfigurasi -> bangun -> ubah input -> solve -> output
Modul ini tidak bergantung pada Streamlit agar bisa dites langsung.
"""
from __future__ import annotations

import contextlib
import copy
import io
import json
import logging
import re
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


# Pilihan opsi yang selalu gagal dibangun karena bug fungsi export `_ui.py` WaterTAP 1.8.0
# (hasil audit semua kombinasi opsi). Halaman menyembunyikannya dan menampilkan alasannya.
OPSI_TIDAK_DIDUKUNG: dict[str, dict[str, dict[str, str]]] = {
    "LSRRO": {"ROPressureDrop": {
        "False": "export WaterTAP selalu membaca kecepatan alir dan bilangan Reynolds membran, "
                 "yang hanya ada bila pressure drop dihitung"}},
    "NF": {"Bypass": {
        "true": "export WaterTAP membaca konsumsi energi spesifik (SEC) yang tidak tersedia "
                "pada flowsheet NF dengan bypass"}},
}
# Batas bawah opsi bilangan bulat yang lebih ketat dari definisi WaterTAP: (fid, opsi) -> (min, alasan)
BATAS_MIN_OPSI: dict[tuple[str, str], tuple[int, str]] = {
    ("OARO", "NumberOfStages"): (2, "OARO 1 tahap membuat export WaterTAP ganda (luas membran RO)"),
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
    fsi = import_module(DAFTAR_FLOWSHEET[fid].modul).export_to_ui()
    fsi.fid_aplikasi = fid
    return fsi


def opsi_bawaan(fsi) -> dict[str, Any]:
    return {k: o.value for k, o in fsi.fs_exp.build_options.items()}


@dataclass
class HasilLangkah:
    sukses: bool
    pesan: str
    waktu_detik: float


class _OpsiBoolean:
    """Pengganti sementara opsi bernilai string "True"/"False" selama build.

    Beberapa `_ui.py` WaterTAP 1.8.0 memperlakukan opsi ini sebagai boolean:
    LSRRO meneruskan `.value` ("False" = truthy) ke argumen bool dan mengecek
    `build_options["ROPressureDrop"] or ...` saat export; BSM2P memakai
    `if build_options["BioP"]:` (objek opsi selalu truthy). Akibatnya pilihan
    "False" diabaikan. Proxy ini membuat `bool(opsi)` dan `opsi.value` sesuai
    pilihan pengguna; atribut lain diteruskan ke opsi asli.
    """

    def __init__(self, asli):
        self._asli = asli
        self.value = str(asli.value) == "True"

    def __bool__(self) -> bool:
        return self.value

    def __getattr__(self, nama):
        return getattr(self._asli, nama)


def _opsi_string_boolean(o) -> bool:
    return isinstance(o.values_allowed, list) and sorted(map(str, o.values_allowed)) == ["False", "True"]


def bangun(fsi, opsi: dict[str, Any]) -> HasilLangkah:
    """Set opsi konfigurasi lalu bangun model (termasuk solve awal di _ui.py)."""
    t0 = time.perf_counter()
    bo = fsi.fs_exp.build_options
    asli = {}
    try:
        for nama, nilai in opsi.items():
            if nama in bo:
                bo[nama].value = nilai
        for nama, o in list(bo.items()):
            if _opsi_string_boolean(o):
                asli[nama] = o
                bo[nama] = _OpsiBoolean(o)
        fsi.build(quiet=True, build_options=bo)
    except Exception as exc:
        return HasilLangkah(False, _ringkas_galat(exc), time.perf_counter() - t0)
    finally:
        bo.update(asli)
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


def _sama(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    a, b = float(a), float(b)
    return abs(a - b) <= 1e-12 * max(1.0, abs(a), abs(b))


def input_berubah(fsi, nilai: dict[str, dict]) -> dict[str, dict]:
    """Bagian input yang berbeda dari kondisi model saat ini (satuan tampilan).

    Menulis ulang nilai yang sama tidak netral: konversi satuan bolak-balik dapat menggeser
    nilai 1 ulp (mis. USD_2020 -> USD_2018) dan model rapuh seperti BSM2 lalu gagal solve.
    """
    hasil = {}
    for key, baru in nilai.items():
        e = fsi.fs_exp.exports.get(key)
        if e is None or not e.is_input or e.is_readonly:
            hasil[key] = baru            # biar terapkan_input memberi peringatan
            continue
        d = {}
        if "fixed" in baru and bool(baru["fixed"]) != bool(e.fixed):
            d["fixed"] = bool(baru["fixed"])
        if baru.get("value") is not None and not _sama(baru["value"], e.value):
            d["value"] = baru["value"]
        for sisi in ("lb", "ub"):
            if sisi in baru and not _sama(baru[sisi], getattr(e, sisi)):
                d[sisi] = baru[sisi]
        if d:
            hasil[key] = d
    return hasil


def jalankan(fsi, nilai: dict[str, dict]) -> tuple[HasilLangkah, list[str]]:
    """Terapkan input pengguna lalu solve, dengan jalur cadangan bila solve langsung gagal.

    1. Terapkan hanya input yang berubah, lalu solve dengan fungsi solve flowsheet.
    2. Bila gagal: pulihkan solusi terakhir yang berhasil, geser input yang berubah secara
       bertahap (kontinuasi, seperti Mode Rantai), lalu solve lagi.
    3. Bila tetap gagal: model dikembalikan ke kondisi sebelum dijalankan.
    """
    from idaes.core.util.model_serializer import from_json, to_json

    from core import rantai as rn

    t0 = time.perf_counter()
    m = fsi.fs_exp.m
    snap = to_json(m, return_dict=True)
    peringatan = terapkan_input(fsi, input_berubah(fsi, nilai))
    h = selesaikan(fsi)
    if h.sukses:
        return HasilLangkah(True, h.pesan, time.perf_counter() - t0), peringatan

    try:
        from_json(m, sd=snap)
        fsi.export_values()
        ubah = input_berubah(fsi, nilai)
        ex = fsi.fs_exp.exports
        param = {k: v for k, v in ubah.items() if k not in ex or not ex[k].obj.is_variable_type()}
        terapkan_input(fsi, param)
        with rn._diam():
            rn.terapkan_dengan_kontinuasi(fsi, [], {k: v for k, v in ubah.items() if k not in param})
        h2 = selesaikan(fsi)
    except Exception as exc:
        h2 = HasilLangkah(False, _ringkas_galat(exc), 0.0)
    if h2.sukses:
        return HasilLangkah(True, "Solusi optimal ditemukan (lewat kontinuasi bertahap dari solusi sebelumnya).",
                            time.perf_counter() - t0), peringatan

    from_json(m, sd=snap)
    try:
        fsi.export_values()
    except Exception:
        pass
    return HasilLangkah(False, f"{h.pesan} Model dikembalikan ke kondisi sebelum dijalankan.",
                        time.perf_counter() - t0), peringatan


# Flowsheet yang fungsi solve-nya bukan sekadar solve model (GENERIC memperbarui umpan dulu),
# sehingga solve cadangan berskala tidak setara dan tidak dipakai.
TANPA_SOLVE_BERSKALA = {"GENERIC"}


def _solve_berskala(fsi) -> bool:
    """Solve cadangan pada salinan model berskala (`core.scale_model`), lalu salin solusinya.

    Masalah NLP-nya sama, hanya variabel/kendala yang diskalakan, persis cara build BSM2 WaterTAP.
    Dipakai bila solve flowsheet gagal karena kondisi numerik, mis. BSM2 di Linux ("Restoration
    Failed") yang di Windows justru berhasil.
    """
    import pyomo.environ as pyo
    from watertap.core.solvers import get_solver

    m = fsi.fs_exp.m
    try:
        skala = pyo.TransformationFactory("core.scale_model")
        ms = skala.create_using(m, rename=False)
        with contextlib.redirect_stdout(io.StringIO()):
            hasil = get_solver().solve(ms)
        if not pyo.check_optimal_termination(hasil):
            return False
        skala.propagate_solution(ms, m)
        return True
    except Exception:
        return False


def selesaikan(fsi) -> HasilLangkah:
    t0 = time.perf_counter()
    try:
        fsi.solve()
    except Exception as exc:
        if getattr(fsi, "fid_aplikasi", None) not in TANPA_SOLVE_BERSKALA and _solve_berskala(fsi):
            fsi.export_values()
            return HasilLangkah(True, "Solusi optimal ditemukan (solve cadangan dengan model berskala).",
                                time.perf_counter() - t0)
        # Pastikan nilai tampilan tetap sinkron dengan model meski gagal.
        try:
            fsi.export_values()
        except Exception:
            pass
        return HasilLangkah(False, _ringkas_galat(exc), time.perf_counter() - t0)
    return HasilLangkah(True, "Solusi optimal ditemukan.", time.perf_counter() - t0)


# Teks satuan yang salah di `_ui.py` WaterTAP 1.8.0 (nilainya benar, hanya labelnya):
# (nama export, label salah) -> label benar. gac_ui: LCOW memakai ui_units $/m3 tetapi label "$/yr".
KOREKSI_SATUAN = {("LCOW", "$/yr"): "$/m3"}


def daftar_export(fsi) -> list[dict]:
    """Semua export (input & output) sebagai list dict sederhana."""
    baris = []
    for key, e in fsi.fs_exp.exports.items():
        baris.append(
            {
                "key": key,
                "name": e.name,
                "description": e.description,
                "display_units": KOREKSI_SATUAN.get((e.name, e.display_units), e.display_units),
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


# KPI: (label, pola berurutan prioritas, boleh dari input). Pola pertama yang cocok dipakai,
# sehingga mis. "System water recovery" diutamakan atas "Desal 1 water recovery" dan
# "Annual water recovery revenue" (biaya) tidak terbaca sebagai recovery.
KPI = [
    ("LCOW", [re.compile(r"levelized cost of water|\bLCOW\b", re.I)], False),
    ("SEC", [re.compile(r"specific energy consumption|\bSEC\b", re.I)], False),
    ("Recovery", [re.compile(r"^system (water )?recovery", re.I),
                  re.compile(r"^(water (mass |volumetric )?recovery|water mass recovery|volumetric recovery"
                             r"( of product water)?)$", re.I),
                  re.compile(r"\bwater (mass |volumetric )?recovery$", re.I)], True),
]


def pilih_kpi(exports: list[dict]) -> list[tuple[str, dict]]:
    """Export yang ditampilkan sebagai kartu KPI (output diutamakan atas input)."""
    hasil = []
    for label, daftar_pola, boleh_input in KPI:
        kandidat = [e for e in exports if e["is_output"]]
        if boleh_input:
            kandidat += [e for e in exports if e["is_input"] and not e["is_output"]]
        cocok = next((e for pola in daftar_pola for e in kandidat if pola.search(e["name"] or "")), None)
        if cocok:
            hasil.append((label, cocok))
    return hasil


def path_diagram(fid: str, fsi) -> Path | None:
    """File gambar diagram flowsheet, atau None.

    Urutan: nama dari `get_diagram` (NF, GENERIC), lalu konvensi `<nama_modul>.png` di folder
    `_ui.py` (RO, SWRO, LSRRO, OARO, GAC, DYE, BSM2...), dicocokkan tanpa membedakan huruf besar.
    """
    modul = DAFTAR_FLOWSHEET[fid].modul
    bo = fsi.fs_exp.build_options
    try:
        # Panggilan pertama get_diagram di FlowsheetProcessor hanya mendaftarkan fungsinya
        # dan selalu mengembalikan None; panggilan berikutnya mengembalikan nama file.
        nama = fsi.get_diagram(build_options=bo) or fsi.get_diagram(build_options=bo)
    except Exception:
        nama = None
    folder = Path(import_module(modul).__file__).parent
    ada = {f.name.lower(): f for f in folder.glob("*.png")}
    for n in (nama, f"{modul.rsplit('.', 1)[-1]}.png"):
        if n and n.lower() in ada:
            return ada[n.lower()]
    return None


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
