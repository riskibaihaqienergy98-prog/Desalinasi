"""Parameter sweep (1D/2D), perbandingan skenario, dan analisis tornado.

Warm start: selama satu sweep, model WaterTAP tiap tahap tetap hidup di memori dan titik
berikutnya dicapai dengan kontinuasi dari titik sebelumnya (tanpa bangun ulang). Titik
dikunjungi berurutan "ular" (serpentine) agar jarak antar titik kecil.
"""
from __future__ import annotations

import copy
import itertools
import json
import math
import time
from dataclasses import asdict, dataclass, fields, replace
from typing import Callable

from core import flowsheet_ui as fu
from core import rantai as rn
from core.ekonomi import ParameterEkonomi, RingkasanPlant, hitung_plant

SINGKAT = {"NF_LAUT": "NF", "LEWATI_PRE": "–", "RO_PX": "RO-PX", "RO_PAT": "RO-PAT", "RO_NOERD": "RO",
           "LSRRO": "LSRRO", "OARO": "OARO", "LEWATI_PEM": "–", "MVC": "MVC", "KRISTAL_SEDERHANA": "Kristal",
           "KRISTAL_WT": "Kristalisator", "TAMBAK_SURYA": "Tambak", "ED_PEM": "ED", "MD_PEM": "MD"}

METRIK = {
    "biaya_bersih_per_t_rp": ("Biaya bersih per ton NaCl", "Rp/t"),
    "biaya_per_t_rp": ("Biaya per ton NaCl", "Rp/t"),
    "energi_kwh_per_t": ("Energi spesifik", "kWh/t NaCl"),
    "capex_rp": ("CAPEX", "Rp"),
    "debit_air_laut_m3_jam": ("Kebutuhan air laut", "m³/jam"),
    "air_tawar_m3_hari": ("Air tawar", "m³/hari"),
    "co2_t_thn": ("Emisi CO₂", "t/tahun"),
    "payback_thn": ("Payback sederhana", "tahun"),
    "jumlah_train": ("Jumlah train", "train"),
    "energi_panas_kwh_per_t": ("Energi termal", "kWh_th/t NaCl"),
    "kemurnian_persen": ("Kemurnian NaCl", "%"),
}

LABEL_PARAM = {
    "target_brine_mvc": ("Target salinitas brine MVC", "fraksi"),
    "yield_nacl": ("Yield NaCl kristalisasi", "fraksi"),
    "energi_kristal_kwh_t": ("Energi kristalisasi", "kWh/t"),
    "capex_kristal_usd_per_t_thn": ("CAPEX kristalisator", "USD per t/thn"),
    "fraksi_bittern": ("TDS bittern", "fraksi"),
    "cairan_terbawa": ("Cairan induk terbawa", "fraksi"),
    "evaporasi_bersih_m_thn": ("Evaporasi bersih tambak", "m/tahun"),
    "efisiensi_tambak": ("Efisiensi tambak", "fraksi"),
    "capex_tambak_usd_m2": ("Biaya tambak", "USD/m²"),
    "energi_tambak_kwh_m3": ("Energi pompa tambak", "kWh/m³"),
}
LABEL_EKONOMI = {
    "kurs_rp_per_usd": ("Kurs", "Rp/USD"),
    "tarif_listrik_rp_kwh": ("Tarif listrik", "Rp/kWh"),
    "harga_garam_rp_t": ("Harga garam", "Rp/t"),
    "harga_air_rp_m3": ("Harga air tawar", "Rp/m³"),
    "faktor_emisi_kg_kwh": ("Faktor emisi", "kg CO₂/kWh"),
    "suku_bunga": ("Suku bunga", "fraksi"),
    "umur_tahun": ("Umur plant", "tahun"),
    "jam_operasi": ("Jam operasi", "jam/tahun"),
    "faktor_emisi_panas_kg_kwh": ("Faktor emisi panas", "kg CO₂/kWh termal"),
}


