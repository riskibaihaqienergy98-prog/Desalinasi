"""Buat Excel perhitungan equipment dari preset atau file konfigurasi (.json) aplikasi.

Menjalankan rantai WaterTAP (±3–5 menit) lalu menyusun workbook dengan rumus hidup.

Contoh:
    python tools/buat_excel.py
    python tools/buat_excel.py --konfigurasi Desalination_Plant_Result_20261128_1200.json --keluaran kasus_baru.xlsx

File .json didapat dari tombol "Unduh konfigurasi (JSON)" atau "Unduh file input (.json)" di halaman Rantai Proses.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--konfigurasi", help="file .json skenario dari aplikasi (default: preset bawaan)")
    ap.add_argument("--preset", default=None, help="nama preset bila --konfigurasi tidak diberikan (default: preset bawaan)")
    ap.add_argument("--keluaran", help="nama file .xlsx (default: Perhitungan_Equipment_<target>kt.xlsx)")
    a = ap.parse_args()

    from core import rantai as rn
    from core.excel_perhitungan import alasan_tidak_didukung, buat_excel
    from core.preset import PRESET_DEFAULT, dari_json, muat_preset
    from core.solver import pastikan_solver
    from core.sweep import label_skenario

    if not pastikan_solver().tersedia:
        print("Solver IPOPT tidak tersedia. Jalankan: idaes get-extensions")
        return 1
    sk = dari_json(Path(a.konfigurasi).read_text(encoding="utf-8")) if a.konfigurasi else muat_preset(a.preset or PRESET_DEFAULT)
    print(f"Skenario: {sk.nama} — target {sk.target_nacl_t_thn:,.0f} t/tahun")
    r = rn.jalankan_rantai(sk.konfig, lambda t, f: print(f"{f:4.0%}  {t}", flush=True))
    if not r.sukses:
        print("Rantai gagal:", r.pesan)
        return 1
    alasan = alasan_tidak_didukung(r)
    if alasan:
        print(alasan)
        return 1
    keluaran = Path(a.keluaran or f"Perhitungan_Equipment_{sk.target_nacl_t_thn / 1000:.0f}kt.xlsx")
    keluaran.write_bytes(buat_excel(r, sk, label_skenario(sk.konfig.model)))
    print("Tersimpan:", keluaran.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
