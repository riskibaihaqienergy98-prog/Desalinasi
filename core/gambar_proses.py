"""Gambar proses (PFD) dan rangkaian sistem plant — SVG bergaya drawing teknik (tampilan baru tab Flowchart).

Isi
---
* **Gambar proses per tahap (PFD)** — simbol equipment seperti diagram proses standar: pompa (lingkaran di atas
  dudukan), membran (kotak bergaris diagonal), turbin/ERD (trapesium) dengan garis energi putus-putus ke pompa
  tekanan tinggi, pressure exchanger, evaporator, kompresor, kristalisator, bak koagulasi, clarifier, UF, dosing
  kimia. Train A digambar rinci; train B … N ditumpuk vertikal dan disambung header pembagi/pengumpul. Dilengkapi
  nomor aliran, tabel aliran (per train) dan daftar equipment (per train & plant).
* **Rangkaian sistem plant** — semua tahap dalam satu lembar bergaya drawing: garis berwarna (biru proses, biru
  muda air tawar, merah limbah/brine, hijau bahan kimia, oranye uap), tag equipment berakhiran A~T sesuai jumlah
  train, konektor masuk/keluar plant.

Topologi sama dengan flowchart blok (core/flowchart.py): Arc flowsheet WaterTAP yang dipakai menghitung, atau
logika neraca massa untuk model buatan sendiri. Tata letak otomatis: graf berlapis (siklus dipecah DFS, lapis =
jalur terpanjang, urutan barycenter, posisi tegak median berbobot + regresi isotonik) dengan garis ortogonal di
kanal antarkolom; aliran balik (resirkulasi) lewat jalur di bawah gambar, garis energi lewat jalur di atasnya.
"""
from __future__ import annotations

import html
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Callable

from core.flowchart import (ELEMEN_PER_PV, GAYA_ALIRAN, KAPASITAS_PX_M3_JAM, LUAS_ELEMEN_M2, Konteks, _aliran_dari,
                            _aliran_peran, _teks_aliran, _train_tampil, angka, info_unit, jumlah_equipment, jumlah_pv,
                            jumlah_px, konteks_plant, teks_jumlah, topologi_tahap)

FONT = "Arial, Helvetica, sans-serif"


@dataclass(frozen=True)
class Gaya:
    isi: str          # isi simbol utama
    isi2: str         # isi sekunder (bak, rangka)
    garis: str        # garis tepi simbol
    tebal: float
    rinci: bool       # True = PFD per tahap (ukuran, nomor aliran); False = lembar plant ringkas


PFD = Gaya("#9dc3e6", "#deebf7", "#111827", 1.8, True)          # seperti diagram RO standar (biru muda, garis hitam)
GAMBAR = Gaya("#ffffff", "#eef2f7", "#1f2937", 1.3, False)      # seperti drawing (garis, tanpa isi)

# jenis garis -> (warna, pola putus-putus, tebal)
GARIS = {"proses": ("#1d4ed8", None, 2.0), "tawar": ("#0891b2", None, 2.0), "buang": ("#dc2626", None, 2.0),
         "kimia": ("#16a34a", None, 1.4), "uap": ("#ea580c", "7 4", 2.0), "energi": ("#111827", "6 4", 1.5),
         "kristal": ("#92400e", None, 3.0), "abu": ("#64748b", None, 1.2)}
NAMA_GARIS = {"proses": "air proses / larutan garam", "tawar": "air tawar (< 2 g/L)", "buang": "limbah / brine dibuang",
              "kimia": "bahan kimia (dosing)", "uap": "uap / panas", "energi": "energi poros dipulihkan (ERD → pompa)",
              "kristal": "kristal NaCl"}
LEGENDA_PFD = ("**Garis:** biru = air proses/larutan garam · biru muda = air tawar (< 2 g/L) · merah = limbah/brine "
               "dibuang · hijau = bahan kimia · oranye putus-putus = uap/panas · hitam putus-putus = energi poros yang "
               "dipulihkan ERD ke pompa · cokelat tebal = kristal NaCl. **Tag:** P = pompa, RO/NF = membran, PX = pressure "
               "exchanger, HT = turbin/ERD, C = kompresor, E = penukar panas, EV = evaporator, CR = kristalisator, "
               "FL = koagulasi-flokulasi, CL = clarifier, UF = ultrafiltrasi, CF = cartridge filter, DS = dosing; akhiran "
               "A~T = jumlah train identik (A = train 1). Titik bulat pada garis = sambungan; garis bersilang tanpa titik "
               "tidak tersambung. Simbol bertumpuk dengan label ×n = n pressure vessel / unit per train.")
_TAG = {"pompa": "P", "kompresor": "C", "erd": "HT", "px": "PX", "ro": "RO", "nf": "NF", "oaro": "OA", "ed": "ED",
        "md": "MD", "uf": "UF", "cartridge": "CF", "hx": "E", "evaporator": "EV", "kondenser": "E", "pemanas": "E",
        "kristalisator": "CR", "mixer": "MX", "splitter": "SP", "koagulasi": "FL", "clarifier": "CL", "kimia": "DS",
        "tambak": "TB", "lain": "X"}
_TITIK_SAMBUNG = ("mixer", "splitter")


# ======================================================================= utilitas teks & SVG
def lebar_teks(s: str, uk: float, tebal: bool = False) -> float:
    """Perkiraan lebar teks Arial (px)."""
    w = 0.0
    for c in s:
        if c in " .,:;'|!iljtf()[]·":
            w += 0.3
        elif c.isupper() or c in "mwMW%~×":
            w += 0.68
        elif c.isdigit():
            w += 0.56
        else:
            w += 0.53
    return w * uk * (1.07 if tebal else 1.0)


def huruf_ke(i: int) -> str:
    """Huruf train ke-i (1 → A, 26 → Z, 27 → AA)."""
    s = ""
    while i > 0:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def huruf_train(n: int) -> str:
    """Akhiran tag untuk n train identik: '' (1), 'A/B', 'A/B/C', 'A~T' (20)."""
    if n <= 1:
        return ""
    if n <= 3:
        return "/".join(huruf_ke(i) for i in range(1, n + 1))
    return f"A~{huruf_ke(n)}"


def tag_unit(unit: list[dict], posisi: int) -> dict[str, str]:
    """Tag equipment per tahap: awalan jenis + nomor tahap + urut, mis. P-601, RO-601, PX-601."""
    hit: Counter = Counter()
    tag = {}
    for u in unit:
        if u["jenis"] in ("umpan", "keluar"):
            continue
        p = _TAG.get(u["jenis"], "X")
        hit[p] += 1
        tag[u["id"]] = f"{p}-{posisi}{hit[p]:02d}"
    return tag


def _n(v) -> str:
    if isinstance(v, (int, float)):
        r = round(float(v), 1)
        s = f"{(0.0 if r == 0 else r):.1f}"
        return s[:-2] if s.endswith(".0") else s
    return str(v)


def _e(s) -> str:
    return html.escape(str(s), quote=True)


def _bentuk(tag: str, g: Gaya, isi: str | None = None, dash: str | None = None, tebal: float | None = None, **atr) -> str:
    a = " ".join(f'{k.replace("_", "-")}="{_n(v)}"' for k, v in atr.items())
    ds = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<{tag} {a} fill="{g.isi if isi is None else isi}" stroke="{g.garis}" '
            f'stroke-width="{_n(g.tebal if tebal is None else tebal)}"{ds}/>')


def _ln(x1, y1, x2, y2, warna: str, tebal: float = 1.0, dash: str | None = None) -> str:
    ds = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<line x1="{_n(x1)}" y1="{_n(y1)}" x2="{_n(x2)}" y2="{_n(y2)}" stroke="{warna}" '
            f'stroke-width="{_n(tebal)}"{ds}/>')


def _teks(x, y, s, uk: float = 10.0, anchor: str = "start", tebal: bool = False, warna: str = "#111827",
          miring: bool = False) -> str:
    a = f' text-anchor="{anchor}"' if anchor != "start" else ""
    b = ' font-weight="bold"' if tebal else ""
    i = ' font-style="italic"' if miring else ""
    return f'<text x="{_n(x)}" y="{_n(y)}" font-size="{_n(uk)}"{a}{b}{i} fill="{warna}">{_e(s)}</text>'


def _jalur(titik: list, jenis: str, panah: bool = True, tebal: float | None = None) -> str:
    warna, dash, t = GARIS[jenis]
    d = "M" + " L".join(f"{_n(x)},{_n(y)}" for x, y in titik)
    ds = f' stroke-dasharray="{dash}"' if dash else ""
    mk = f' marker-end="url(#pn-{jenis})"' if panah else ""
    return (f'<path d="{d}" fill="none" stroke="{warna}" stroke-width="{_n(tebal or t)}"{ds}{mk} '
            'stroke-linejoin="round"/>')


def _sambung(x, y, jenis: str) -> str:
    return f'<circle cx="{_n(x)}" cy="{_n(y)}" r="3.2" fill="{GARIS[jenis][0]}"/>'


def _defs() -> str:
    m = "".join(f'<marker id="pn-{k}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" '
                f'markerUnits="userSpaceOnUse" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="{w}"/></marker>'
                for k, (w, _, _) in GARIS.items())
    return f"<defs>{m}</defs>"


def _svg(isi: list[str], lebar: float, tinggi: float, judul: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{_n(lebar)}" height="{_n(tinggi)}" '
            f'viewBox="0 0 {_n(lebar)} {_n(tinggi)}" font-family="{FONT}"><title>{_e(judul)}</title>{_defs()}'
            f'<rect x="0" y="0" width="{_n(lebar)}" height="{_n(tinggi)}" fill="#ffffff"/>' + "".join(isi) + "</svg>")


# ======================================================================= simbol equipment
@dataclass(frozen=True)
class Ikon:
    w: float
    h: float
    ay: float                       # tinggi garis proses utama dari sisi atas simbol
    masuk: Callable                 # n -> [(dx, dy)] titik port masuk (sisi kiri), urut atas → bawah
    keluar: Callable                # n -> [(dx, dy)] titik port keluar (sisi kanan)
    gambar: Callable                # Gaya -> SVG lokal (0, 0 = kiri atas)
    energi: tuple | None = None     # titik sambung garis energi (didekati dari atas)
    util_x: tuple = ()              # x sambungan utilitas (dosing, uap) di sisi atas
    util_y: float = 0.0


def _slot(x, n, y0, y1, utama):
    if n <= 1:
        return [(x, utama)] * max(n, 0)
    return [(x, y0 + (y1 - y0) * i / (n - 1)) for i in range(n)]


def _slot_tetap(peta: dict, x, y0, y1, utama):
    return lambda n: list(peta[n]) if n in peta else _slot(x, n, y0, y1, utama)


def _slot_lingkar(cx, cy, r, kanan: bool, y0, y1):
    def f(n):
        ys = [cy] if n == 1 else [y0 + (y1 - y0) * i / (n - 1) for i in range(n)]
        return [(cx + (1 if kanan else -1) * math.sqrt(max(r * r - (y - cy) ** 2, 0.0)), y) for y in ys]
    return f


def _muka_air(x, y, g: Gaya) -> str:
    return (f'<path d="M{_n(x - 5)},{_n(y - 6)} H{_n(x + 5)} L{_n(x)},{_n(y)} Z" fill="none" stroke="{g.garis}" '
            'stroke-width="0.9"/>' + _ln(x - 7, y + 2, x + 7, y + 2, g.garis, 0.9) + _ln(x - 4, y + 4.5, x + 4, y + 4.5,
                                                                                           g.garis, 0.9))


def _motor(x, y, huruf: str, g: Gaya) -> str:
    return _bentuk("circle", g, isi="#ffffff", tebal=1.1, cx=x, cy=y, r=5.5) + _teks(x, y + 2.7, huruf, 7.5, "middle",
                                                                                      True, g.garis)


def _g_pompa(g):
    return (_bentuk("polygon", g, points="12,31 32,31 39,44 5,44") + _bentuk("rect", g, x=22, y=2, width=24, height=7)
            + _bentuk("circle", g, cx=22, cy=19, r=17))


def _g_kompresor(g):
    return _bentuk("polygon", g, points="3,3 53,13 53,31 3,41") + _ln(28, 8, 28, 36, g.garis, 0.8, "2 2")


