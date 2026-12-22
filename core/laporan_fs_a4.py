"""Laporan Studi Kelayakan (FS) format A4: satu model isi halaman → PDF (fpdf2) dan pratinjau HTML.

Struktur bab mengikuti mock-up "FS Desalinasi NaCl (9 langkah)" langkah 8. Semua angka dibaca dari mesin FS
(Versi 1 · Referensi dan Versi 2 · WaterTAP BOM) yang tervalidasi sama dengan kertas kerja Desember 26; kalimat
temuan dan kesimpulan disusun dari aturan sederhana atas angka tersebut (bukan teks tetap).
"""
from __future__ import annotations

import datetime
import html
import os
from dataclasses import dataclass, field

import matplotlib
from fpdf import FPDF
from fpdf.fonts import FontFace

from core import fs_hitung as fh

FONT_DIR = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf")
NADA = {"ok": ((227, 243, 234), (20, 101, 61)), "warn": ((255, 241, 214), (138, 82, 0)), "bad": ((252, 228, 225), (163, 32, 26)),
        "inf": ((216, 238, 242), (8, 82, 95)), "neu": ((238, 242, 244), (62, 76, 86))}
TEAL, INK, SLATE = (11, 110, 127), (20, 33, 43), (91, 107, 118)


# ---------------------------------------------------------------- format angka (gaya Indonesia, tanpa streamlit)
def n(x, d: int = 0) -> str:
    if x is None:
        return "–"
    s = f"{x:,.{d}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def pct(x, d: int = 1) -> str:
    return "–" if x is None else n(x * 100, d) + "%"


def thn(x) -> str:
    return "tidak tercapai" if x is None else n(x, 1) + " th"


# ---------------------------------------------------------------- model isi
@dataclass
class Hal:
    kode: str
    bagian: str
    judul: str = ""
    lead: str = ""
    blok: list = field(default_factory=list)
    sampul: dict | None = None


BAGIAN = [("sampul", "Sampul", 1), ("toc", "Daftar isi", 1), ("ringkasan", "Ringkasan eksekutif & kartu penilaian", 2),
          ("b1", "1 · Gambaran proyek", 1), ("b2", "2 · Pasar", 1), ("b3", "3 · Produk dan pendapatan", 1), ("b4", "4 · Teknologi", 1),
          ("b5", "5 · Kapasitas", 1), ("b6", "6 · Investasi", 1), ("b7", "7 · Biaya operasi", 1), ("b8", "8 · Utilitas dan energi", 1),
          ("b9", "9 · Pendanaan", 1), ("b10", "10 · Hasil keuangan, NPV dan IRR", 2), ("b11", "11 · Sensitivitas", 2),
          ("b12", "12 · Mutu model", 1), ("b13", "13 · Risiko dan peluang", 1), ("b14", "14 · Kesimpulan kelayakan", 1),
          ("b15", "15 · Rekomendasi", 1), ("lampA", "Lampiran A · Asumsi, metode, dan sumber", 1),
          ("lampC", "Lampiran C · Proyeksi keuangan", 2)]


def sensitivitas(d: dict) -> dict:
    """Perhitungan ulang mesin untuk bab sensitivitas (±10 %, titik impas, dua arah Versi 2)."""
    out = {"tornado": {v: fh.tornado(d, v) for v in (1, 2)}, "impas": {v: fh.titik_impas_harga(d, v) for v in (1, 2)}}
    langkah = (-0.2, -0.1, 0.0, 0.1, 0.2)
    out["dua"] = (langkah, fh.dua_arah(d, 2, "f_harga_salt", "f_investasi", langkah=langkah, ukuran="irr"))
    return out


def _layak(L, wacc) -> bool:
    return L.npv > 0 and (L.irr or -1) > wacc


def _dscr_min(L, inp) -> float | None:
    x = [v for v in fh.dscr(L, max(inp.tenor_ki, inp.tenor_kmk)) if v is not None]
    return min(x) if x else None


