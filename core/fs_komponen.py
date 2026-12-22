"""Komponen HTML kecil bergaya mock-up FS: pita kelompok tabel, baris batang, tabel dengan batang porsi,
strip ringkasan, legenda donut. Semua teks di-escape; warna dari tokens core.ui."""
from __future__ import annotations

import streamlit as st

from core import ui

esc = ui.esc

CSS = """
.fk-pita{display:flex;align-items:center;gap:10px;padding:9px 14px;border-left:4px solid var(--c);background:var(--b);
  border-radius:8px;margin:6px 0 2px;font-size:13px}
.fk-pita .j{font-weight:700;letter-spacing:.04em;text-transform:uppercase;color:var(--c)}
.fk-pita .s{color:#3E4C56}.fk-pita .k{margin-left:auto;color:#3E4C56}
.fk-batang{display:grid;grid-template-columns:minmax(120px,1.1fr) 3fr auto;gap:6px 14px;align-items:center;font-size:13px}
.fk-batang .l{color:#14212B}.fk-batang .v{text-align:right;font-weight:600;white-space:nowrap}
.fk-batang .t{height:10px;border-radius:6px;background:#EDF1F3;overflow:hidden}
.fk-batang .t i{display:block;height:100%;border-radius:6px}
.fk-tab{width:100%;border-collapse:separate;border-spacing:0;font-size:13px;border:1px solid #E3E8EB;border-radius:10px;overflow:hidden}
.fk-tab th{background:#EEF5F7;color:#2F4C59;font-weight:600;text-align:left;padding:9px 12px}
.fk-tab td{padding:8px 12px;border-top:1px solid #EDF1F3}
.fk-tab td.n,.fk-tab th.n{text-align:right;white-space:nowrap}
.fk-tab tr.tot td{background:#F2F6F7;font-weight:700}
.fk-tab .bar{display:flex;align-items:center;gap:8px}.fk-tab .bar .t{flex:1;height:7px;border-radius:5px;background:#EDF1F3;overflow:hidden}
.fk-tab .bar .t i{display:block;height:100%;border-radius:5px}.fk-tab .bar span{min-width:46px;text-align:right;color:#5B6B76}
.fk-tab .ket{color:#5B6B76;font-size:12px;margin-left:4px}
.fk-strip{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;background:#EEF7F9;border:1px solid #D8EEF2;
  border-radius:12px;padding:12px 16px}
.fk-strip .l{font-size:12.5px;color:#5B6B76}.fk-strip .v{font-size:16px;font-weight:700;color:#14212B;margin-top:2px}
.fk-leg{display:grid;grid-template-columns:auto 1fr auto auto;gap:6px 10px;align-items:center;font-size:13px}
.fk-leg i{width:11px;height:11px;border-radius:3px;display:inline-block}.fk-leg .n{text-align:right;white-space:nowrap}
.fk-leg .p{text-align:right;font-weight:700;min-width:52px}
.fk-catatan{background:#E3F3EA;color:#14653D;border-radius:10px;padding:10px 14px;font-size:13px;line-height:1.5}
.fk-catatan.warn{background:#FFF1D6;color:#8A5200}.fk-catatan.netral{background:#EEF2F4;color:#3E4C56}
.fk-kosong{border:1px dashed #CBD5DA;border-radius:10px;padding:16px;text-align:center;color:#5B6B76;font-size:13px;background:#F7FAFB}
.fk-kartu-kecil{border:1px solid #E3E8EB;border-radius:12px;padding:12px 14px}
.fk-kartu-kecil .l{font-size:12.5px;color:#5B6B76}.fk-kartu-kecil .v{font-size:24px;font-weight:700;color:#14212B}
.fk-kartu-kecil .v small{font-size:13px;font-weight:500;color:#3A93A3;margin-left:4px}
"""

WARNA_KELOMPOK = {"0": ("#0B6E7F", "#E6F3F5"), "A": ("#2457A6", "#EAF1FB"), "B": ("#1F7A4D", "#E8F5EE"),
                  "C": ("#B4532A", "#FDF0E8"), "D": ("#6D3FB5", "#F2ECFB")}