def _g_erd(g):
    return _bentuk("polygon", g, points="3,13 53,3 53,41 3,31") + _ln(28, 8, 28, 36, g.garis, 0.8, "2 2")


def _g_px(g):
    s = _bentuk("rect", g, x=3, y=5, width=58, height=32, rx=6)
    s += _bentuk("rect", g, isi=g.isi2, tebal=1.0, x=16, y=11, width=32, height=20, rx=3)
    s += "".join(_ln(x, 11, x, 31, g.garis, 0.9) for x in (22, 28, 34, 40))
    return s


def _g_membran(teks: str | None = None):
    def f(g):
        s = _bentuk("rect", g, x=2, y=2, width=76, height=46)
        s += _ln(2, 2, 78, 48, g.garis, g.tebal * 0.8, "6 4")
        if teks:
            s += _teks(74, 13, teks, 8.5, "end", True, g.garis)
        return s
    return f


def _g_ed(g):
    s = _bentuk("rect", g, x=2, y=2, width=72, height=46)
    for k, x in enumerate(range(14, 64, 8)):
        s += _ln(x, 6, x, 44, g.garis, 1.0, "3 2" if k % 2 else None)
    return s + _teks(8, 15, "+", 10, "middle", True, "#dc2626") + _teks(68, 15, "−", 10, "middle", True, "#1d4ed8")


def _g_md(g):
    s = _bentuk("rect", g, isi="#fecaca" if g.rinci else g.isi, x=2, y=2, width=36, height=46)
    s += _bentuk("rect", g, x=38, y=2, width=36, height=46)
    return s + _ln(38, 2, 38, 48, g.garis, 1.4, "4 3")


def _g_uf(g):
    s = _bentuk("rect", g, isi=g.isi2, dash="4 3", tebal=1.0, x=2, y=4, width=66, height=48, rx=3)
    for x in (10, 24, 38, 52):
        s += _bentuk("rect", g, x=x, y=9, width=9, height=38, rx=4.5)
    return s


def _g_cartridge(g):
    return _bentuk("rect", g, x=6, y=3, width=24, height=52, rx=10) + _ln(18, 11, 18, 47, g.garis, 1.0, "3 2")


def _g_hx(g):
    return (_bentuk("circle", g, cx=25, cy=25, r=22) + f'<polyline points="3,25 13,25 18,13 25,37 32,13 37,25 47,25" '
            f'fill="none" stroke="{g.garis}" stroke-width="{_n(g.tebal)}"/>')


def _g_pemanas(g):
    return _g_hx(g) + _bentuk("rect", g, isi="#fed7aa", tebal=0.8, x=19, y=0, width=12, height=5)


def _g_kondenser(g):
    return (_bentuk("rect", g, x=2, y=3, width=64, height=32, rx=16)
            + f'<polyline points="10,19 18,19 23,10 31,28 39,10 47,28 52,19 58,19" fill="none" stroke="{g.garis}" '
              'stroke-width="1.2"/>')


def _g_evaporator(g):
    s = _bentuk("rect", g, x=8, y=4, width=40, height=82, rx=20)
    s += _ln(12, 26, 44, 26, g.garis, 1.0, "3 2")
    s += "".join(_ln(14, y, 42, y, g.garis, 1.0) for y in (50, 55, 60, 65))
    return s


def _g_kristalisator(g):
    s = _bentuk("path", g, d="M8,14 H58 V60 L38,84 H28 L8,60 Z")
    s += _ln(33, 11, 33, 56, g.garis, 1.4) + _ln(25, 56, 41, 56, g.garis, 1.8)
    s += _bentuk("rect", g, isi=g.isi2, tebal=1.1, x=27, y=2, width=12, height=9)
    s += f'<path d="M33,84 V92 H64" fill="none" stroke="{g.garis}" stroke-width="{_n(g.tebal)}"/>'
    return s


def _g_titik(g):
    return _bentuk("circle", g, isi="#ffffff", tebal=1.4, cx=7, cy=7, r=5.5)


def _g_koagulasi(g):
    s = _bentuk("path", g, isi=g.isi2, d="M2,16 V62 H102 V16")
    s += _ln(38, 16, 38, 52, g.garis, g.tebal) + _ln(4, 22, 100, 22, "#60a5fa", 0.8, "4 3") + _muka_air(13, 21, g)
    for x, lebar in ((20, 7), (58, 9), (84, 9)):
        s += _ln(x, 12.5, x, 50, g.garis, 1.1) + _ln(x - lebar, 50, x + lebar, 50, g.garis, 2.0) + _motor(x, 7, "M", g)
    return s


def _g_clarifier(g):
    s = _bentuk("path", g, isi=g.isi2, d="M4,10 V42 L44,64 H56 L96,42 V10")
    s += _ln(6, 16, 94, 16, "#60a5fa", 0.8, "4 3") + _muka_air(16, 15, g)
    s += "".join(_ln(34 + 10 * k, 22, 46 + 10 * k, 40, g.garis, 0.9) for k in range(4))
    s += f'<path d="M50,64 V70 H98" fill="none" stroke="{g.garis}" stroke-width="{_n(g.tebal)}"/>'
    return s


def _g_kimia(g):
    hijau = GARIS["kimia"][0]
    s = _bentuk("rect", g, x=16, y=14, width=32, height=32, rx=2) + _muka_air(24, 22, g)
    s += _ln(32, 12.5, 32, 40, g.garis, 1.1) + _ln(26, 40, 38, 40, g.garis, 1.6) + _motor(32, 7, "A", g)
    s += _ln(32, 46, 32, 53, hijau, 1.4) + _bentuk("circle", g, cx=32, cy=58, r=5) + _ln(32, 63, 32, 71, hijau, 1.4)
    s += _ln(2, 74, 62, 74, GARIS["proses"][0], 2.0) + f'<circle cx="32" cy="74" r="3" fill="{hijau}"/>'
    return s


def _g_tambak(g):
    s = '<circle cx="106" cy="12" r="6" fill="#fde047" stroke="#ca8a04" stroke-width="1"/>'
    s += "".join(_ln(106 + 8 * math.cos(a), 12 + 8 * math.sin(a), 106 + 11 * math.cos(a), 12 + 11 * math.sin(a),
                     "#ca8a04", 1.0) for a in (k * math.pi / 4 for k in range(8)))
    s += _bentuk("path", g, d="M4,22 H116 L104,56 H16 Z")
    s += (f'<path d="M22,32 q6,-4 12,0 t12,0 t12,0 t12,0 t12,0 t12,0" fill="none" stroke="{g.garis}" '
          'stroke-width="0.8"/>')
    oranye = GARIS["uap"][0]
    for x in (34, 56, 78):
        s += _ln(x, 20, x, 6, oranye, 1.2, "3 2") + (f'<path d="M{x - 3},9 L{x},5 L{x + 3},9" fill="none" '
                                                    f'stroke="{oranye}" stroke-width="1.2"/>')
    s += "".join(f'<rect x="{x}" y="{y}" width="5" height="4" fill="#ffffff" stroke="{g.garis}" stroke-width="0.7"/>'
                 for x, y in ((40, 48), (52, 50), (64, 48), (76, 50)))
    return s


def _g_lain(g):
    return _bentuk("rect", g, x=2, y=2, width=66, height=40, rx=4)


_RO_MASUK, _RO_KELUAR = (lambda n: _slot(2, n, 13, 37, 25)), (lambda n: _slot(78, n, 12, 40, 25))
IKON: dict[str, Ikon] = {
    "pompa": Ikon(48, 46, 19, lambda n: [(5, 19)] * n, lambda n: [(46, 5.5)] * n, _g_pompa, energi=(10, 7)),
    "kompresor": Ikon(56, 44, 22, lambda n: _slot(3, n, 12, 32, 22), lambda n: _slot(53, n, 16, 28, 22), _g_kompresor),
    "erd": Ikon(56, 44, 22, lambda n: _slot(3, n, 16, 28, 22), lambda n: _slot(53, n, 10, 34, 22), _g_erd,
                energi=(28, 8)),
    "px": Ikon(64, 42, 21, lambda n: _slot(3, n, 13, 29, 21), lambda n: _slot(61, n, 13, 29, 21), _g_px),
    "ro": Ikon(80, 50, 25, _RO_MASUK, _RO_KELUAR, _g_membran()),
    "nf": Ikon(80, 50, 25, _RO_MASUK, _RO_KELUAR, _g_membran("NF")),
    "oaro": Ikon(80, 50, 25, _RO_MASUK, _RO_KELUAR, _g_membran("OARO")),
    "ed": Ikon(76, 50, 25, lambda n: _slot(2, n, 15, 35, 25), lambda n: _slot(74, n, 15, 35, 25), _g_ed),
    "md": Ikon(76, 50, 25, lambda n: _slot(2, n, 15, 35, 25), lambda n: _slot(74, n, 15, 35, 25), _g_md),
    "uf": Ikon(70, 56, 28, lambda n: _slot(2, n, 20, 40, 28), lambda n: _slot(68, n, 16, 42, 28), _g_uf),
    "cartridge": Ikon(36, 58, 29, lambda n: _slot(6, n, 18, 40, 29), lambda n: _slot(30, n, 16, 46, 29), _g_cartridge),
    "hx": Ikon(50, 50, 25, _slot_lingkar(25, 25, 22, False, 15, 35), _slot_lingkar(25, 25, 22, True, 15, 35), _g_hx),
    "pemanas": Ikon(50, 50, 25, _slot_lingkar(25, 25, 22, False, 15, 35), _slot_lingkar(25, 25, 22, True, 15, 35),
                    _g_pemanas),
    "kondenser": Ikon(68, 38, 19, lambda n: _slot(3, n, 12, 26, 19), lambda n: _slot(65, n, 12, 26, 19), _g_kondenser),
    "evaporator": Ikon(56, 90, 60, _slot_tetap({2: [(8, 44), (8, 64)]}, 8, 40, 70, 60),
                       _slot_tetap({2: [(45.9, 15), (46.3, 74)], 3: [(45.9, 15), (48, 45), (46.3, 74)]}, 48, 30, 64, 60),
                       _g_evaporator),
    "kristalisator": Ikon(66, 96, 34, lambda n: _slot(8, n, 26, 46, 34),
                          _slot_tetap({2: [(58, 22), (58, 48)], 3: [(58, 22), (58, 48), (64, 92)]}, 58, 22, 56, 34),
                          _g_kristalisator, util_x=(48,), util_y=14),
    "mixer": Ikon(14, 14, 7, lambda n: [(1.5, 7)] * n, lambda n: [(12.5, 7)] * n, _g_titik),
    "splitter": Ikon(14, 14, 7, lambda n: [(1.5, 7)] * n, lambda n: [(12.5, 7)] * n, _g_titik),
    "koagulasi": Ikon(104, 64, 34, lambda n: _slot(2, n, 28, 50, 34), lambda n: _slot(102, n, 28, 50, 34),
                      _g_koagulasi, util_x=(9, 96), util_y=16),
    "clarifier": Ikon(100, 74, 22, lambda n: _slot(4, n, 18, 34, 22),
                      _slot_tetap({2: [(96, 22), (98, 70)]}, 96, 22, 40, 22), _g_clarifier),
    "kimia": Ikon(64, 80, 74, lambda n: [(2, 74)] * n, lambda n: _slot(62, n, 70, 78, 74), _g_kimia),
    "tambak": Ikon(120, 60, 28, lambda n: _slot(6, n, 26, 40, 28),
                   _slot_tetap({1: [(110, 40)], 2: [(116, 22), (110, 40)], 3: [(116, 22), (110, 40), (104, 56)]},
                               110, 24, 50, 40), _g_tambak),
    "lain": Ikon(70, 44, 22, lambda n: _slot(2, n, 12, 32, 22), lambda n: _slot(68, n, 12, 32, 22), _g_lain),
}

_PORT_ATAS = ("permeate", "treated", "product", "produk", "diluate", "distillate", "kondensat", "cold_ch_outlet")
_PORT_BAWAH = ("retentate", "brine", "byproduct", "reject", "concentrate", "purge", "disp", "waste", "bittern",
               "hot_ch_outlet", "recycle", "to_conc", "makeup")