def susun(h: fh.HasilFS, d: dict, meta: dict, sens: dict, pilih: list[str] | None = None) -> list[Hal]:
    """Daftar halaman laporan FS. `meta`: judul, penyusun, tanggal, status, sumber_sim."""
    pilih = pilih or [k for k, _, _ in BAGIAN]
    v = {1: h.v1, 2: h.v2}
    inp = {1: h.v1_input, 2: h.v2_input}
    wacc = inp[2].wacc
    umur = d["umum"]["umur"]
    lay = {k: _layak(v[k], wacc) for k in (1, 2)}
    imp = sens["impas"]
    harga_kg = d["produksi"]["harga_salt"] * 1000
    dsc = {k: _dscr_min(v[k], inp[k]) for k in (1, 2)}
    t2 = 2
    nm_alur = fh.NAMA_ALUR[d["pil2"]["alur"]]
    hal: list[Hal] = []

    def tambah(kode, *isi):
        if kode in pilih:
            hal.extend(isi)

    def total_op(L):
        b = L.baris
        return b["hpp"][t2] + b["pemasaran"][t2] + b["admin"][t2]

    # ---- sampul & daftar isi
    tambah("sampul", Hal("sampul", "Sampul", sampul=dict(
        judul="Studi Kelayakan Pabrik Garam dan Air Tawar",
        sub=f"Kapasitas {n(inp[2].kapasitas_salt)} ton garam per tahun",
        catatan="Perbandingan Versi 1 · Referensi dan Versi 2 · WaterTAP BOM: pasar, produk, CAPEX, OPEX, pendanaan, NPV/IRR, "
                "sensitivitas, risiko, dan rekomendasi.",
        kpi=[(n(v[1].npv / 1e6, 2) + " T", "NPV Versi 1 (Rp)"), (n(v[2].npv / 1e6, 2) + " T", "NPV Versi 2 (Rp)"),
             (pct(v[2].irr, 2), f"IRR Versi 2 · WACC {pct(wacc, 2)}")],
        meta=[("Penyusun", meta.get("penyusun") or "–"), ("Tanggal", meta.get("tanggal") or "–"),
              ("Dasar perhitungan", "Kertas kerja Desember 26-kertas kerja ACWA manyar NBO"),
              ("Model proses", "WaterTAP 1.8.0 (IDAES/Pyomo, IPOPT) · " + nm_alur)],
        kaki=meta.get("status") or "Internal · hasil studi untuk tahap screening")))
    isi_toc = [[nm, str(hl)] for k, nm, hl in BAGIAN if k in pilih and k not in ("sampul", "toc")]
    tambah("toc", Hal("toc", "Daftar isi", "Daftar isi", "", [("tabel", "", ["Bagian", "Halaman"], isi_toc, {1}, set())]))

    # ---- ringkasan
    if lay[1] and lay[2]:
        putusan = "Kedua versi lulus uji kelayakan dasar (NPV positif dan IRR di atas WACC)"
    elif lay[1] or lay[2]:
        putusan = f"Hanya Versi {1 if lay[1] else 2} yang lulus uji kelayakan dasar"
    else:
        putusan = "Kedua versi belum lulus uji kelayakan dasar"
    bantal = {k: (1 - imp[k]) if imp[k] is not None else None for k in (1, 2)}
    temuan = [f"Versi 1: NPV Rp {n(v[1].npv)} juta, IRR {pct(v[1].irr, 2)}, payback {thn(v[1].payback)}.",
              f"Versi 2: NPV Rp {n(v[2].npv)} juta, IRR {pct(v[2].irr, 2)}, payback {thn(v[2].payback)}.",
              f"Total investasi Versi 2 {'lebih tinggi' if v[2].investasi > v[1].investasi else 'lebih rendah'} "
              f"Rp {n(abs(v[2].investasi - v[1].investasi))} juta; biaya operasi Th2 berselisih Rp {n(total_op(v[2]) - total_op(v[1]))} juta.",
              "Harga garam impas: " + "; ".join(f"Versi {k} Rp {n(harga_kg * imp[k])}/kg (bantalan {pct(bantal[k], 1)})"
                                                 for k in (1, 2) if imp[k] is not None) + "."]
    if any(x is not None and x < 1 for x in dsc.values()):
        temuan.append("DSCR minimum selama tenor di bawah 1,0 (" + ", ".join(f"Versi {k} {n(dsc[k], 2)}" for k in (1, 2)
                                                                             if dsc[k] is not None) + "): arus kas belum menutup angsuran + bunga.")
    tambah("ringkasan",
           Hal("ring", "Ringkasan eksekutif", putusan,
               f"Kapasitas {n(inp[2].kapasitas_salt)} t garam dan {n(inp[2].kapasitas_air)} m³ air tawar per tahun, umur proyek "
               f"{umur} tahun, WACC {pct(wacc, 2)}. Versi 1 memakai CAPEX pabrik referensi; Versi 2 memakai BOM dari simulasi "
               f"WaterTAP ({nm_alur}).",
               [("kpi", [(n(v[1].npv / 1e6, 2) + " T", "NPV Versi 1 (Rp)", "ok" if v[1].npv > 0 else "bad"),
                         (n(v[2].npv / 1e6, 2) + " T", "NPV Versi 2 (Rp)", "ok" if v[2].npv > 0 else "bad"),
                         (pct(v[1].irr, 2), "IRR Versi 1", "ok" if lay[1] else "bad"),
                         (pct(v[2].irr, 2), "IRR Versi 2", "ok" if lay[2] else "bad"),
                         (pct(wacc, 2), "WACC", "neu")]),
                ("butir", "Temuan utama", temuan),
                ("catatan", "Status", "Layak bersyarat: angka mengikuti kertas kerja dan simulasi; harga, tarif, dan penawaran vendor "
                                      "perlu dikonfirmasi sebelum keputusan investasi." if (lay[1] or lay[2]) else
                 "Belum layak pada asumsi kertas kerja; lihat bab sensitivitas untuk syarat perbaikan.", "warn")]),
           Hal("ring", "Ringkasan eksekutif", "Kartu penilaian kelayakan",
               "Setiap kriteria dinilai untuk kedua versi pada asumsi kertas kerja.",
               [("tabel", "Kartu penilaian", ["Kriteria", "Ambang", "Versi 1", "Versi 2"],
                 [["NPV", "> 0", n(v[1].npv), n(v[2].npv)],
                  ["IRR", f"> WACC {pct(wacc, 2)}", pct(v[1].irr, 2), pct(v[2].irr, 2)],
                  ["Payback arus kas", f"< {umur} th", thn(v[1].payback), thn(v[2].payback)],
                  ["Payback terdiskonto", f"< {umur} th", thn(v[1].payback_diskonto), thn(v[2].payback_diskonto)],
                  ["Profitability index", "> 1", n(v[1].pi, 2), n(v[2].pi, 2)],
                  ["Benefit-cost ratio", "> 1", n(v[1].bcr, 2), n(v[2].bcr, 2)],
                  ["DSCR minimum selama tenor", "≥ 1,0", n(dsc[1], 2), n(dsc[2], 2)],
                  ["Bantalan harga garam", "≥ 10%", pct(bantal[1], 1), pct(bantal[2], 1)]], {2, 3}, set()),
                ("tabel", "Status", ["Kriteria", "Versi 1", "Versi 2"],
                 [["NPV > 0 dan IRR > WACC", "Lulus" if lay[1] else "Tidak", "Lulus" if lay[2] else "Tidak"],
                  ["DSCR ≥ 1,0", *("Lulus" if (dsc[k] or 0) >= 1 else "Tidak" for k in (1, 2))],
                  ["Bantalan harga ≥ 10%", *("Lulus" if (bantal[k] or 0) >= 0.10 else "Tidak" for k in (1, 2))]], set(), set())]))

    # ---- 1 gambaran proyek
    iv, pr = d["investasi"], d["produksi"]
    tambah("b1", Hal("b1", "1 · Gambaran proyek", "Satu proyek dinilai dengan dua cara: pabrik referensi dan simulasi proses",
                     "Kedua versi memakai produksi, harga jual, pendanaan, dan pajak yang sama; perbedaannya ada pada CAPEX, kebutuhan "
                     "bahan & utilitas, R&M, dan penggantian membran.",
                     [("tabel", "Tabel 1.1 · Basis proyek", ["Parameter", "Nilai"],
                       [["Kapasitas garam", f"{n(inp[2].kapasitas_salt)} t/tahun"], ["Air tawar", f"{n(inp[2].kapasitas_air)} m³/tahun"],
                        ["Hari operasi · laju garam", f"{n(pr['hari_operasi'])} hari · {n(pr['laju_salt'], 1)} t/jam"],
                        ["Umur proyek", f"{umur} tahun"], ["WACC · pajak", f"{pct(wacc, 2)} · {pct(d['pajak_wacc']['pajak'], 0)}"],
                        ["Kurs", f"Rp {n(iv['kurs'])}/USD · Rp {n(iv['kurs_rmb'], 1)}/RMB"],
                        ["Harga garam · air (Th1)", f"Rp {n(harga_kg, 1)}/kg · Rp {n(pr['harga_air'] * 1e6)}/m³"]], set(), set()),
                      ("tabel", "Tabel 1.2 · Perbedaan inti dua versi", ["Aspek", "Versi 1 · Referensi", "Versi 2 · WaterTAP BOM"],
                       [["CAPEX", f"USD {n(iv['referensi_usd'] / 1e6)} juta × kurs", "pos non-BOM (six-tenths) + 6 pos BOM simulasi"],
                        ["Bahan & utilitas", f"{len(inp[1].bahan)} baris konsumsi pabrik referensi",
                         f"{len(inp[2].bahan)} baris dari neraca simulasi"],
                        ["R&M", f"{pct(inp[1].rm_pct, 2)} × CAPEX", f"pilihan {d['pil2']['pilihan_rm']} · {pct(inp[2].rm_pct, 2)} × CAPEX"],
                        ["Membran", "masuk persen R&M", f"pola {d['pil2']['pola_membran']} (umur {', '.join(map(str, d['pil2']['umur_membran']))} th)"]],
                       set(), set())]))

    # ---- 2 pasar
    ps = d.get("pasar", {})
    offt = ps.get("offtaker") or []
    blok2 = [("kpi", [(f"Rp {n(harga_kg, 1)}", "harga garam basis /kg", "inf"), (pct(pr["eskalasi_salt"], 1), "eskalasi harga garam", "neu"),
                      (pct(pr["utilisasi"], 0), "utilisasi produksi", "neu"),
                      (n(ps.get("kebutuhan_nasional") or 0), "kebutuhan nasional t/th", "neu" if ps.get("kebutuhan_nasional") else "warn")])]
    if offt:
        kol = list(offt[0].keys())
        blok2.append(("tabel", "Tabel 2.1 · Pembeli dan offtaker", kol, [[str(x.get(k) if x.get(k) is not None else "") for k in kol] for x in offt],
                      set(), set()))
    blok2.append(("catatan", "Catatan data", "Kebutuhan garam nasional dan volume impor belum diisi; pangsa pasar belum dapat dihitung."
                  if not ps.get("kebutuhan_nasional") else
                  f"Pangsa target {pct(inp[2].kapasitas_salt / ps['kebutuhan_nasional'], 1)} dari kebutuhan nasional.",
                  "warn" if not ps.get("kebutuhan_nasional") else "ok"))
    tambah("b2", Hal("b2", "2 · Pasar", "Harga jual dan penyerapan pasar menentukan pendapatan kedua versi",
                     "Harga dan volume dibaca dari katalog produk langkah 2; data pasar diisi tim bisnis di langkah 1.", blok2))

    # ---- 3 produk & pendapatan
    from core import fs_produk_katalog as kp
    from core import fs_desember as fd
    semua = d.get("produk") or kp.katalog_awal(d, fd.dasar(d).kapasitas_salt, fd.dasar(d).kapasitas_air)
    kat = [x for x in semua if x.get("cek") and (x.get("volume") or 0) > 0]
    b2v = v[2].baris
    tambah("b3", Hal("b3", "3 · Produk dan pendapatan", f"Pendapatan Th2 Rp {n(b2v['pendapatan'][t2])} juta dari garam dan air tawar",
                     "Pendapatan = volume × harga dipakai × eskalasi × utilisasi.",
                     [("tabel", "Tabel 3.1 · Produk dicentang", ["Produk", "Volume", "Harga dipakai", "Rp M/th"],
                       [[x["nama"], f"{n(x['volume'])} {'m³' if x.get('satuan') == 'm3' else 't'}", n(x.get("dipakai"), 1),
                         n(kp.rupiah(x) / 1e9, 1)] for x in kat] or [["(katalog bawaan kertas kerja)", "", "", ""]], {1, 2, 3}, set()),
                      ("batang", "Gambar 3.1 · Komposisi pendapatan Th2 (Rp juta)",
                       [("Garam", b2v["pendapatan_salt"][t2], n(b2v["pendapatan_salt"][t2]), "#0B6E7F"),
                        ("Air tawar", b2v["pendapatan_air"][t2], n(b2v["pendapatan_air"][t2]), "#3A93A3")])]))

    # ---- 4 teknologi
    bom = h.bom
    p = bom.param
    kel = [("Peralatan proses", sum(x.total for x in bom.equipment)), ("Bejana tekan", sum(x.total for x in bom.vessel)),
           ("Fasilitas pabrik", sum(x.total for x in bom.fasilitas)), ("Isi awal membran & cartridge", sum(x.total for x in bom.isi_awal)),
           ("Engineering MIEP", bom.rekap["rp_mie"])]
    tambah("b4", Hal("b4", "4 · Teknologi", f"Versi 2 memakai {nm_alur}",
                     f"Hasil simulasi WaterTAP ({meta.get('sumber_sim') or 'simulasi acuan kertas kerja'}) diterjemahkan menjadi daftar "
                     f"peralatan, membran, dan utilitas (Detail BOM).",
                     [("kpi", [(str(bom.N), "train paralel", "inf"), (n(bom.F, 3), "faktor plant F", "neu"),
                               (n(p.daya_kw), "daya kW", "neu"), (n(p.steam_t_thn), "uap t/tahun", "neu")]),
                      ("batang", "Gambar 4.1 · BOM CAPEX per kelompok (Rp juta)", [(k_, x, n(x / 1e6), "#0B6E7F") for k_, x in kel]),
                      ("tabel", "Tabel 4.1 · Biaya 1 set membran (Rp juta)", ["Tahap", "Biaya set", "Umur (th)"],
                       [[nm, n(s), str(u)] for nm, s, u in zip(("NF", "SWRO", "LSRRO/OARO"), p.set_membran, d["pil2"]["umur_membran"])],
                       {1, 2}, set())]))

    # ---- 5 kapasitas
    tambah("b5", Hal("b5", "5 · Kapasitas", f"Kapasitas rancangan {n(inp[2].kapasitas_salt)} t garam per tahun",
                     "Kapasitas = laju produksi × jam efektif operasi (rumus kertas kerja).",
                     [("tabel", "Tabel 5.1 · Kapasitas dan intensitas investasi", ["Parameter", "Versi 1", "Versi 2"],
                       [["Kapasitas garam (t/th)", n(inp[1].kapasitas_salt), n(inp[2].kapasitas_salt)],
                        ["Air tawar (m³/th)", n(inp[1].kapasitas_air), n(inp[2].kapasitas_air)],
                        ["Faktor skala terhadap desain", "1,000", n(h.p2.faktor_skala, 3)],
                        ["CAPEX per kapasitas (Rp juta per t/th)", n(inp[1].capex / inp[1].kapasitas_salt, 2),
                         n(inp[2].capex / inp[2].kapasitas_salt, 2)],
                        ["Tenaga kerja (orang)", n(inp[1].jumlah_tk), n(inp[2].jumlah_tk)]], {1, 2}, set())]))

    # ---- 6 investasi
    pra = {k: fh.rincian_pra(d, k, h.p2.input.bahan if k == 2 else inp[k].bahan, h.p2.kapasitas_salt) for k in (1, 2)}
    tambah("b6", Hal("b6", "6 · Investasi", f"Total investasi Th0: Versi 1 Rp {n(v[1].investasi / 1e6, 2)} T, Versi 2 Rp {n(v[2].investasi / 1e6, 2)} T",
                     "Investasi = CAPEX pabrik + biaya start-up / pra-proyek; didanai kredit investasi dan ekuitas.",
                     [("tabel", "Tabel 6.1 · Investasi (Rp juta)", ["Komponen", "Versi 1", "Versi 2"],
                       [["CAPEX pabrik", n(inp[1].capex), n(inp[2].capex)],
                        ["Konsultan & perizinan", n(pra[1]["total_konsultan"]), n(pra[2]["total_konsultan"])],
                        ["Bahan start-up", n(pra[1]["total_startup"]), n(pra[2]["total_startup"])],
                        ["Tim OCC + dinas", n(pra[1]["occ"]), n(pra[2]["occ"])],
                        ["Total investasi", n(v[1].investasi), n(v[2].investasi)],
                        ["Kredit investasi (KI)", n(v[1].kredit_ki), n(v[2].kredit_ki)],
                        ["Ekuitas", n(v[1].investasi - v[1].kredit_ki), n(v[2].investasi - v[2].kredit_ki)]], {1, 2}, {4}),
                      ("batang", "Gambar 6.1 · Rincian CAPEX Versi 2 (Rp juta)",
                       [(nm, x[3], n(x[3] / 1e6), "#0B6E7F" if "BOM" not in x[1] else "#3A93A3")
                        for nm, x in sorted(((x[0], x) for x in h.pos_v2), key=lambda y: -y[1][3])[:8]])]))

    # ---- 7 biaya operasi
    def komp(L):
        b = L.baris
        return [b["bahan_baku"][t2], b["handling"][t2], b["gaji"][t2], b["overhead"][t2], b["rm"][t2], b["asuransi"][t2],
                b["biaya_produksi"][t2], b["hpp"][t2] - b["biaya_produksi"][t2], b["pemasaran"][t2], b["admin"][t2], total_op(L)]
    nama7 = ["Bahan baku & utilitas", "Handling", "Gaji", "Overhead", "R&M (+ membran V2)", "Asuransi", "Biaya produksi",
             "Koreksi persediaan", "Pemasaran", "Administrasi", "Total biaya operasi"]
    k1, k2 = komp(v[1]), komp(v[2])
    tambah("b7", Hal("b7", "7 · Biaya operasi", f"Biaya operasi Th2 Versi 2 {'lebih tinggi' if k2[-1] > k1[-1] else 'lebih rendah'} "
                     f"Rp {n(abs(k2[-1] - k1[-1]))} juta per tahun",
                     "Rekap komponen pembentuk total biaya operasi tahun operasi 2 (kapasitas penuh).",
                     [("tabel", "Tabel 7.1 · Struktur biaya operasi Th2 (Rp juta)", ["Komponen", "Versi 1", "Versi 2", "Selisih"],
                       [[nm, n(a), n(b), n(b - a)] for nm, a, b in zip(nama7, k1, k2)], {1, 2, 3}, {6, 10}),
                      ("kpi", [(n(k1[-1] / (v[1].baris["produksi_salt"][t2] or 1), 2), "Rp juta/t · Versi 1", "neu"),
                               (n(k2[-1] / (v[2].baris["produksi_salt"][t2] or 1), 2), "Rp juta/t · Versi 2", "neu"),
                               (n(v[2].baris["harga_salt"][t2], 2), "harga garam Rp juta/t", "inf")])]))

    # ---- 8 utilitas & energi
    def tab_bahan(k):
        b = v[k].baris
        return [[x.nama, x.satuan, n(x.konsumsi, 4), n(x.harga * 1e6, 1), n(b[f"biaya_bahan_{i}"][t2])] for i, x in enumerate(inp[k].bahan)]
    tambah("b8", Hal("b8", "8 · Utilitas dan energi", "Listrik, uap, dan bahan kimia adalah pembeda utama biaya Versi 2",
                     "Konsumsi per ton garam × harga × produksi; Versi 2 dari neraca daya, panas, dan dosis hasil simulasi.",
                     [("tabel", "Tabel 8.1 · Bahan & utilitas Versi 1", ["Bahan", "Sat.", "Konsumsi/t", "Rp/sat.", "Biaya Th2"], tab_bahan(1),
                       {2, 3, 4}, set()),
                      ("tabel", "Tabel 8.2 · Bahan & utilitas Versi 2", ["Bahan", "Sat.", "Konsumsi/t", "Rp/sat.", "Biaya Th2"], tab_bahan(2),
                       {2, 3, 4}, set())]))

    # ---- 9 pendanaan
    ten = max(iv["tenor_ki"], iv["tenor_kmk"])
    tambah("b9", Hal("b9", "9 · Pendanaan", f"Kredit investasi {pct(iv['porsi_ki'], 0)} dengan tenor {iv['tenor_ki']} tahun",
                     "DSCR = arus kas bersih ÷ (angsuran KI + angsuran KMK + bunga) per tahun selama tenor (indikator turunan).",
                     [("tabel", "Tabel 9.1 · Struktur pembiayaan", ["Parameter", "Nilai"],
                       [["Porsi KI · bunga · tenor", f"{pct(iv['porsi_ki'], 0)} · {pct(iv['bunga_ki'], 1)} · {iv['tenor_ki']} th"],
                        ["Porsi KMK · bunga · tenor", f"{pct(iv['porsi_kmk'], 0)} · {pct(iv['bunga_kmk'], 1)} · {iv['tenor_kmk']} th"],
                        ["KI Versi 1 · Versi 2 (Rp juta)", f"{n(v[1].kredit_ki)} · {n(v[2].kredit_ki)}"]], set(), set()),
                      ("tabel", "Tabel 9.2 · DSCR per tahun", ["Tahun", "Versi 1", "Versi 2"],
                       [[f"Th {t}", n(a, 2), n(b, 2)] for t, a, b in zip(range(1, ten + 1), fh.dscr(v[1], ten), fh.dscr(v[2], ten))],
                       {1, 2}, set())]))

    # ---- 10 hasil keuangan
    th = [0, 1, 2, 3, 5, 10, 15, 20, umur]
    th = sorted(set(t for t in th if t <= umur))
    tambah("b10",
           Hal("b10", "10 · Hasil keuangan", f"NPV Versi 1 Rp {n(v[1].npv)} juta dan Versi 2 Rp {n(v[2].npv)} juta",
               "Indikator dihitung dari arus kas bersih 25 tahun dengan metode kertas kerja.",
               [("tabel", "Tabel 10.1 · Indikator kelayakan", ["Indikator", "Versi 1", "Versi 2"],
                 [[nm, (pct(getattr(v[1], k), 2) if k == "irr" else thn(getattr(v[1], k)) if "pay" in k or k == "pot"
                        else n(getattr(v[1], k), 2 if k in ("pi", "bcr") else 0)),
                   (pct(getattr(v[2], k), 2) if k == "irr" else thn(getattr(v[2], k)) if "pay" in k or k == "pot"
                    else n(getattr(v[2], k), 2 if k in ("pi", "bcr") else 0))] for k, nm, _, _ in fh.INDIKATOR], {1, 2}, set()),
                ("tabel", "Tabel 10.2 · Arus kas bersih dan kumulatif (Rp juta)", ["Tahun", "FCF V1", "Kumulatif V1", "FCF V2", "Kumulatif V2"],
                 [[f"Th {t}", n(v[1].baris["arus_kas"][t]), n(v[1].baris["kumulatif"][t]), n(v[2].baris["arus_kas"][t]),
                   n(v[2].baris["kumulatif"][t])] for t in th], {1, 2, 3, 4}, set())]),
           Hal("b10", "10 · Perhitungan NPV dan IRR", f"IRR {'melewati' if lay[2] else 'di bawah'} WACC {pct(wacc, 2)} pada Versi 2",
               "NPV = jumlah nilai kini arus kas bersih; IRR = tingkat diskonto yang membuat NPV nol. Tabel 10.4 menunjukkan NPV bila WACC berubah.",
               [("tabel", "Tabel 10.3 · Nilai kini arus kas (Rp juta)", ["Tahun", "Faktor diskonto", "PV V1", "PV V2"],
                 [[f"Th {t}", n(v[2].baris["faktor_diskonto"][t], 4), n(v[1].baris["pv"][t]), n(v[2].baris["pv"][t])] for t in th],
                 {1, 2, 3}, set()),
                ("tabel", "Tabel 10.4 · NPV pada WACC berbeda (Rp juta)", ["WACC", "NPV V1", "NPV V2"],
                 [[pct(w, 2), n(fh.npv_pada_wacc(v[1], w)), n(fh.npv_pada_wacc(v[2], w))]
                  for w in (wacc - 0.02, wacc - 0.01, wacc, wacc + 0.01, wacc + 0.02)], {1, 2}, set())]))

    # ---- 11 sensitivitas
    tor = sens["tornado"]
    langkah, grid = sens["dua"]
    tambah("b11",
           Hal("b11", "11 · Sensitivitas satu arah", f"{tor[2][0][0]} paling menentukan NPV Versi 2",
               "Setiap faktor diubah ±10% dan NPV dihitung ulang dengan mesin (bukan estimasi linear).",
               [("tabel", f"Tabel 11.{k} · Tornado NPV Versi {k} (Rp juta)", ["Faktor", "−10%", "+10%", "Rentang"],
                 [[nm, n(lo), n(hi), n(abs(hi - lo))] for nm, lo, hi in tor[k]], {1, 2, 3}, set()) for k in (1, 2)]
               + [("tabel", "Tabel 11.3 · Harga garam impas (NPV = 0)", ["Versi", "Faktor harga", "Harga impas", "Bantalan"],
                   [[f"Versi {k}", n(imp[k], 4), f"Rp {n(harga_kg * imp[k])}/kg" if imp[k] else "–", pct(bantal[k], 1)] for k in (1, 2)],
                   {1, 2, 3}, set())]),
           Hal("b11", "11 · Sensitivitas dua arah", "IRR Versi 2 terhadap harga garam dan total investasi",
               "Baris = perubahan total investasi; kolom = perubahan harga garam. Sel di atas WACC berarti layak.",
               [("tabel", "Tabel 11.4 · IRR Versi 2", ["Investasi \\ harga garam"] + [("+" if x > 0 else "") + pct(x, 0) for x in langkah],
                 [[("+" if dy > 0 else "") + pct(dy, 0)] + [pct(z, 1) for z in row] for dy, row in zip(langkah, grid)],
                 set(range(1, len(langkah) + 1)), set()),
                ("catatan", "Cara membaca", f"WACC {pct(wacc, 2)}. Sel dengan IRR lebih kecil dari WACC menunjukkan kombinasi yang membuat "
                                            "Versi 2 tidak layak.", "inf")]))

    # ---- 12 mutu model
    km = fh.koreksi_model()
    status = {}
    for x in km:
        s = str(x["status"]).split(" —")[0]
        status[s] = status.get(s, 0) + 1
    besar = sorted([x for x in km if x.get("delta_npv")], key=lambda x: -abs(x["delta_npv"]))[:8]
    tambah("b12", Hal("b12", "12 · Mutu model", f"Audit kertas kerja mencatat {len(km)} butir koreksi",
                      "Hasil audit rumus kertas kerja (sheet Koreksi Model). Dampak NPV dihitung terhadap model Versi 2.",
                      [("tabel", "Tabel 12.1 · Status butir audit", ["Status", "Jumlah"], [[s, str(c)] for s, c in status.items()], {1}, set()),
                       ("tabel", "Tabel 12.2 · Butir berdampak terbesar", ["No", "Kategori", "Masalah", "Δ NPV (Rp juta)"],
                        [[str(x["no"]), x["kategori"], str(x["masalah"])[:70], n(x["delta_npv"])] for x in besar] or [["–", "", "", ""]],
                        {3}, set())]))

    # ---- 13 risiko & peluang
    risiko = [f"{nm}: NPV Versi 2 berkisar Rp {n(min(lo, hi))} – {n(max(lo, hi))} juta untuk perubahan ±10%." for nm, lo, hi in tor[2][:4]]
    if bantal[2] is not None and bantal[2] < 0.10:
        risiko.append(f"Bantalan harga garam Versi 2 hanya {pct(bantal[2], 1)}: penurunan harga kecil sudah membuat NPV negatif.")
    if dsc[2] is not None and dsc[2] < 1:
        risiko.append(f"DSCR minimum Versi 2 {n(dsc[2], 2)}: struktur utang perlu tenor lebih panjang atau porsi ekuitas lebih besar.")
    peluang = ["Kontrak offtaker jangka panjang menurunkan risiko harga dan utilisasi.",
               "Penawaran vendor (membran, MVC, pompa) dapat menggantikan harga katalog BOM pada kolom Custom CAPEX.",
               "Harga uap dan listrik kawasan yang dikunci kontrak mengurangi ketidakpastian biaya Versi 2."]
    tambah("b13", Hal("b13", "13 · Risiko dan peluang", "Faktor dengan rentang NPV terbesar adalah risiko utama",
                      "Diturunkan dari hasil sensitivitas dan indikator pendanaan.",
                      [("butir", "Risiko", risiko), ("butir", "Peluang", peluang)]))

    # ---- 14 kesimpulan
    tambah("b14", Hal("b14", "14 · Kesimpulan kelayakan", putusan,
                      "Putusan memakai kriteria NPV > 0 dan IRR > WACC, dengan DSCR dan bantalan harga sebagai syarat tambahan.",
                      [("tabel", "Tabel 14.1 · Putusan", ["Versi", "NPV", "IRR", "Putusan"],
                        [[f"Versi {k}", n(v[k].npv), pct(v[k].irr, 2),
                          ("Layak bersyarat" if (dsc[k] or 0) < 1 or (bantal[k] or 0) < 0.10 else "Layak") if lay[k] else "Belum layak"]
                         for k in (1, 2)], {1, 2}, set()),
                       ("catatan", "Catatan", "Angka mengikuti kertas kerja Desember 26 dan simulasi WaterTAP; konfirmasi harga vendor, tarif "
                                              "utilitas, dan kontrak penjualan masih diperlukan.", "warn")]))

    # ---- 15 rekomendasi
    rek = ["Validasi harga utama (listrik, uap, bahan kimia, membran) dengan penawaran resmi dan masukkan ke kolom Custom.",
           "Kunci kontrak offtaker untuk volume dan harga garam rancangan."]
    if any((dsc[k] or 0) < 1 for k in (1, 2)):
        rek.append("Susun ulang pendanaan (tenor KI lebih panjang, masa tenggang, atau porsi ekuitas) agar DSCR ≥ 1,0.")
    if (bantal[2] or 0) < 0.10:
        rek.append("Cari penghematan biaya Versi 2 (energi, recovery, R&M) untuk menambah bantalan harga di atas 10%.")
    rek.append("Selesaikan butir audit model yang masih terbuka sebelum keputusan investasi.")
    tambah("b15", Hal("b15", "15 · Rekomendasi", "Lanjutkan ke validasi data sebelum keputusan investasi",
                      "Urutan langkah yang disarankan berdasarkan hasil bab 10–13.", [("butir", "Rekomendasi", rek)]))

    # ---- lampiran
    pw = d["pajak_wacc"]
    tambah("lampA", Hal("lampA", "Lampiran A", "Asumsi, metode, dan sumber", "",
                        [("tabel", "Tabel A.1 · Asumsi utama", ["Asumsi", "Nilai", "Sumber"],
                          [["Harga garam Th1", f"Rp {n(harga_kg, 1)}/kg", "Panduan E170"],
                           ["Harga air Th1", f"Rp {n(pr['harga_air'] * 1e6)}/m³", "Panduan E172"],
                           ["Eskalasi garam · air", f"{pct(pr['eskalasi_salt'], 1)} · {pct(pr['eskalasi_air'], 1)}", "Panduan E171, E173"],
                           ["Umur depresiasi · amortisasi", f"{pw['umur_depresiasi']} · {pw['umur_amortisasi']} th", "Panduan E246–E247"],
                           ["Pajak", pct(pw["pajak"], 0), "Panduan E245"], ["WACC", pct(wacc, 2), "Panduan (metode tulis/CAPM)"],
                           ["Asuransi · pemasaran · admin", f"{pct(d['biaya_lain']['asuransi_pct'], 1)} · {pct(d['biaya_lain']['pemasaran_pct'], 0)} · "
                            f"{pct(d['biaya_lain']['admin_pct'], 0)}", "Panduan biaya lain"],
                           ["Faktor instalasi equipment", f"opsi {d['pil2']['pilihan_instalasi']}", "Panduan U64:Z86"],
                           ["Simulasi proses", meta.get("sumber_sim") or "simulasi acuan", "WaterTAP 1.8.0"]], set(), set()),
                         ("p", "Metode: lini masa tahunan Th0–Th25 meniru sheet Panduan NPV-IRR-PP; Versi 2 memakai Detail BOM CAPEX/OPEX. "
                               "Mesin website diuji sama dengan Excel (selisih relatif ≤ 1e-9).")]))
    kol = ["Th", "Pendapatan", "Biaya operasi", "EBITDA", "EAT", "FCF"]
    tambah("lampC", *[Hal("lampC", "Lampiran C", f"Proyeksi keuangan 25 tahun · Versi {k}", "Rp juta.",
                          [("tabel", f"Tabel C.{k} · Versi {k}", kol,
                            [[str(t)] + [n(v[k].baris[x][t]) for x in ("pendapatan", "biaya_operasi", "ebitda", "eat", "arus_kas")]
                             for t in range(0, umur + 1)], {1, 2, 3, 4, 5}, set())]) for k in (1, 2)])
    return hal