def ringkasan_ke_metrik(p: RingkasanPlant) -> dict[str, float]:
    d = asdict(p)
    d["air_tawar_m3_hari"] = p.air_tawar_m3_thn / 365
    return {k: (math.nan if d.get(k) is None else float(d[k])) for k in METRIK}


# ------------------------------------------------------------- skenario
def daftar_kombinasi(pilihan: dict[str, list[str]]) -> list[dict[str, str]]:
    kunci = [k for k, _ in rn.TAHAP]
    daftar = [pilihan.get(k) or [rn.model_untuk_tahap(k)[0].id] for k in kunci]
    return [dict(zip(kunci, kombinasi)) for kombinasi in itertools.product(*daftar)]


def label_skenario(model: dict[str, str]) -> str:
    return " → ".join(SINGKAT.get(model[k], model[k]) for k, _ in rn.TAHAP if not model[k].startswith("LEWATI"))


# ---------------------------------------------------------- pelari hangat
class PelariHangat:
    """Pelari tahap untuk jalankan_rantai yang menyimpan model (warm start) dan hasil."""

    def __init__(self):
        self.fsi: dict[str, object] = {}
        self.opsi: dict[str, str] = {}
        self.cache: dict[tuple, rn.HasilTahap] = {}
        self.jumlah_hangat = 0
        self.jumlah_dingin = 0

    def __call__(self, mid, umpan, inp, opsi, param) -> rn.HasilTahap:
        inp_j = json.dumps(inp or {}, sort_keys=True, default=float)
        opsi_j = json.dumps(opsi or {}, sort_keys=True, default=str)
        kunci = (mid, umpan, inp_j, opsi_j, param)
        if kunci in self.cache:
            return self.cache[kunci]
        if mid in self.fsi and self.opsi.get(mid) == opsi_j:
            h = rn.jalankan_tahap_hangat(self.fsi[mid], mid, umpan, inp, param)
            self.jumlah_hangat += 1
            if not h.sukses:
                h = self._dingin(mid, umpan, inp, opsi, param, opsi_j)
        else:
            h = self._dingin(mid, umpan, inp, opsi, param, opsi_j)
        self.cache[kunci] = h
        return h

    def _dingin(self, mid, umpan, inp, opsi, param, opsi_j):
        self.jumlah_dingin += 1
        self.fsi.pop(mid, None)
        h = rn.jalankan_tahap(mid, umpan, inp, opsi, param, wadah_fsi=self.fsi)
        self.opsi[mid] = opsi_j
        return h


# ---------------------------------------------------------------- sumbu
@dataclass(frozen=True)
class Sumbu:
    jenis: str                 # "input" | "param" | "ekonomi" | "target"
    nama: str                  # key export (input) / nama field
    label: str
    satuan: str
    nilai: tuple[float, ...]
    model_id: str | None = None

    @property
    def butuh_wattertap(self) -> bool:
        return self.jenis in ("input", "param")


def rentang(awal: float, akhir: float, n: int) -> tuple[float, ...]:
    if n <= 1:
        return (float(awal),)
    return tuple(awal + (akhir - awal) * i / (n - 1) for i in range(n))


def titik_ular(n1: int, n2: int) -> list[tuple[int, int]]:
    """Urutan serpentine agar titik berurutan selalu bertetangga."""
    hasil = []
    for i in range(n1):
        kolom = range(n2) if i % 2 == 0 else range(n2 - 1, -1, -1)
        hasil += [(i, j) for j in kolom]
    return hasil


def _terapkan_sumbu(konfig: rn.KonfigurasiRantai, ek: ParameterEkonomi, target: float,
                    sumbu: Sumbu, v: float):
    if sumbu.jenis == "input":
        konfig = copy.deepcopy(konfig)
        lama = konfig.input_pengguna.setdefault(sumbu.model_id, {}).get(sumbu.nama, {})
        konfig.input_pengguna[sumbu.model_id][sumbu.nama] = {**lama, "value": v, "fixed": True}
    elif sumbu.jenis == "param":
        konfig = replace(konfig, param=replace(konfig.param, **{sumbu.nama: v}))
    elif sumbu.jenis == "ekonomi":
        tipe = int if sumbu.nama == "umur_tahun" else float
        ek = replace(ek, **{sumbu.nama: tipe(round(v) if tipe is int else v)})
    elif sumbu.jenis == "target":
        target = v
    return konfig, ek, target