def _kelas_port(nama: str, a: dict | None) -> int:
    """Urutan port keluar dari atas: uap, produk/permeat, umum, konsentrat/brine, padatan."""
    n = (nama or "").lower()
    if (a and a.get("fase") == "uap") or "vapor" in n or "uap" in n or "penguapan" in n:
        return 0
    if (a and a.get("fase") == "padat") or "solid" in n or "kristal" in n:
        return 4
    if any(k in n for k in _PORT_BAWAH):
        return 3
    if any(k in n for k in _PORT_ATAS):
        return 1
    return 2


# ======================================================================= tata letak graf
@dataclass
class _Simpul:
    id: str
    jenis: str
    ikon: Ikon | None = None
    u: dict | None = None
    teks: list = field(default_factory=list)      # (teks, ukuran, tebal, warna) di bawah simbol
    util: list = field(default_factory=list)      # (jenis, nama, keterangan) di atas simbol
    tumpuk: int = 1                               # jumlah PV / unit per train (digambar bertumpuk)
    lapis: int = 0
    x: float = 0.0
    y: float = 0.0                                # garis proses utama simbol
    atas: float = 10.0
    bawah: float = 10.0
    lebar: float = 10.0
    port_m: dict = field(default_factory=dict)    # k garis -> (dx, dy) lokal simbol
    port_k: dict = field(default_factory=dict)

    def port(self, k: int, keluar: bool) -> tuple[float, float]:
        if self.ikon is None:
            return self.x, self.y
        dx, dy = (self.port_k if keluar else self.port_m)[k]
        return self.x - self.ikon.w / 2 + dx, self.y - self.ikon.ay + dy

    def off(self, k: int, keluar: bool) -> float:
        if self.ikon is None:
            return 0.0
        return (self.port_k if keluar else self.port_m)[k][1] - self.ikon.ay

    def kotak(self) -> tuple[float, float, float, float]:
        return self.x - self.lebar / 2, self.y - self.atas, self.x + self.lebar / 2, self.y + self.bawah


@dataclass
class _Garis:
    k: int
    dari: str
    ke: str
    port_dari: str
    aliran: dict | None
    jenis: str = "proses"
    balik: bool = False
    utama: bool = False
    rantai: list = field(default_factory=list)
    titik: list = field(default_factory=list)
    nomor: int = 0


@dataclass
class Tata:
    simpul: dict
    garis: list
    energi: list
    x0: float = 0.0
    y0: float = 0.0
    x1: float = 0.0
    y1: float = 0.0


JARAK_V = 26.0                       # jarak tegak antarkotak simpul dalam satu kolom
KANAL_MIN, KANAL_JALUR = 52.0, 10.0  # lebar kanal antarkolom minimum & jarak antarjalur garis tegak
JALUR_BAWAH = 12.0                   # jarak antarjalur aliran balik di bawah gambar
UTIL_W, UTIL_H = 92.0, 78.0


def _median(c: list[tuple[float, float]]) -> float:
    c = sorted(c)
    tot = sum(w for _, w in c)
    acc = 0.0
    for i, (v, w) in enumerate(c):
        acc += w
        if abs(acc - tot / 2) < 1e-9 and i + 1 < len(c):
            return (v + c[i + 1][0]) / 2
        if acc > tot / 2:
            return v
    return c[-1][0]


def _isotonik(ingin: list[float], jarak: list[float]) -> list[float]:
    """Posisi berurutan sedekat mungkin dengan `ingin` dengan p[i+1] − p[i] ≥ jarak[i] (pool adjacent violators)."""
    off = [0.0]
    for d in jarak:
        off.append(off[-1] + d)
    blok: list[list[float]] = []
    for v, o in zip(ingin, off):
        blok.append([v - o, 1.0])
        while len(blok) > 1 and blok[-2][0] / blok[-2][1] > blok[-1][0] / blok[-1][1]:
            s, n = blok.pop()
            blok[-1][0] += s
            blok[-1][1] += n
    q: list[float] = []
    for s, n in blok:
        q += [s / n] * int(n)
    return [a + o for a, o in zip(q, off)]


def _rapikan(titik: list) -> list:
    out: list = []
    for p in titik:
        if out and abs(out[-1][0] - p[0]) < 0.05 and abs(out[-1][1] - p[1]) < 0.05:
            continue
        out.append(p)
    i = 1
    while i < len(out) - 1:
        (ax, ay), (bx, by), (cx, cy) = out[i - 1], out[i], out[i + 1]
        if (abs(ax - bx) < 0.05 and abs(bx - cx) < 0.05) or (abs(ay - by) < 0.05 and abs(by - cy) < 0.05):
            out.pop(i)
        else:
            i += 1
    return out


def _titik_energi(s: _Simpul) -> tuple[float, float]:
    dx, dy = s.ikon.energi or (s.ikon.w / 2, 3.0)
    return s.x - s.ikon.w / 2 + dx, s.y - s.ikon.ay + dy


def tata_letak(simpul: dict[str, _Simpul], garis: list[_Garis], energi: list[tuple] = ()) -> Tata:
    """Tata letak berlapis kiri → kanan dengan garis ortogonal (lihat docstring modul)."""
    ids = list(simpul)
    out_e: dict[str, list] = defaultdict(list)
    in_e: dict[str, list] = defaultdict(list)
    for g in garis:
        out_e[g.dari].append(g)
        in_e[g.ke].append(g)

    # 1) siklus: panah yang kembali ke simpul lebih dekat ke umpan (jarak BFS) = aliran balik (brine ke PX,
    #    resirkulasi, sisi panas HX); sisa siklus dipecah DFS (cabang berdebit terbesar dulu)
    jarak = {i: 0 for i in ids if simpul[i].jenis == "umpan"}
    antre = list(jarak)
    while antre:
        i = antre.pop(0)
        for g in out_e[i]:
            if g.ke not in jarak:
                jarak[g.ke] = jarak[i] + 1
                antre.append(g.ke)
    for g in garis:
        if g.dari == g.ke or (g.dari in jarak and g.ke in jarak and jarak[g.ke] < jarak[g.dari]):
            g.balik = True
    status = dict.fromkeys(ids, 0)
    urut: list[str] = []

    def anak(i):
        return sorted((g for g in out_e[i] if not g.balik), key=lambda g: -((g.aliran or {}).get("t_jam") or 0.0))

    akar = [i for i in ids if simpul[i].jenis == "umpan"] + [i for i in ids if not in_e[i]] + ids
    for a in akar:
        if status[a]:
            continue
        status[a] = 1
        urut.append(a)
        tumpukan = [(a, iter(anak(a)))]
        while tumpukan:
            i, it = tumpukan[-1]
            g = next(it, None)
            if g is None:
                status[i] = 2
                tumpukan.pop()
            elif status[g.ke] == 1:
                g.balik = True
            elif status[g.ke] == 0:
                status[g.ke] = 1
                urut.append(g.ke)
                tumpukan.append((g.ke, iter(anak(g.ke))))
    maju = [g for g in garis if not g.balik]

    # jalur utama (debit terbesar dari umpan) diberi bobot lebih agar lurus
    i = next((x for x in ids if simpul[x].jenis == "umpan"), None)
    lewat: set = set()
    while i is not None and i not in lewat:
        lewat.add(i)
        cab = [g for g in out_e[i] if not g.balik]
        if not cab:
            break
        g = max(cab, key=lambda g: (g.aliran or {}).get("t_jam") or 0.0)
        g.utama = True
        i = g.ke

    # 2) lapis = jalur terpanjang; umpan di kolom 0, semua keluaran di kolom terakhir
    deg = Counter(g.ke for g in maju)
    lapis = {i: 0 if simpul[i].jenis == "umpan" else 1 for i in ids}
    antre = [i for i in urut if deg[i] == 0]
    while antre:
        i = antre.pop(0)
        for g in out_e[i]:
            if g.balik:
                continue
            lapis[g.ke] = max(lapis[g.ke], lapis[i] + 1)
            deg[g.ke] -= 1
            if deg[g.ke] == 0:
                antre.append(g.ke)
    akhir = max([lapis[i] for i in ids if simpul[i].jenis != "keluar"], default=0) + 1
    for i in ids:
        if simpul[i].jenis == "keluar":
            lapis[i] = akhir
    nL = akhir + 1

    # simpul bantu untuk garis yang melompati kolom
    asal_bantu: dict[str, int] = {}
    for g in maju:
        g.rantai = [g.dari]
        for L in range(lapis[g.dari] + 1, lapis[g.ke]):
            d = f"~{g.k}~{L}"
            simpul[d] = _Simpul(d, "bantu", atas=5.0, bawah=5.0, lebar=0.0)
            lapis[d] = L
            asal_bantu[d] = urut.index(g.dari) if g.dari in urut else 0
            g.rantai.append(d)
        g.rantai.append(g.ke)
    for i, s in simpul.items():
        s.lapis = lapis[i]

    # 3) urutan dalam kolom: barycenter, simpan susunan dengan persilangan paling sedikit
    seg = []
    for g in maju:
        w = 4.0 if g.utama else 1.0
        seg += [(a, b, w, g) for a, b in zip(g.rantai, g.rantai[1:])]
    pred: dict[str, list] = defaultdict(list)
    succ: dict[str, list] = defaultdict(list)
    for a, b, w, _ in seg:
        succ[a].append((b, w))
        pred[b].append((a, w))
    no = {i: n for n, i in enumerate(urut)}

    lap: list[list[str]] = [[] for _ in range(nL)]
    for i in sorted(simpul, key=lambda i: no.get(i, asal_bantu.get(i, 0) + 0.5)):
        lap[simpul[i].lapis].append(i)
    pos = {i: n for L in lap for n, i in enumerate(L)}

    def silang() -> int:
        per: dict[int, list] = defaultdict(list)
        for a, b, _, _ in seg:
            per[simpul[a].lapis].append((pos[a], pos[b]))
        c = 0
        for e in per.values():
            for x in range(len(e)):
                for z in range(x + 1, len(e)):
                    if (e[x][0] - e[z][0]) * (e[x][1] - e[z][1]) < 0:
                        c += 1
        return c

    def bary(i, tet):
        t = tet.get(i)
        return sum(pos[j] * w for j, w in t) / sum(w for _, w in t) if t else pos[i]

    terbaik = (silang(), [list(L) for L in lap])
    for it in range(12):
        turun = it % 2 == 0
        for L in (range(1, nL) if turun else range(nL - 2, -1, -1)):
            tet = pred if turun else succ
            lap[L].sort(key=lambda i: (bary(i, tet), pos[i]))
            for n, i in enumerate(lap[L]):
                pos[i] = n
        c = silang()
        if c < terbaik[0]:
            terbaik = (c, [list(L) for L in lap])
    lap = terbaik[1]
    pos = {i: n for L in lap for n, i in enumerate(L)}

    # 4) port: keluaran urut kelas (uap/permeat di atas, brine/padatan di bawah), aliran balik paling bawah
    def atur_port(ky):
        for i, s in simpul.items():
            if s.ikon is None:
                continue
            m = sorted(in_e[i], key=lambda g: (g.balik, ky(g.rantai[-2] if not g.balik else g.dari)))
            k = sorted(out_e[i], key=lambda g: (g.balik, _kelas_port(g.port_dari, g.aliran),
                                                 ky(g.rantai[1] if not g.balik else g.ke)))
            s.port_m = {g.k: p for g, p in zip(m, s.ikon.masuk(len(m)))}
            s.port_k = {g.k: p for g, p in zip(k, s.ikon.keluar(len(k)))}

    atur_port(lambda i: pos[i])

    # 5) posisi tegak: median berbobot posisi tetangga (memperhitungkan port) + regresi isotonik per kolom
    y: dict[str, float] = {}
    for L in lap:
        cur = 0.0
        for n, i in enumerate(L):
            if n:
                cur += simpul[L[n - 1]].bawah + JARAK_V + simpul[i].atas
            y[i] = cur

    def susun(iterasi: int):
        tet: dict[str, list] = defaultdict(list)
        for a, b, w, g in seg:
            oa = simpul[a].off(g.k, True) if a == g.dari else 0.0
            ob = simpul[b].off(g.k, False) if b == g.ke else 0.0
            w *= 1.0 + 3.0 * ((simpul[a].ikon is None and a != g.dari) + (simpul[b].ikon is None and b != g.ke))
            tet[a].append((b, w, ob - oa))
            tet[b].append((a, w, oa - ob))
        for it in range(iterasi):
            for L in (range(nL) if it % 2 == 0 else range(nL - 1, -1, -1)):
                kol = lap[L]
                ingin = [_median([(y[j] + d, w) for j, w, d in tet[i]]) if tet.get(i) else y[i] for i in kol]
                jarak = [simpul[kol[n]].bawah + JARAK_V + simpul[kol[n + 1]].atas for n in range(len(kol) - 1)]
                for i, v in zip(kol, _isotonik(ingin, jarak)):
                    y[i] = v

    susun(24)
    atur_port(lambda i: y[i])
    susun(16)

    # garis panjang dibuat lurus: semua simpul bantu (dan titik keluar di ujungnya) pada satu ketinggian, sedekat
    # mungkin dengan port asal, selama tidak menabrak kotak simpul lain di kolom yang dilewati
    for g in maju:
        ikut = g.rantai[1:-1] + ([g.ke] if simpul[g.ke].jenis == "keluar" else [])
        if not g.rantai[1:-1]:
            continue
        lo, hi = -math.inf, math.inf
        for d in ikut:
            kol = lap[simpul[d].lapis]
            n = kol.index(d)
            if n > 0:
                a = kol[n - 1]
                lo = max(lo, y[a] + simpul[a].bawah + JARAK_V / 2 + simpul[d].atas)
            if n + 1 < len(kol):
                c = kol[n + 1]
                hi = min(hi, y[c] - simpul[c].atas - JARAK_V / 2 - simpul[d].bawah)
        if lo <= hi:
            yy = min(max(y[g.dari] + simpul[g.dari].off(g.k, True), lo), hi)
            for d in ikut:
                y[d] = yy
    for i in y:                       # kisi 0,5 px (port simbol juga kelipatan 0,5) → garis lurus benar-benar datar
        y[i] = round(y[i] * 2) / 2

    # 6) kanal antarkolom: jalur garis tegak; aliran balik turun ke jalur di bawah gambar
    def py(i, k, keluar):
        return y[i] + simpul[i].off(k, keluar)

    kanal: dict[int, list] = defaultdict(list)
    for g in maju:
        for n, (a, b) in enumerate(zip(g.rantai, g.rantai[1:])):
            ya = py(a, g.k, True) if a == g.dari else y[a]
            yb = py(b, g.k, False) if b == g.ke else y[b]
            if abs(ya - yb) > 0.1:
                kanal[simpul[a].lapis].append(((g.k, n), ya, yb))
    balik = [g for g in garis if g.balik]
    y_bawah = max(y[i] + simpul[i].bawah for i in simpul) + 20
    lajur = {g.k: y_bawah + JALUR_BAWAH * n for n, g in enumerate(balik)}
    for g in balik:
        kanal[simpul[g.dari].lapis].append(((g.k, "b1"), py(g.dari, g.k, True), lajur[g.k]))
        kanal[simpul[g.ke].lapis - 1].append(((g.k, "b2"), lajur[g.k], py(g.ke, g.k, False)))
    trek: dict = {}
    lebar_kanal = []
    for c in range(nL - 1):
        sc = kanal.get(c, [])
        turun = sorted([s for s in sc if s[2] > s[1]], key=lambda s: -s[1])
        naik = sorted([s for s in sc if s[2] <= s[1]], key=lambda s: s[1])
        for t, s in enumerate(turun + naik):
            trek[(c, s[0])] = t
        lebar_kanal.append(max(KANAL_MIN, 36.0 + KANAL_JALUR * max(len(sc) - 1, 0)))

    W = [max([simpul[i].lebar for i in L] + [8.0]) for L in lap]
    X = [0.0]
    for c in range(nL - 1):
        X.append(X[c] + W[c] + lebar_kanal[c])
    for i, s in simpul.items():
        s.x, s.y = X[s.lapis] + W[s.lapis] / 2, y[i]

    def tx(c, kunci):
        n = len(kanal.get(c, []))
        return X[c] + W[c] + (lebar_kanal[c] - KANAL_JALUR * max(n - 1, 0)) / 2 + KANAL_JALUR * trek[(c, kunci)]

    for g in maju:
        pts = [simpul[g.dari].port(g.k, True)]
        for n, (a, b) in enumerate(zip(g.rantai, g.rantai[1:])):
            sb = simpul[b]
            pb = sb.port(g.k, False) if b == g.ke else (X[sb.lapis] + W[sb.lapis], y[b])
            if abs(pts[-1][1] - pb[1]) > 0.1:
                t = tx(simpul[a].lapis, (g.k, n))
                pts += [(t, pts[-1][1]), (t, pb[1])]
            pts.append(pb)
        g.titik = _rapikan(pts)
    for g in balik:
        pa, pb = simpul[g.dari].port(g.k, True), simpul[g.ke].port(g.k, False)
        t1, t2 = tx(simpul[g.dari].lapis, (g.k, "b1")), tx(simpul[g.ke].lapis - 1, (g.k, "b2"))
        g.titik = _rapikan([pa, (t1, pa[1]), (t1, lajur[g.k]), (t2, lajur[g.k]), (t2, pb[1]), pb])

    # 7) garis energi (ERD → pompa, kondenser → evaporator) lewat jalur di atas gambar; bila terhalang simbol
    #    lain, cukup ditandai rujukan E1, E2, ... di kedua ujung
    kotak = [(s.kotak(), i) for i, s in simpul.items() if s.ikon is not None]
    y_atas = min(s.y - s.atas for s in simpul.values()) - 18
    e_out = []
    for n, (a, b, teks, jenis) in enumerate(energi):
        sa, sb = simpul.get(a), simpul.get(b)
        if sa is None or sb is None or sa.ikon is None or sb.ikon is None:
            continue
        pa, pb = _titik_energi(sa), _titik_energi(sb)
        L = y_atas - 12 * len(e_out)

        def bebas(x, y1, y2):
            return not any(k[0] < x < k[2] and not (k[3] < y1 or k[1] > y2) and i not in (a, b) for k, i in kotak)

        if bebas(pa[0], L, pa[1]) and bebas(pb[0], L, pb[1]):
            e_out.append({"titik": [pa, (pa[0], L), (pb[0], L), pb], "jenis": jenis, "teks": teks})
        else:
            e_out.append({"titik": None, "jenis": jenis, "teks": teks, "dari": pa, "ke": pb,
                          "rujukan": f"E{sum(1 for e in e_out if e['titik'] is None) + 1}"})

    # 8) nomor aliran: urut kolom asal lalu ketinggian
    for n, g in enumerate(sorted(garis, key=lambda g: (simpul[g.dari].lapis, g.titik[0][1] if g.titik else 0,
                                                        simpul[g.ke].lapis)), start=1):
        g.nomor = n

    xs = [v for s in simpul.values() for v in (s.kotak()[0], s.kotak()[2])]
    ys = [v for s in simpul.values() for v in (s.kotak()[1], s.kotak()[3])]
    for g in garis:
        xs += [p[0] for p in g.titik]
        ys += [p[1] for p in g.titik]
    for e in e_out:
        if e["titik"]:
            ys.append(e["titik"][1][1] - 14)
        else:
            ys += [e["dari"][1] - 34, e["ke"][1] - 34]
    return Tata(simpul, garis, e_out, min(xs), min(ys), max(xs), max(ys) + 4)


