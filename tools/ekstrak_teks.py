"""Kumpulkan semua teks Inggris unik dari katalog flowsheet untuk diterjemahkan.

Pakai:  python tools/ekstrak_teks.py          -> cetak ringkasan & teks yang belum diterjemahkan
        python tools/ekstrak_teks.py --semua  -> cetak semua teks unik
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AKAR))

from core.terjemahan import _pola, kamus  # noqa: E402


def normal(x: str) -> str:
    return re.sub(r"\s+", " ", x).strip()


def kumpulkan() -> Counter:
    c: Counter = Counter()
    for f in sorted((AKAR / "data" / "katalog").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        for o in d.get("build_options", {}).values():
            for x in (o.get("display_name"), o.get("description"), o.get("category")):
                if isinstance(x, str) and x:
                    c[normal(x)] += 1
            nilai = o.get("display_values") or (o["values_allowed"] if isinstance(o.get("values_allowed"), list) else [])
            for x in nilai:
                if isinstance(x, str):
                    c[normal(x)] += 1
        for e in d.get("exports", []):
            for k in ("name", "description", "display_units", "input_category", "output_category"):
                x = e.get(k)
                if isinstance(x, str) and x.strip():
                    c[normal(x)] += 1
    return c


def main(argv):
    c = kumpulkan()
    ada = kamus()
    belum = [x for x in c if x not in ada and not _pola(x)]
    daftar = list(c) if "--semua" in argv else belum
    for x in sorted(daftar, key=str.lower):
        print(x)
    print(f"# unik={len(c)} terjemahan={len(c) - len(belum)} belum={len(belum)}", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1:])