def _kunci_proses(k: rn.KonfigurasiRantai) -> str:
    return json.dumps({"inp": k.input_pengguna, "param": asdict(k.param), "model": k.model}, sort_keys=True, default=float)


def sweep_rantai(konfig: rn.KonfigurasiRantai, ek: ParameterEkonomi, target: float, sumbu1: Sumbu,
                 sumbu2: Sumbu | None = None, pelari: PelariHangat | None = None,
                 kemajuan: Callable[[str, float], None] | None = None,
                 hasil_dasar: rn.HasilRantai | None = None) -> list[dict]:
    """Sweep 1D/2D pada rantai. Mengembalikan baris {x, y, sukses, pesan, <metrik>...}.

    `hasil_dasar` (hasil rantai untuk `konfig`) dipakai ulang untuk titik yang proses
    WaterTAP-nya tidak berubah — sweep parameter ekonomi menjadi instan.
    """
    pelari = pelari or PelariHangat()
    n2 = len(sumbu2.nilai) if sumbu2 else 1
    urutan = titik_ular(len(sumbu1.nilai), n2)
    baris, t0 = [], time.perf_counter()
    cache_rantai: dict[str, rn.HasilRantai] = {}
    if hasil_dasar is not None and hasil_dasar.sukses:
        cache_rantai[_kunci_proses(konfig)] = hasil_dasar
    for n, (i, j) in enumerate(urutan):
        k, e, tg = _terapkan_sumbu(konfig, ek, target, sumbu1, sumbu1.nilai[i])
        if sumbu2:
            k, e, tg = _terapkan_sumbu(k, e, tg, sumbu2, sumbu2.nilai[j])
        if kemajuan:
            kemajuan(f"Titik {n + 1}/{len(urutan)}", n / len(urutan))
        kunci_proses = _kunci_proses(k)
        r = cache_rantai.get(kunci_proses)
        if r is None:
            r = rn.jalankan_rantai(k, jalankan=pelari)
            cache_rantai[kunci_proses] = r
        b = {"i": i, "j": j, "x": sumbu1.nilai[i], "y": sumbu2.nilai[j] if sumbu2 else None,
             "sukses": r.sukses, "pesan": r.pesan}
        if r.sukses:
            try:
                b.update(ringkasan_ke_metrik(hitung_plant(r, tg, k.debit_basis_m3_jam, e)))
                b.update({f"SEC {h.nama_model}": h.sec_kwh_m3 for h in r.tahap if h.sec_kwh_m3 is not None})
            except ValueError as exc:
                b.update(sukses=False, pesan=str(exc))
        baris.append(b)
    if kemajuan:
        kemajuan(f"Selesai dalam {time.perf_counter() - t0:.0f} detik", 1.0)
    return sorted(baris, key=lambda r: (r["i"], r["j"]))