# ---------------------------------------------------------------- PDF
class _PDF(FPDF):
    def __init__(self, judul: str, kaki: str = "Studi kelayakan · hasil perhitungan model, bukan desain detail"):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.judul_lap = judul
        self.kaki = kaki
        self.bagian = ""
        self.hal_sampul: set[int] = set()
        self.set_auto_page_break(True, margin=18)
        self.set_margins(18, 16, 18)
        for gaya, f in (("", "DejaVuSans.ttf"), ("B", "DejaVuSans-Bold.ttf"), ("I", "DejaVuSans-Oblique.ttf")):
            self.add_font("DejaVu", gaya, os.path.join(FONT_DIR, f))
        self.set_font("DejaVu", "", 9.5)

    def header(self):
        if self.page_no() in self.hal_sampul:
            return
        self.set_font("DejaVu", "", 7.5)
        self.set_text_color(*SLATE)
        self.cell(0, 5, self.judul_lap[:90], align="L")
        self.set_x(self.l_margin)
        self.cell(0, 5, self.bagian, align="R", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(*TEAL)
        self.line(self.l_margin, self.get_y() + 1, self.w - self.r_margin, self.get_y() + 1)
        self.ln(6)
        self.set_text_color(*INK)

    def footer(self):
        if self.page_no() in self.hal_sampul:
            return
        self.set_y(-12)
        self.set_font("DejaVu", "", 7.5)
        self.set_text_color(*SLATE)
        self.cell(0, 6, f"{self.kaki} · Hal. {self.page_no()}", align="C")


def _rgb(hex_: str) -> tuple[int, int, int]:
    hex_ = hex_.lstrip("#")
    return tuple(int(hex_[i:i + 2], 16) for i in (0, 2, 4))


def _pdf_sampul(pdf: _PDF, s: dict) -> None:
    pdf.set_auto_page_break(False)                      # sampul penuh satu halaman; teks kaki tidak memicu halaman baru
    pdf.set_fill_color(15, 62, 76)
    pdf.rect(0, 0, pdf.w, pdf.h, "F")
    pdf.set_fill_color(11, 110, 127)
    pdf.rect(0, pdf.h * 0.62, pdf.w, pdf.h * 0.38, "F")
    pdf.set_text_color(255, 255, 255)
    pdf.set_xy(22, 30)
    pdf.set_font("DejaVu", "B", 10)
    pdf.cell(0, 6, s.get("merek", "STUDI KELAYAKAN"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_xy(22, 70)
    pdf.set_font("DejaVu", "B", 24)
    pdf.multi_cell(pdf.w - 44, 11, s["judul"], align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(22)
    pdf.set_font("DejaVu", "", 13)
    pdf.multi_cell(pdf.w - 44, 7, s["sub"], align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(22)
    pdf.set_font("DejaVu", "", 9)
    pdf.multi_cell(pdf.w - 44, 5, s["catatan"], align="L", new_x="LMARGIN", new_y="NEXT")
    y = pdf.get_y() + 8
    w = (pdf.w - 44 - 8) / 3
    for i, (nilai, lbl) in enumerate(s["kpi"]):
        x = 22 + i * (w + 4)
        pdf.set_draw_color(120, 170, 182)
        pdf.set_fill_color(28, 84, 99)
        pdf.rect(x, y, w, 20, "DF")
        pdf.set_xy(x + 3, y + 3)
        pdf.set_font("DejaVu", "B", 13)
        pdf.cell(w - 6, 7, nilai)
        pdf.set_xy(x + 3, y + 11)
        pdf.set_font("DejaVu", "", 7)
        pdf.multi_cell(w - 6, 3.5, lbl, align="L")
    y = pdf.h - 62
    pdf.set_draw_color(180, 215, 222)
    pdf.line(22, y, pdf.w - 22, y)
    for i, (k, val) in enumerate(s["meta"]):
        x, yy = 22 + (i % 2) * ((pdf.w - 44) / 2), y + 4 + (i // 2) * 14
        pdf.set_xy(x, yy)
        pdf.set_font("DejaVu", "", 6.5)
        pdf.cell(0, 4, k.upper())
        pdf.set_xy(x, yy + 4)
        pdf.set_font("DejaVu", "B", 8)
        pdf.multi_cell((pdf.w - 44) / 2 - 4, 4, val, align="L")
    pdf.set_xy(22, pdf.h - 22)
    pdf.set_font("DejaVu", "I", 7.5)
    pdf.multi_cell(pdf.w - 44, 4, s["kaki"], align="L")
    pdf.set_text_color(*INK)
    pdf.set_auto_page_break(True, margin=18)


def _pdf_blok(pdf: _PDF, b) -> None:
    lebar = pdf.w - pdf.l_margin - pdf.r_margin
    jenis = b[0]
    if jenis == "kpi":
        k = len(b[1])
        w = (lebar - 3 * (k - 1)) / k
        if pdf.get_y() > pdf.h - 45:
            pdf.add_page()
        y = pdf.get_y()
        for i, (nilai, lbl, nada) in enumerate(b[1]):
            bg, fg = NADA.get(nada, NADA["neu"])
            x = pdf.l_margin + i * (w + 3)
            pdf.set_fill_color(*bg)
            pdf.rect(x, y, w, 18, "F")
            pdf.set_text_color(*fg)
            pdf.set_xy(x + 2.5, y + 2.5)
            pdf.set_font("DejaVu", "B", 11.5)
            pdf.cell(w - 5, 6, nilai)
            pdf.set_xy(x + 2.5, y + 9.5)
            pdf.set_font("DejaVu", "", 6.8)
            pdf.multi_cell(w - 5, 3.2, lbl, align="L")
        pdf.set_text_color(*INK)
        pdf.set_y(y + 22)
    elif jenis == "tabel":
        _, judul, kol, baris, angka, total = b
        if judul:
            if pdf.get_y() > pdf.h - 40:
                pdf.add_page()
            pdf.set_font("DejaVu", "B", 8.5)
            pdf.set_text_color(*TEAL)
            pdf.cell(0, 6, judul, new_x="LMARGIN", new_y="NEXT")
            pdf.set_text_color(*INK)
        panjang = [max([len(str(kol[j]))] + [len(str(r[j])) for r in baris]) for j in range(len(kol))]
        panjang = [min(max(p_, 6), 48) for p_ in panjang]
        pdf.set_font("DejaVu", "", 7.6 if len(kol) > 5 else 8.2)
        pdf.set_fill_color(247, 250, 251)
        pdf.set_draw_color(227, 232, 235)
        with pdf.table(col_widths=panjang, text_align=["RIGHT" if j in angka else "LEFT" for j in range(len(kol))],
                       headings_style=FontFace(emphasis="BOLD", color=(47, 76, 89), fill_color=(230, 241, 244)),
                       line_height=4.6, padding=1.2, borders_layout="HORIZONTAL_LINES", first_row_as_headings=True,
                       cell_fill_color=(250, 252, 252), cell_fill_mode="ROWS", width=lebar) as t:
            t.row([str(x) for x in kol])
            for i, r in enumerate(baris):
                gaya = FontFace(emphasis="BOLD", fill_color=(242, 246, 247)) if i in total else None
                t.row([str(x) for x in r], style=gaya)
        pdf.ln(3)
    elif jenis == "batang":
        _, judul, rows = b
        if pdf.get_y() > pdf.h - 20 - 6 * len(rows):
            pdf.add_page()
        pdf.set_font("DejaVu", "B", 8.5)
        pdf.set_text_color(*TEAL)
        pdf.cell(0, 6, judul, new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(*INK)
        m = max((abs(x[1]) for x in rows), default=1) or 1
        for lbl, nilai, teks, w in rows:
            y = pdf.get_y()
            pdf.set_font("DejaVu", "", 7.5)
            pdf.set_xy(pdf.l_margin, y)
            pdf.cell(52, 5, str(lbl)[:40])
            pdf.set_fill_color(237, 241, 243)
            pdf.rect(pdf.l_margin + 54, y + 1.2, lebar - 54 - 26, 2.8, "F")
            pdf.set_fill_color(*_rgb(w))
            pdf.rect(pdf.l_margin + 54, y + 1.2, (lebar - 80) * abs(nilai) / m, 2.8, "F")
            pdf.set_xy(pdf.w - pdf.r_margin - 24, y)
            pdf.set_font("DejaVu", "B", 7.5)
            pdf.cell(24, 5, teks, align="R", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)
    elif jenis == "butir":
        _, judul, daftar = b
        pdf.set_font("DejaVu", "B", 9)
        pdf.set_text_color(*TEAL)
        pdf.cell(0, 6, judul, new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(*INK)
        pdf.set_font("DejaVu", "", 8.6)
        for teks in daftar:
            pdf.set_x(pdf.l_margin + 2)
            pdf.multi_cell(lebar - 2, 4.6, f"•  {teks}", align="L", new_x="LMARGIN", new_y="NEXT")
            pdf.ln(0.8)
        pdf.ln(2)
    elif jenis == "catatan":
        _, judul, teks, nada = b
        bg, fg = NADA.get(nada, NADA["neu"])
        pdf.set_fill_color(*bg)
        pdf.set_text_color(*fg)
        pdf.set_font("DejaVu", "B", 8.6)
        pdf.multi_cell(lebar, 5, f"  {judul}", fill=True, align="L", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("DejaVu", "", 8.4)
        pdf.multi_cell(lebar, 4.6, teks, fill=True, padding=(0.5, 2.5, 2.5, 2.5), align="L", new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(*INK)
        pdf.ln(3)
    elif jenis == "p":
        pdf.set_font("DejaVu", "", 8.8)
        pdf.multi_cell(lebar, 4.8, b[1], align="L", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)


def buat_pdf(halaman: list[Hal], judul: str, kaki: str | None = None) -> bytes:
    pdf = _PDF(judul, kaki) if kaki else _PDF(judul)
    for h in halaman:
        pdf.bagian = h.bagian
        if h.sampul:
            pdf.hal_sampul.add(pdf.page_no() + 1)
        pdf.add_page()
        if h.sampul:
            _pdf_sampul(pdf, h.sampul)
            continue
        lebar = pdf.w - pdf.l_margin - pdf.r_margin
        pdf.set_font("DejaVu", "B", 7.5)
        pdf.set_text_color(*TEAL)
        pdf.cell(0, 5, h.bagian.upper(), new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(*INK)
        pdf.set_font("DejaVu", "B", 15)
        pdf.multi_cell(lebar, 7.2, h.judul, align="L", new_x="LMARGIN", new_y="NEXT")
        if h.lead:
            pdf.ln(1)
            pdf.set_font("DejaVu", "", 9.2)
            pdf.set_text_color(*SLATE)
            pdf.multi_cell(lebar, 5, h.lead, align="L", new_x="LMARGIN", new_y="NEXT")
            pdf.set_text_color(*INK)
        pdf.ln(3)
        for b in h.blok:
            _pdf_blok(pdf, b)
    return bytes(pdf.output())


# ---------------------------------------------------------------- pratinjau HTML (A4, rasio 210 : 297)
CSS = """
.a4w{max-height:980px;overflow-y:auto;background:#E9EEF0;border-radius:12px;padding:16px}
.a4{width:100%;max-width:760px;margin:0 auto 18px;aspect-ratio:210/297;background:#fff;box-shadow:0 2px 10px rgba(20,33,43,.12);
  padding:5.5% 6.5%;box-sizing:border-box;overflow:hidden;font-family:Inter,system-ui,sans-serif;color:#14212B;position:relative}
.a4 .rh{display:flex;justify-content:space-between;font-size:9px;color:#5B6B76;border-bottom:1px solid #0B6E7F;padding-bottom:4px;margin-bottom:14px}
.a4 .sec{font-size:9.5px;font-weight:700;letter-spacing:.08em;color:#0B6E7F;text-transform:uppercase}
.a4 h3{font-size:19px;line-height:1.25;margin:4px 0 6px;font-weight:700}
.a4 .lead{font-size:11px;color:#5B6B76;line-height:1.5;margin-bottom:10px}
.a4 .kp{display:flex;gap:6px;margin:8px 0 10px}.a4 .kp div{flex:1;border-radius:6px;padding:6px 8px}
.a4 .kp b{display:block;font-size:14px}.a4 .kp span{font-size:8.5px}
.a4 .tj{font-size:10px;font-weight:700;color:#0B6E7F;margin:8px 0 3px}
.a4 table{width:100%;border-collapse:collapse;font-size:9.2px;margin-bottom:8px}
.a4 th{background:#E6F1F4;color:#2F4C59;text-align:left;padding:3px 5px}.a4 td{padding:3px 5px;border-bottom:1px solid #EDF1F3}
.a4 td.n,.a4 th.n{text-align:right}.a4 tr.t td{font-weight:700;background:#F2F6F7}
.a4 ul{margin:2px 0 8px 16px;padding:0;font-size:10.2px;line-height:1.45}
.a4 .ct{border-radius:6px;padding:7px 9px;font-size:10px;line-height:1.45;margin:6px 0 8px}
.a4 .bt{display:grid;grid-template-columns:38% 1fr 70px;gap:3px 8px;font-size:9.5px;align-items:center;margin-bottom:8px}
.a4 .bt i{display:block;height:6px;border-radius:3px}.a4 .bt .r{text-align:right;font-weight:700}
.a4 .pg{position:absolute;bottom:2.5%;left:0;right:0;text-align:center;font-size:8.5px;color:#5B6B76}
.a4.cv{background:linear-gradient(160deg,#0F3E4C 0%,#0F3E4C 55%,#0B6E7F 100%);color:#fff}
.a4.cv .br{font-size:11px;font-weight:700;letter-spacing:.12em}.a4.cv h2{font-size:28px;line-height:1.2;margin:22% 0 6px}
.a4.cv .s{font-size:15px}.a4.cv .c{font-size:10.5px;opacity:.85;margin-top:6px;line-height:1.45}
.a4.cv .ck{display:flex;gap:8px;margin-top:18px}.a4.cv .ck div{flex:1;border:1px solid rgba(255,255,255,.35);border-radius:8px;padding:8px;
  background:rgba(255,255,255,.08)}.a4.cv .ck b{display:block;font-size:17px}.a4.cv .ck span{font-size:9px;opacity:.85}
.a4.cv .mt{position:absolute;left:6.5%;right:6.5%;bottom:11%;border-top:1px solid rgba(255,255,255,.4);padding-top:8px;display:grid;
  grid-template-columns:1fr 1fr;gap:8px 16px}.a4.cv .mt span{display:block;font-size:8px;letter-spacing:.08em;opacity:.8}
.a4.cv .mt b{font-size:10px}.a4.cv .ft{position:absolute;left:6.5%;right:6.5%;bottom:4%;font-size:9px;font-style:italic;opacity:.85}
"""
_HEX = {k: ("#%02x%02x%02x" % v[0], "#%02x%02x%02x" % v[1]) for k, v in NADA.items()}


def _e(x) -> str:
    return html.escape(str(x))


def _html_blok(b) -> str:
    j = b[0]
    if j == "kpi":
        return '<div class="kp">' + "".join(f'<div style="background:{_HEX.get(nd, _HEX["neu"])[0]};color:{_HEX.get(nd, _HEX["neu"])[1]}">'
                                            f'<b>{_e(v)}</b><span>{_e(l)}</span></div>' for v, l, nd in b[1]) + "</div>"
    if j == "tabel":
        _, judul, kol, baris, angka, total = b
        th = "".join(f'<th class="{"n" if i in angka else ""}">{_e(k)}</th>' for i, k in enumerate(kol))
        tr = "".join(f'<tr class="{"t" if i in total else ""}">' + "".join(f'<td class="{"n" if c in angka else ""}">{_e(x)}</td>'
                                                                       for c, x in enumerate(r)) + "</tr>" for i, r in enumerate(baris))
        return (f'<div class="tj">{_e(judul)}</div>' if judul else "") + f"<table><tr>{th}</tr>{tr}</table>"
    if j == "batang":
        m = max((abs(x[1]) for x in b[2]), default=1) or 1
        return (f'<div class="tj">{_e(b[1])}</div><div class="bt">' + "".join(
            f'<span>{_e(l)}</span><span style="background:#EDF1F3;border-radius:3px"><i style="width:{abs(v) / m * 100:.1f}%;background:{w}"></i>'
            f'</span><span class="r">{_e(t)}</span>' for l, v, t, w in b[2]) + "</div>")
    if j == "butir":
        return f'<div class="tj">{_e(b[1])}</div><ul>' + "".join(f"<li>{_e(x)}</li>" for x in b[2]) + "</ul>"
    if j == "catatan":
        bg, fg = _HEX.get(b[3], _HEX["neu"])
        return f'<div class="ct" style="background:{bg};color:{fg}"><b>{_e(b[1])}</b><br>{_e(b[2])}</div>'
    if j == "p":
        return f'<p style="font-size:10.5px;line-height:1.5">{_e(b[1])}</p>'
    return ""


def html_pratinjau(halaman: list[Hal], judul: str) -> str:
    out = []
    for i, h in enumerate(halaman, start=1):
        if h.sampul:
            s = h.sampul
            out.append(f'<div class="a4 cv"><div class="br">{_e(s.get("merek", "STUDI KELAYAKAN"))}</div><h2>{_e(s["judul"])}</h2><div class="s">{_e(s["sub"])}</div>'
                       f'<div class="c">{_e(s["catatan"])}</div><div class="ck">'
                       + "".join(f"<div><b>{_e(v)}</b><span>{_e(l)}</span></div>" for v, l in s["kpi"]) + '</div><div class="mt">'
                       + "".join(f"<div><span>{_e(k.upper())}</span><b>{_e(v)}</b></div>" for k, v in s["meta"])
                       + f'</div><div class="ft">{_e(s["kaki"])}</div></div>')
            continue
        out.append(f'<div class="a4"><div class="rh"><span>{_e(judul[:80])}</span><span>{_e(h.bagian)}</span></div>'
                   f'<div class="sec">{_e(h.bagian)}</div><h3>{_e(h.judul)}</h3>'
                   + (f'<div class="lead">{_e(h.lead)}</div>' if h.lead else "")
                   + "".join(_html_blok(b) for b in h.blok) + f'<div class="pg">Hal. {i}</div></div>')
    return f'<style>{CSS}</style><div class="a4w">{"".join(out)}</div>'


def tanggal_id(t: datetime.date | None = None) -> str:
    t = t or datetime.date.today()
    bulan = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]
    return f"{t.day} {bulan[t.month - 1]} {t.year}"