# ======================================================================= simpul dari topologi
def _jumlah_dalam(u: dict, ktx: Konteks) -> tuple[int, str] | None:
    """Jumlah pressure vessel / unit PX per train (rumus Excel)."""
    j = u["jenis"]
    if j in ("ro", "nf") and u.get("luas_m2"):
        return jumlah_pv(u["luas_m2"], j, ktx)[0], "PV"
    if j == "px" and u.get("q_m3_jam"):
        return jumlah_px(u["q_m3_jam"], ktx), "unit"
    return None


def _teks_simpul(u: dict, tag: str, huruf: str, ktx: Konteks, gaya: Gaya) -> list:
    if u["jenis"] in _TITIK_SAMBUNG:
        return []
    kode = f"{tag} {huruf}".strip()
    if gaya.rinci:
        return [(u["label"], 10.5, True, "#111827"), (kode, 9.0, True, "#1d4ed8")] + [
            (t, 8.8, False, "#374151") for t in info_unit(u, ktx)]
    b = [(u["label"].upper(), 8.6, True, "#111827"), (kode, 8.2, False, "#1d4ed8")]
    jd = _jumlah_dalam(u, ktx)
    if jd:
        b.append((f"{jd[0]} {jd[1]}/train", 8.2, False, "#374151"))
    return b


def _utilitas(u: dict, ktx: Konteks, gaya: Gaya, logika: bool) -> list:
    out = []
    if u["jenis"] != "kimia":
        for nama, _, kg in u.get("dosis") or []:
            if kg:
                out.append(("kimia", f"Dosing {nama.lower()}" if gaya.rinci else f"DOSING {nama.upper()}",
                            f"{angka(kg * ktx.beban)} kg/jam" if gaya.rinci else ""))
    if u["jenis"] == "kristalisator" and u.get("kw_panas") and not logika:
        out.append(("uap", "Uap pemanas" if gaya.rinci else "UAP PEMANAS",
                    f"{angka(abs(u['kw_panas']) * ktx.beban)} kW termal" if gaya.rinci else ""))
    return out


def _util_x(s: _Simpul) -> list[float]:
    ik, n = s.ikon, len(s.util)
    if ik.util_x and len(ik.util_x) >= n:
        return list(ik.util_x[:n])
    return [ik.w * (k + 1) / (n + 1) for k in range(n)]


def _ukur(s: _Simpul) -> None:
    ik = s.ikon
    ext = 10.0 if s.tumpuk > 1 else 0.0
    tinggi_teks = sum(uk * 1.28 for _, uk, _, _ in s.teks)
    s.atas = ik.ay + (UTIL_H if s.util else 0.0) + (9.0 if s.tumpuk > 1 and not s.util else 0.0)
    s.bawah = ik.h - ik.ay + ext + (6.0 + tinggi_teks if s.teks else 2.0)
    lebar = max([ik.w + ext] + [lebar_teks(t, uk, tb) for t, uk, tb, _ in s.teks])
    for ux in _util_x(s):
        lebar = max(lebar, 2 * (abs(ux - ik.w / 2) + UTIL_W / 2))
    s.lebar = lebar + 10


def _indeks(nama: str) -> str | None:
    m = re.search(r"\[(\w+)\]", nama)
    return m.group(1) if m else None


def _pasangan_energi(unit: list[dict], ktx: Konteks, gaya: Gaya, tag: dict) -> list[tuple]:
    """ERD/turbin → pompa tekanan tinggi (poros sama; ERD ke-i ↔ pompa primer ke-i); kondenser → evaporator."""
    pompa = [u for u in unit if u["jenis"] == "pompa"]
    out = []
    for u in unit:
        if u["jenis"] == "erd" and pompa:
            idx = _indeks(u["id"])
            p = next((q for q in pompa if idx and _indeks(q["id"]) == idx and "Primary" in q["id"]), None)
            p = p or max(pompa, key=lambda q: q.get("kw") or 0.0)
            kw = -(u.get("kw") or 0.0) * ktx.beban
            teks = (f"energi dipulihkan {angka(kw)} kW → {tag.get(p['id'], '')}" if gaya.rinci and kw > 0
                    else "energi dipulihkan")
            out.append((u["id"], p["id"], teks, "energi"))
        elif u["jenis"] == "kondenser":
            ev = next((q for q in unit if q["jenis"] == "evaporator"), None)
            if ev:
                out.append((u["id"], ev["id"], "panas kondensasi → evaporasi", "uap"))
    return out


def jenis_garis(a: dict | None, buang: bool = False) -> str:
    if a and a.get("fase") == "uap":
        return "uap"
    if a and a.get("fase") == "padat":
        return "kristal"
    if buang:
        return "buang"
    if a and a.get("g_L") is not None and a["g_L"] < 2:
        return "tawar"
    return "proses"


@dataclass
class _Bangun:
    tata: Tata
    tag: dict
    keluar: dict          # id simpul keluar -> info tujuan aliran