def pasang() -> None:
    st.html(f"<style>{CSS}</style>")


def pita(kode: str, judul: str, sub: str = "", kanan: str = "") -> None:
    c, b = WARNA_KELOMPOK.get(kode, ("#0B6E7F", "#E6F3F5"))
    st.html(f'<div class="fk-pita" style="--c:{c};--b:{b}"><span class="j">{esc(judul)}</span><span class="s">{esc(sub)}</span>'
            f'<span class="k">{esc(kanan)}</span></div>')


def batang(baris: list[tuple[str, float, str, str]], maks: float | None = None) -> None:
    """Baris (label, nilai, teks nilai, warna) dengan batang horizontal relatif terhadap `maks`."""
    m = maks or max((abs(v) for _, v, _, _ in baris), default=1) or 1
    isi = "".join(f'<span class="l">{esc(l)}</span><span class="t"><i style="width:{max(0.0, min(1.0, abs(v) / m)) * 100:.1f}%;'
                  f'background:{w}"></i></span><span class="v">{esc(tx)}</span>' for l, v, tx, w in baris)
    st.html(f'<div class="fk-batang">{isi}</div>')


def tabel(kolom: list[str], baris: list[list], angka: set[int] | None = None, total: set[int] | None = None,
          porsi: int | None = None, warna_porsi: list[str] | None = None) -> None:
    """Tabel HTML. `porsi` = indeks kolom berisi pecahan 0–1 yang digambar sebagai batang + persen."""
    angka, total = angka or set(), total or set()
    th = "".join(f'<th class="{"n" if j in angka else ""}">{esc(k)}</th>' for j, k in enumerate(kolom))
    tr = []
    for i, r in enumerate(baris):
        sel = []
        for j, v in enumerate(r):
            if j == porsi and isinstance(v, (int, float)):
                w = (warna_porsi[i] if warna_porsi and i < len(warna_porsi) else "#0B6E7F")
                p = f"{v * 100:.1f}".replace(".", ",")
                sel.append(f'<td><div class="bar"><span class="t"><i style="width:{max(0.0, min(1.0, v)) * 100:.1f}%;background:{w}"></i>'
                           f'</span><span>{p}%</span></div></td>')
            elif isinstance(v, tuple):          # (teks, keterangan kecil)
                sel.append(f'<td>{esc(v[0])}<span class="ket">{esc(v[1])}</span></td>')
            else:
                sel.append(f'<td class="{"n" if j in angka else ""}">{esc(v)}</td>')
        tr.append(f'<tr class="{"tot" if i in total else ""}">{"".join(sel)}</tr>')
    st.html(f'<table class="fk-tab"><thead><tr>{th}</tr></thead><tbody>{"".join(tr)}</tbody></table>')


def strip(item: list[tuple[str, str]]) -> None:
    st.html('<div class="fk-strip">' + "".join(f'<div><div class="l">{esc(l)}</div><div class="v">{esc(v)}</div></div>'
                                               for l, v in item) + "</div>")


def legenda(item: list[tuple[str, str, str, str]]) -> None:
    """(warna, nama, nilai, persen)."""
    st.html('<div class="fk-leg">' + "".join(f'<i style="background:{w}"></i><span>{esc(nm)}</span><span class="n">{esc(v)}</span>'
                                             f'<span class="p">{esc(p)}</span>' for w, nm, v, p in item) + "</div>")


def catatan(teks: str, status: str = "ok") -> None:
    st.html(f'<div class="fk-catatan {status if status != "ok" else ""}">{esc(teks)}</div>')


def kosong(teks: str) -> None:
    st.html(f'<div class="fk-kosong">{esc(teks)}</div>')


def kartu_kecil(label: str, nilai: str, satuan: str = "", pil: str = "") -> str:
    return (f'<div class="fk-kartu-kecil"><div class="l">{esc(label)}</div><div class="v">{esc(nilai)}<small>{esc(satuan)}</small></div>'
            + (ui.badge(pil, "netral", kecil=True) if pil else "") + "</div>")
