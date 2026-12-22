"""Ekspor laporan A4 (daftar Hal dari core/laporan_fs_a4 atau core/laporan_teknis) ke Word .docx.

Ditulis langsung sebagai paket Office Open XML (zipfile, tanpa dependensi tambahan): ukuran kertas A4, satu halaman
Word per halaman laporan, judul bab, paragraf pembuka, kotak KPI, tabel, batang (sebagai tabel), butir, dan catatan.
"""
from __future__ import annotations

import io
import zipfile
from xml.sax.saxutils import escape

from core.laporan_fs_a4 import Hal

_HEX = {"ok": ("E3F3EA", "14653D"), "warn": ("FFF1D6", "8A5200"), "bad": ("FCE4E1", "A3201A"), "inf": ("D8EEF2", "08525F"),
        "neu": ("EEF2F4", "3E4C56")}
TEAL, INK, SLATE = "0B6E7F", "14212B", "5B6B76"
LEBAR = 9638  # lebar isi A4 (twip) dengan margin 1134 kiri-kanan


def _run(teks: str, *, b=False, i=False, sz=19, warna=INK) -> str:
    return (f'<w:r><w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial"/>{"<w:b/>" if b else ""}{"<w:i/>" if i else ""}'
            f'<w:color w:val="{warna}"/><w:sz w:val="{sz}"/></w:rPr><w:t xml:space="preserve">{escape(str(teks))}</w:t></w:r>')


def _p(isi: str, *, sebelum=0, sesudah=80, rata="left", isian=None, putus=False) -> str:
    shd = f'<w:shd w:val="clear" w:color="auto" w:fill="{isian}"/>' if isian else ""
    br = '<w:pageBreakBefore/>' if putus else ""
    return (f'<w:p><w:pPr>{br}<w:spacing w:before="{sebelum}" w:after="{sesudah}"/>{shd}<w:jc w:val="{rata}"/></w:pPr>{isi}</w:p>')


def _sel(teks: str, w: int, *, kepala=False, kanan=False, isian=None, tebal=False, warna=INK, sz=16) -> str:
    fill = isian or ("E6F1F4" if kepala else None)
    shd = f'<w:shd w:val="clear" w:color="auto" w:fill="{fill}"/>' if fill else ""
    return (f'<w:tc><w:tcPr><w:tcW w:w="{w}" w:type="dxa"/>{shd}</w:tcPr>'
            + _p(_run(teks, b=kepala or tebal, sz=sz, warna="2F4C59" if kepala else warna), sesudah=0, rata="right" if kanan else "left")
            + "</w:tc>")


def _tabel(kol: list[str], baris: list[list], angka=frozenset(), total=frozenset()) -> str:
    k = max(len(kol), 1)
    w0 = int(LEBAR * (0.34 if k > 2 else 0.5))
    lebar = [w0] + [int((LEBAR - w0) / max(k - 1, 1))] * (k - 1)
    batas = "".join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="DDE5E8"/>' for s in ("top", "bottom", "insideH"))
    out = [f'<w:tbl><w:tblPr><w:tblW w:w="{LEBAR}" w:type="dxa"/><w:tblBorders>{batas}</w:tblBorders>'
           f'<w:tblCellMar><w:left w:w="70" w:type="dxa"/><w:right w:w="70" w:type="dxa"/></w:tblCellMar></w:tblPr>'
           '<w:tblGrid>' + "".join(f'<w:gridCol w:w="{x}"/>' for x in lebar) + '</w:tblGrid>']
    out.append("<w:tr>" + "".join(_sel(c, lebar[i], kepala=True, kanan=i in angka) for i, c in enumerate(kol)) + "</w:tr>")
    for r, row in enumerate(baris):
        t = r in total
        out.append("<w:tr>" + "".join(_sel(c, lebar[i] if i < len(lebar) else lebar[-1], kanan=i in angka, tebal=t,
                                           isian="F2F6F7" if t else None) for i, c in enumerate(row)) + "</w:tr>")
    out.append("</w:tbl>")
    return "".join(out) + _p("", sesudah=60)