def _bangun(topo: dict, h, ktx: Konteks, gaya: Gaya, sesudah) -> _Bangun:
    from core.rantai import MODEL

    unit = topo["unit"]
    tag = tag_unit(unit, h.posisi)
    huruf = huruf_train(ktx.N if ktx.ada_plant else 1)
    logika = bool(topo.get("logika"))
    simpul: dict[str, _Simpul] = {}
    for u in unit:
        j = u["jenis"]
        if j in ("umpan", "keluar"):
            simpul[u["id"]] = _Simpul(u["id"], j, u=u)
            continue
        s = _Simpul(u["id"], j, IKON.get(j, IKON["lain"]), u=u)
        s.teks = _teks_simpul(u, tag[u["id"]], huruf, ktx, gaya)
        s.util = _utilitas(u, ktx, gaya, logika)
        jd = _jumlah_dalam(u, ktx)
        s.tumpuk = jd[0] if jd else 1
        _ukur(s)
        simpul[u["id"]] = s
    garis = [_Garis(k, p["dari"], p["ke"], p["port_dari"], p["aliran"]) for k, p in enumerate(topo["panah"])
             if p["dari"] in simpul and p["ke"] in simpul]

    teruskan = MODEL[h.model_id].teruskan
    keluar = {}
    for s in simpul.values():
        if s.jenis != "keluar":
            continue
        peran = s.u.get("peran") or "konsentrat"
        al = _aliran_peran(h, peran)
        ke_tahap = peran == teruskan and sesudah is not None
        jenis = "kristal" if peran == "kristal" else (al.jenis if al is not None else "proses")
        keluar[s.id] = {"peran": peran, "aliran": al, "ke_tahap": ke_tahap, "jenis": jenis,
                        "buang": not ke_tahap and jenis in ("limbah", "brine", "bittern")}
    for g in garis:
        info = keluar.get(g.ke)
        g.jenis = jenis_garis(g.aliran, bool(info and info["buang"]))
    berubah = True                  # merah dirambatkan mundur lewat unit yang semua keluarannya dibuang
    while berubah:
        berubah = False
        for i, s in simpul.items():
            o = [g for g in garis if g.dari == i]
            if s.ikon is not None and o and all(g.jenis == "buang" for g in o):
                for g in garis:
                    if g.ke == i and g.jenis == "proses":
                        g.jenis, berubah = "buang", True
    return _Bangun(tata_letak(simpul, garis, _pasangan_energi(unit, ktx, gaya, tag)), tag, keluar)


# ======================================================================= menggambar
def _gambar_ikon(s: _Simpul, gaya: Gaya) -> str:
    ik = s.ikon
    x0, y0 = s.x - ik.w / 2, s.y - ik.ay
    out = []
    if s.tumpuk > 1:            # unit identik dalam satu train: simbol bertumpuk + label ×n
        for d in (10, 5):
            out.append(f'<g transform="translate({_n(x0 + d)},{_n(y0 + d)})" opacity="0.5">{ik.gambar(gaya)}</g>')
    out.append(f'<g transform="translate({_n(x0)},{_n(y0)})">{ik.gambar(gaya)}</g>')
    if s.tumpuk > 1:
        t = f"×{s.tumpuk}"
        bw = lebar_teks(t, 8.5, True) + 9
        bx, by = x0 + ik.w - bw + 8, y0 - 9
        out.append(f'<rect x="{_n(bx)}" y="{_n(by)}" width="{_n(bw)}" height="13" rx="6.5" fill="#fef3c7" '
                   f'stroke="#b45309" stroke-width="0.9"/>' + _teks(bx + bw / 2, by + 9.6, t, 8.5, "middle", True,
                                                                  "#92400e"))
    return "".join(out)


def _gambar_teks_util(s: _Simpul, gaya: Gaya) -> str:
    ik = s.ikon
    x0, y0 = s.x - ik.w / 2, s.y - ik.ay
    out = []
    yy = y0 + ik.h + (10 if s.tumpuk > 1 else 0) + 6
    for t, uk, tb, w in s.teks:
        yy += uk * 1.28
        out.append(_teks(s.x, yy - uk * 0.32, t, uk, "middle", tb, w))
    atas = y0 - UTIL_H
    for (jenis, nama, ket), ux in zip(s.util, _util_x(s)):
        cx, cy = x0 + ux, y0 + ik.util_y
        warna = GARIS[jenis][0]
        out.append(_teks(cx, atas + 9, nama, 8.6 if gaya.rinci else 8.0, "middle", True, "#14532d" if jenis == "kimia"
                         else "#9a3412"))
        if ket:
            out.append(_teks(cx, atas + 19.5, ket, 8.4, "middle", False, "#374151"))
        if jenis == "kimia":            # tangki dosing berpengaduk (A) seperti drawing
            out.append(_bentuk("rect", gaya, isi=gaya.isi2, tebal=1.1, x=cx - 12, y=atas + 37, width=24, height=21,
                               rx=2) + _ln(cx, atas + 35.5, cx, atas + 53, gaya.garis, 0.9) + _motor(cx, atas + 30,
                                                                                                    "A", gaya))
            out.append(_jalur([(cx, atas + 58), (cx, cy)], "kimia"))
        else:                           # header uap dengan katup
            out.append(_ln(cx - 22, atas + 34, cx + 22, atas + 34, warna, 2.0))
            out.append(f'<path d="M{_n(cx - 5)},{_n(atas + 41)} L{_n(cx + 5)},{_n(atas + 49)} V{_n(atas + 41)} '
                       f'L{_n(cx - 5)},{_n(atas + 49)} Z" fill="#ffffff" stroke="{warna}" stroke-width="1.2"/>')
            out.append(_jalur([(cx, atas + 34), (cx, cy)], "uap"))
    return "".join(out)


def _tag_aliran(g: _Garis) -> str:
    best = None
    for (x1, y1), (x2, y2) in zip(g.titik, g.titik[1:]):
        panjang = abs(x2 - x1) + abs(y2 - y1)
        kunci = (abs(y2 - y1) < 0.5 and panjang >= 24, panjang)
        if best is None or kunci > best[0]:
            best = (kunci, (x1 + x2) / 2, (y1 + y2) / 2)
    if best is None:
        return ""
    t = str(g.nomor)
    w = 9 + 5.4 * len(t)
    _, cx, cy = best
    return (f'<rect x="{_n(cx - w / 2)}" y="{_n(cy - 6.5)}" width="{_n(w)}" height="13" rx="6.5" fill="#ffffff" '
            f'stroke="{GARIS[g.jenis][0]}" stroke-width="1"/>' + _teks(cx, cy + 3.2, t, 8.5, "middle", True,
                                                                     "#111827"))


def _gambar_tata(t: Tata, gaya: Gaya, nomor: bool) -> str:
    out = [_gambar_ikon(s, gaya) for s in t.simpul.values() if s.ikon is not None]
    for g in t.garis:
        out.append(_jalur(g.titik, g.jenis, t.simpul[g.ke].ikon is not None))
    for e in t.energi:
        if e["titik"]:
            out.append(_jalur(e["titik"], e["jenis"], True, 1.5))
            (xa, _), (_, L), (xb, _) = e["titik"][0], e["titik"][1], e["titik"][2]
            out.append(_teks((xa + xb) / 2, L - 4, e["teks"], 8.4 if gaya.rinci else 7.8, "middle", False,
                             "#111827", True))
        else:
            for (x, y), tujuan in ((e["dari"], False), (e["ke"], True)):
                out.append(_jalur([(x, y - 18), (x, y)] if tujuan else [(x, y), (x, y - 18)], e["jenis"], tujuan, 1.5))
                out.append(f'<circle cx="{_n(x)}" cy="{_n(y - 25)}" r="7" fill="#ffffff" stroke="#111827" '
                           f'stroke-width="1"/>' + _teks(x, y - 22, e["rujukan"], 7.5, "middle", True))
            if gaya.rinci:
                out.append(_teks(e["dari"][0] + 10, e["dari"][1] - 30, e["teks"], 8.2, "start", False, "#111827", True))
    out += [_gambar_teks_util(s, gaya) for s in t.simpul.values() if s.ikon is not None]
    if nomor:
        out += [_tag_aliran(g) for g in t.garis]
    return "".join(out)


# ------------------------------------------------------------------- komponen lembar
def _ukur_bendera(baris: list[tuple]) -> tuple[float, float]:
    return (max(lebar_teks(t, uk, tb) for t, uk, tb in baris) + 28,
            sum(uk * 1.3 for _, uk, _ in baris) + 10)


def _bendera(x, y, baris: list[tuple], jenis: str, isi: str = "#ffffff") -> str:
    """Konektor masuk/keluar lembar (segi lima menunjuk ke kanan); (x, y) = tengah sisi kiri."""
    lebar, tinggi = _ukur_bendera(baris)
    pts = [(x, y - tinggi / 2), (x + lebar - 12, y - tinggi / 2), (x + lebar, y), (x + lebar - 12, y + tinggi / 2),
           (x, y + tinggi / 2)]
    s = (f'<polygon points="{" ".join(f"{_n(a)},{_n(b)}" for a, b in pts)}" fill="{isi}" stroke="{GARIS[jenis][0]}" '
         'stroke-width="1.5"/>')
    ty = y - tinggi / 2 + 5
    for t, uk, tb in baris:
        ty += uk * 1.3
        s += _teks(x + 9, ty - uk * 0.3, t, uk, "start", tb, "#111827")
    return s


def _tabel(x, y, judul: str, kolom: list[tuple[str, str]], baris: list[list[str]], uk: float = 8.8,
           catatan: str | None = None) -> tuple[str, float, float]:
    """Tabel bergaris; kolom = (judul, perataan 'l'/'r'). Mengembalikan (svg, lebar, tinggi)."""
    lebar = [max([lebar_teks(j, uk, True)] + [lebar_teks(b[n], uk) for b in baris]) + 14 for n, (j, _) in
             enumerate(kolom)]
    tb = uk * 1.85
    total = sum(lebar)
    out = [_teks(x, y + 12, judul, 11, "start", True)]
    y0 = y + 20
    out.append(f'<rect x="{_n(x)}" y="{_n(y0)}" width="{_n(total)}" height="{_n(tb)}" fill="#e2e8f0"/>')
    for n, b in enumerate(baris):
        if n % 2:
            out.append(f'<rect x="{_n(x)}" y="{_n(y0 + tb * (n + 1))}" width="{_n(total)}" height="{_n(tb)}" '
                       'fill="#f8fafc"/>')
    for r, isi in enumerate([[j for j, _ in kolom]] + baris):
        cx = x
        for c, (teks, (_, rata)) in enumerate(zip(isi, kolom)):
            ty = y0 + tb * r + tb / 2 + uk * 0.35
            if rata == "r" and r:
                out.append(_teks(cx + lebar[c] - 7, ty, teks, uk, "end"))
            else:
                out.append(_teks(cx + 7, ty, teks, uk, "start", r == 0))
            cx += lebar[c]
    tinggi = tb * (len(baris) + 1)
    out.append(f'<rect x="{_n(x)}" y="{_n(y0)}" width="{_n(total)}" height="{_n(tinggi)}" fill="none" '
               'stroke="#64748b" stroke-width="0.8"/>')
    cx = x
    for w in lebar[:-1]:
        cx += w
        out.append(_ln(cx, y0, cx, y0 + tinggi, "#cbd5e1", 0.6))
    out.append(_ln(x, y0 + tb, x + total, y0 + tb, "#64748b", 0.8))
    akhir = y0 + tinggi
    if catatan:
        out.append(_teks(x, akhir + 13, catatan, 8.2, "start", False, "#475569", True))
        akhir += 16
    return "".join(out), total, akhir - y


def _legenda(x, y, dipakai: set, lebar_maks: float) -> tuple[str, float, float]:
    out = [_teks(x, y + 10, "Legenda garis:", 9.5, "start", True)]
    cx, cy = x + 92, y + 7
    for k in ("proses", "tawar", "buang", "kimia", "uap", "energi", "kristal"):
        if k not in dipakai:
            continue
        w = 40 + lebar_teks(NAMA_GARIS[k], 9) + 22
        if cx + w > x + lebar_maks:
            cx, cy = x + 92, cy + 18
        out.append(_jalur([(cx, cy), (cx + 32, cy)], k, True))
        out.append(_teks(cx + 40, cy + 3.3, NAMA_GARIS[k], 9, "start", False, "#1f2937"))
        cx += w
    return "".join(out), lebar_maks, cy - y + 12


