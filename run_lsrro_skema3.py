"""
run_lsrro_skema3.py
Menjalankan flowsheet LSRRO bawaan WaterTAP untuk tahap LSRRO pada skema 3 (NF -> SWRO -> LSRRO -> MVC)
dan mencetak energi spesifik (SEC) serta LCOW per jumlah tahap.

Masukan tahap ini berasal dari neraca massa screening (screening_garam_v2.py):
  umpan LSRRO = brine SWRO ~66 g/L, ~1.170 m3/jam ; target brine ~170 g/L

Pakai:  python run_lsrro_skema3.py
Fungsi yang dipanggil: lsrro.run_lsrro_case(...) - signature dibaca otomatis dari versi yang terpasang,
jadi argumen yang tidak ada di versi Anda otomatis dilewati.
"""
import csv, importlib, inspect, sys

# ---------------- MASUKAN (ubah sesuai kebutuhan) ----------------
Q_IN_M3_H   = 1170.0        # m3/jam brine SWRO (hasil screening)
C_IN_KG_M3  = 66.0          # kg/m3 (= g/L)
C_BRINE_TGT = 170.0         # kg/m3 target brine LSRRO
STAGES      = [2, 3, 4, 5]  # jumlah tahap yang dicoba
HOURS_YR    = 8000
SALT_T_YR   = 500_000       # t NaCl/tahun (asumsi tpy)
SPEC_BY     = "recovery"    # "recovery" (disarankan) atau "cbrine": satu saja yang dikunci

WATER_RECOVERY = 1.0 - C_IN_KG_M3 / C_BRINE_TGT   # neraca massa, penolakan garam ~penuh

def load_lsrro():
    for name in ("watertap.flowsheets.lsrro.lsrro",            # v1.x
                 "watertap.examples.flowsheets.lsrro.lsrro"):  # v0.x
        try:
            return importlib.import_module(name)
        except ModuleNotFoundError:
            continue
    sys.exit("Modul LSRRO tidak ditemukan. Jalankan probe_watertap.py dan kirim hasilnya ke Claude.")

def getv(m, path):
    """Ambil nilai Pyomo dari path 'fs.costing.LCOW'; None bila tidak ada."""
    try:
        obj = m
        for p in path.split("."):
            obj = getattr(obj, p)
        from pyomo.environ import value
        return float(value(obj))
    except Exception:
        return None

def main():
    lsrro = load_lsrro()
    fn = lsrro.run_lsrro_case
    params = inspect.signature(fn).parameters
    print("run_lsrro_case", inspect.signature(fn), "\n")
    print(f"Umpan: {Q_IN_M3_H:.0f} m3/jam @ {C_IN_KG_M3} g/L | target brine {C_BRINE_TGT} g/L "
          f"(recovery massa ~{WATER_RECOVERY:.2f})\n")

    rows = []
    for n in STAGES:
        kw = dict(number_of_stages=n, Cin=C_IN_KG_M3, Qin=Q_IN_M3_H/3600.0)   # Qin dalam m3/s
        if SPEC_BY == "recovery":
            kw["water_recovery"] = WATER_RECOVERY
        else:
            kw["Cbrine"] = C_BRINE_TGT
        kw = {k: v for k, v in kw.items() if k in params}
        print(f"--- {n} tahap, argumen: {kw}")
        try:
            result = fn(**kw)
            m, res = result if isinstance(result, tuple) else (result, None)
        except Exception as e:
            print(f"    GAGAL: {type(e).__name__}: {e}\n"); rows.append((n, None, None, None, "gagal")); continue

        status = "ok"
        if res is not None:
            try:
                from pyomo.environ import check_optimal_termination
                status = "ok" if check_optimal_termination(res) else "tidak optimal"
            except Exception:
                status = "?"
        sec  = getv(m, "fs.costing.specific_energy_consumption") or getv(m, "fs.costing.SEC")
        lcow = getv(m, "fs.costing.LCOW")
        rows.append((n, sec, lcow, None, status))
        print(f"    status={status}  SEC={sec}  LCOW={lcow}\n")

    # per ton NaCl (SEC WaterTAP = kWh per m3 permeat sistem LSRRO)
    perm_m3_yr = Q_IN_M3_H * WATER_RECOVERY * HOURS_YR
    print(f"{'tahap':>6}{'status':>14}{'SEC kWh/m3':>13}{'LCOW $/m3':>12}{'kWh/ton NaCl':>15}")
    for n, sec, lcow, _, st in rows:
        per_t = f"{sec*perm_m3_yr/SALT_T_YR:,.0f}" if sec else "n/a"
        print(f"{n:>6}{st:>14}{(f'{sec:.2f}' if sec else 'n/a'):>13}{(f'{lcow:.3f}' if lcow else 'n/a'):>12}{per_t:>15}")

    with open("lsrro_skema3_hasil.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["stages", "status", "SEC_kWh_m3", "LCOW_usd_m3"])
        for n, sec, lcow, _, st in rows:
            w.writerow([n, st, sec, lcow])
    print("\nTersimpan: lsrro_skema3_hasil.csv  (kirim isinya + pesan error bila ada)")

if __name__ == "__main__":
    main()