def _blok(b) -> str:
    j = b[0]
    if j == "kpi":
        lebar = int(LEBAR / max(len(b[1]), 1))
        sel = "".join(f'<w:tc><w:tcPr><w:tcW w:w="{lebar}" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="{_HEX.get(nd, _HEX["neu"])[0]}"/>'
                      f'</w:tcPr>{_p(_run(v, b=True, sz=24, warna=_HEX.get(nd, _HEX["neu"])[1]), sesudah=0)}'
                      f'{_p(_run(lbl, sz=14, warna=_HEX.get(nd, _HEX["neu"])[1]), sesudah=40)}</w:tc>' for v, lbl, nd in b[1])
        grid = f'<w:gridCol w:w="{lebar}"/>' * len(b[1])
        return (f'<w:tbl><w:tblPr><w:tblW w:w="{LEBAR}" w:type="dxa"/><w:tblCellSpacing w:w="40" w:type="dxa"/></w:tblPr>'
                f'<w:tblGrid>{grid}</w:tblGrid><w:tr>{sel}</w:tr></w:tbl>') + _p("", sesudah=60)
    if j == "tabel":
        _, judul, kol, baris, angka, total = b
        return (_p(_run(judul, b=True, sz=17, warna=TEAL), sebelum=80, sesudah=40) if judul else "") + _tabel(kol, baris, angka, total)
    if j == "batang":
        return (_p(_run(b[1], b=True, sz=17, warna=TEAL), sebelum=80, sesudah=40)
                + _tabel(["Butir", "Nilai"], [[lbl, teks] for lbl, _, teks, _ in b[2]], {1}))
    if j == "butir":
        return (_p(_run(b[1], b=True, sz=17, warna=TEAL), sebelum=80, sesudah=40)
                + "".join(_p(_run(f"{i}. ", b=True, sz=18, warna=TEAL) + _run(x, sz=18), sesudah=40) for i, x in enumerate(b[2], 1)))
    if j == "catatan":
        bg, fg = _HEX.get(b[3], _HEX["neu"])
        return _p(_run(b[1], b=True, sz=18, warna=fg), sebelum=60, sesudah=0, isian=bg) + _p(_run(b[2], sz=18, warna=fg), sesudah=100, isian=bg)
    if j == "p":
        return _p(_run(b[1], sz=18))
    return ""


def buat_docx(halaman: list[Hal], judul: str, kaki: str = "Hasil perhitungan model, bukan desain detail") -> bytes:
    badan = []
    for i, h in enumerate(halaman):
        putus = i > 0
        if h.sampul:
            s = h.sampul
            badan.append(_p(_run(s.get("merek", "STUDI KELAYAKAN"), b=True, sz=20, warna=TEAL), putus=putus, sebelum=600, sesudah=1400))
            badan.append(_p(_run(s["judul"], b=True, sz=48), sesudah=120))
            badan.append(_p(_run(s["sub"], sz=28, warna=SLATE), sesudah=120))
            badan.append(_p(_run(s["catatan"], sz=19, warna=SLATE), sesudah=400))
            badan.append(_blok(("kpi", [(v, lbl, "inf") for v, lbl in s["kpi"]])))
            badan.append(_p("", sesudah=1200))
            badan.append(_tabel(["Keterangan", "Isi"], [[k, v] for k, v in s["meta"]]))
            badan.append(_p(_run(s["kaki"], i=True, sz=16, warna=SLATE), sebelum=200))
            continue
        badan.append(_p(_run(h.bagian.upper(), b=True, sz=15, warna=TEAL), putus=putus, sesudah=40))
        badan.append(_p(_run(h.judul, b=True, sz=30), sesudah=100))
        if h.lead:
            badan.append(_p(_run(h.lead, sz=19, warna=SLATE), sesudah=160))
        badan.extend(_blok(b) for b in h.blok)
    halaman_no = '<w:fldSimple w:instr="PAGE"><w:r><w:rPr><w:sz w:val="14"/></w:rPr><w:t>1</w:t></w:r></w:fldSimple>'
    kaki_xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                + _p(_run(f"{judul} · {kaki} · Hal. ", sz=14, warna=SLATE) + halaman_no, rata="center") + '</w:ftr>')
    dok = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
           'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><w:body>'
           + "".join(badan)
           + '<w:sectPr><w:footerReference w:type="default" r:id="rIdKaki"/><w:pgSz w:w="11906" w:h="16838"/>'
             '<w:pgMar w:top="1020" w:right="1134" w:bottom="1020" w:left="1134" w:header="567" w:footer="567" w:gutter="0"/></w:sectPr>'
             '</w:body></w:document>')
    berkas = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>'
        '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
        '</Relationships>',
        "word/_rels/document.xml.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rIdKaki" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>'
        '</Relationships>',
        "docProps/core.xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        f'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{escape(judul)}</dc:title></cp:coreProperties>',
        "word/document.xml": dok,
        "word/footer1.xml": kaki_xml,
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for nama, isi in berkas.items():
            z.writestr(nama, isi)
    return buf.getvalue()
