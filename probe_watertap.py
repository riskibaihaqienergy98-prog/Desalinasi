"""
probe_watertap.py (v2) - jalankan sekali:  python probe_watertap.py
Hanya MEMBACA struktur paket (tidak menjalankan simulasi). Hasil tersimpan di probe_output.txt.
Mendukung path baru (watertap.flowsheets, v1.x) dan lama (watertap.examples.flowsheets, v0.x).
"""
import importlib, inspect, pkgutil, sys, io
from importlib import metadata

buf = io.StringIO()
def out(*a):
    s = " ".join(str(x) for x in a)
    print(s); buf.write(s + "\n")

out("Python:", sys.version.split()[0])
for pkg in ("watertap", "idaes-pse", "pyomo"):
    try:
        out(f"{pkg}:", metadata.version(pkg))
    except Exception as e:
        out(f"{pkg}: tidak ditemukan ({type(e).__name__})")

BASES = ("watertap.flowsheets", "watertap.examples.flowsheets")
TARGETS = (
    "lsrro.lsrro",
    "mvc.mvc_single_stage",
    "RO_with_energy_recovery.RO_with_energy_recovery",
    "nf_dspmde.nf",
    "oaro.oaro_multi",
    "seawater_RO_desalination.seawater_RO_desalination",
    "generic_desalination_train.generic_desalination_train",
)

def try_import(sub):
    for b in BASES:
        name = f"{b}.{sub}"
        try:
            return name, importlib.import_module(name)
        except ModuleNotFoundError:
            continue
        except Exception as e:
            return name, e
    return None, None

for base in BASES:
    try:
        mod = importlib.import_module(base)
        out(f"\n== subpaket di {base} ==")
        for m in pkgutil.iter_modules(mod.__path__):
            out("  ", m.name)
    except Exception as e:
        out(f"\n[{base}] tidak tersedia ({type(e).__name__})")

for sub in TARGETS:
    name, m = try_import(sub)
    if name is None:
        out(f"\n[-] {sub}: tidak ditemukan di kedua path"); continue
    if isinstance(m, Exception):
        out(f"\n[X] {name}: {type(m).__name__}: {m}"); continue
    out(f"\n== fungsi di {name} ==")
    for n, f in inspect.getmembers(m, inspect.isfunction):
        if f.__module__ == name and not n.startswith("_"):
            try:
                out(f"  {n}{inspect.signature(f)}")
            except Exception:
                out(f"  {n}(?)")

with open("probe_output.txt", "w", encoding="utf-8") as f:
    f.write(buf.getvalue())
out("\nSelesai. Kirim isi probe_output.txt ke Claude.")