# ---------------------------------------------------------------- tornado
def tornado(konfig: rn.KonfigurasiRantai, ek: ParameterEkonomi, target: float, sumbu_daftar: list[Sumbu],
            metrik: str = "biaya_bersih_per_t_rp", hasil_dasar: rn.HasilRantai | None = None,
            pelari: PelariHangat | None = None,
            kemajuan: Callable[[str, float], None] | None = None) -> tuple[float, list[dict]]:
    """Setiap sumbu berisi tepat 2 nilai (rendah, tinggi). Kembalikan (nilai dasar, baris)."""
    pelari = pelari or PelariHangat()
    if hasil_dasar is None:
        hasil_dasar = rn.jalankan_rantai(konfig, jalankan=pelari)
    if not hasil_dasar.sukses:
        raise RuntimeError(hasil_dasar.pesan)
    dasar = ringkasan_ke_metrik(hitung_plant(hasil_dasar, target, konfig.debit_basis_m3_jam, ek))[metrik]
    baris = []
    for n, s in enumerate(sumbu_daftar):
        if kemajuan:
            kemajuan(f"{s.label}", n / max(1, len(sumbu_daftar)))
        hasil_ujung = []
        for v in s.nilai:
            k, e, tg = _terapkan_sumbu(konfig, ek, target, s, v)
            r = rn.jalankan_rantai(k, jalankan=pelari) if s.butuh_wattertap else hasil_dasar
            nilai = math.nan
            if r.sukses:
                try:
                    nilai = ringkasan_ke_metrik(hitung_plant(r, tg, k.debit_basis_m3_jam, e))[metrik]
                except ValueError:
                    pass
            hasil_ujung.append(nilai)
        baris.append({"Parameter": s.label, "Satuan": s.satuan, "Nilai rendah": s.nilai[0],
                      "Nilai tinggi": s.nilai[1], "Hasil rendah": hasil_ujung[0], "Hasil tinggi": hasil_ujung[1],
                      "Rentang": abs(hasil_ujung[1] - hasil_ujung[0])})
    if kemajuan:
        kemajuan("Selesai", 1.0)
    baris.sort(key=lambda b: -b["Rentang"] if not math.isnan(b["Rentang"]) else 0)
    return dasar, baris


def sumbu_ekonomi_tornado(ek: ParameterEkonomi, persen: float) -> list[Sumbu]:
    hasil = []
    for f in fields(ParameterEkonomi):
        if f.name.startswith("faktor_emisi"):
            continue
        v = getattr(ek, f.name)
        label, satuan = LABEL_EKONOMI[f.name]
        hasil.append(Sumbu("ekonomi", f.name, label, satuan, (v * (1 - persen), v * (1 + persen))))
    return hasil


# ------------------------------------------------------ sweep model tunggal
def sweep_model_tunggal(fsi, sumbu1: tuple[str, tuple[float, ...]], sumbu2: tuple[str, tuple[float, ...]] | None = None,
                        kemajuan: Callable[[str, float], None] | None = None) -> list[dict]:
    """Sweep input (key export, satuan tampilan) pada FlowsheetInterface yang sudah dibangun."""
    from idaes.core.util.model_serializer import from_json, to_json

    m = fsi.fs_exp.m
    ex = fsi.fs_exp.exports
    snap_awal = to_json(m, return_dict=True)
    snap_baik = snap_awal
    k1, nilai1 = sumbu1
    k2, nilai2 = sumbu2 if sumbu2 else (None, (None,))
    urutan = titik_ular(len(nilai1), len(nilai2))
    baris = []
    for n, (i, j) in enumerate(urutan):
        if kemajuan:
            kemajuan(f"Titik {n + 1}/{len(urutan)}", n / len(urutan))
        pasangan = []
        for key, v in ((k1, nilai1[i]), (k2, nilai2[j])):
            if key is None:
                continue
            e = ex[key]
            if not e.obj.fixed:
                e.obj.fix()
            pasangan.append((e.obj, rn._ke_satuan_model(e, float(v))))
        b = {"i": i, "j": j, "x": nilai1[i], "y": nilai2[j]}
        try:
            with rn._diam():
                ok, _ = rn.geser_ke_target(m, pasangan)
                s = fu.selesaikan(fsi) if ok else None
            sukses = bool(ok and s and s.sukses)
        except Exception:
            sukses = False
        b["sukses"] = sukses
        if sukses:
            snap_baik = to_json(m, return_dict=True)
            b.update({e["name"]: e["value"] for e in fu.daftar_export(fsi) if e["is_output"]})
        else:
            from_json(m, sd=snap_baik)
        baris.append(b)
    from_json(m, sd=snap_awal)          # kembalikan model ke kondisi sebelum sweep
    with rn._diam():
        fu.selesaikan(fsi)
    if kemajuan:
        kemajuan("Selesai", 1.0)
    return sorted(baris, key=lambda r: (r["i"], r["j"]))