def _blok_judul(x, y, baris: list[tuple[str, str]]) -> tuple[str, float, float]:
    """Kotak judul gambar (pojok kanan bawah)."""
    lebar = max(lebar_teks(k, 8, True) + lebar_teks(v, 9) for k, v in baris) + 40
    tb = 17.0
    out = [f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(lebar)}" height="{_n(tb * len(baris))}" fill="#ffffff" '
           'stroke="#334155" stroke-width="1.2"/>']
    for n, (k, v) in enumerate(baris):
        yy = y + tb * n
        if n:
            out.append(_ln(x, yy, x + lebar, yy, "#94a3b8", 0.7))
        out.append(_teks(x + 6, yy + 11.8, k, 8, "start", True, "#475569"))
        out.append(_teks(x + 12 + lebar_teks(k, 8, True), yy + 12, v, 9, "start", n == 0))
    return "".join(out), lebar, tb * len(baris)


def _id_pertama(topo: dict | None) -> str | None:
    if not topo:
        return None
    umpan = {u["id"] for u in topo["unit"] if u["jenis"] == "umpan"}
    return next((p["ke"] for p in topo["panah"] if p["dari"] in umpan), None)


def _id_asal(topo: dict | None, peran: str) -> str | None:
    if not topo:
        return None
    keluar = {u["id"] for u in topo["unit"] if u["jenis"] == "keluar" and u.get("peran") == peran}
    return next((p["dari"] for p in topo["panah"] if p["ke"] in keluar), None)


def _label(topo: dict, uid: str | None) -> str:
    return next((u["label"] for u in topo["unit"] if u["id"] == uid), uid or "")


def _nama_pendek(m, h) -> str:
    return (m.singkat or h.nama_model).upper()


def _aliran_keluar(h, info: dict) -> dict | None:
    if info["peran"] == "kristal":
        return {"t_jam": h.kristal_kg_jam / 1000, "fase": "padat"}
    al = info["aliran"]
    return _aliran_dari(al, "uap" if al is not None and al.jenis == "penguapan" else "cair") if al is not None else None


def _teks_total(a: dict | None, F: float, awalan: str = "total plant: ") -> str:
    return awalan + " · ".join(_teks_aliran(a, F, True)) if a else ""


@dataclass
class Lembar:
    svg: str
    lebar: float
    tinggi: float


# ======================================================================= lembar PFD satu tahap
def lembar_tahap(r, i: int, ktx: Konteks) -> Lembar | None:
    """PFD tahap ke-i: Train A rinci (simbol, nomor aliran), train lain ditumpuk + header, tabel aliran & equipment."""
    from core.rantai import MODEL, lewati
    from core.versi import VERSI_APLIKASI

    h = r.tahap[i]
    topo = topologi_tahap(h)
    if topo is None or not h.sukses:
        return None
    m = MODEL[h.model_id]
    aktif = [x for x in r.tahap if not lewati(x.model_id)]
    j = aktif.index(h)
    sebelum = aktif[j - 1] if j > 0 else None
    sesudah = aktif[j + 1] if j + 1 < len(aktif) and h is not r.tahap[-1] else None
    N = ktx.N if ktx.ada_plant else 1
    hf = huruf_train(N)
    b = _bangun(topo, h, ktx, PFD, sesudah)
    t = b.tata
    M = 28.0
    out: list[str] = []

    out.append(_teks(M, M + 14, f"TAHAP {h.posisi} · {_nama_pendek(m, h)} — PROCESS FLOW DIAGRAM (PFD)", 16, "start",
                     True))
    if ktx.ada_plant:
        sub = (f"{h.nama_model} · {N} train identik" + (f" (Train {hf})" if hf else "") + "; Train A digambar rinci · "
               f"angka pada simbol & tabel aliran = per train (beban {angka(100 * ktx.beban, 1)} % kapasitas basis)")
    else:
        sub = f"{h.nama_model} · 1 train basis (jumlah train tidak dapat dihitung)"
    out.append(_teks(M, M + 32, sub, 10, "start", False, "#334155"))
    y_inti = M + 56

    # ---- konektor sumber
    a_umpan = _aliran_dari(h.umpan)
    if sebelum is None:
        src = [("INTAKE AIR LAUT", 10.0, True), ("umpan plant", 8.8, False)]
    else:
        ms, topo_s = MODEL[sebelum.model_id], topologi_tahap(sebelum)
        tag_s = tag_unit(topo_s["unit"], sebelum.posisi) if topo_s else {}
        uid = _id_asal(topo_s, ms.teruskan)
        asal = f"{_label(topo_s, uid)} ({tag_s.get(uid, '')})" if topo_s and uid else sebelum.nama_model
        src = [(f"DARI TAHAP {sebelum.posisi} · {_nama_pendek(ms, sebelum)}", 10.0, True),
               (f"{asal} → {h.umpan.nama}", 8.8, False)]
    if a_umpan:
        src.append((_teks_total(a_umpan, ktx.F), 8.8, False))
    fw_src, _ = _ukur_bendera(src)
    x_hin = M + fw_src + 26
    kiri = x_hin + 28 if N > 1 else M + fw_src + 34
    PAD, JUD = 16.0, 26.0
    ox, oy = kiri + PAD - t.x0, y_inti + JUD - t.y0
    kanan = ox + t.x1 + PAD
    bawah_f = oy + t.y1 + 8

    # ---- bingkai train A
    out.append(f'<rect x="{_n(kiri)}" y="{_n(y_inti)}" width="{_n(kanan - kiri)}" height="{_n(bawah_f - y_inti)}" '
               'rx="6" fill="#fbfdff" stroke="#64748b" stroke-width="1.1" stroke-dasharray="6 3"/>')
    jt = "TRAIN A — digambar rinci" + (f" (identik untuk Train {huruf_ke(2)}~{huruf_ke(N)})" if N > 2 else
                                       " (identik untuk Train B)" if N == 2 else "")
    out.append(_teks(kiri + 10, y_inti + 16, jt, 10, "start", True, "#334155"))
    out.append(f'<g transform="translate({_n(ox)},{_n(oy)})">{_gambar_tata(t, PFD, True)}</g>')

    # ---- train B … N bertumpuk
    strip = _train_tampil(N)[1:] if N > 1 else []
    ys = bawah_f + 14
    y_strip = []
    for tr in strip:
        if tr is None:
            out.append(_teks((kiri + kanan) / 2, ys + 12, "⋮", 16, "middle", True, "#64748b"))
            ys += 18
            continue
        ym = ys + 11
        out.append(f'<rect x="{_n(kiri)}" y="{_n(ys)}" width="{_n(kanan - kiri)}" height="22" rx="4" fill="#f1f5f9" '
                   'stroke="#94a3b8" stroke-width="1" stroke-dasharray="5 3"/>')
        out.append(_teks(kiri + 10, ym + 3.5, f"TRAIN {huruf_ke(tr)} ({tr}) — identik dengan Train A", 9.5, "start",
                         True, "#475569"))
        y_strip.append(ym)
        ys += 30
    bawah_inti = ys if strip else bawah_f

    # ---- umpan: konektor → header pembagi → train
    umpan = [s for s in t.simpul.values() if s.jenis == "umpan"]
    g_umpan = next((g for g in t.garis if t.simpul[g.dari].jenis == "umpan"), None)
    j_umpan = g_umpan.jenis if g_umpan else "proses"
    yu = oy + (umpan[0].y if umpan else (t.y0 + t.y1) / 2)
    out.append(_bendera(M, yu, src, j_umpan))
    if N > 1:
        out.append(_jalur([(M + fw_src, yu), (x_hin, yu)], j_umpan, False))
        for s in umpan:
            out.append(_jalur([(x_hin, oy + s.y), (ox + s.x, oy + s.y)], j_umpan, False))
        bawah_h = max(y_strip) if y_strip else yu
        out.append(_jalur([(x_hin, yu), (x_hin, bawah_h)], j_umpan, False))
        for ym in y_strip:
            out.append(_jalur([(x_hin, ym), (kiri, ym)], j_umpan, True))
        out += [_sambung(x_hin, yy, j_umpan) for yy in [yu] + y_strip[:-1]]
        out.append(_teks(x_hin - 4, bawah_h + 14, "header umpan", 8, "middle", False, "#475569", True))
    else:
        for s in umpan:
            out.append(_jalur([(M + fw_src, yu), (x_hin, yu), (x_hin, oy + s.y), (ox + s.x, oy + s.y)], j_umpan, False))

    # ---- keluaran: header pengumpul → konektor tujuan
    ex = sorted(((t.simpul[sid], info) for sid, info in b.keluar.items()), key=lambda e: e[0].y)
    x_h = {s.id: kanan + 24 + 22 * n for n, (s, _) in enumerate(ex)}
    x_dest = (max(x_h.values()) if N > 1 and ex else kanan) + 34
    isi_dest = []
    for s, info in ex:
        g_in = next((g for g in t.garis if g.ke == s.id), None)
        jenis = g_in.jenis if g_in else "proses"
        if info["ke_tahap"]:
            mn, topo_n = MODEL[sesudah.model_id], topologi_tahap(sesudah)
            pid = _id_pertama(topo_n)
            tag_n = tag_unit(topo_n["unit"], sesudah.posisi) if topo_n else {}
            baris = [(f"KE TAHAP {sesudah.posisi} · {_nama_pendek(mn, sesudah)}", 10.0, True),
                     (f"input: {_label(topo_n, pid)} ({tag_n.get(pid, '')} {hf})".replace(" )", ")") if pid
                      else "input: umpan", 8.8, False)]
        elif info["peran"] == "kristal":
            baris = [("NaCl KRISTAL", 10.0, True), ("produk utama → pengering & gudang", 8.8, False)]
        else:
            al = info["aliran"]
            nama = al.nama if al is not None else info["peran"]
            judul = GAYA_ALIRAN.get(info["jenis"], nama).upper()
            baris = [(judul, 10.0, True), (f"{nama} · keluar plant" if nama.lower() not in judul.lower()
                                          else "keluar plant", 8.8, False)]
        tot = _teks_total(_aliran_keluar(h, info), ktx.F)
        if tot:
            baris.append((tot, 8.8, False))
        isi_dest.append((s, jenis, baris))
    tinggi_d = [_ukur_bendera(bs)[1] for _, _, bs in isi_dest]
    y_dest = _isotonik([oy + s.y for s, _, _ in isi_dest],
                       [(tinggi_d[n] + tinggi_d[n + 1]) / 2 + 10 for n in range(len(isi_dest) - 1)])
    lebar_dest = 0.0
    for n, (s, jenis, baris) in enumerate(isi_dest):
        ex_, ey = ox + s.x, oy + s.y
        yd = y_dest[n]
        if N > 1:
            xh = x_h[s.id]
            out.append(_jalur([(ex_, ey), (xh, ey)], jenis, False))
            out.append(_jalur(_rapikan([(xh, ey), (x_dest - 16, ey), (x_dest - 16, yd), (x_dest, yd)]), jenis, True))
            if y_strip:
                out.append(_jalur([(xh, ey), (xh, max(y_strip))], jenis, False))
                for ym in y_strip:
                    out.append(_jalur([(kanan, ym), (xh, ym)], jenis, False))
                out += [_sambung(xh, yy, jenis) for yy in [ey] + y_strip[:-1]]
        else:
            out.append(_jalur(_rapikan([(ex_, ey), (x_dest - 16, ey), (x_dest - 16, yd), (x_dest, yd)]), jenis, True))
        out.append(_bendera(x_dest, yd, baris, jenis))
        lebar_dest = max(lebar_dest, _ukur_bendera(baris)[0])
        bawah_inti = max(bawah_inti, yd + tinggi_d[n] / 2)

    # ---- bawah: legenda, daftar equipment, tabel aliran, kotak judul
    lebar_isi = x_dest + lebar_dest - M
    y = bawah_inti + 26
    dipakai = {g.jenis for g in t.garis} | {e["jenis"] for e in t.energi} | {k for s in t.simpul.values()
                                                                              for k, _, _ in s.util}
    s_leg, _, h_leg = _legenda(M, y, dipakai, max(lebar_isi, 700))
    out.append(s_leg)
    y += h_leg + 16

    baris_eq = []
    for u in topo["unit"]:
        if u["jenis"] in ("umpan", "keluar") + _TITIK_SAMBUNG:
            continue
        jd = _jumlah_dalam(u, ktx)
        n_tr, sat = (jd[0], jd[1]) if jd else (1, "unit")
        per = f"{n_tr} {sat}" + (f" × {ELEMEN_PER_PV['nf' if u['jenis'] == 'nf' else 'ro']} elemen" if sat == "PV" else "")
        baris_eq.append([f"{b.tag[u['id']]} {hf}".strip(), u["label"], per, f"{angka(n_tr * N, 0)} {sat}",
                         "; ".join(x for x in info_unit(u, ktx) if " PV × " not in x and " unit × " not in x) or "–"])
    s_eq, w_eq, h_eq = _tabel(M, y, "Daftar equipment", [("Tag", "l"), ("Equipment", "l"), ("Per train", "r"),
                                                         (f"Plant ({N} train)", "r"), ("Ukuran / kebutuhan per train", "l")],
                              baris_eq, catatan="MX/SP = tee & manifold perpipaan (tidak dihitung sebagai equipment). "
                              + (f"PV & PX: elemen 8″ {angka(LUAS_ELEMEN_M2, 0)} m², {ELEMEN_PER_PV['ro']} elemen/PV RO, "
                                 f"{ELEMEN_PER_PV['nf']} elemen/PV NF, PX {angka(KAPASITAS_PX_M3_JAM, 0)} m³/jam per unit."
                                 if any(u["jenis"] in ("ro", "nf", "px") for u in topo["unit"]) else ""))
    out.append(s_eq)
    y += h_eq + 18

    def nama_ujung(uid: str) -> str:
        s = t.simpul[uid]
        if s.jenis == "umpan":
            return "umpan train"
        if s.jenis == "keluar":
            info = b.keluar.get(uid, {})
            if info.get("ke_tahap"):
                return f"→ Tahap {sesudah.posisi}"
            if info.get("peran") == "kristal":
                return "→ NaCl kristal"
            return "→ " + GAYA_ALIRAN.get(info.get("jenis"), info.get("peran", "keluar")).split(" (")[0].lower()
        lab = s.u["label"]
        return f"{b.tag[uid]} {lab if len(lab) <= 24 else lab[:23] + '…'}"

    be = ktx.beban
    baris_al = []
    for g in sorted(t.garis, key=lambda g: g.nomor):
        a = g.aliran or {}
        baris_al.append([str(g.nomor), nama_ujung(g.dari), nama_ujung(g.ke), a.get("fase", "–"),
                         angka(a["m3_jam"] * be) if a.get("m3_jam") is not None else "–",
                         angka(a["g_L"]) if a.get("g_L") is not None else "–",
                         angka(a["tss_mg_L"]) if a.get("tss_mg_L") else "–",
                         angka(a["bar"]) if a.get("bar") is not None else "–",
                         angka(a["C"], 1) if a.get("C") is not None else "–",
                         angka(a["t_jam"] * be) if a.get("t_jam") is not None else "–"])
    s_al, w_al, h_al = _tabel(M, y, "Tabel aliran (per train)", [
        ("No", "r"), ("Dari", "l"), ("Ke", "l"), ("Fase", "l"), ("Debit m³/jam", "r"), ("TDS g/L", "r"),
        ("TSS mg/L", "r"), ("P bar", "r"), ("T °C", "r"), ("Massa t/jam", "r")], baris_al,
        catatan="Nomor aliran sesuai label bulat pada garis. Tekanan & suhu dari blok state WaterTAP (kosong bila "
                "model tidak menghitungnya).")
    out.append(s_al)
    y += h_al + 18

    sumber = "logika neraca massa (core/rantai.py)" if topo.get("logika") else "Arc flowsheet WaterTAP 1.8.0"
    s_tb, w_tb, h_tb = _blok_judul(0, 0, [("JUDUL", f"PFD Tahap {h.posisi} · {h.nama_model}"),
                                          ("PROYEK", "Desalination Plant Simulator — air laut → NaCl"),
                                          ("SUMBER", sumber), ("SKALA", "tanpa skala · satuan SI"),
                                          ("VERSI", f"aplikasi v{VERSI_APLIKASI}")])
    W = max(x_dest + lebar_dest + M, M + w_eq + M, M + w_al + M, M + w_tb + M, 760)
    out.append(f'<g transform="translate({_n(W - M - w_tb)},{_n(y)})">{s_tb}</g>')
    H = y + h_tb + M
    out.append(f'<rect x="10" y="10" width="{_n(W - 20)}" height="{_n(H - 20)}" fill="none" stroke="#334155" '
               'stroke-width="1.2"/>')
    return Lembar(_svg(out, W, H, f"PFD Tahap {h.posisi} {h.nama_model}"), W, H)


