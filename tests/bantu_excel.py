"""Bantuan tes: hitung semua rumus workbook .xlsx tanpa Excel (paket `formulas`)."""
from __future__ import annotations

import io
import tempfile
import warnings
from pathlib import Path


def hitung_workbook(data: bytes) -> tuple[dict[tuple[str, str], object], list[str]]:
    """({(LEMBAR, sel): nilai}, [daftar error]) untuk semua sel berumus."""
    import formulas
    import openpyxl

    warnings.filterwarnings("ignore")
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "uji.xlsx"
        f.write_bytes(data)
        sol = formulas.ExcelModel().loads(str(f)).finish().calculate()
    nilai = {}
    for kunci, v in sol.items():
        if "!" not in kunci or ":" in kunci.split("!")[1]:
            continue
        lembar, sel = kunci.split("]")[1].split("!")
        try:
            x = v.value[0][0]
        except Exception:
            x = v
        nilai[(lembar.strip("'").upper(), sel)] = x
    error = []
    wb = openpyxl.load_workbook(io.BytesIO(data))
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and c.value.startswith("="):
                    x = nilai.get((ws.title.upper(), c.coordinate))
                    if x is None or type(x).__name__ == "XlError" or (isinstance(x, str) and x.startswith("#")):
                        error.append(f"{ws.title}!{c.coordinate}: {x} <- {c.value[:80]}")
    return nilai, error


def nilai_nama(data: bytes, nilai: dict, nama: str):
    """Nilai sel bernama (defined name) dari hasil hitung_workbook."""
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(data))
    ref = wb.defined_names[nama].attr_text            # 'Lembar'!$E$12
    lembar, sel = ref.rsplit("!", 1)
    return nilai[(lembar.strip("'").upper(), sel.replace("$", ""))]