# ======================================================================= lembar rangkaian sistem plant
def lembar_plant(r, ktx: Konteks) -> Lembar:
    """Semua tahap dalam satu lembar bergaya drawing (baris zig-zag kiri → kanan, disambung garis antar-baris)."""
    from core.rantai import MODEL, aliran_ke_tahap_berikut, lewati
    from core.versi import VERSI_APLIKASI

    N = ktx.N if ktx.ada_plant else 1
    hf = huruf_train(N)
    aktif = [h for h in r.tahap if not lewati(h.model_id)]
    PAD, JUD = 14.0, 40.0
    sek: list[dict] = []
    for n, h in enumerate(aktif):
        m = MODEL[h.model_id]
        topo = topologi_tahap(h)
        judul = f"TAHAP {h.posisi} · {_nama_pendek(m, h)}"
        if not h.sukses or topo is None:
            w = max(260.0, lebar_teks(judul, 10.5, True) + 40)
            sek.append({"gagal": True, "h": h, "judul": judul, "w": w, "t": 96.0})
            break
        sesudah = aktif[n + 1] if n + 1 < len(aktif) and h is not r.tahap[-1] else None
        b = _bangun(topo, h, ktx, GAMBAR, sesudah)
        tt = b.tata
        bendera = {}
        for sid, info in b.keluar.items():
            if info["ke_tahap"]:
                continue
            if info["peran"] == "kristal":
                jud = "NaCl KRISTAL → GUDANG"
            else:
                al = info["aliran"]
                jud = GAYA_ALIRAN.get(info["jenis"], al.nama if al else info["peran"]).upper()
            bs = [(jud, 8.6, True)]
            tot = _teks_total(_aliran_keluar(h, info), ktx.F, "")
            if tot:
                bs.append((tot, 8.0, False))
            bendera[sid] = bs
        lanjut = next((sid for sid, info in b.keluar.items() if info["ke_tahap"]), None)
        a_lanjut = _aliran_dari(aliran_ke_tahap_berikut(h)) if lanjut else None
        teks_lanjut = _teks_total(a_lanjut, ktx.F, "") if a_lanjut else ""
        fw = max([_ukur_bendera(bs)[0] for bs in bendera.values()] + [lebar_teks(teks_lanjut, 8) + 6 if lanjut else 0])
        jml = jumlah_equipment(topo, ktx)
        sub = (f"{N} TRAIN ({hf}) · " if N > 1 else "1 TRAIN · ") + ("per train: " + teks_jumlah(jml) if jml else "")
        w = PAD + (tt.x1 - tt.x0) + 16 + fw + PAD
        w = max(w, lebar_teks(judul, 10.5, True) + 2 * PAD + (60 if N > 1 else 0), lebar_teks(sub, 8.2) + 2 * PAD)
        sek.append({"gagal": False, "h": h, "m": m, "b": b, "judul": judul, "sub": sub, "bendera": bendera,
                    "lanjut": lanjut, "teks_lanjut": teks_lanjut, "w": w,
                    "t": JUD + PAD + (tt.y1 - tt.y0) + PAD, "kristal": h.kristal_kg_jam > 0})

    M = 28.0
    a_laut = _aliran_dari(r.umpan) if r.umpan is not None else None
    intake = [("INTAKE AIR LAUT", 9.5, True)] + ([(_teks_total(a_laut, ktx.F, ""), 8.2, False)] if a_laut else [])
    fw_in, _ = _ukur_bendera(intake)
    x_awal = M + fw_in + 44
    TUMPUK = 12.0 if N > 1 else 0.0
    JARAK_H = 70.0

    def kemas(lebar_baris: float) -> list[list[dict]]:
        baris: list[list[dict]] = [[]]
        xc = x_awal
        for s in sek:
            if baris[-1] and xc + s["w"] + TUMPUK > lebar_baris - M:
                baris.append([])
                xc = x_awal
            s["x"] = xc
            baris[-1].append(s)
            xc += s["w"] + TUMPUK + JARAK_H
        return baris

    # lebar lembar dipilih agar proporsi mendekati kertas lanskap (≈ 1,5 : 1)
    minimum = max((s["w"] for s in sek), default=0) + x_awal + M + TUMPUK + 40
    pilihan = []
    for lb in [max(minimum, v) for v in (1800, 2100, 2400, 2700, 3000, 3300)]:
        bs = kemas(lb)
        tinggi = sum(max(s["t"] for s in row) + TUMPUK + 92 for row in bs) + 400
        lebar = max(s["x"] + s["w"] for row in bs for s in row) + TUMPUK + 40 + M
        pilihan.append((abs(math.log(lebar / tinggi / 1.5)), lb))
    lebar_baris = min(pilihan)[1]
    baris = kemas(lebar_baris)
    out: list[str] = []
    out.append(_teks(M, M + 16, "RANGKAIAN SISTEM PLANT — DESALINASI AIR LAUT → NaCl", 17, "start", True))
    out.append(_teks(M, M + 34, (f"{N} train paralel identik per tahap (Train {hf}) · F = {angka(ktx.F, 2)} train-basis, "
                                 f"beban tiap train {angka(100 * ktx.beban, 1)} % · simbol = Train A, akhiran tag {hf} = "
                                 "jumlah unit di plant · angka aliran = total plant") if ktx.ada_plant else
                     "1 train basis (jumlah train tidak dapat dihitung) · angka aliran = basis",
                     10, "start", False, "#334155"))
    y = M + 64
    for row in baris:
        for s in row:
            s["y"] = y
        y += max(s["t"] for s in row) + TUMPUK + 92
        for s in row:
            s["bawah_baris"] = y - 92
    y_akhir = y - 92

    titik_u, titik_e = {}, {}
    for s in sek:
        x0, y0, w, t = s["x"], s["y"], s["w"], s["t"]
        if N > 1:                     # train lain = bingkai bertumpuk di belakang
            for d in (TUMPUK, TUMPUK / 2):
                out.append(f'<rect x="{_n(x0 + d)}" y="{_n(y0 + d)}" width="{_n(w)}" height="{_n(t)}" rx="5" '
                           'fill="#ffffff" stroke="#94a3b8" stroke-width="1"/>')
        out.append(f'<rect x="{_n(x0)}" y="{_n(y0)}" width="{_n(w)}" height="{_n(t)}" rx="5" fill="#ffffff" '
                   f'stroke="{"#dc2626" if s["gagal"] else "#334155"}" stroke-width="1.3"/>')
        out.append(_ln(x0, y0 + 32, x0 + w, y0 + 32, "#cbd5e1", 0.8))
        out.append(_teks(x0 + PAD, y0 + 15, s["judul"], 10.5, "start", True))
        if N > 1:
            bt = f"×{N} TRAIN"
            bw = lebar_teks(bt, 8.5, True) + 12
            out.append(f'<rect x="{_n(x0 + w - bw - 8)}" y="{_n(y0 + 5)}" width="{_n(bw)}" height="14" rx="7" '
                       'fill="#fef3c7" stroke="#b45309" stroke-width="0.9"/>'
                       + _teks(x0 + w - bw / 2 - 8, y0 + 15, bt, 8.5, "middle", True, "#92400e"))
        if s["gagal"]:
            out.append(_teks(x0 + PAD, y0 + 56, "GAGAL — lihat pesan galat tahap ini", 9.5, "start", True, "#dc2626"))
            titik_u[id(s)] = (x0, y0 + 56)
            continue
        out.append(_teks(x0 + PAD, y0 + 27, s["sub"], 8.2, "start", False, "#475569"))
        tt = s["b"].tata
        ox, oy = x0 + PAD - tt.x0, y0 + JUD + PAD - tt.y0
        out.append(f'<g transform="translate({_n(ox)},{_n(oy)})">{_gambar_tata(tt, GAMBAR, False)}</g>')
        u = next((v for v in tt.simpul.values() if v.jenis == "umpan"), None)
        if u is not None:
            titik_u[id(s)] = (ox + u.x, oy + u.y)
        x_bendera = ox + tt.x1 + 16
        for sid, bs in s["bendera"].items():
            k = tt.simpul[sid]
            g_in = next((g for g in tt.garis if g.ke == sid), None)
            jenis = g_in.jenis if g_in else "proses"
            out.append(_jalur([(ox + k.x, oy + k.y), (x_bendera, oy + k.y)], jenis, True))
            out.append(_bendera(x_bendera, oy + k.y, bs, jenis, "#fff7ed" if jenis == "kristal" else "#ffffff"))
        if s["lanjut"]:
            k = tt.simpul[s["lanjut"]]
            g_in = next((g for g in tt.garis if g.ke == s["lanjut"]), None)
            titik_e[id(s)] = (ox + k.x, oy + k.y, g_in.jenis if g_in else "proses")
            if s["teks_lanjut"]:
                out.append(_teks(ox + k.x + 6, oy + k.y - 5, s["teks_lanjut"], 8, "start", False, "#1f2937", True))

    # ---- sambungan antartahap (dalam baris & berbelok ke baris berikut)
    for n, s in enumerate(sek[:-1]):
        nx = sek[n + 1]
        if id(s) not in titik_e or id(nx) not in titik_u:
            continue
        ex, ey, jenis = titik_e[id(s)]
        ux, uy = titik_u[id(nx)]
        kanan_s = s["x"] + s["w"] + TUMPUK
        if abs(nx["y"] - s["y"]) < 1:
            xm = (kanan_s + nx["x"]) / 2
            pts = [(ex, ey), (xm, ey), (xm, uy), (ux, uy)]
        else:
            xe, yg, xl = kanan_s + 22, s["bawah_baris"] + 44, nx["x"] - 30
            pts = [(ex, ey), (xe, ey), (xe, yg), (xl, yg), (xl, uy), (ux, uy)]
        out.append(_jalur(_rapikan(pts), jenis, True, 2.4))
    if sek and id(sek[0]) in titik_u:
        ux, uy = titik_u[id(sek[0])]
        out.append(_bendera(M, uy, intake, "proses", "#eff6ff"))
        out.append(_jalur([(M + fw_in, uy), (ux, uy)], "proses", True, 2.4))

    # ---- legenda, ringkasan jumlah equipment per tahap, kotak judul
    W = max(lebar_baris, max((s["x"] + s["w"] + TUMPUK + 40 for s in sek), default=0) + M)
    y = y_akhir + 30
    dipakai = set()
    for s in sek:
        if not s["gagal"]:
            dipakai |= {g.jenis for g in s["b"].tata.garis} | {e["jenis"] for e in s["b"].tata.energi}
            dipakai |= {k for v in s["b"].tata.simpul.values() for k, _, _ in v.util}
    s_leg, _, h_leg = _legenda(M, y, dipakai, W - 2 * M)
    out.append(s_leg)
    y += h_leg + 16
    ringkas = []
    for s in sek:
        if s["gagal"]:
            ringkas.append([s["judul"].title(), "GAGAL", "–", "–", "–"])
            continue
        jml = jumlah_equipment(topologi_tahap(s["h"]), ktx)
        ringkas.append([f"{s['h'].posisi}", s["h"].nama_model, f"{N} ({hf})" if hf else "1",
                        teks_jumlah(jml) or "–", teks_jumlah(jml, N) or "–"])
    s_tab, w_tab, h_tab = _tabel(M, y, "Jumlah equipment utama per tahap", [
        ("Tahap", "r"), ("Model", "l"), ("Train", "l"), ("Per train", "l"), (f"Plant ({N} train)", "l")], ringkas,
        catatan="Mixer/splitter = perpipaan (tidak dihitung). PV & PX memakai rumus Excel perhitungan.")
    out.append(s_tab)
    s_tb, w_tb, h_tb = _blok_judul(0, 0, [("JUDUL", "Rangkaian sistem plant (process flow drawing)"),
                                          ("PROYEK", "Desalination Plant Simulator — air laut → NaCl"),
                                          ("SUMBER", "topologi model WaterTAP 1.8.0 / logika neraca massa"),
                                          ("SKALA", "tanpa skala · satuan SI"), ("VERSI", f"aplikasi v{VERSI_APLIKASI}")])
    W = max(W, M + w_tab + 40 + w_tb + M)
    out.append(f'<g transform="translate({_n(W - M - w_tb)},{_n(y + h_tab - h_tb)})">{s_tb}</g>')
    H = y + max(h_tab, h_tb) + M
    out.append(f'<rect x="10" y="10" width="{_n(W - 20)}" height="{_n(H - 20)}" fill="none" stroke="#334155" '
               'stroke-width="1.2"/>')
    return Lembar(_svg(out, W, H, "Rangkaian sistem plant"), W, H)


# ======================================================================= tampilan Streamlit
def html_penampil(svg: str) -> str:
    """Halaman penampil gambar: tombol zoom, Ctrl + scroll untuk zoom, seret untuk menggeser."""
    return """<!doctype html><html><head><meta charset="utf-8"><style>
html,body{margin:0;height:100%;font:12px Arial,Helvetica,sans-serif;background:transparent;color:#64748b}
.bar{display:flex;gap:6px;align-items:center;height:34px;flex-wrap:wrap}
.bar button{border:1px solid #cbd5e1;background:#fff;color:#0f172a;border-radius:6px;padding:3px 11px;cursor:pointer;
font:13px Arial,Helvetica,sans-serif}.bar button:hover{background:#f1f5f9}
#wrap{overflow:auto;height:calc(100% - 40px);border:1px solid #cbd5e1;border-radius:6px;background:#fff;cursor:grab}
#wrap.seret{cursor:grabbing}#isi svg{display:block}
</style></head><body>
<div class="bar"><button id="kecil" title="Perkecil">&minus;</button><button id="pas">Pas lebar</button>
<button id="asli">100%</button><button id="besar" title="Perbesar">+</button><span id="pct"></span>
<span>&middot; Ctrl + scroll = zoom &middot; seret = geser</span></div>
<div id="wrap"><div id="isi">""" + svg + """</div></div>
<script>
(function(){
  var wrap=document.getElementById('wrap'), svg=document.querySelector('#isi svg'), pct=document.getElementById('pct');
  var W=+svg.getAttribute('width'), H=+svg.getAttribute('height'), z=1;
  function atur(n){ z=Math.max(0.15,Math.min(4,n)); svg.setAttribute('width',W*z); svg.setAttribute('height',H*z);
    pct.textContent=Math.round(z*100)+'%'; }
  function pas(){ atur(Math.min(1.25,(wrap.clientWidth-6)/W)); }
  document.getElementById('kecil').onclick=function(){atur(z/1.25);};
  document.getElementById('besar').onclick=function(){atur(z*1.25);};
  document.getElementById('asli').onclick=function(){atur(1);};
  document.getElementById('pas').onclick=pas;
  wrap.addEventListener('wheel',function(e){ if(!e.ctrlKey) return; e.preventDefault();
    atur(z*(e.deltaY<0?1.15:1/1.15)); },{passive:false});
  var seret=null;
  wrap.addEventListener('pointerdown',function(e){ seret=[e.clientX,e.clientY,wrap.scrollLeft,wrap.scrollTop];
    wrap.classList.add('seret'); });
  window.addEventListener('pointermove',function(e){ if(!seret) return;
    wrap.scrollLeft=seret[2]-(e.clientX-seret[0]); wrap.scrollTop=seret[3]-(e.clientY-seret[1]); });
  window.addEventListener('pointerup',function(){ seret=null; wrap.classList.remove('seret'); });
  pas();
})();
</script></body></html>"""


def tinggi_penampil(lb: Lembar, lebar_wadah: float = 1250.0, maks: int = 900) -> int:
    skala = min(1.25, lebar_wadah / lb.lebar)
    return int(min(maks, max(300, lb.tinggi * skala + 52)))


def tampilkan_lembar(lb: Lembar, nama_file: str, kunci: str) -> None:
    import streamlit as st

    st.iframe(html_penampil(lb.svg), height=tinggi_penampil(lb))
    st.download_button("Unduh gambar (SVG)", lb.svg, file_name=nama_file, mime="image/svg+xml", key=kunci,
                       icon=":material/download:", help="SVG = gambar vektor: tajam di semua ukuran; bisa dibuka "
                       "di browser, Inkscape, atau disisipkan ke Word/PowerPoint.")


def tampilkan(hasil, plant, model_ids, label: str | None = None) -> None:
    """Isi tab Flowchart versi gambar proses (PFD). `hasil` None = belum dijalankan."""
    import streamlit as st

    from core import flowchart as fc
    from core.rantai import MODEL, lewati

    st.caption("Gambar proses bergaya drawing teknik, dibangkitkan otomatis dari model yang dipakai menghitung (Arc "
               "flowsheet WaterTAP; model buatan sendiri dari logika neraca massanya): simbol equipment, garis "
               "berwarna, tag berakhiran A~T = jumlah train, nomor & tabel aliran. Zoom dengan tombol +/− atau "
               "Ctrl + scroll, seret untuk menggeser.")
    if hasil is None:
        for dot in fc.dot_ikhtisar([fc.TahapIkhtisar(i + 1, mid) for i, mid in enumerate(model_ids)]):
            st.graphviz_chart(dot, width="stretch")
        st.info("Klik **Jalankan** untuk membuat gambar proses (PFD) tiap tahap dan rangkaian sistem plant dari model "
                "yang dihitung (simbol equipment, jumlah train, PV/PX, debit). Sebelum dijalankan ditampilkan alur "
                "tahap sesuai susunan.", icon=":material/account_tree:")
        return
    ktx = konteks_plant(plant)
    if ktx.ada_plant:
        st.markdown(f"**Alur plant{' — ' + label if label else ''}:** {angka(ktx.N, 0)} train paralel "
                    f"(Train {huruf_train(ktx.N) or 'A'}; F = {angka(ktx.F, 2)} train-basis; beban tiap train "
                    f"{angka(100 * ktx.beban, 1)} % kapasitas basis).")
    else:
        st.warning("Jumlah train tidak dapat dihitung (rantai tidak menghasilkan NaCl). Gambar memakai 1 train basis.")
    st.markdown("#### Rangkaian sistem plant")
    tampilkan_lembar(lembar_plant(hasil, ktx), "rangkaian_sistem_plant.svg", "pfd_unduh_plant")
    st.caption(LEGENDA_PFD)

    aktif = [i for i, h in enumerate(hasil.tahap) if not lewati(h.model_id)]
    if not aktif:
        return
    st.markdown("#### Gambar proses (PFD) per tahap")
    sub = st.tabs([f"{hasil.tahap[i].posisi} · {MODEL[hasil.tahap[i].model_id].singkat or hasil.tahap[i].nama_model}"
                   for i in aktif])
    for tb, i in zip(sub, aktif):
        h = hasil.tahap[i]
        with tb:
            if not h.sukses:
                st.error(f"Tahap gagal, gambar tidak dibuat: {h.pesan}")
                continue
            lb = lembar_tahap(hasil, i, ktx)
            if lb is None:
                st.info("Gambar proses tidak tersedia untuk tahap ini.")
                continue
            jml = jumlah_equipment(topologi_tahap(h), ktx)
            if jml:
                teks = f"**Jumlah equipment utama** — per train: {teks_jumlah(jml)}"
                if ktx.ada_plant and ktx.N > 1:
                    teks += f" · plant ({angka(ktx.N, 0)} train): {teks_jumlah(jml, ktx.N)}"
                st.markdown(teks)
            tampilkan_lembar(lb, f"PFD_tahap{h.posisi}_{h.model_id}.svg", f"pfd_unduh_{i}")
            st.caption(fc.sumber_flowchart(h))
            gambar = fc.diagram_resmi(h.model_id)
            if gambar:
                with st.expander("Diagram resmi WaterTAP (referensi, tanpa jumlah & debit)"):
                    st.image(gambar, caption="Sumber: WaterTAP 1.8.0 (" + gambar.replace("\\", "/").split("/flowsheets/")[-1]
                             + ")" + (" — blok pretreatment" if MODEL[h.model_id].kelompok == "pretreatment" else ""))
