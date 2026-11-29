"""Excel perhitungan equipment untuk skenario rantai yang sudah dijalankan.

Tiap tahap satu sheet: INPUT → PERHITUNGAN → OUTPUT → JUMLAH EQUIPMENT → BIAYA → PEMERIKSAAN.
Rumus Excel hidup memakai nama sel (mis. =nf_Qf/3600*nf_dP*100000/nf_eta/1000) dan kolom
"WaterTAP (website)" berisi hasil model aplikasi sebagai pembanding. Semua angka diambil dari
hasil run (HasilTahap.detail, lihat core/detail_model.py), sehingga workbook mengikuti kasus apa pun
yang dijalankan di aplikasi.
"""
from __future__ import annotations

import io
import re
from datetime import datetime
from decimal import Decimal

from core import rantai as rn
from core.detail_model import ION_NF
from core.ekonomi import hitung_plant

INTI = ("NF_LAUT", "RO_PX", "LSRRO", "MVC", "KRISTAL_WT")
ZO_DIDUKUNG = ("KOAG_ZO", "CLARIFIER_ZO", "UF_ZO", "ANTISKALAN_ZO")


def susunan(r: rn.HasilRantai) -> tuple[list, list]:
    """(tahap pretreatment zero-order di depan, tahap sisanya) — tahap 'lewati' diabaikan."""
    tahap = [h for h in r.tahap if not rn.lewati(h.model_id)]
    pt = []
    while tahap and tahap[0].model_id in ZO_DIDUKUNG:
        pt.append(tahap.pop(0))
    return pt, tahap


def alasan_tidak_didukung(r: rn.HasilRantai) -> str | None:
    """None bila skenario bisa dibuatkan Excel; selain itu alasan (Bahasa Indonesia)."""
    if not r.sukses:
        return "Rantai belum berhasil dihitung."
    pt, inti = susunan(r)
    if tuple(h.model_id for h in inti) != INTI:
        return ("Excel perhitungan tersedia untuk susunan: [pretreatment zero-order — koagulasi-flokulasi, clarifier, UF, "
                "antiscalant + cartridge; opsional, urutan bebas] → NF → SWRO + pressure exchanger → LSRRO → MVC → "
                "Crystallizer WaterTAP. Susunan skenario ini: "
                + " → ".join(f"{h.posisi}. {rn.MODEL[h.model_id].singkat}" for h in r.tahap) + ".")
    if any(getattr(h, "detail", None) is None for h in pt + inti):
        return "Detail model belum tersedia untuk hasil ini — klik **Jalankan** sekali lagi lalu buat Excel."
    return None


# ================================================================== gaya
def _gaya():
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    f = "Arial"
    tipis = Side(style="thin", color="BFBFBF")
    return {
        "N": Font(name=f, size=10), "B": Font(name=f, size=10, bold=True), "IN": Font(name=f, size=10, color="0000FF"),
        "LINK": Font(name=f, size=10, color="008000"), "HEAD": Font(name=f, size=10, bold=True, color="FFFFFF"),
        "TITLE": Font(name=f, size=14, bold=True, color="1F4E78"), "SUB": Font(name=f, size=10, italic=True, color="595959"),
        "SEC": Font(name=f, size=11, bold=True, color="1F4E78"), "NOTE": Font(name=f, size=9, italic=True, color="595959"),
        "SUBB": Font(name=f, size=10, bold=True, italic=True, color="1F4E78"),
        "fIN": PatternFill("solid", fgColor="FFF2CC"), "fWT": PatternFill("solid", fgColor="FCE4D6"),
        "fOUT": PatternFill("solid", fgColor="E2EFDA"), "fHEAD": PatternFill("solid", fgColor="1F4E78"),
        "fSEC": PatternFill("solid", fgColor="D9E1F2"), "fKUNING": PatternFill("solid", fgColor="FFE699"),
        "fMERAH": PatternFill("solid", fgColor="F8CBAD"),
        "GARIS": Border(left=tipis, right=tipis, top=tipis, bottom=tipis),
        "WRAP": Alignment(wrap_text=True, vertical="top"), "TENGAH": Alignment(horizontal="center", vertical="top", wrap_text=True),
        "ATAS": Alignment(vertical="top"), "KIRI": Alignment(horizontal="left"),
    }


F0, F1, F2, F3, F4, F5 = "#,##0", "#,##0.0", "#,##0.00", "0.000", "0.0000", "0.00000"
FP, FP1, FE = "0.00%", "0.0%", "0.000E+00"
LEBAR = {"A": 5, "B": 40, "C": 13, "D": 48, "E": 16, "F": 13, "G": 16, "H": 16, "I": 10, "J": 60, "K": 14, "L": 14, "M": 12}


# ---------------------------------------------- potongan rumus (korelasi WaterTAP)
def piosm(w, tk):
    """Tekanan osmotik NaCl WaterTAP (bar): π = i·φ(w)·molalitas·ρ_w·R·T."""
    return f"2*(c_o0+c_o1*{w}+c_o2*{w}^2)*({w}/(1-{w})/(c_MW/1000))*c_rhow*c_R*{tk}/1E5"


def w_dari_C(c):
    return f"(-c_d0+SQRT(c_d0^2+4*c_d1*{c}))/(2*c_d1)"


def dhvap(t):
    return f"(c_h0+c_h1*{t}+c_h2*{t}^2+c_h3*{t}^3+c_h4*{t}^4)"


def hw(t):
    return f"(c_w0+c_w1*{t}+c_w2*{t}^2+c_w3*{t}^3)"


def hv(t):
    return f"({hw(t)}+{dhvap(t)})/1000"


def tsat(p_kpa):
    return f"(c_t0+c_t1/(LN({p_kpa}/c_t2)+c_t3))"


def chen(a, b):
    return f"(({a})*({b})*(({a})+({b}))/2)^(1/3)"


def _kali(x, k):
    return None if x is None else x * k


# ================================================================== lembar
class Lembar:
    KOL = ["No", "Parameter", "Simbol", "Rumus / persamaan", "Nilai", "Satuan", "Total plant", "WaterTAP (website)", "Selisih",
           "Keterangan / sumber"]

    def __init__(self, buku, nama, judul, sub):
        self.b, self.g, self.nama = buku, buku.g, nama
        self.ws = buku.wb.create_sheet(nama)
        self.ws.sheet_view.showGridLines = False
        for col, w in LEBAR.items():
            self.ws.column_dimensions[col].width = w
        self.ws["A1"], self.ws["A1"].font = judul, self.g["TITLE"]
        self.ws["A2"], self.ws["A2"].font = sub, self.g["SUB"]
        self.r, self.no, self.sel = 4, 0, []
        ps = self.ws.page_setup
        ps.orientation, ps.fitToWidth, ps.fitToHeight = "landscape", 1, 0
        self.ws.sheet_properties.pageSetUpPr.fitToPage = True

    def namai(self, nama, sel):
        self.b.namai(nama, self.nama, sel)

    def sel_kepala(self, r, kolom, tinggi=28):
        for i, teks in enumerate(kolom, start=1):
            c = self.ws.cell(r, i, teks)
            c.font, c.fill, c.alignment, c.border = self.g["HEAD"], self.g["fHEAD"], self.g["TENGAH"], self.g["GARIS"]
        self.ws.row_dimensions[r].height = tinggi

    def bagian(self, teks, catatan=""):
        self.r += 1
        self.ws.cell(self.r, 1, teks).font = self.g["SEC"]
        for col in range(1, 11):
            self.ws.cell(self.r, col).fill = self.g["fSEC"]
        if catatan:
            self.r += 1
            n = self.ws.cell(self.r, 2, catatan)
            n.font, n.alignment = self.g["NOTE"], self.g["WRAP"]
            self.ws.merge_cells(start_row=self.r, start_column=2, end_row=self.r, end_column=10)
            self.ws.row_dimensions[self.r].height = 15 * max(1, len(catatan) // 150 + 1)
        self.r += 1

    def kepala(self, kolom=None):
        self.sel_kepala(self.r, kolom or self.KOL)
        self.r += 1

    def sub(self, teks):
        self.ws.cell(self.r, 2, teks).font = self.g["SUBB"]
        self.r += 1

    def baris(self, nama, param, simbol, rumus, nilai, satuan="", jenis="f", wt=None, ket="", total=None, fmt=F2):
        """jenis: in (input), wt (parameter dari solusi WaterTAP), link (sheet lain), f (rumus), out (output utama)."""
        g, ws, r = self.g, self.ws, self.r
        self.no += 1
        isi = [self.no, param, simbol, rumus, nilai, satuan, None, wt, None, ket]
        if total == "F":
            isi[6] = f"=E{r}*b_F"
        elif total == "N":
            isi[6] = f"=E{r}*b_N"
        if wt is not None:
            isi[8] = f'=IFERROR(E{r}/H{r}-1,"")'
            self.sel.append(f"I{r}")
        for i, x in enumerate(isi, start=1):
            if i in (2, 3, 4, 6, 10) and isinstance(x, str) and x.startswith("="):
                x = " " + x                       # teks, bukan rumus
            c = ws.cell(r, i, x)
            c.font, c.border = g["N"], g["GARIS"]
            c.alignment = g["WRAP"] if i in (2, 4, 10) else g["ATAS"]
        e = ws.cell(r, 5)
        for col in (5, 7, 8):
            ws.cell(r, col).number_format = fmt
        ws.cell(r, 9).number_format = FP
        ws.cell(r, 1).alignment = g["TENGAH"]
        if jenis == "in":
            e.font, e.fill = g["IN"], g["fIN"]
        elif jenis == "wt":
            e.font, e.fill = g["IN"], g["fWT"]
        elif jenis == "link":
            e.font = g["LINK"]
        elif jenis == "out":
            e.font, e.fill = g["B"], g["fOUT"]
        if nama:
            self.namai(nama, f"E{r}")
        n = max(len(str(param)) / 38, len(str(rumus)) / 46, len(str(ket)) / 58, 1)
        ws.row_dimensions[r].height = 13.5 * min(6, int(n + 0.999))
        self.r += 1

    def catatan(self, teks, tinggi=None):
        c = self.ws.cell(self.r, 2, teks)
        c.font, c.alignment = self.g["N"], self.g["WRAP"]
        self.ws.merge_cells(start_row=self.r, start_column=2, end_row=self.r, end_column=10)
        self.ws.row_dimensions[self.r].height = tinggi or 14 * max(1, len(teks) // 170 + 1)
        self.r += 1

    def selesai(self):
        from openpyxl.formatting.rule import FormulaRule

        for sel in self.sel:
            for batas, isi in ((0.05, self.g["fMERAH"]), (0.01, self.g["fKUNING"])):
                self.ws.conditional_formatting.add(sel, FormulaRule(
                    formula=[f"AND(ISNUMBER({sel}),ABS({sel})>{batas})"], fill=isi, stopIfTrue=True))
        self.ws.freeze_panes = "C4"


class Buku:
    def __init__(self):
        import openpyxl

        self.wb = openpyxl.Workbook()
        self.wb.remove(self.wb.active)
        self.g = _gaya()
        self._nama: set[str] = set()
        # nomor tahap (posisi rantai) & nama sheet; diisi buat_excel()
        self.no = {"nf": 1, "ro": 2, "ls": 3, "mv": 4, "kr": 5}
        self.lembar = {"basis": "0 Basis", "nf": "1 NF", "ro": "2 SWRO", "ls": "3 LSRRO", "mv": "4 MVC", "kr": "5 Kristalisasi",
                       "ek": "6 Ekonomi", "rs": "7 Ringkasan", "bom": "8 BOM", "src": "9 Sumber harga"}
        self.pt: list = []            # HasilTahap pretreatment zero-order (urut)

    def namai(self, nama, lembar, sel):
        from openpyxl.workbook.defined_name import DefinedName

        if nama.lower() in self._nama:                 # nama Excel tidak membedakan huruf besar/kecil
            raise ValueError(f"nama sel ganda: {nama}")
        self._nama.add(nama.lower())
        kol = "".join(ch for ch in sel if ch.isalpha())
        self.wb.defined_names[nama] = DefinedName(nama, attr_text=f"'{lembar}'!${kol}${sel[len(kol):]}")

    def simpan(self) -> bytes:
        pola = re.compile(r"(?<![A-Za-z_\d.])(\d+(?:\.\d+)?)E([+-]?\d+)")
        for ws in self.wb.worksheets:
            for row in ws.iter_rows():
                for c in row:
                    if isinstance(c.value, str) and c.value.startswith("="):
                        c.value = pola.sub(lambda m: format(Decimal(m.group(0)).normalize(), "f"), c.value)
        self.wb.calculation.fullCalcOnLoad = True
        buf = io.BytesIO()
        self.wb.save(buf)
        return buf.getvalue()


# ================================================================== sheet
def _basis(bk, r, sk, P):
    B = Lembar(bk, bk.lembar["basis"], "0 · Basis desain: air laut, target produksi, faktor plant, konstanta",
               f"Semua tahap dihitung per 1 train-basis ({r.umpan.debit:,.0f} m³/jam air laut) lalu dikalikan faktor plant F "
               "agar produksi NaCl = target. Sel kuning = input pengguna.")
    B.bagian("A. INPUT — DATA ION AIR LAUT (dari skenario)")
    B.kepala()
    c_gL = r.umpan.konsentrasi_g_L
    komp = dict(r.umpan.komposisi)
    ion = [("Na", "Na⁺", "Na_+", 22.99, 1), ("K", "K⁺", "K_+", 39.10, 1), ("Ca", "Ca²⁺", "Ca_2+", 40.08, 2),
           ("Mg", "Mg²⁺", "Mg_2+", 24.305, 2), ("SO4", "SO₄²⁻", "SO4_2-", 96.06, -2), ("HCO3", "HCO₃⁻", "HCO3_-", 61.02, -1),
           ("Cl", "Cl⁻", "Cl_-", 35.45, -1)]
    for kode, lbl, wid, mw, z in ion:
        B.baris(f"b_C_{kode}", f"Konsentrasi {lbl}", f"C_{kode}", "data air laut skenario", round(komp.get(wid, 0) * c_gL * 1000, 4),
                "mg/L", "in", ket=f"MW {mw} g/mol, muatan {z:+d}", fmt=F0)
    meq = "+".join(f"{z}*b_C_{kd}/{mw}" for kd, _, _, mw, z in ion[:-1])
    B.baris(None, "Cl⁻ menurut neraca muatan (cek)", "", "C_Cl = 35,45 · Σ(z_i·C_i/MW_i) ion lain", f"=({meq})*35.45", "mg/L",
            ket="Pembanding: Cl⁻ yang dipakai di atas sebaiknya ≈ nilai ini", fmt=F0)
    B.baris("b_TDS", "TDS dari jumlah ion", "TDS", "TDS = Σ C_i", "=" + "+".join(f"b_C_{kd}" for kd, *_ in ion), "mg/L", "f",
            c_gL * 1000, (f"TDS terukur lab {sk.tds_terukur_mg_L:,.0f} mg/L (info; aplikasi memakai jumlah ion)"
                          if sk.tds_terukur_mg_L else ""), fmt=F0)
    for kode, lbl, wid, *_ in ion:
        B.baris(f"b_x_{kode}", f"Fraksi massa {lbl} dalam TDS", f"x_{kode}", f"x = C_{kode} / TDS", f"=b_C_{kode}/b_TDS", "-",
                wt=komp.get(wid, 0), fmt=F5)
    B.baris("b_fNaCl", "Fraksi TDS yang dapat menjadi NaCl", "f_NaCl", "f = min(x_Na/22,99 ; x_Cl/35,45) × 58,44",
            "=MIN(b_x_Na/22.99,b_x_Cl/35.45)*58.44", "-", wt=r.umpan.fraksi_nacl_tds(), ket="Dibatasi ion yang lebih sedikit", fmt=F4)

    B.bagian("B. INPUT — BASIS TRAIN & TARGET")
    B.kepala()
    B.baris("b_Q", "Debit air laut per train-basis", "Q_sw", "kapasitas 1 train (skenario)", r.umpan.debit, "m³/jam", "in", total="F",
            fmt=F1)
    B.baris("b_rho", "Densitas air laut", "ρ_sw", "asumsi aplikasi", round(r.umpan.massa_kg_jam / r.umpan.debit, 4), "kg/m³", "in", fmt=F1)
    B.baris("b_mtds", "Laju TDS masuk", "ṁ_TDS", "ṁ_TDS = TDS[g/L] × Q", "=b_TDS/1000*b_Q", "kg/jam", wt=r.umpan.tds_kg_jam, total="F",
            fmt=F1)
    B.baris("b_mw", "Laju air masuk", "ṁ_w", "ṁ_w = ρ·Q − ṁ_TDS", "=b_rho*b_Q-b_mtds", "kg/jam", wt=r.umpan.air_kg_jam, total="F",
            fmt=F1)
    B.baris("b_TSS", "TSS air laut (padatan tersuspensi)", "TSS", "data skenario (ASUMSI bila tidak diukur)", sk.konfig.tss_mg_L, "mg/L",
            "in", ket="Disisihkan unit pretreatment; di luar TDS & massa larutan", fmt=F1)
    B.baris("b_mtss", "Laju TSS masuk", "ṁ_TSS", "ṁ_TSS = TSS × Q / 1000", "=b_TSS*b_Q/1000", "kg/jam", wt=r.umpan.tss_kg_jam,
            total="F", fmt=F3)
    B.baris("b_target", "Target produksi NaCl", "P_NaCl", "input proyek", sk.target_nacl_t_thn, "t/tahun", "in", fmt=F0)
    B.baris("b_jam", "Jam operasi plant", "t_op", "input proyek", sk.ekonomi.jam_operasi, "jam/tahun", "in", fmt=F0)

    B.bagian("C. FAKTOR PLANT & JUMLAH TRAIN", "Rantai linear terhadap debit (modul identik paralel), sehingga hasil per "
             f"train-basis cukup dikalikan F. Produksi kristal per train-basis diambil dari sheet {bk.lembar['kr']}.")
    B.kepala()
    B.baris("b_F", "Faktor plant", "F", "F = (P_NaCl / t_op) / ṁ_kristal,basis", "=(b_target/b_jam)/(kr_cr/1000)", "×", "out", P.faktor,
            "Pengali dari 1 train-basis ke plant penuh", fmt=F4)
    B.baris("b_Qplant", "Kebutuhan air laut plant", "Q_plant", "Q_plant = Q_sw × F", "=b_Q*b_F", "m³/jam", "out",
            P.debit_air_laut_m3_jam, fmt=F1)
    B.baris("b_N", "Jumlah train", "N", "N = ROUNDUP(F)", "=MAX(1,ROUNDUP(b_F-1E-9,0))", "train", "out", P.jumlah_train, fmt=F0)
    B.baris("b_beban", "Beban tiap train terhadap train-basis", "F/N", "beban = F / N", "=b_F/b_N", "-",
            ket="Ukuran equipment per train aktual = nilai basis × beban", fmt=FP1)

    B.bagian("D. KONSTANTA & KORELASI (sama dengan WaterTAP 1.8.0)")
    B.kepala()
    for nm, p, s, val, sat, ket in [
        ("c_R", "Konstanta gas", "R", 8.314462618, "J/(mol·K)", ""),
        ("c_g", "Percepatan gravitasi", "g", 9.80665, "m/s²", ""),
        ("c_MW", "Massa molar NaCl", "MW", 58.44, "g/mol", "WaterTAP NaCl_prop_pack"),
        ("c_rhow", "Densitas air (rumus osmotik & fluks)", "ρ_w", 1000, "kg/m³", "WaterTAP"),
        ("c_Patm", "Tekanan atmosfer", "P_atm", 1.01325, "bar", ""),
        ("c_jamWT", "Jam per tahun versi WaterTAP (365,25 hari)", "", 8766, "jam", "biaya aliran tahunan WaterTAP"),
        ("c_CE01", "CEPCI 2001", "", 394.3, "-", "konversi mata uang WaterTAP"),
        ("c_CE07", "CEPCI 2007", "", 525.4, "-", ""),
        ("c_CE18", "CEPCI 2018 (mata uang dasar WaterTAP)", "", 603.1, "-", ""),
        ("c_CE20", "CEPCI 2020", "", 596.2, "-", ""),
        ("c_gal", "Galon AS per m³", "", 264.172052, "gal/m³", "konversi kurva biaya zero-order"),
        ("c_lb", "Pound per kg", "", 2.20462262, "lb/kg", ""),
        ("c_d0", "Densitas NaCl: konstanta", "ρ = d0 + d1·w", 995, "kg/m³", "Bartholomew dkk. (WaterTAP)"),
        ("c_d1", "Densitas NaCl: koefisien w", "", 756, "kg/m³", ""),
        ("c_o0", "Koefisien osmotik φ: a0", "φ = a0 + a1·w + a2·w²", 0.918, "-", "WaterTAP NaCl_prop_pack"),
        ("c_o1", "Koefisien osmotik φ: a1", "", 0.0889, "-", ""),
        ("c_o2", "Koefisien osmotik φ: a2", "", 4.92, "-", ""),
        ("c_h0", "Kalor laten Δh_vap: b0", "Δh = Σ b_n·tⁿ (t °C)", 2.501e6, "J/kg", "Sharqawy dkk. 2010"),
        ("c_h1", "Kalor laten: b1", "", -2.369e3, "J/(kg·°C)", ""),
        ("c_h2", "Kalor laten: b2", "", 2.678e-1, "", ""),
        ("c_h3", "Kalor laten: b3", "", -8.103e-3, "", ""),
        ("c_h4", "Kalor laten: b4", "", -2.079e-5, "", ""),
        ("c_w0", "Entalpi air cair: a0", "h_w = Σ a_n·tⁿ", 141.355, "J/kg", "Sharqawy dkk. 2010"),
        ("c_w1", "Entalpi air cair: a1", "", 4202.07, "", ""),
        ("c_w2", "Entalpi air cair: a2", "", -0.535, "", ""),
        ("c_w3", "Entalpi air cair: a3", "", 0.004, "", ""),
        ("c_t0", "T jenuh: e0", "T = e0 + e1/(ln(P/e2)+e3)", 42.6776, "K", "El-Dessouky & Ettouney"),
        ("c_t1", "T jenuh: e1", "", -3892.7, "K", ""),
        ("c_t2", "T jenuh: e2", "", 1000, "kPa", ""),
        ("c_t3", "T jenuh: e3", "", -9.48654, "-", ""),
    ]:
        B.baris(nm, p, s, "konstanta", val, sat, "in", ket=ket, fmt=FE if abs(val) < 1e-2 or abs(val) > 1e5 else "General")
    B.selesai()


DOK_ZO_UNIT = "https://watertap.readthedocs.io/en/latest/technical_reference/unit_models/zero_order_unit_models/"
DOK_ZO = {"CoagulationFlocculationZO": DOK_ZO_UNIT + "coag_and_floc_zo.html", "ClarifierZO": DOK_ZO_UNIT + "clarifier_zo.html",
          "UltraFiltrationZO": DOK_ZO_UNIT + "ultra_filtration_zo.html",
          "ChemicalAdditionZO": DOK_ZO_UNIT + "chemical_addition_zo.html",
          "CartridgeFiltrationZO": DOK_ZO_UNIT + "cartridge_filtration_zo.html"}
LABEL_ZO = {"CoagulationFlocculationZO": "Koagulasi-flokulasi (rapid mix, flokulator, dosing alum & polimer)",
            "ClarifierZO": "Clarifier", "UltraFiltrationZO": "Ultrafiltrasi (UF)",
            "ChemicalAdditionZO": "Dosing antiscalant (pompa + tangki)", "CartridgeFiltrationZO": "Cartridge filter"}
CATATAN_ZO = {
    "CoagulationFlocculationZO": "WaterTAP (McGivney & Kawamura 2008): Σ (a·ukuran + b) rapid mix, flokulator, injeksi alum & polimer, "
                                 "× TPEC.",
    "ClarifierZO": "WaterTAP (McGivney & Kawamura 2008): A·(Q/Q_ref)^B × TPEC.",
    "UltraFiltrationZO": "WaterTAP (TWDB IT3P): A·(Q/1 MGD)^B, tanpa faktor tambahan.",
    "ChemicalAdditionZO": "WaterTAP (McGivney & Kawamura 2008): A·(Q_larutan [gal/hari])^B × TPEC.",
    "CartridgeFiltrationZO": "WaterTAP (TWDB IT3P): A·(Q/1 MGD)^B, tanpa faktor tambahan.",
}


def _spek_zo(j, q, u):
    """(spesifikasi, ukuran per train aktual, satuan ukuran) untuk BOM."""
    n = f"p{j}u{q}_"
    if u["kelas"] == "CoagulationFlocculationZO":
        return (f'="Rapid mix "&FIXED({n}Vrm,1)&" m³ (G "&FIXED({n}Grm,0)&" 1/s) + flokulator "&FIXED({n}Vfl,0)&" m³ (G "&'
                f'FIXED({n}Gfl,0)&" 1/s, "&FIXED({n}tfl,0)&" menit); alum "&FIXED({n}dA,1)&" mg/L, polimer "&FIXED({n}dP,2)&" mg/L"',
                f"=p{j}_Q*b_beban", "m³/jam")
    if u["kelas"] == "ChemicalAdditionZO":
        return (f'="Dosis "&FIXED({n}dos,1)&" mg/L, larutan "&FIXED({n}QL*b_beban,2)&" L/jam per train, kadar "&FIXED({n}rat*100,0)&" %"',
                f"={n}QL*b_beban", "L/jam")
    teks = {"ClarifierZO": "Clarifier konvensional", "UltraFiltrationZO": "Membran UF",
            "CartridgeFiltrationZO": "Cartridge filter (tipikal 5 µm)"}[u["kelas"]]
    return (f'="{teks}, recovery air "&FIXED({n}r*100,2)&" %, penyisihan TSS "&FIXED({n}Rtss*100,1)&" %, energi "&FIXED({n}Ein,4)&'
            f'" kWh/m³"', f"=p{j}_Q*b_beban", "m³/jam")


def _pretreatment(bk, pt):
    """Sheet pretreatment zero-order: satu bagian per tahap, rumus = persamaan unit ZO WaterTAP."""
    a, b = pt[0].posisi, pt[-1].posisi
    L = Lembar(bk, bk.lembar["pt"], f"TAHAP {a}–{b} · Pretreatment zero-order WaterTAP (koagulasi-flokulasi, clarifier, UF, "
               "antiscalant + cartridge)" if b > a else f"TAHAP {a} · Pretreatment zero-order WaterTAP",
               "Unit zero-order: neraca air/TDS/TSS dengan koefisien recovery & penyisihan, daya dari intensitas/gradien kecepatan, "
               "dosis bahan kimia, dan kurva biaya database WaterTAP (ZeroOrderCosting, studi kasus Seawater RO Desalination, USD 2018). "
               "Disolve langsung pada debit per train-basis.")
    g0 = pt[0].detail["glob"]
    L.bagian("A. PARAMETER BIAYA ZERO-ORDER (seawater_RO_desalination_global_costing.yaml)")
    L.kepala()
    for nm, prm, kunci, sat in [("pt_land", "Biaya lahan (% FCI)", "land_cost_percent_FCI", "-"),
                                ("pt_wc", "Modal kerja (% FCI)", "working_capital_percent_FCI", "-"),
                                ("pt_sal", "Gaji (% FCI per tahun)", "salaries_percent_FCI", "/tahun"),
                                ("pt_ben", "Tunjangan (% gaji)", "benefit_percent_of_salary", "-"),
                                ("pt_mnt", "Perawatan (% FCI per tahun)", "maintenance_costs_percent_FCI", "/tahun"),
                                ("pt_lab", "Laboratorium (% FCI per tahun)", "laboratory_fees_percent_FCI", "/tahun"),
                                ("pt_ins", "Asuransi & pajak (% FCI per tahun)", "insurance_and_taxes_percent_FCI", "/tahun")]:
        L.baris(nm, prm, "", "ZeroOrderCosting WaterTAP", g0[kunci], sat, "in", fmt=FP1 if g0[kunci] >= 0.01 else "0.000%")
    L.baris("pt_fcap", "Faktor total capital cost", "f_cap", "1 + lahan + modal kerja", "=1+pt_land+pt_wc", "×", fmt=F4)
    L.baris("pt_ffix", "Faktor OPEX tetap", "f_fix", "gaji·(1 + tunjangan) + perawatan + lab + asuransi",
            "=pt_sal*(1+pt_ben)+pt_mnt+pt_lab+pt_ins", "/tahun × FCI", fmt="0.000%")

    for j, h in enumerate(pt, start=1):
        d = h.detail
        p = f"p{j}_"
        asal = ("b_mw", "b_mtds", "b_mtss") if j == 1 else (f"p{j - 1}_mwo", f"p{j - 1}_mso", f"p{j - 1}_msso")
        L.bagian(f"TAHAP {h.posisi} · {h.nama_model}", rn.MODEL[h.model_id].keterangan)
        L.kepala()
        L.sub("Input aliran")
        L.baris(p + "mw", "Air masuk", "ṁ_w", "link tahap sebelumnya", f"={asal[0]}", "kg/jam", "link", h.umpan.air_kg_jam, total="F", fmt=F1)
        L.baris(p + "ms", "TDS masuk", "ṁ_TDS", "link", f"={asal[1]}", "kg/jam", "link", h.umpan.tds_kg_jam, total="F", fmt=F1)
        L.baris(p + "mss", "TSS masuk", "ṁ_TSS", "link", f"={asal[2]}", "kg/jam", "link", h.umpan.tss_kg_jam, total="F", fmt=F4)
        L.baris(p + "rho", "Densitas larutan (konversi massa → volume di model ZO)", "ρ", "aplikasi: ρ aliran masuk", d["rho"],
                "kg/m³", "in", fmt=F1)
        L.baris(p + "Q", "Debit masuk model ZO", "Q", "Q = (ṁ_w + ṁ_TDS + ṁ_TSS) / ρ", f"=({p}mw+{p}ms+{p}mss)/{p}rho", "m³/jam",
                wt=d["unit"][0]["Qin"], total="F", fmt=F2)
        cap, daya, opa = [], [], []
        sido = None
        for q, u in enumerate(d["unit"], start=1):
            n = f"p{j}u{q}_"
            L.sub(f"Unit {q}: {LABEL_ZO.get(u['kelas'], u['label'])} — WaterTAP {u['kelas']}")
            if u["kelas"] == "CoagulationFlocculationZO":
                for nm, prm, sim, val, sat, fm in [
                        ("dA", "Dosis alum", "D_alum", u["dA"], "mg/L", F2), ("rA", "Kadar alum dalam larutan", "", u["rA"], "-", FP1),
                        ("dP", "Dosis polimer", "D_pol", u["dP"], "mg/L", F3), ("rP", "Kadar polimer dalam larutan", "", u["rP"], "-", FP1),
                        ("trm", "Waktu tinggal rapid mix", "t_rm", u["trm"], "s", F1),
                        ("tfl", "Waktu tinggal flokulasi", "t_fl", u["tfl"], "menit", F1),
                        ("Grm", "Gradien kecepatan rapid mix", "G_rm", u["Grm"], "1/s", F0),
                        ("Gfl", "Gradien kecepatan flokulasi", "G_fl", u["Gfl"], "1/s", F0),
                        ("nrm", "Jumlah pengaduk rapid mix", "", u["nrm"], "unit", F0), ("nfl", "Jumlah pengaduk flokulator", "", u["nfl"], "unit", F0),
                        ("mu", "Viskositas dinamik air", "μ", u["mu"], "Pa·s", FE),
                        ("head", "Head pompa bahan kimia", "H", u["head"], "m", F2), ("eta", "Efisiensi pompa bahan kimia", "η", u["eta"], "-", FP1)]:
                    L.baris(n + nm, prm, sim, "database WaterTAP (coag_and_floc.yaml)", val, sat, "in", fmt=fm)
                L.baris(n + "Vrm", "Volume bak rapid mix", "V_rm", "V = Q·t_rm", f"=p{j}_Q/3600*{n}trm", "m³", wt=u["Vrm"], fmt=F2)
                L.baris(n + "Vfl", "Volume bak flokulasi", "V_fl", "V = Q·t_fl", f"=p{j}_Q/60*{n}tfl", "m³", wt=u["Vfl"], fmt=F1)
                L.baris(n + "mA", "Kebutuhan larutan alum", "ṁ_alum", "D·Q / kadar", f"={n}dA*p{j}_Q/1000/{n}rA", "kg/jam", wt=u["mA"],
                        total="F", fmt=F3)
                L.baris(n + "mP", "Kebutuhan polimer", "ṁ_pol", "D·Q / kadar", f"={n}dP*p{j}_Q/1000/{n}rP", "kg/jam", wt=u["mP"],
                        total="F", fmt=F4)
                L.baris(n + "Wrm", "Daya rapid mix", "P_rm", "P = n·μ·V·G²", f"={n}nrm*{n}mu*{n}Vrm*{n}Grm^2/1000", "kW", wt=u["Wrm"], fmt=F3)
                L.baris(n + "Wfl", "Daya flokulator", "P_fl", "P = n·μ·V·G²", f"={n}nfl*{n}mu*{n}Vfl*{n}Gfl^2/1000", "kW", wt=u["Wfl"], fmt=F3)
                L.baris(n + "WA", "Daya pompa alum", "", "H·ṁ·g/η", f"={n}head*{n}mA/3600*c_g/{n}eta/1000", "kW", wt=u["WA"], fmt=F5)
                L.baris(n + "WP", "Daya pompa polimer", "", "H·ṁ·g/η", f"={n}head*{n}mP/3600*c_g/{n}eta/1000", "kW", wt=u["WP"], fmt=F5)
                L.baris(n + "W", "Daya listrik unit", "P", "Σ", f"={n}Wrm+{n}Wfl+{n}WA+{n}WP", "kW", "out", u["W"], total="F", fmt=F3)
                for k_, prm, sat in [("kA", "a rapid mix", "USD₂₀₀₇/gal"), ("kB", "b rapid mix", "USD₂₀₀₇"),
                                     ("kC", "a flokulator", "USD₂₀₀₇/Mgal"), ("kD", "b flokulator", "USD₂₀₀₇"),
                                     ("kE", "a injeksi alum", "USD₂₀₀₇/(lb/jam)"), ("kF", "b injeksi alum", "USD₂₀₀₇"),
                                     ("kG", "a injeksi polimer", "USD₂₀₀₇/(lb/hari)"), ("kH", "b injeksi polimer", "USD₂₀₀₇")]:
                    L.baris(n + k_, f"Parameter biaya {prm}", "", "coag_and_floc.yaml (McGivney & Kawamura)", u[k_], sat, "in", fmt=F2)
                for k_, prm, kunci in [("prm", "Jumlah proses rapid mix", "prm"), ("pfl", "Jumlah proses flokulasi", "pfl"),
                                       ("pco", "Jumlah proses injeksi koagulan", "pco"), ("pfi", "Jumlah proses injeksi polimer", "pfi")]:
                    L.baris(n + k_, prm, "", "database WaterTAP", u[kunci], "-", "in", fmt=F0)
                L.baris(n + "fx", "Konversi USD₂₀₀₇ → USD₂₀₁₈ (CEPCI)", "", "CEPCI 2018 / CEPCI 2007", "=c_CE18/c_CE07", "×", wt=u["fx"],
                        fmt=F4)
                L.baris(n + "Crm", "Biaya rapid mix", "", "(a·V[gal] + b)·n_proses·fx", f"=({n}kA*{n}Vrm*c_gal+{n}kB)*{n}prm*{n}fx",
                        "USD", wt=u["Crm"], fmt=F0)
                L.baris(n + "Cfl", "Biaya flokulator", "", "(c·V[Mgal] + d)·n_proses·fx", f"=({n}kC*{n}Vfl*c_gal/1E6+{n}kD)*{n}pfl*{n}fx",
                        "USD", wt=u["Cfl"], fmt=F0)
                L.baris(n + "Cco", "Biaya injeksi alum", "", "(e·ṁ[lb/jam] + f)·n_proses·fx", f"=({n}kE*{n}mA*c_lb+{n}kF)*{n}pco*{n}fx",
                        "USD", wt=u["Cco"], fmt=F0)
                L.baris(n + "Cfi", "Biaya injeksi polimer", "", "(g·ṁ[lb/hari] + h)·n_proses·fx",
                        f"=({n}kG*{n}mP*24*c_lb+{n}kH)*{n}pfi*{n}fx", "USD", wt=u["Cfi"], fmt=F0)
                L.baris(n + "fk", "Faktor biaya (TPEC)", "", "ZeroOrderCosting", u["fakt"], "×", "in", fmt=F2)
                L.baris(n + "C", "CAPEX unit", "C", "TPEC·Σ komponen", f"={n}fk*({n}Crm+{n}Cfl+{n}Cco+{n}Cfi)", "USD", "out", u["C"],
                        total="F", fmt=F0)
                L.baris(n + "hA", "Harga alum", "", "studi kasus WaterTAP (0,67 USD₂₀₂₃/kg)", u["hA"], "USD₂₀₁₈/kg", "in", fmt=F4)
                L.baris(n + "hP", "Harga polimer", "", "studi kasus WaterTAP (0,79 USD₂₀₁₇/kg)", u["hP"], "USD₂₀₁₈/kg", "in", fmt=F4)
                L.baris(n + "Op", "Biaya bahan kimia", "", "(harga·ṁ)·8766/8760", f"=({n}hA*{n}mA+{n}hP*{n}mP)*c_jamWT/8760", "USD/jam",
                        fmt=F3)
                opa.append(n + "Op")
            elif u["kelas"] == "ChemicalAdditionZO":
                for nm, prm, sim, val, sat, fm in [
                        ("dos", "Dosis antiscalant", "D", u["dosis"], "mg/L", F2), ("rat", "Kadar bahan aktif dalam larutan", "", u["ratio"], "-", FP1),
                        ("rhoL", "Densitas larutan", "ρ_L", u["rhoL"], "kg/m³", F0), ("lift", "Head pompa dosis", "H", u["lift"], "ft", F1),
                        ("ep", "Efisiensi pompa", "η_p", u["ep"], "-", FP1), ("em", "Efisiensi motor", "η_m", u["em"], "-", FP1)]:
                    L.baris(n + nm, prm, sim, "database WaterTAP (chemical_addition.yaml, anti-scalant)", val, sat, "in", fmt=fm)
                L.baris(n + "mC", "Kebutuhan antiscalant", "ṁ", "D·Q / kadar", f"={n}dos*p{j}_Q/1000/{n}rat", "kg/jam", wt=u["mC"],
                        total="F", fmt=F3)
                L.baris(n + "QL", "Debit larutan dosis", "Q_L", "ṁ / ρ_L", f"={n}mC/{n}rhoL*1000", "L/jam", wt=u["QL"], fmt=F3)
                L.baris(n + "Qgd", "Debit larutan (galon/hari)", "", "Q_L·24 / 3,785", f"={n}QL*24*c_gal/1000", "gal/hari", fmt=F2)
                L.baris(n + "W", "Daya pompa dosis", "P", "0,746·Q[gpm]·H / (3960·η_p·η_m)",
                        f"=0.746*({n}QL/60/(1000/c_gal))*{n}lift/(3960*{n}ep*{n}em)", "kW", "out", u["W"], total="F", fmt=F5)
                L.baris(n + "kA", "Parameter biaya A", "A", "chemical_addition.yaml", u["kA"], "USD₂₀₀₇", "in", fmt=F2)
                L.baris(n + "kB", "Parameter biaya B (eksponen)", "B", "chemical_addition.yaml", u["kB"], "-", "in", fmt=F4)
                L.baris(n + "fx", "Konversi mata uang ke USD₂₀₁₈ (CEPCI)", "", "CEPCI 2018 / CEPCI 2007", "=c_CE18/c_CE07", "×", wt=u["fx"],
                        fmt=F4)
                L.baris(n + "fk", "Faktor biaya (TPEC)", "", "ZeroOrderCosting", u["fakt"], "×", "in", fmt=F2)
                L.baris(n + "C", "CAPEX unit", "C", "TPEC·fx·A·Q_L[gal/hari]^B", f"={n}fk*{n}fx*{n}kA*{n}Qgd^{n}kB", "USD", "out", u["C"],
                        total="F", fmt=F0)
                L.baris(n + "harga", "Harga antiscalant", "", "studi kasus WaterTAP (3,49 USD₂₀₂₀/kg)", u["harga"], "USD₂₀₁₈/kg", "in",
                        fmt=F4)
                L.baris(n + "Op", "Biaya antiscalant", "", "harga·ṁ·8766/8760", f"={n}harga*{n}mC*c_jamWT/8760", "USD/jam", fmt=F3)
                opa.append(n + "Op")
            else:
                sido = (n, u)
                yaml_ = {"ClarifierZO": "clarifier.yaml", "UltraFiltrationZO": "ultra_filtration.yaml",
                         "CartridgeFiltrationZO": "cartridge_filtration.yaml"}[u["kelas"]]
                L.baris(n + "r", "Recovery air (ke air terolah)", "r", f"database WaterTAP ({yaml_})", u["r"], "-", "in", fmt="0.00%")
                L.baris(n + "Rtss", "Penyisihan TSS (ke limbah)", "R_TSS", f"database WaterTAP ({yaml_})", u["Rtss"], "-", "in", fmt="0.00%")
                L.baris(n + "Rtds", "Fraksi TDS ke limbah", "R_TDS", "aplikasi: 1 − r (garam terlarut lolos)", f"=1-{n}r", "-",
                        wt=u["Rtds"], fmt="0.00%")
                L.baris(n + "Ein", "Intensitas listrik", "e", f"database WaterTAP ({yaml_})", u["Ein"], "kWh/m³", "in", fmt=F5)
                L.baris(n + "W", "Daya listrik unit", "P", "P = e·Q", f"={n}Ein*p{j}_Q", "kW", "out",
                        u["W"] if abs(u["W"]) > 1e-6 else None, total="F", fmt=F3)
                L.baris(n + "kA", "Parameter biaya A", "A", yaml_, u["kA"], "USD (tahun data)", "in", fmt=F0)
                L.baris(n + "kB", "Parameter biaya B (eksponen)", "B", yaml_, u["kB"], "-", "in", fmt=F4)
                L.baris(n + "Qref", "Debit acuan kurva biaya", "Q_ref", yaml_, u["Qref"], "m³/jam", "in", fmt=F2)
                L.baris(n + "fx", "Konversi mata uang ke USD₂₀₁₈ (CEPCI)", "", "CEPCI 2018 / CEPCI tahun data", u["fx"], "×", "in", fmt=F4)
                L.baris(n + "fk", "Faktor biaya", "", "ZeroOrderCosting (TPEC atau 1)", u["fakt"], "×", "in", fmt=F2)
                L.baris(n + "C", "CAPEX unit", "C", "faktor·fx·A·(Q/Q_ref)^B", f"={n}fk*{n}fx*{n}kA*(p{j}_Q/{n}Qref)^{n}kB", "USD", "out",
                        u["C"], total="F", fmt=F0)
            cap.append(n + "C")
            daya.append(n + "W")
        L.sub("Output aliran (air terolah diteruskan, limbah dibuang)")
        if sido:
            n = sido[0]
            L.baris(p + "mwo", "Air terolah", "", "r·ṁ_w", f"={n}r*{p}mw", "kg/jam", "out", h.produk.air_kg_jam, total="F", fmt=F1)
            L.baris(p + "mso", "TDS air terolah", "", "(1 − R_TDS)·ṁ_TDS", f"=(1-{n}Rtds)*{p}ms", "kg/jam", wt=h.produk.tds_kg_jam,
                    total="F", fmt=F1)
            L.baris(p + "msso", "TSS air terolah", "", "(1 − R_TSS)·ṁ_TSS", f"=(1-{n}Rtss)*{p}mss", "kg/jam", wt=h.produk.tss_kg_jam,
                    total="F", fmt=FE)
        else:
            L.baris(p + "mwo", "Air terolah (diteruskan utuh)", "", "= ṁ_w", f"={p}mw", "kg/jam", "out", h.produk.air_kg_jam, total="F",
                    fmt=F1)
            L.baris(p + "mso", "TDS air terolah", "", "= ṁ_TDS", f"={p}ms", "kg/jam", wt=h.produk.tds_kg_jam, total="F", fmt=F1)
            L.baris(p + "msso", "TSS air terolah", "", "= ṁ_TSS (flok dipisahkan di clarifier)", f"={p}mss", "kg/jam",
                    wt=h.produk.tss_kg_jam, total="F", fmt=FE)
        L.baris(p + "Qo", "Debit air terolah", "Q_o", "aplikasi: ṁ/(997 + 750·w)",
                f"=({p}mwo+{p}mso)/(997+750*{p}mso/({p}mwo+{p}mso))", "m³/jam", wt=h.produk.debit, total="F", fmt=F2)
        L.baris(p + "TSSo", "TSS air terolah", "TSS_o", "ṁ_TSS / Q_o", f"={p}msso/{p}Qo*1000", "mg/L", "out", h.produk.tss_mg_L, fmt=F4)
        L.baris(p + "mwb", "Air ke limbah (lumpur/backwash)", "", "ṁ_w − air terolah", f"={p}mw-{p}mwo", "kg/jam",
                wt=h.konsentrat.air_kg_jam if h.konsentrat else None, total="F", fmt=F1)
        L.baris(p + "msb", "TDS ke limbah", "", "ṁ_TDS − TDS air terolah", f"={p}ms-{p}mso", "kg/jam",
                wt=h.konsentrat.tds_kg_jam if h.konsentrat else None, total="F", fmt=F2)
        L.baris(p + "mssb", "TSS ke limbah", "", "ṁ_TSS − TSS air terolah", f"={p}mss-{p}msso", "kg/jam",
                wt=h.konsentrat.tss_kg_jam if h.konsentrat else None, total="F", fmt=F4)
        L.baris(p + "Qw", "Debit limbah", "Q_w", "aplikasi: ṁ/(997 + 750·w)",
                f"=IF({p}mwb>0,({p}mwb+{p}msb)/(997+750*{p}msb/({p}mwb+{p}msb)),0)", "m³/jam",
                wt=h.konsentrat.debit if h.konsentrat else None, total="F", fmt=F3)
        L.sub("Biaya & energi tahap")
        L.baris(p + "Cu", "Σ CAPEX unit (FCI)", "", "Σ C", "=" + "+".join(cap), "USD", wt=d["Cagg"], total="F", fmt=F0)
        L.baris(p + "TCC", "CAPEX tahap (total capital cost)", "CAPEX", "FCI·f_cap", f"={p}Cu*pt_fcap", "USD", "out", h.capex_usd,
                total="F", fmt=F0)
        L.baris(p + "daya", "Daya listrik tahap", "", "Σ P", "=" + "+".join(daya), "kW", "out", h.daya_kw, total="F", fmt=F3)
        L.baris(p + "OPf", "OPEX tetap", "", "FCI·f_fix", f"={p}Cu*pt_ffix", "USD/tahun", wt=h.opex_lain_usd_thn, fmt=F0)
        L.baris(p + "OPa", "OPEX bahan kimia", "", "Σ biaya bahan kimia", "=" + ("+".join(opa) if opa else "0"), "USD/jam",
                wt=h.opex_aliran_usd_jam if h.opex_aliran_usd_jam else None, fmt=F3)
    L.catatan("Pemeriksaan: umpan membran NF/SWRO umumnya perlu TSS < ±1 mg/L (SDI < 3–5). Nilai TSS air terolah tahap terakhir: "
              "lihat baris TSS air terolah. Unit zero-order tidak menghitung SDI/fouling.", 28)
    L.selesai()


def _biaya_umum(L, pre, d):
    L.baris(f"{pre}_TIC", "Faktor instalasi (Total Installed Cost)", "TIC", "costing WaterTAP", d["TIC"], "×", "in", fmt=F2)
    L.baris(f"{pre}_MLC", "Faktor perawatan-tenaga kerja-kimia", "f_MLC", "costing WaterTAP", d["MLC"], "/tahun × CAPEX", "in", fmt=FP1)
    L.baris(f"{pre}_hp", "Biaya pompa tekanan tinggi", "c_HP", "costing WaterTAP", d["hp"], "USD/W", "in", fmt=F3)


def _nf(bk, h, umpan=("b_mw", "b_mtds")):
    d, k = h.detail, h.faktor_skala
    asal = bk.lembar["pt"] if bk.pt else bk.lembar["basis"]
    NF = Lembar(bk, bk.lembar["nf"], f"TAHAP {bk.no['nf']} · Nanofiltrasi (NF-DSPM-DE, mode air laut) — softening",
                "Model WaterTAP: Donnan-Steric Pore Model with Dielectric Exclusion. Excel: neraca massa per ion + pompa + luas + "
                "biaya, dengan rejeksi ion & fluks dari solusi WaterTAP (sel oranye).")
    NF.bagian("A. INPUT")
    NF.kepala()
    NF.baris("nf_mw", f"Air masuk (dari {asal})", "ṁ_w,f", "link", f"={umpan[0]}", "kg/jam", "link", total="F", fmt=F1)
    NF.baris("nf_mtds", "TDS masuk", "ṁ_TDS,f", "link", f"={umpan[1]}", "kg/jam", "link", total="F", fmt=F1)
    NF.baris("nf_rho", "Densitas larutan di model NF", "ρ_NF", "WaterTAP NF: densitas tetap", d["rho"], "kg/m³", "in",
             ket="Debit model = massa/ρ_NF", fmt=F0)
    NF.baris("nf_Rv", "Recovery volumetrik NF", "R_v", "input skenario", d["Rv"], "-", "in", fmt=FP1)
    NF.baris("nf_P", "Tekanan keluar pompa NF", "P_out", "input skenario", d["P"], "bar", "in", fmt=F2)
    NF.baris("nf_Pin", "Tekanan masuk pompa", "P_in", "WaterTAP", d["Pin"], "bar", "in", fmt=F5)
    NF.baris("nf_eta", "Efisiensi pompa NF", "η_p", "WaterTAP", d["eta"], "-", "in", fmt=FP1)
    NF.baris("nf_T", "Temperatur", "T", "WaterTAP NF", d["T"], "°C", "in", fmt=F1)
    NF.baris("nf_rp", "Jari-jari pori membran", "r_p", "input skenario", d["rp"], "nm", "in", fmt=F3)
    NF.baris("nf_dx", "Tebal efektif membran (Δx/ε)", "Δx_e", "WaterTAP", d["dx"], "nm", "in", fmt=F2)
    NF.baris("nf_Xd", "Densitas muatan membran", "X_d", "WaterTAP/skenario", d["Xd"], "mol/m³", "in", fmt=F1)
    NF.baris("nf_mu", "Viskositas air", "μ", "WaterTAP MCAS", d["mu"], "Pa·s", "in", fmt=FE)
    NF.baris("nf_J", "Fluks permeat rata-rata (hasil DSPM-DE)", "J_v", "J_v = Q_p / A (solusi WaterTAP)", d["Qp"] * 3.6e6 / d["area"],
             "L/(m²·jam)", "wt", ket="Hasil Hagen-Poiseuille + transport ion WaterTAP; tidak eksplisit di Excel", fmt=F3)
    NF.baris("nf_hm", "Harga membran NF", "c_mem", "costing WaterTAP", d["hm"], "USD/m²", "in", fmt=F2)
    NF.baris("nf_frep", "Laju penggantian membran", "f_rep", "costing WaterTAP", d["frep"], "/tahun", "in", fmt=FP1)
    NF.baris("nf_hdisp", "Biaya pembuangan konsentrat", "c_disp", "costing WaterTAP (USD 2020)", d["hdisp"], "USD/m³", "in", fmt=F3)
    _biaya_umum(NF, "nf", d)
    NF.baris("nf_Ael", "Luas aktif 1 elemen NF 8\"", "A_el", "katalog (mis. NF270-400/34i)", 37, "m²", "in", fmt=F1)
    NF.baris("nf_nPV", "Elemen per pressure vessel", "n_el/PV", "praktik desain NF", 6, "elemen", "in", fmt=F0)

    NF.bagian("B. PERHITUNGAN — DEBIT & NERACA ION", "Rejeksi teramati R_i dari solusi DSPM-DE WaterTAP (sel oranye). "
              "Neraca massa per ion: C_p = C_f(1−R), ṁ_p = C_p·Q_p, ṁ_r = C_f·Q_f − ṁ_p, C_r = ṁ_r/Q_r.")
    NF.kepala()
    NF.baris("nf_Qf", "Debit umpan (basis volume model)", "Q_f", "Q_f = (ṁ_w + ṁ_TDS) / ρ_NF", "=(nf_mw+nf_mtds)/nf_rho", "m³/jam",
             wt=_kali(d["Qf"], 3600 * k), total="F", fmt=F2)
    NF.baris("nf_Qp", "Debit permeat", "Q_p", "Q_p = R_v · Q_f", "=nf_Rv*nf_Qf", "m³/jam", wt=_kali(d["Qp"], 3600 * k), total="F", fmt=F2)
    NF.baris("nf_Qr", "Debit konsentrat (retentat)", "Q_r", "Q_r = Q_f − Q_p", "=nf_Qf-nf_Qp", "m³/jam", wt=_kali(d["Qr"], 3600 * k),
             total="F", fmt=F2)
    NF.r += 1
    NF.sel_kepala(NF.r, ["No", "Ion", "x umpan", "C_f umpan (g/L)", "R_obs (WaterTAP)", "C_p permeat (g/L)", "ṁ_p permeat (kg/jam)",
                         "ṁ_r konsentrat (kg/jam)", "C_r konsentrat (g/L)", "x permeat (fraksi TDS)", "WaterTAP ṁ_p (kg/jam)",
                         "Selisih ṁ_p", "WaterTAP R_intrinsik"], 30)
    NF.r += 1
    g = bk.g
    kode_ion = {"Na_+": "Na", "K_+": "K", "Ca_2+": "Ca", "Mg_2+": "Mg", "SO4_2-": "SO4", "HCO3_-": "HCO3", "Cl_-": "Cl"}
    for wid in ION_NF:
        kd, r, di = kode_ion[wid], NF.r, d["ion"][wid]
        NF.no += 1
        isi = [NF.no, wid.replace("_", ""), f"=b_x_{kd}", f"=nf_x_{kd}*nf_mtds/nf_Qf", di["rej"], f"=nf_Cf_{kd}*(1-nf_R_{kd})",
               f"=nf_Cp_{kd}*nf_Qp", f"=nf_Cf_{kd}*nf_Qf-nf_mp_{kd}", f"=nf_mr_{kd}/nf_Qr", f"=nf_mp_{kd}/nf_tdsp", di["mp"] * 3600 * k,
               f'=IFERROR(G{r}/K{r}-1,"")', di["rint"]]
        for i, (x, fm) in enumerate(zip(isi, [None, None, F5, F4, F4, F4, F2, F2, F4, F5, F2, FP, F4]), start=1):
            c = NF.ws.cell(r, i, x)
            c.font, c.border = g["N"], g["GARIS"]
            if fm:
                c.number_format = fm
        NF.ws.cell(r, 3).font = g["LINK"]
        NF.ws.cell(r, 5).font, NF.ws.cell(r, 5).fill = g["IN"], g["fWT"]
        for kol, nm in zip("CDEFGHIJ", ["x", "Cf", "R", "Cp", "mp", "mr", "Cr", "xp"]):
            NF.namai(f"nf_{nm}_{kd}", f"{kol}{r}")
        NF.r += 1
    NF.catatan("Rumus inti WaterTAP (info): fluks air J_w = r_p²·(ΔP − Δπ)/(8·μ·Δx_e) (Hagen-Poiseuille); fluks ion "
               "j_i = −D_i,p·dc_i/dx + c_i·J_w·K_i,c − z_i·c_i·D_i,p·(F/RT)·dψ/dx (Nernst-Planck diperluas); partisi di mulut "
               "pori = sterik × Donnan × dielektrik. R_intrinsik negatif Na⁺/K⁺ = efek Donnan.", 42)
    NF.kepala()
    kd_all = [kode_ion[w] for w in ION_NF]
    NF.baris("nf_tdsp", "TDS permeat", "ṁ_TDS,p", "Σ ṁ_p,i", "=" + "+".join(f"nf_mp_{x}" for x in kd_all), "kg/jam", "out",
             h.produk.tds_kg_jam, total="F", fmt=F1)
    NF.baris("nf_tdsr", "TDS konsentrat", "ṁ_TDS,r", "Σ ṁ_r,i", "=" + "+".join(f"nf_mr_{x}" for x in kd_all), "kg/jam", "f",
             h.konsentrat.tds_kg_jam, total="F", fmt=F1)
    NF.baris("nf_mwp", "Air permeat", "ṁ_w,p", "ṁ_w,p = Q_p·ρ_NF − ṁ_TDS,p", "=nf_Qp*nf_rho-nf_tdsp", "kg/jam", "out",
             h.produk.air_kg_jam, total="F", fmt=F1)
    NF.baris("nf_mwr", "Air konsentrat", "ṁ_w,r", "ṁ_w,r = Q_r·ρ_NF − ṁ_TDS,r", "=nf_Qr*nf_rho-nf_tdsr", "kg/jam", "f",
             h.konsentrat.air_kg_jam, total="F", fmt=F1)
    NF.baris("nf_Ctp", "TDS permeat (konsentrasi)", "C_TDS,p", "C = ṁ_TDS,p / Q_p", "=nf_tdsp/nf_Qp", "g/L",
             wt=sum(x["mp"] for x in d["ion"].values()) / d["Qp"] if d["Qp"] else None, fmt=F3)
    NF.baris("nf_rejTDS", "Rejeksi TDS total", "R_TDS", "R = 1 − C_TDS,p / C_TDS,f", "=1-nf_Ctp/(nf_mtds/nf_Qf)", "-", fmt=FP1)
    keras = lambda ca, mg: f"=({ca}*1000)*100.0869/40+({mg}*1000)*100.0869/24.305"  # noqa: E731
    NF.baris("nf_Kf", "Kesadahan umpan (as CaCO₃)", "H_f", "H = C_Ca·100,09/40 + C_Mg·100,09/24,305", keras("nf_Cf_Ca", "nf_Cf_Mg"), "mg/L",
             wt=d["Hf"], ket="MW Ca 40 & Mg 24,305 sesuai WaterTAP", fmt=F1)
    NF.baris("nf_Kp", "Kesadahan permeat", "H_p", "idem, C permeat", keras("nf_Cp_Ca", "nf_Cp_Mg"), "mg/L", wt=d["Hp"], fmt=F1)
    NF.baris("nf_Kr", "Kesadahan konsentrat", "H_r", "idem, C konsentrat", keras("nf_Cr_Ca", "nf_Cr_Mg"), "mg/L", wt=d["Hr"], fmt=F1)
    NF.sub("Pompa & membran")
    NF.baris("nf_dP", "Kenaikan tekanan pompa", "ΔP", "ΔP = P_out − P_in", "=nf_P-nf_Pin", "bar", fmt=F4)
    NF.baris("nf_W", "Daya pompa NF", "W_p", "W = Q_f·ΔP / η_p", "=nf_Qf/3600*nf_dP*1E5/nf_eta/1000", "kW", "out", d["W"] / 1000 * k,
             total="F", fmt=F1)
    NF.baris("nf_SEC", "Konsumsi energi spesifik", "SEC", "SEC = W / Q_p", "=nf_W/nf_Qp", "kWh/m³ permeat", wt=h.sec_kwh_m3, fmt=F3)
    NF.baris("nf_A", "Luas membran NF", "A", "A = Q_p·1000 / J_v", "=nf_Qp*1000/nf_J", "m²", "out", d["area"] * k, total="F", fmt=F0)
    NF.baris("nf_Lp", "Permeabilitas hidraulik pori (info)", "L_p", "L_p = r_p²/(8·μ·Δx_e)",
             "=(nf_rp*1E-9)^2/(8*nf_mu*nf_dx*1E-9)*1E5*1000*3600", "L/(m²·jam·bar)", ket="Hagen-Poiseuille", fmt=F3)
    NF.baris("nf_NDP", "Tekanan pendorong bersih efektif (info)", "NDP", "NDP = J_v / L_p", "=nf_J/nf_Lp", "bar", fmt=F2)
    NF.baris("nf_dpi", "Beda tekanan osmotik efektif (info)", "Δπ_eff", "Δπ = ΔP − NDP", "=nf_dP-nf_NDP", "bar",
             ket="Besar karena partisi Donnan/dielektrik di mulut pori", fmt=F2)

    NF.bagian("C. OUTPUT — ALIRAN KELUAR")
    NF.kepala()
    NF.baris(None, "Permeat → Tahap 2 SWRO: air", "", "", "=nf_mwp", "kg/jam", "link", total="F", fmt=F1)
    NF.baris(None, "Permeat → Tahap 2 SWRO: TDS", "", "", "=nf_tdsp", "kg/jam", "link", total="F", fmt=F1)
    NF.baris("nf_Qbuang", "Konsentrat NF dibuang ke laut: debit", "", "aplikasi: massa/(997+750·w)",
             "=(nf_mwr+nf_tdsr)/(997+750*nf_tdsr/(nf_mwr+nf_tdsr))", "m³/jam", wt=h.konsentrat.debit, total="F", fmt=F1)
    NF.baris("nf_loss", "Fraksi TDS air laut yang terbuang di konsentrat NF", "", "ṁ_TDS,r / ṁ_TDS,f", "=nf_tdsr/nf_mtds", "-",
             ket="Kerugian garam terbesar di rantai", fmt=FP1)

    NF.bagian("D. JUMLAH & UKURAN EQUIPMENT")
    NF.kepala()
    NF.baris("nf_nEL", "Jumlah elemen NF (plant, luas WaterTAP)", "n_el", "n = ROUNDUP(A·F / A_el)", "=ROUNDUP(nf_A*b_F/nf_Ael,0)",
             "elemen", fmt=F0)
    NF.baris("nf_nPVp", "Jumlah pressure vessel (plant)", "n_PV", "ROUNDUP(n_el / n_el/PV)", "=ROUNDUP(nf_nEL/nf_nPV,0)", "PV", fmt=F0)
    NF.baris("nf_PVtr", "Pressure vessel per train", "", "ROUNDUP(n_PV / N)", "=ROUNDUP(nf_nPVp/b_N,0)", "PV/train", "out", total="N",
             fmt=F0)
    NF.baris("nf_ELtr", "Elemen per train", "", "PV/train × n_el/PV", "=nf_PVtr*nf_nPV", "elemen/train", total="N", fmt=F0)
    NF.baris(None, "Pompa umpan NF (duty) per train", "", "1 per train (+1 standby disarankan)", 1, "unit/train", "in", total="N",
             fmt=F0)
    NF.baris(None, "Kapasitas pompa NF per train", "", "Q_f × beban", "=nf_Qf*b_beban", "m³/jam", fmt=F1)
    NF.baris(None, "Daya pompa NF per train", "", "W × beban", "=nf_W*b_beban", "kW", fmt=F1)

    NF.bagian("E. BIAYA (metode costing WaterTAP, USD 2018)")
    NF.kepala()
    NF.baris("nf_Cp", "CAPEX pompa NF", "", "TIC × c_HP × W[W]", "=nf_TIC*nf_hp*nf_W*1000", "USD", wt=d["C_pump"] * k, total="F", fmt=F0)
    NF.baris("nf_Cmem", "CAPEX membran NF", "", "TIC × c_mem × A", "=nf_TIC*nf_hm*nf_A", "USD", wt=d["C_mem"] * k, total="F", fmt=F0)
    NF.baris("nf_TCC", "CAPEX tahap NF", "CAPEX", "Σ", "=nf_Cp+nf_Cmem", "USD", "out", h.capex_usd, total="F", fmt=F0)
    NF.baris("nf_OPf", "OPEX tetap", "", "f_MLC·CAPEX + f_rep·c_mem·A", "=nf_MLC*nf_TCC+nf_frep*nf_hm*nf_A", "USD/tahun", "out",
             h.opex_lain_usd_thn, total="F", fmt=F0)
    NF.baris("nf_OPa", "Biaya pembuangan konsentrat", "", "Q_r × c_disp × CEPCI18/20 × 8766/8760",
             "=nf_Qr*nf_hdisp*c_CE18/c_CE20*c_jamWT/8760", "USD/jam operasi", "out", h.opex_aliran_usd_jam, total="F", fmt=F2)
    NF.baris("nf_daya", "Daya listrik tahap NF", "", "= W_p", "=nf_W", "kW", "out", h.daya_kw, total="F", fmt=F1)

    NF.bagian("F. PEMERIKSAAN DESAIN & CATATAN KONSULTAN")
    NF.kepala()
    NF.baris(None, "Fluks NF dalam rentang praktik (10–20 LMH)?", "", "", '=IF(AND(nf_J>=10,nf_J<=20),"OK","PERIKSA")', "", fmt="General")
    NF.baris(None, "Rejeksi SO₄²⁻ ≥ 95 %?", "", "", '=IF(nf_R_SO4>=0.95,"OK","PERIKSA")', "", fmt="General")
    NF.catatan('="• Recovery NF "&FIXED(nf_Rv*100,0)&" % membuang "&FIXED(nf_loss*100,0)&" % TDS air laut (termasuk NaCl) ke laut. '
               'Menaikkan recovery NF menurunkan debit intake, tetapi kesadahan permeat naik — cek ulang di aplikasi."', 30)
    NF.catatan("• Pretreatment sebelum NF (intake, saringan, UF/DAF, antiscalant) belum dimodelkan — tambahkan CAPEX/OPEX-nya.", 18)
    NF.selesai()


def _swro(bk, h):
    d, k = h.detail, h.faktor_skala
    RO = Lembar(bk, bk.lembar["ro"], f"TAHAP {bk.no['ro']} · SWRO + pressure exchanger (RO 0D, model solution-diffusion WaterTAP)",
                "Fluks lokal dihitung di ujung masuk (x=0) dan keluar (x=1) lalu dirata-rata — sama dengan ReverseOsmosis0D "
                "WaterTAP. CP (polarisasi konsentrasi) diambil dari solusi WaterTAP (model film).")
    RO.bagian("A. INPUT")
    RO.kepala()
    RO.baris("ro_mw", "Air umpan (permeat NF)", "ṁ_w,f", "link", "=nf_mwp", "kg/jam", "link", total="F", fmt=F1)
    RO.baris("ro_ms", "Garam umpan (TDS dianggap NaCl)", "ṁ_s,f", "link", "=nf_tdsp", "kg/jam", "link", total="F", fmt=F1)
    RO.baris("ro_T", "Temperatur", "T", "WaterTAP RO", d["T"], "°C", "in", fmt=F1)
    RO.baris("ro_R", "Recovery air (massa)", "R_w", "input skenario", d["R"], "-", "in", fmt=FP1)
    RO.baris("ro_P", "Tekanan umpan RO (keluar pompa HP)", "P_f", "nilai model WaterTAP", d["P"], "bar", "wt", fmt=F4)
    RO.baris("ro_dPch", "Pressure drop sisi umpan", "ΔP_ch", "hasil WaterTAP (korelasi spacer)", d["P"] - d["Pout"], "bar", "wt", fmt=F4)
    RO.baris("ro_Pp", "Tekanan permeat", "P_p", "WaterTAP", d["Pp"], "bar", "in", fmt=F5)
    RO.baris("ro_A", "Permeabilitas air", "A", "WaterTAP/skenario", d["A"], "L/(m²·jam·bar)", "in", fmt=F3)
    RO.baris("ro_B", "Permeabilitas garam", "B", "WaterTAP/skenario", d["B"], "L/(m²·jam)", "in", fmt=F3)
    RO.baris("ro_CPi", "Modulus polarisasi masuk", "CP_0", "WaterTAP (model film)", d["CP0"], "-", "wt",
             ket="CP = exp(J_w/(ρ·k)) − (J_s/J_w)·ρ·(exp(J_w/(ρ·k))−1)/C_b", fmt=F4)
    RO.baris("ro_CPo", "Modulus polarisasi keluar", "CP_1", "WaterTAP (model film)", d["CP1"], "-", "wt", fmt=F4)
    RO.baris("ro_eHP", "Efisiensi pompa HP", "η_HP", "WaterTAP", d["eHP"], "-", "in", fmt=FP1)
    RO.baris("ro_ePX", "Efisiensi pressure exchanger", "η_PX", "WaterTAP", d["ePX"], "-", "in", fmt=FP1)
    RO.baris("ro_eBP", "Efisiensi pompa booster", "η_BP", "WaterTAP", d["eBP"], "-", "in", fmt=FP1)
    RO.baris("ro_hm", "Harga membran RO", "c_mem", "costing WaterTAP", d["hm"], "USD/m²", "in", fmt=F2)
    RO.baris("ro_frep", "Laju penggantian membran", "f_rep", "costing WaterTAP", d["frep"], "/tahun", "in", fmt=FP1)
    RO.baris("ro_hpx", "Harga pressure exchanger", "c_PX", "costing WaterTAP", d["hpx"], "USD/(m³/jam)", "in", fmt=F0)
    _biaya_umum(RO, "ro", d)
    RO.baris("ro_Ael", "Luas aktif 1 elemen SWRO 8\"", "A_el", "katalog (mis. SW30HRLE-400)", 37, "m²", "in", fmt=F1)
    RO.baris("ro_nPV", "Elemen per pressure vessel", "", "praktik SWRO", 7, "elemen", "in", fmt=F0)
    RO.baris("ro_Qpxu", "Kapasitas 1 unit PX", "", "katalog (mis. ERI PX-Q300)", 68, "m³/jam", "in", fmt=F0)
    RO.baris("ro_Jd", "Fluks desain praktik SWRO", "J_desain", "pedoman pabrikan membran", 15, "L/(m²·jam)", "in",
             ket="Umpan permeat NF (SDI rendah): 13–17 LMH", fmt=F1)
    RO.baris("ro_Pmax", "Tekanan maksimum elemen standar", "P_max", "katalog SWRO (1200 psi)", 82.7, "bar", "in", fmt=F1)
    RO.baris("ro_TDSmax", "Batas TDS air minum", "", "Permenkes RI 2/2023 (verifikasi)", 300, "mg/L", "in", fmt=F0)

    RO.bagian("B. PERHITUNGAN — UMPAN")
    RO.kepala()
    RO.baris("ro_ASI", "A dalam satuan SI", "A", "A[LMH/bar] / (1000·3600·10⁵)", "=ro_A/(1000*3600*1E5)", "m/(s·Pa)", fmt=FE)
    RO.baris("ro_BSI", "B dalam satuan SI", "B", "B[LMH] / (1000·3600)", "=ro_B/(1000*3600)", "m/s", fmt=FE)
    RO.baris("ro_TK", "Temperatur absolut", "T", "T + 273,15", "=ro_T+273.15", "K", fmt=F2)
    RO.baris("ro_wf", "Fraksi massa garam umpan", "w_f", "w = ṁ_s / (ṁ_s + ṁ_w)", "=ro_ms/(ro_ms+ro_mw)", "-", wt=d["wf"], fmt=F5)
    RO.baris("ro_rhof", "Densitas umpan", "ρ_f", "ρ = 995 + 756·w", "=c_d0+c_d1*ro_wf", "kg/m³", wt=d["rhof"], fmt=F2)
    RO.baris("ro_Qf", "Debit umpan", "Q_f", "Q = ṁ / ρ", "=(ro_ms+ro_mw)/ro_rhof", "m³/jam", wt=_kali(d["Qf"], 3600 * k), total="F",
             fmt=F2)
    RO.baris("ro_Cf", "Konsentrasi umpan", "C_f", "C = w·ρ", "=ro_wf*ro_rhof", "g/L", wt=d["Cf"], fmt=F3)
    RO.baris("ro_pif", "Tekanan osmotik umpan (bulk)", "π_f", "π = 2·φ(w)·m(w)·ρ_w·R·T, m = w/((1−w)·MW)", "=" + piosm("ro_wf", "ro_TK"),
             "bar", fmt=F2)
    RO.baris("ro_mwp", "Air permeat", "ṁ_w,p", "ṁ_w,p = R_w · ṁ_w,f", "=ro_R*ro_mw", "kg/jam", wt=d["mwp"] * 3600 * k, total="F", fmt=F1)
    RO.baris("ro_mwb", "Air brine", "ṁ_w,b", "ṁ_w,b = ṁ_w,f − ṁ_w,p", "=ro_mw-ro_mwp", "kg/jam", total="F", fmt=F1)

    for ujung, s, P, cb, cp in [("UJUNG MASUK (x = 0)", "0", "ro_P", "ro_Cf", "ro_CPi"),
                                ("UJUNG KELUAR (x = 1)", "1", "ro_P-ro_dPch", None, "ro_CPo")]:
        RO.bagian(f"B{int(s) + 2}. PERHITUNGAN — FLUKS LOKAL {ujung}",
                  "Langkah: C_m = CP·C_b → w_m → π_m; fluks awal tanpa π permeat; w_p = J_s/(J_s+J_w) → π_p; fluks final "
                  "J_w = A·ρ_w·(ΔP − π_m + π_p); J_s = B·(C_m − C_p).")
        RO.kepala()
        RO.baris(f"ro_P{s}", "Tekanan sisi umpan", f"P_{s}", "P_1 = P_f − ΔP_ch" if s == "1" else "P_0 = P_f", f"={P}", "bar", fmt=F4)
        if cb is None:
            RO.baris("ro_wb1", "Fraksi massa garam bulk keluar", "w_b",
                     "w_b = ṁ_s,f/(ṁ_s,f + ṁ_w,b) — asumsi awal garam tertahan seluruhnya", "=ro_ms/(ro_ms+ro_mwb)", "-",
                     wt=d["wb"], ket="Lolos garam (<1 %) diabaikan di langkah ini; dikoreksi di neraca akhir", fmt=F5)
            RO.baris("ro_Cb1", "Konsentrasi bulk keluar", "C_b,1", "C = w·(995 + 756·w)", "=ro_wb1*(c_d0+c_d1*ro_wb1)", "g/L",
                     wt=d["Cb"], fmt=F3)
            cb = "ro_Cb1"
        RO.baris(f"ro_Cm{s}", "Konsentrasi di permukaan membran", f"C_m,{s}", "C_m = CP · C_b", f"={cp}*{cb}", "g/L", wt=d[f"Cm{s}"],
                 fmt=F3)
        RO.baris(f"ro_wm{s}", "Fraksi massa di membran", f"w_m,{s}", "akar dari C = w(995+756w)", "=" + w_dari_C(f"ro_Cm{s}"), "-",
                 wt=d[f"wm{s}"], fmt=F5)
        RO.baris(f"ro_pim{s}", "Tekanan osmotik di membran", f"π_m,{s}", "π = 2·φ·m·ρ_w·R·T", "=" + piosm(f"ro_wm{s}", "ro_TK"), "bar",
                 wt=d[f"pim{s}"], fmt=F3)
        RO.baris(f"ro_Jx{s}", "Fluks air awal (tanpa π permeat)", "J_w*", "J* = A·ρ_w·(P − P_p − π_m)",
                 f"=ro_ASI*c_rhow*(ro_P{s}-ro_Pp-ro_pim{s})*1E5", "kg/(m²·s)", fmt=FE)
        RO.baris(f"ro_Jsx{s}", "Fluks garam awal", "J_s*", "J_s* = B·C_m", f"=ro_BSI*ro_Cm{s}", "kg/(m²·s)", fmt=FE)
        RO.baris(f"ro_wp{s}", "Fraksi massa garam permeat lokal", f"w_p,{s}", "w_p = J_s/(J_s + J_w)", f"=ro_Jsx{s}/(ro_Jsx{s}+ro_Jx{s})",
                 "-", wt=d[f"wp{s}"], fmt=FE)
        RO.baris(f"ro_pip{s}", "Tekanan osmotik permeat lokal", f"π_p,{s}", "π = 2·φ·m·ρ_w·R·T", "=" + piosm(f"ro_wp{s}", "ro_TK"),
                 "bar", wt=d[f"pip{s}"], fmt=F4)
        RO.baris(f"ro_Jw{s}", "Fluks air", f"J_w,{s}", "J_w = A·ρ_w·(P − P_p − π_m + π_p)",
                 f"=ro_ASI*c_rhow*(ro_P{s}-ro_Pp-ro_pim{s}+ro_pip{s})*1E5", "kg/(m²·s)", "out", d[f"Jw{s}"], fmt=FE)
        RO.baris(f"ro_Js{s}", "Fluks garam", f"J_s,{s}", "J_s = B·(C_m − w_p·ρ_p)", f"=ro_BSI*(ro_Cm{s}-ro_wp{s}*(c_d0+c_d1*ro_wp{s}))",
                 "kg/(m²·s)", wt=d[f"Js{s}"], fmt=FE)

    RO.bagian("B4. PERHITUNGAN — LUAS, NERACA GARAM, POMPA & PRESSURE EXCHANGER")
    RO.kepala()
    RO.baris("ro_Jw", "Fluks air rata-rata", "J_w", "J = (J_w,0 + J_w,1)/2", "=(ro_Jw0+ro_Jw1)/2", "kg/(m²·s)", wt=d["Javg"], fmt=FE)
    RO.baris("ro_Jlmh", "Fluks air rata-rata", "J_w", "J × 3600 (≈ L/m²·jam)", "=ro_Jw*3600", "L/(m²·jam)", "out", d["Javg"] * 3600,
             fmt=F1)
    RO.baris("ro_Aa", "Luas membran SWRO", "A", "A = ṁ_w,p / J_w", "=ro_mwp/3600/ro_Jw", "m²", "out", d["area"] * k, total="F", fmt=F0)
    RO.baris("ro_msp", "Garam lolos ke permeat", "ṁ_s,p", "ṁ_s,p = ½(J_s,0+J_s,1)·A", "=(ro_Js0+ro_Js1)/2*ro_Aa*3600", "kg/jam",
             wt=d["msp"] * 3600 * k, total="F", fmt=F2)
    RO.baris("ro_msb", "Garam di brine", "ṁ_s,b", "ṁ_s,b = ṁ_s,f − ṁ_s,p", "=ro_ms-ro_msp", "kg/jam", wt=d["msb"] * 3600 * k, total="F",
             fmt=F1)
    RO.baris("ro_wp", "Fraksi massa permeat campuran", "w_p", "ṁ_s,p/(ṁ_s,p+ṁ_w,p)", "=ro_msp/(ro_msp+ro_mwp)", "-", fmt=FE)
    RO.baris("ro_Qp", "Debit permeat (air tawar SWRO)", "Q_p", "Q = ṁ/(995+756·w)", "=(ro_msp+ro_mwp)/(c_d0+c_d1*ro_wp)", "m³/jam", "out",
             _kali(d["Qp"], 3600 * k), total="F", fmt=F2)
    RO.baris("ro_Cp", "TDS permeat SWRO", "C_p", "C_p = ṁ_s,p / Q_p", "=ro_msp/ro_Qp*1000", "mg/L", "out", _kali(d["Cp"], 1000), fmt=F1)
    RO.baris("ro_rej", "Rejeksi garam", "R_s", "R = 1 − C_p/C_f", "=1-ro_Cp/1000/ro_Cf", "-", wt=d["rej"], fmt="0.000%")
    RO.baris("ro_wb", "Fraksi massa brine", "w_b", "ṁ_s,b/(ṁ_s,b+ṁ_w,b)", "=ro_msb/(ro_msb+ro_mwb)", "-", wt=d["wb"], fmt=F5)
    RO.baris("ro_Qb", "Debit brine", "Q_b", "Q = ṁ/(995+756·w)", "=(ro_msb+ro_mwb)/(c_d0+c_d1*ro_wb)", "m³/jam",
             wt=_kali(d["Qb"], 3600 * k), total="F", fmt=F2)
    RO.baris("ro_Cb", "Konsentrasi brine", "C_b", "C = w·ρ", "=ro_wb*(c_d0+c_d1*ro_wb)", "g/L", wt=d["Cb"], fmt=F3)
    RO.sub("Pompa HP, pressure exchanger (PX), booster")
    RO.baris("ro_Qpx", "Debit melalui PX (sisi tekanan rendah)", "Q_PX", "Q_PX = Q_b (aliran volumetrik seimbang)", "=ro_Qb", "m³/jam",
             wt=_kali(d["Qf"], (1 - d["split_hp"]) * 3600 * k), total="F", fmt=F2)
    RO.baris("ro_Qhp", "Debit melalui pompa HP", "Q_HP", "Q_HP = Q_f − Q_PX", "=ro_Qf-ro_Qpx", "m³/jam",
             wt=_kali(d["Qf"], d["split_hp"] * 3600 * k), total="F", fmt=F2)
    RO.baris("ro_dPhp", "Kenaikan tekanan pompa HP", "ΔP_HP", "ΔP = P_f − P_atm", "=ro_P-c_Patm", "bar", fmt=F3)
    RO.baris("ro_Whp", "Daya pompa HP", "W_HP", "W = Q_HP·ΔP_HP / η_HP", "=ro_Qhp/3600*ro_dPhp*1E5/ro_eHP/1000", "kW", "out",
             d["Whp"] / 1000 * k, total="F", fmt=F1)
    RO.baris("ro_Ppx", "Tekanan keluar PX (sisi umpan)", "P_PX", "P_PX = P_atm + η_PX·(P_f − ΔP_ch − P_atm)",
             "=c_Patm+ro_ePX*(ro_P-ro_dPch-c_Patm)", "bar", wt=d["Ppx"], fmt=F3)
    RO.baris("ro_dPbp", "Kenaikan tekanan booster", "ΔP_BP", "ΔP = P_f − P_PX", "=ro_P-ro_Ppx", "bar", wt=d["dPbp"], fmt=F3)
    RO.baris("ro_Wbp", "Daya pompa booster", "W_BP", "W = Q_PX·ΔP_BP / η_BP", "=ro_Qpx/3600*ro_dPbp*1E5/ro_eBP/1000", "kW",
             wt=d["Wbp"] / 1000 * k, total="F", fmt=F2)
    RO.baris("ro_Erec", "Energi hidraulik dipulihkan PX (info)", "", "Q_PX·(P_PX − P_atm)", "=ro_Qpx/3600*(ro_Ppx-c_Patm)*1E5/1000",
             "kW", total="F", fmt=F1)
    RO.baris("ro_W", "Daya total SWRO", "W", "W = W_HP + W_BP", "=ro_Whp+ro_Wbp", "kW", "out", h.daya_kw, total="F", fmt=F1)
    RO.baris("ro_SEC", "Konsumsi energi spesifik", "SEC", "SEC = W / Q_p", "=ro_W/ro_Qp", "kWh/m³", "out", h.sec_kwh_m3, fmt=F3)

    RO.bagian("C. OUTPUT — ALIRAN KELUAR")
    RO.kepala()
    RO.baris(None, "Air tawar SWRO (produk): air", "", "", "=ro_mwp", "kg/jam", "link", h.produk.air_kg_jam, total="F", fmt=F1)
    RO.baris(None, "Air tawar SWRO (produk): TDS", "", "", "=ro_msp", "kg/jam", "link", h.produk.tds_kg_jam, total="F", fmt=F2)
    RO.baris(None, "Brine → Tahap 3 LSRRO: air", "", "", "=ro_mwb", "kg/jam", "link", h.konsentrat.air_kg_jam, total="F", fmt=F1)
    RO.baris(None, "Brine → Tahap 3 LSRRO: garam", "", "", "=ro_msb", "kg/jam", "link", h.konsentrat.tds_kg_jam, total="F", fmt=F1)

    RO.bagian("D. JUMLAH & UKURAN EQUIPMENT")
    RO.kepala()
    RO.baris("ro_nEL", "Elemen SWRO (plant) — luas WaterTAP", "n_el", "ROUNDUP(A·F / A_el)", "=ROUNDUP(ro_Aa*b_F/ro_Ael,0)", "elemen",
             fmt=F0)
    RO.baris("ro_nPVp", "Pressure vessel (plant) — luas WaterTAP", "n_PV", "ROUNDUP(n_el / n_el/PV)", "=ROUNDUP(ro_nEL/ro_nPV,0)", "PV",
             fmt=F0)
    RO.baris("ro_PVtr", "Pressure vessel per train — luas WaterTAP", "", "ROUNDUP(n_PV / N)", "=ROUNDUP(ro_nPVp/b_N,0)", "PV/train", "out",
             total="N", fmt=F0)
    RO.baris("ro_Ad", "Luas membran pada fluks desain praktik", "A_desain", "A = ṁ_w,p / J_desain", "=ro_mwp/ro_Jd", "m²", total="F",
             ket="Pembanding konsultan (tidak dipakai aplikasi)", fmt=F0)
    RO.baris("ro_nELd", "Elemen SWRO (plant) — fluks desain", "", "ROUNDUP(A_desain·F / A_el)", "=ROUNDUP(ro_Ad*b_F/ro_Ael,0)",
             "elemen", fmt=F0)
    RO.baris("ro_PVd", "Pressure vessel per train — fluks desain", "", "ROUNDUP(ROUNDUP(n_el/n_el/PV)/N)",
             "=ROUNDUP(ROUNDUP(ro_nELd/ro_nPV,0)/b_N,0)", "PV/train", "out", total="N", fmt=F0)
    RO.baris(None, "Pompa HP per train", "", "1 duty (+1 standby disarankan)", 1, "unit/train", "in", total="N", fmt=F0)
    RO.baris(None, "Kapasitas pompa HP per train", "", "Q_HP × beban; head = ΔP_HP", "=ro_Qhp*b_beban", "m³/jam", fmt=F1)
    RO.baris(None, "Daya pompa HP per train", "", "W_HP × beban", "=ro_Whp*b_beban", "kW", fmt=F1)
    RO.baris("ro_nPX", "Unit pressure exchanger per train", "", "ROUNDUP(Q_PX × beban / kapasitas 1 PX)",
             "=ROUNDUP(ro_Qpx*b_beban/ro_Qpxu,0)", "unit/train", "out", total="N", fmt=F0)
    RO.baris(None, "Pompa booster per train", "", "1 per train", 1, "unit/train", "in", total="N", fmt=F0)

    RO.bagian("E. BIAYA (metode costing WaterTAP, USD 2018)")
    RO.kepala()
    RO.baris("ro_Chp", "CAPEX pompa HP", "", "TIC × c_HP × W_HP[W]", "=ro_TIC*ro_hp*ro_Whp*1000", "USD", wt=d["C_hp"] * k, total="F",
             fmt=F0)
    RO.baris("ro_Cbp", "CAPEX pompa booster", "", "TIC × c_HP × W_BP[W]", "=ro_TIC*ro_hp*ro_Wbp*1000", "USD", wt=d["C_bp"] * k,
             total="F", fmt=F0)
    RO.baris("ro_Cpx", "CAPEX pressure exchanger", "", "TIC × c_PX × Q_PX", "=ro_TIC*ro_hpx*ro_Qpx", "USD", wt=d["C_px"] * k, total="F",
             fmt=F0)
    RO.baris("ro_Cmem", "CAPEX membran", "", "TIC × c_mem × A", "=ro_TIC*ro_hm*ro_Aa", "USD", wt=d["C_mem"] * k, total="F", fmt=F0)
    RO.baris("ro_TCC", "CAPEX tahap SWRO", "CAPEX", "Σ", "=ro_Chp+ro_Cbp+ro_Cpx+ro_Cmem", "USD", "out", h.capex_usd, total="F", fmt=F0)
    RO.baris("ro_OPf", "OPEX tetap", "", "f_MLC·CAPEX + f_rep·c_mem·A", "=ro_MLC*ro_TCC+ro_frep*ro_hm*ro_Aa", "USD/tahun", "out",
             h.opex_lain_usd_thn, total="F", fmt=F0)
    RO.baris("ro_OPa", "Biaya aliran non-listrik", "", "tidak ada", 0, "USD/jam operasi", fmt=F2)
    RO.baris("ro_daya", "Daya listrik tahap SWRO", "", "= W", "=ro_W", "kW", "out", h.daya_kw, total="F", fmt=F1)

    RO.bagian("F. PEMERIKSAAN DESAIN & CATATAN KONSULTAN")
    RO.kepala()
    RO.baris(None, "Fluks rata-rata vs fluks desain praktik", "", "J_w / J_desain", "=ro_Jlmh/ro_Jd", "×", fmt=F2)
    RO.baris(None, "Status fluks", "", "", '=IF(ro_Jlmh<=1.2*ro_Jd,"OK","JAUH DI ATAS PRAKTIK")', "", fmt="General")
    RO.baris(None, "Tekanan umpan ≤ tekanan maksimum elemen standar?", "", "", '=IF(ro_P<=ro_Pmax,"OK","PERLU ELEMEN UHP")', "",
             fmt="General")
    RO.baris(None, "TDS permeat ≤ batas air minum?", "", "", '=IF(ro_Cp<=ro_TDSmax,"OK","PERLU BLENDING/PASS 2")', "", fmt="General")
    RO.catatan('=IF(ro_Jlmh>1.2*ro_Jd,"• Fluks "&FIXED(ro_Jlmh,1)&" LMH ("&FIXED(ro_Jlmh/ro_Jd,1)&"× fluks desain) karena WaterTAP '
               'mengoptimasi LCOW dengan harga membran murah tanpa batas fluks. Pakai jumlah PV baris ''fluks desain'' untuk tender '
               '(tekanan lebih rendah, luas lebih besar).","• Fluks "&FIXED(ro_Jlmh,1)&" LMH dalam rentang praktik.")', 30)
    RO.catatan("• Boron, remineralisasi, dan desinfeksi air minum belum dimodelkan.", 18)
    RO.selesai()


def _lsrro(bk, h):
    d, k = h.detail, h.faktor_skala
    n, st = d["n"], d["stage"]
    LS = Lembar(bk, bk.lembar["ls"], f"TAHAP {bk.no['ls']} · Low-Salt-Rejection RO ({n} tahap, optimasi LCOW WaterTAP)",
                "Tahap 1 = RO rejeksi tinggi (produk), tahap 2..n = membran rejeksi rendah; permeat tahap i+1 didaur ulang ke "
                "umpan tahap i. Tekanan, luas, dan B tahap 2..n adalah hasil optimasi WaterTAP (sel oranye).")
    LS.bagian("A. INPUT")
    LS.kepala()
    LS.baris("ls_fw", "Air umpan segar (brine SWRO)", "ṁ_w,F", "link", "=ro_mwb", "kg/jam", "link", total="F", fmt=F1)
    LS.baris("ls_fs", "Garam umpan segar", "ṁ_s,F", "link", "=ro_msb", "kg/jam", "link", total="F", fmt=F1)
    LS.baris("ls_n", "Jumlah tahap LSRRO", "n", "input skenario", n, "tahap", "in", fmt=F0)
    LS.baris("ls_Rsys", "Recovery volumetrik sistem (target)", "R_sys", "input skenario", d["Rsys"], "-", "in", fmt=FP1)
    LS.baris("ls_T", "Temperatur", "T", "WaterTAP LSRRO", d["T"], "°C", "in", fmt=F1)
    LS.baris("ls_frep", "Laju penggantian membran", "f_rep", "costing WaterTAP", d["frep"], "/tahun", "in", fmt=FP1)
    LS.baris("ls_herd", "Harga ERD", "c_ERD", "costing WaterTAP", d["herd"], "USD/(m³/jam)", "in", fmt=F0)
    _biaya_umum(LS, "ls", d)
    LS.baris("ls_Ael", "Luas aktif 1 elemen 8\"", "A_el", "katalog", 37, "m²", "in", fmt=F1)
    LS.baris("ls_nPV", "Elemen per pressure vessel", "", "praktik", 7, "elemen", "in", fmt=F0)
    for i, s in enumerate(st, start=1):
        LS.sub(f"Tahap {i}")
        LS.baris(f"ls_r{i}", f"Recovery air tahap {i}", f"r_{i}", "hasil optimasi WaterTAP", s["r"], "-", "wt", fmt=FP)
        LS.baris(f"ls_sp{i}", f"Lolos garam tahap {i} (garam ke permeat / garam umpan)", f"s_{i}", "hasil WaterTAP", s["s"], "-", "wt",
                 fmt=FP)
        LS.baris(f"ls_A{i}", f"Luas membran tahap {i} (per train-basis)", f"A_{i}", "hasil optimasi WaterTAP × faktor skala",
                 s["area"] * k, "m²", "wt", total="F", fmt=F1)
        LS.baris(f"ls_P{i}", f"Tekanan umpan tahap {i}", f"P_{i}", "batas/optimasi WaterTAP", s["P"], "bar", "wt", fmt=F3)
        LS.baris(f"ls_dP{i}", f"Pressure drop sisi umpan tahap {i}", f"ΔP_ch,{i}", "hasil WaterTAP", s["P"] - s["Pret"], "bar", "wt",
                 fmt=F4)
        LS.baris(f"ls_Pin{i}", f"Tekanan masuk pompa primer {i}", f"P_in,{i}", "hasil WaterTAP", s["pp_Pin"], "bar", "wt",
                 ket="Tahap 1: atmosfer; tahap 2: keluaran ERD 1; tahap >2: brine tahap sebelumnya", fmt=F3)
        LS.baris(f"ls_eP{i}", f"Efisiensi pompa primer {i}", "η", "WaterTAP", s["pp_eta"], "-", "in", fmt=FP1)
        if i >= 2:
            LS.baris(f"ls_eB{i}", f"Efisiensi pompa booster {i}", "η", "WaterTAP", s["bp_eta"], "-", "in", fmt=FP1)
        if "erd_eta" in s:
            LS.baris(f"ls_eE{i}", f"Efisiensi ERD tahap {i} (turbin)", "η_ERD", "WaterTAP", s["erd_eta"], "-", "in", fmt=FP1)
        LS.baris(f"ls_B{i}", f"Permeabilitas garam tahap {i} (info)", f"B_{i}", "WaterTAP", s["B"], "L/(m²·jam)",
                 "in" if i == 1 else "wt", fmt=F3)
        LS.baris(f"ls_hm{i}", f"Harga membran tahap {i}", "", "standar (tahap 1) / tekanan tinggi", s["hm"], "USD/m²", "in", fmt=F0)

    LS.bagian("B. PERHITUNGAN — NERACA DAUR ULANG (analitik, n tahap)",
              "W_i = (1−r_{i−1})·W_{i−1} + r_{i+1}·W_{i+1}. Rekursi mundur: W_{i+1} = g_i·W_i, g_{n−1} = 1−r_{n−1}, "
              "g_i = (1−r_i)/(1 − r_{i+2}·g_{i+1}); W_1 = F/(1 − r_2·g_1). Rumus yang sama untuk garam dengan s_i.")
    LS.kepala()
    for jenis, r_, F_, W_, g_, lbl in (("air", "ls_r", "ls_fw", "ls_W", "ls_g", "Air"), ("garam", "ls_sp", "ls_fs", "ls_S", "ls_gs", "Garam")):
        for i in range(n - 1, 0, -1):
            rumus = f"=1-{r_}{i}" if i == n - 1 else f"=(1-{r_}{i})/(1-{r_}{i + 2}*{g_}{i + 1})"
            LS.baris(f"{g_}{i}", f"Rasio daur ulang {jenis} g_{i}", f"g_{i}", "g_{n−1} = 1−r_{n−1}" if i == n - 1 else
                     "g_i = (1−r_i)/(1 − r_{i+2}·g_{i+1})", rumus, "-", fmt=F5)
        wt_w = {1: st[0]["Wf" if jenis == "air" else "Sf"]}
        LS.baris(f"{W_}1", f"{lbl} umpan tahap 1 (segar + daur ulang)", f"{W_[-1]}_1", "F/(1 − r_2·g_1)" if n > 1 else "= F",
                 f"={F_}/(1-{r_}2*{g_}1)" if n > 1 else f"={F_}", "kg/jam", wt=wt_w[1] * 3600 * k, total="F", fmt=F1)
        for i in range(2, n + 1):
            LS.baris(f"{W_}{i}", f"{lbl} umpan tahap {i}", f"{W_[-1]}_{i}", f"g_{i - 1}·{W_[-1]}_{i - 1}", f"={g_}{i - 1}*{W_}{i - 1}",
                     "kg/jam", wt=st[i - 1]["Wf" if jenis == "air" else "Sf"] * 3600 * k, total="F", fmt=F1)
    for i, s in enumerate(st, start=1):
        LS.sub(f"Tahap {i}: aliran & sifat")
        LS.baris(f"ls_pw{i}", f"Air permeat tahap {i}", f"P_w,{i}", f"r_{i}·W_{i}", f"=ls_r{i}*ls_W{i}", "kg/jam", wt=s["Wp"] * 3600 * k,
                 total="F", fmt=F1)
        LS.baris(f"ls_ps{i}", f"Garam permeat tahap {i}", f"P_s,{i}", f"s_{i}·S_{i}", f"=ls_sp{i}*ls_S{i}", "kg/jam",
                 wt=s["Sp"] * 3600 * k, total="F", fmt=F2)
        LS.baris(f"ls_bw{i}", f"Air brine tahap {i}", f"B_w,{i}", f"W_{i} − P_w,{i}", f"=ls_W{i}-ls_pw{i}", "kg/jam", total="F", fmt=F1)
        LS.baris(f"ls_bs{i}", f"Garam brine tahap {i}", f"B_s,{i}", f"S_{i} − P_s,{i}", f"=ls_S{i}-ls_ps{i}", "kg/jam", total="F", fmt=F1)
        LS.baris(f"ls_wf{i}", f"Fraksi massa umpan tahap {i}", "w_f", "S/(S+W)", f"=ls_S{i}/(ls_S{i}+ls_W{i})", "-", fmt=F5)
        LS.baris(f"ls_wb{i}", f"Fraksi massa brine tahap {i}", "w_b", "B_s/(B_s+B_w)", f"=ls_bs{i}/(ls_bs{i}+ls_bw{i})", "-", fmt=F5)
        LS.baris(f"ls_wp{i}", f"Fraksi massa permeat tahap {i}", "w_p", "P_s/(P_s+P_w)", f"=ls_ps{i}/(ls_ps{i}+ls_pw{i})", "-",
                 wt=s["Sp"] / (s["Sp"] + s["Wp"]), fmt=F5)
        LS.baris(f"ls_Cf{i}", f"Konsentrasi umpan tahap {i}", "C_f", "w·(995+756w)", f"=ls_wf{i}*(c_d0+c_d1*ls_wf{i})", "g/L", fmt=F2)
        LS.baris(f"ls_Cp{i}", f"Konsentrasi permeat tahap {i}", "C_p", "w·(995+756w)", f"=ls_wp{i}*(c_d0+c_d1*ls_wp{i})", "g/L", fmt=F3)
        LS.baris(f"ls_rej{i}", f"Rejeksi teramati tahap {i}", "R", "1 − C_p/C_f", f"=1-ls_Cp{i}/ls_Cf{i}", "-", wt=s["rej"], fmt=FP)
        LS.baris(f"ls_pib{i}", f"Tekanan osmotik brine tahap {i}", "π_b", "π = 2φ·m·ρ_w·R·T", "=" + piosm(f"ls_wb{i}", "(ls_T+273.15)"),
                 "bar", fmt=F2)
        LS.baris(f"ls_pip{i}", f"Tekanan osmotik permeat tahap {i}", "π_p", "idem", "=" + piosm(f"ls_wp{i}", "(ls_T+273.15)"), "bar",
                 fmt=F2)
        LS.baris(f"ls_NDP{i}", f"Tekanan pendorong bersih di ujung keluar tahap {i}", "NDP", "(P − ΔP_ch − P_atm) − (π_b − π_p)",
                 f"=(ls_P{i}-ls_dP{i}-c_Patm)-(ls_pib{i}-ls_pip{i})", "bar", ket="Harus > 0 (bulk; CP menurunkan nilai nyata)", fmt=F2)
        LS.baris(f"ls_J{i}", f"Fluks air rata-rata tahap {i}", "J", "J = P_w / A", f"=ls_pw{i}/ls_A{i}", "L/(m²·jam)", "out",
                 s["J"] * 3600, fmt=F2)

    LS.bagian("B2. PERHITUNGAN — PRODUK, POMPA & ERD",
              "Pompa: W = Q·ΔP/η. ERD (turbin): W = −Q·ΔP·η. Pompa primer i>1 hanya menambah tekanan bila tekanan masuknya < P_i.")
    LS.kepala()
    vol = lambda m, s, w: f"=({m}+{s})/(c_d0+c_d1*{w})"  # noqa: E731
    LS.baris("ls_Qprod", "Debit produk (permeat tahap 1)", "Q_prod", "ṁ/(995+756w)", vol("ls_pw1", "ls_ps1", "ls_wp1"), "m³/jam", "out",
             _kali(d["Qprod"], 3600 * k), total="F", fmt=F2)
    LS.baris("ls_Cprod", "TDS produk LSRRO", "C_prod", "C_p tahap 1", "=ls_Cp1*1000", "mg/L", "out", fmt=F1)
    LS.baris("ls_Qfeed", "Debit umpan segar", "Q_F", "ṁ/(995+756w)", "=(ls_fw+ls_fs)/(c_d0+c_d1*ls_fs/(ls_fs+ls_fw))", "m³/jam",
             wt=_kali(d["Qf"], 3600 * k), total="F", fmt=F2)
    LS.baris("ls_Rv", "Recovery volumetrik tercapai", "R_v", "Q_prod / Q_F", "=ls_Qprod/ls_Qfeed", "-", wt=d["Rsys"], fmt=FP)
    pw = lambda q, dp, eta: f"={q}/3600*({dp})*1E5/{eta}/1000"  # noqa: E731
    suku = []
    for i, s in enumerate(st, start=1):
        q_in = "ls_Qfeed" if i == 1 else f"ls_Qb{i - 1}"
        LS.baris(f"ls_Qb{i}", f"Debit brine tahap {i}", f"Q_B{i}", "ṁ/(995+756w)", vol(f"ls_bw{i}", f"ls_bs{i}", f"ls_wb{i}"), "m³/jam",
                 fmt=F2)
        LS.baris(f"ls_Wpp{i}", f"Pompa primer {i}", f"W_PP{i}", f"Q·(P_{i} − P_in,{i})/η", pw(q_in, f"ls_P{i}-ls_Pin{i}", f"ls_eP{i}"),
                 "kW", wt=s["pp_W"] / 1000 * k, total="F", fmt=F2)
        suku.append(f"ls_Wpp{i}")
        if i >= 2:
            LS.baris(f"ls_Qbp{i}", f"Debit booster {i} (permeat tahap {i})", f"Q_BP{i}", "ṁ/(995+756w)",
                     vol(f"ls_pw{i}", f"ls_ps{i}", f"ls_wp{i}"), "m³/jam", fmt=F4)
            LS.baris(f"ls_Wbp{i}", f"Pompa booster {i} (permeat {i} → P_{i - 1})", f"W_BP{i}", f"Q_BP{i}·(P_{i - 1} − P_atm)/η",
                     pw(f"ls_Qbp{i}", f"ls_P{i - 1}-c_Patm", f"ls_eB{i}"), "kW", wt=s["bp_W"] / 1000 * k, total="F", fmt=F2)
            suku.append(f"ls_Wbp{i}")
        if "erd_eta" in s:
            p_keluar = "c_Patm" if i == n else f"ls_Pin{i + 1}"
            LS.baris(f"ls_Werd{i}", f"ERD tahap {i}, daya dipulihkan", f"W_ERD{i}",
                     f"−Q_B{i}·(P_{i} − ΔP_ch,{i} − P_keluar)·η_ERD",
                     f"=-ls_Qb{i}/3600*(ls_P{i}-ls_dP{i}-{p_keluar})*1E5*ls_eE{i}/1000", "kW", wt=s["erd_W"] / 1000 * k, total="F",
                     ket="Keluar ke " + ("buangan (atmosfer)" if i == n else f"pompa primer {i + 1}"), fmt=F1)
            suku.append(f"ls_Werd{i}")
    LS.baris("ls_W", "Daya bersih LSRRO", "W_net", "Σ pompa + Σ ERD", "=" + "+".join(suku), "kW", "out", h.daya_kw, total="F", fmt=F1)
    LS.baris("ls_SEC", "Konsumsi energi spesifik", "SEC", "W_net / Q_prod", "=ls_W/ls_Qprod", "kWh/m³", "out", h.sec_kwh_m3, fmt=F3)
    pompa = "+".join(x for x in suku if not x.startswith("ls_Werd"))
    erd = "+".join(x for x in suku if x.startswith("ls_Werd")) or "0"
    LS.baris("ls_ER", "Fraksi energi dipulihkan", "", "−Σ ERD / Σ pompa", f"=-({erd})/({pompa})", "-", fmt=FP)

    LS.bagian("C. OUTPUT — ALIRAN KELUAR")
    LS.kepala()
    LS.baris(None, "Air tawar LSRRO (produk): air", "", "= P_w,1", "=ls_pw1", "kg/jam", "link", h.produk.air_kg_jam, total="F", fmt=F1)
    LS.baris(None, "Air tawar LSRRO (produk): TDS", "", "= P_s,1", "=ls_ps1", "kg/jam", "link", h.produk.tds_kg_jam, total="F", fmt=F2)
    LS.baris("ls_bwN", "Brine → Tahap 4 MVC: air", "", f"= B_w,{n}", f"=ls_bw{n}", "kg/jam", "link", h.konsentrat.air_kg_jam, total="F",
             fmt=F1)
    LS.baris("ls_bsN", "Brine → Tahap 4 MVC: garam", "", f"= B_s,{n}", f"=ls_bs{n}", "kg/jam", "link", h.konsentrat.tds_kg_jam,
             total="F", fmt=F1)
    LS.baris(None, "Cek neraca air (masuk − keluar)", "", f"F − P_w,1 − B_w,{n}", "=ls_fw-ls_pw1-ls_bwN", "kg/jam", fmt=F3)

    LS.bagian("D. JUMLAH & UKURAN EQUIPMENT")
    LS.kepala()
    for i in range(1, n + 1):
        LS.baris(f"ls_nEL{i}", f"Elemen tahap {i} (plant)", "", "ROUNDUP(A_i·F / A_el)", f"=ROUNDUP(ls_A{i}*b_F/ls_Ael,0)", "elemen", fmt=F0)
        LS.baris(f"ls_PV{i}", f"Pressure vessel tahap {i} per train", "", "ROUNDUP(ROUNDUP(n_el/n_el/PV)/N)",
                 f"=ROUNDUP(ROUNDUP(ls_nEL{i}/ls_nPV,0)/b_N,0)", "PV/train", "out", total="N", fmt=F0)
    LS.baris(None, "Pompa primer 1 per train", "", "1 duty", 1, "unit/train", "in", total="N", fmt=F0)
    LS.baris(None, "Daya pompa primer 1 per train", "", "W_PP1 × beban", "=ls_Wpp1*b_beban", "kW", fmt=F1)
    if n >= 2:
        LS.baris(None, "Pompa booster per train", "", "tahap 2..n", n - 1, "unit/train", "in", total="N", fmt=F0)
        LS.baris(None, "Pompa primer 2..n per train (head kecil bila tekanan sudah dipenuhi)", "", "tahap 2..n", n - 1, "unit/train",
                 "in", total="N", fmt=F0)
    LS.baris(None, "ERD per train", "", "tahap 1 & tahap terakhir", len([s for s in st if "erd_eta" in s]), "unit/train", "in",
             total="N", fmt=F0)

    LS.bagian("E. BIAYA (metode costing LSRRO WaterTAP, USD 2018)",
              "Pompa LSRRO dihargai dari tekanan keluar × debit (bukan daya): CAPEX = TIC·c_HP·P_out·Q. Membran tahap 1 standar, "
              "tahap 2..n tekanan tinggi.")
    LS.kepala()
    cp = lambda p, q: f"=ls_TIC*ls_hp*{p}*1E5*{q}/3600"  # noqa: E731
    capex = []
    for i, s in enumerate(st, start=1):
        q_in = "ls_Qfeed" if i == 1 else f"ls_Qb{i - 1}"
        LS.baris(f"ls_Cpp{i}", f"CAPEX pompa primer {i}", "", f"TIC·c_HP·P_{i}·Q", cp(f"ls_P{i}", q_in), "USD", wt=s["pp_C"] * k, total="F",
                 fmt=F0)
        capex.append(f"ls_Cpp{i}")
        if i >= 2:
            LS.baris(f"ls_Cbp{i}", f"CAPEX booster {i}", "", f"TIC·c_HP·P_{i - 1}·Q_BP{i}", cp(f"ls_P{i - 1}", f"ls_Qbp{i}"), "USD",
                     wt=s["bp_C"] * k, total="F", fmt=F0)
            capex.append(f"ls_Cbp{i}")
        if "erd_eta" in s:
            LS.baris(f"ls_Ce{i}", f"CAPEX ERD tahap {i}", "", f"TIC·c_ERD·Q_B{i}", f"=ls_TIC*ls_herd*ls_Qb{i}", "USD", wt=s["erd_C"] * k,
                     total="F", fmt=F0)
            capex.append(f"ls_Ce{i}")
        LS.baris(f"ls_Cmem{i}", f"CAPEX membran tahap {i}", "", f"TIC·c_mem,{i}·A_{i}", f"=ls_TIC*ls_hm{i}*ls_A{i}", "USD",
                 wt=s["C_mem"] * k, total="F", fmt=F0)
        capex.append(f"ls_Cmem{i}")
    LS.baris("ls_TCC", "CAPEX tahap LSRRO", "CAPEX", "Σ", "=" + "+".join(capex), "USD", "out", h.capex_usd, total="F", fmt=F0)
    LS.baris("ls_OPf", "OPEX tetap", "", "f_MLC·CAPEX + f_rep·Σ c_mem,i·A_i",
             "=ls_MLC*ls_TCC+ls_frep*(" + "+".join(f"ls_hm{i}*ls_A{i}" for i in range(1, n + 1)) + ")", "USD/tahun", "out",
             h.opex_lain_usd_thn, total="F", fmt=F0)
    LS.baris("ls_OPa", "Biaya aliran non-listrik", "", "tidak ada", 0, "USD/jam operasi", fmt=F2)
    LS.baris("ls_daya", "Daya listrik tahap LSRRO", "", "= W_net", "=ls_W", "kW", "out", h.daya_kw, total="F", fmt=F1)

    LS.bagian("F. PEMERIKSAAN DESAIN & CATATAN KONSULTAN")
    LS.kepala()
    LS.baris(None, "Tekanan tahap 1 ≤ elemen standar (82,7 bar)?", "", "", '=IF(ls_P1<=ro_Pmax,"OK","PERLU ELEMEN & VESSEL UHP")', "",
             fmt="General")
    if n >= 2:
        LS.baris(None, f"Recovery tahap {n} bermakna (> 5 %)?", "", "", f'=IF(ls_r{n}>0.05,"OK","TAHAP {n} PRAKTIS TIDAK BERFUNGSI")',
                 "", fmt="General")
    LS.baris(None, "TDS produk LSRRO ≤ batas air minum?", "", "", '=IF(ls_Cprod<=ro_TDSmax,"OK","PERLU BLENDING")', "", fmt="General")
    if n >= 2:
        LS.baris("ls_Cpp2n", "CAPEX pompa primer 2..n (plant)", "", "Σ C_PP,i·F", "=(" + "+".join(f"ls_Cpp{i}" for i in range(2, n + 1))
                 + ")*b_F", "USD", ket="Dihargai sebagai pompa HP penuh walau dayanya bisa ≈ 0 → kemungkinan estimasi berlebih", fmt=F0)
        LS.catatan(f'=IF(ls_r{n}<=0.05,"• Optimasi WaterTAP menekan tahap {n} ke batas bawah (recovery "&FIXED(ls_r{n}*100,1)&" %): '
                   f'konfigurasi {n - 1} tahap kemungkinan setara dan lebih sederhana — uji di aplikasi.","• Semua tahap LSRRO '
                   'bekerja dengan recovery bermakna.")', 28)
    LS.catatan("• Tekanan > 82,7 bar butuh elemen/vessel ultra-high-pressure (UHP RO). Permeat LSRRO yang melebihi batas TDS "
               "air minum aman bila dicampur permeat SWRO (lihat 7 Ringkasan).", 28)
    LS.selesai()


def _mvc(bk, h, sk):
    d, k = h.detail, h.faktor_skala
    MV = Lembar(bk, bk.lembar["mv"], f"TAHAP {bk.no['mv']} · Mechanical Vapor Compression (evaporator 1 efek + kompresor uap)",
                "Brine dipanaskan awal oleh 2 HX (distilat & brine panas), diuapkan di evaporator; uap dikompresi lalu mengembun "
                "di sisi panas evaporator. Suhu & rasio tekanan = hasil optimasi LCOW WaterTAP (sel oranye).")
    MV.bagian("A. INPUT")
    MV.kepala()
    MV.baris("mv_mw", "Air umpan (brine LSRRO)", "ṁ_w,f", "link", "=ls_bwN", "kg/jam", "link", total="F", fmt=F1)
    MV.baris("mv_ms", "TDS umpan", "ṁ_s,f", "link", "=ls_bsN", "kg/jam", "link", total="F", fmt=F1)
    MV.baris("mv_wb", "Target fraksi TDS brine keluar MVC", "w_b", "input skenario", sk.konfig.param.target_brine_mvc, "-", "in", fmt=F3)
    MV.baris("mv_Tf", "Temperatur umpan", "T_f", "WaterTAP MVC", d["Tf"], "°C", "in", fmt=F2)
    MV.baris("mv_Tb", "Temperatur brine evaporator", "T_b", "hasil optimasi WaterTAP", d["Tb"], "°C", "wt", fmt=F2)
    MV.baris("mv_Pev", "Tekanan evaporator (P jenuh brine, termasuk BPE)", "P_ev", "WaterTAP (sifat air laut)", d["Pev"], "kPa", "wt",
             fmt=F3)
    MV.baris("mv_PR", "Rasio tekanan kompresor", "PR", "hasil optimasi WaterTAP", d["PR"], "-", "wt", fmt=F4)
    MV.baris("mv_eta", "Efisiensi isentropik kompresor", "η_c", "WaterTAP", d["eta"], "-", "in", fmt=FP1)
    MV.baris("mv_gam", "Rasio kalor spesifik uap (konstanta WaterTAP)", "γ", "WaterTAP compressor", 1.3, "-", "in", fmt=F2)
    MV.baris("mv_Uev", "Koefisien perpindahan panas evaporator", "U_ev", "WaterTAP", d["Uev"], "W/(m²·K)", "in", fmt=F0)
    MV.baris("mv_Uhx", "Koefisien perpindahan panas HX", "U_hx", "WaterTAP", d["Uhx"], "W/(m²·K)", "in", fmt=F0)
    MV.baris("mv_Tcd", "T keluar sisi dingin HX distilat", "T_c,d", "hasil WaterTAP", d["Tcd"], "°C", "wt", fmt=F2)
    MV.baris("mv_Tcb", "T keluar sisi dingin HX brine", "T_c,b", "hasil WaterTAP", d["Tcb"], "°C", "wt", fmt=F2)
    MV.baris("mv_Tdo", "T distilat keluar HX (produk)", "T_d,out", "hasil WaterTAP", d["Tdo"], "°C", "wt", fmt=F2)
    MV.baris("mv_Tbo", "T brine keluar HX", "T_b,out", "hasil WaterTAP", d["Tbo"], "°C", "wt", fmt=F2)
    MV.baris("mv_cpf", "Kalor spesifik umpan", "c_p,f", "diturunkan dari neraca HX WaterTAP", d["cpf"], "kJ/(kg·K)", "wt", fmt=F4)
    MV.baris("mv_dPf", "ΔP pompa umpan", "", "WaterTAP", d["dPf"], "kPa", "in", fmt=F2)
    MV.baris("mv_dPb", "ΔP pompa brine", "", "hasil WaterTAP", d["dPb"], "kPa", "wt", fmt=F2)
    MV.baris("mv_dPd", "ΔP pompa distilat", "", "WaterTAP", d["dPd"], "kPa", "in", fmt=F2)
    MV.baris("mv_ep", "Efisiensi pompa", "η_p", "WaterTAP", d["ep"], "-", "in", fmt=FP1)
    MV.baris("mv_rf", "Densitas umpan", "ρ_f", "WaterTAP (sifat air laut)", d["rf"], "kg/m³", "wt", fmt=F1)
    MV.baris("mv_rb", "Densitas brine panas", "ρ_b", "WaterTAP", d["rb"], "kg/m³", "wt", fmt=F1)
    MV.baris("mv_rd", "Densitas distilat panas", "ρ_d", "WaterTAP", d["rd"], "kg/m³", "wt", fmt=F1)
    MV.baris("mv_rdp", "Densitas distilat produk", "", "WaterTAP", d["rdp"], "kg/m³", "wt", fmt=F1)
    MV.baris("mv_rmx", "Densitas umpan masuk evaporator", "", "WaterTAP", d["rmx"], "kg/m³", "wt", fmt=F1)
    MV.baris("mv_hev", "Harga evaporator", "", "costing WaterTAP (USD 2020)", d["hev"], "USD/m²", "in", fmt=F0)
    MV.baris("mv_fmev", "Faktor material evaporator", "", "costing WaterTAP", d["fmev"], "×", "in", fmt=F1)
    MV.baris("mv_hhx", "Harga HX", "", "costing WaterTAP (USD 2020)", d["hhx"], "USD/m²", "in", fmt=F0)
    MV.baris("mv_fmhx", "Faktor material HX", "", "costing WaterTAP", d["fmhx"], "×", "in", fmt=F1)
    MV.baris("mv_hcp", "Harga dasar kompresor", "", "costing WaterTAP (USD 2001)", d["hcp"], "USD", "in", fmt=F0)
    MV.baris("mv_xcp", "Eksponen biaya kompresor", "", "costing WaterTAP", d["xcp"], "-", "in", fmt=F2)
    MV.baris("mv_hmx", "Harga mixer", "", "costing WaterTAP", d["hmx"], "USD/(L/s)", "in", fmt=F0)
    _biaya_umum(MV, "mv", d)

    MV.bagian("B. PERHITUNGAN — NERACA MASSA & EVAPORATOR")
    MV.kepala()
    MV.baris("mv_mf", "Laju umpan total", "ṁ_f", "ṁ_w + ṁ_s", "=mv_mw+mv_ms", "kg/jam", total="F", fmt=F1)
    MV.baris("mv_wf", "Fraksi TDS umpan", "w_f", "ṁ_s / ṁ_f", "=mv_ms/mv_mf", "-", wt=d["wf"], fmt=F5)
    MV.baris("mv_R", "Recovery (uap / umpan)", "R", "R = 1 − w_f / w_b (neraca garam)", "=1-mv_wf/mv_wb", "-", wt=d["R"], fmt=FP)
    MV.baris("mv_md", "Laju uap = distilat", "ṁ_d", "ṁ_d = R · ṁ_f", "=mv_R*mv_mf", "kg/jam", "out", h.produk.air_kg_jam, total="F", fmt=F1)
    MV.baris("mv_mb", "Laju brine keluar", "ṁ_b", "ṁ_f − ṁ_d", "=mv_mf-mv_md", "kg/jam", total="F", fmt=F1)
    MV.baris("mv_mbw", "Air dalam brine", "ṁ_w,b", "ṁ_b − ṁ_s", "=mv_mb-mv_ms", "kg/jam", wt=h.konsentrat.air_kg_jam, total="F", fmt=F1)
    MV.baris("mv_Tin", "T umpan masuk evaporator (campuran 2 HX)", "T_in", "R·T_c,d + (1−R)·T_c,b", "=mv_R*mv_Tcd+(1-mv_R)*mv_Tcb", "°C",
             wt=d["Tin"], fmt=F3)
    MV.baris("mv_dh", "Kalor laten pada T_b", "Δh_vap", "Sharqawy: Σ b_n·Tⁿ", "=" + dhvap("mv_Tb") + "/1000", "kJ/kg",
             wt=_kali(d["dh"], 1 / 1000), fmt=F2)
    MV.baris("mv_Qs", "Panas sensibel umpan", "Q_s", "ṁ_f·c_p·(T_b − T_in)", "=mv_mf/3600*mv_cpf*(mv_Tb-mv_Tin)", "kW", fmt=F1)
    MV.baris("mv_Ql", "Panas laten penguapan", "Q_l", "ṁ_d·Δh_vap", "=mv_md/3600*mv_dh", "kW", fmt=F1)
    MV.baris("mv_Qev", "Beban panas evaporator", "Q_ev", "Q_s + Q_l", "=mv_Qs+mv_Ql", "kW", "out", d["Qev"] / 1000 * k, total="F",
             ket="WaterTAP memakai entalpi larutan pekat (BPE & panas pencampuran) → selisih ±0,5 %", fmt=F1)

    MV.bagian("B2. PERHITUNGAN — KOMPRESOR UAP", "WaterTAP: T_s = T_in·PR^(1−1/γ) (γ = 1,3); η_c·(h_out − h_in) = h_vap(T_s) − h_in; "
              "h_vap(T) = h_w(T) + Δh_vap(T). T_out dicari dengan 1 langkah Newton.")
    MV.kepala()
    MV.baris("mv_Pout", "Tekanan keluar kompresor", "P_out", "PR · P_ev", "=mv_PR*mv_Pev", "kPa", wt=d["Pout"], fmt=F3)
    MV.baris("mv_TK", "T masuk kompresor", "T_in,c", "T_b + 273,15", "=mv_Tb+273.15", "K", fmt=F2)
    MV.baris("mv_Ts", "T keluar isentropik", "T_s", "T_s = T_in·PR^(1−1/γ)", "=mv_TK*mv_PR^(1-1/mv_gam)", "K", fmt=F2)
    MV.baris("mv_hin", "Entalpi uap masuk", "h_in", "h_w(T) + Δh_vap(T)", "=" + hv("mv_Tb"), "kJ/kg", wt=_kali(d["hin"], 1 / 1000), fmt=F2)
    MV.baris("mv_hs", "Entalpi uap isentropik", "h_s", "h_vap(T_s)", "=" + hv("(mv_Ts-273.15)"), "kJ/kg", fmt=F2)
    MV.baris("mv_dhs", "Kenaikan entalpi isentropik", "Δh_s", "h_s − h_in", "=mv_hs-mv_hin", "kJ/kg", fmt=F2)
    MV.baris("mv_hout", "Entalpi uap keluar aktual", "h_out", "h_in + Δh_s/η_c", "=mv_hin+mv_dhs/mv_eta", "kJ/kg",
             wt=_kali(d["hout"], 1 / 1000), fmt=F2)
    MV.baris("mv_Wc", "Daya kompresor", "W_c", "ṁ_d·Δh_s/η_c", "=mv_md/3600*mv_dhs/mv_eta", "kW", "out", d["Wc"] / 1000 * k, total="F",
             fmt=F1)
    MV.baris("mv_T1", "T keluar tebakan awal", "T_1", "T_in + (T_s − T_in)/η_c", "=mv_TK+(mv_Ts-mv_TK)/mv_eta", "K", fmt=F2)
    MV.baris("mv_h1", "Entalpi pada T_1", "h_1", "h_vap(T_1)", "=" + hv("(mv_T1-273.15)"), "kJ/kg", fmt=F2)
    MV.baris("mv_Tout", "T uap keluar kompresor (superheated)", "T_out", "T_1 + (h_out − h_1)/[(h_1 − h_s)/(T_1 − T_s)]",
             "=mv_T1+(mv_hout-mv_h1)/((mv_h1-mv_hs)/(mv_T1-mv_Ts))", "K", wt=d["Tout"], fmt=F2)
    MV.baris("mv_Tcond", "T kondensasi (jenuh pada P_out)", "T_cond", "El-Dessouky: e0 + e1/(ln(P/e2)+e3)", "=" + tsat("mv_Pout"), "K",
             wt=d["Tcond"], ket="Korelasi ini ±0,07 K berbeda dari WaterTAP → luas evaporator berbeda ±1 %", fmt=F2)

    MV.bagian("B3. PERHITUNGAN — LUAS EVAPORATOR & HX (LMTD pendekatan Chen, seperti WaterTAP)")
    MV.kepala()
    MV.baris("mv_dT1", "ΔT masuk evaporator", "ΔT_1", "T_out − T_b", "=mv_Tout-mv_TK", "K", wt=d["dT1"], fmt=F3)
    MV.baris("mv_dT2", "ΔT keluar evaporator", "ΔT_2", "T_cond − T_b", "=mv_Tcond-mv_TK", "K", wt=d["dT2"], fmt=F3)
    MV.baris("mv_LM", "LMTD evaporator (Chen)", "LMTD", "[ΔT1·ΔT2·(ΔT1+ΔT2)/2]^(1/3)", "=" + chen("mv_dT1", "mv_dT2"), "K", wt=d["lmtd"],
             fmt=F3)
    MV.baris("mv_Aev", "Luas evaporator", "A_ev", "Q_ev / (U_ev·LMTD)", "=mv_Qev*1000/(mv_Uev*mv_LM)", "m²", "out", d["Aev"] * k,
             total="F", fmt=F1)
    MV.baris("mv_Qhd", "Beban HX distilat", "Q_hd", "R·ṁ_f·c_p·(T_c,d − T_f)", "=mv_R*mv_mf/3600*mv_cpf*(mv_Tcd-mv_Tf)", "kW",
             wt=d["Qhd"] / 1000 * k, total="F", fmt=F1)
    MV.baris("mv_LMd", "LMTD HX distilat (Chen)", "", "ΔT1 = T_cond − T_c,d ; ΔT2 = T_d,out − T_f",
             "=" + chen("mv_Tcond-273.15-mv_Tcd", "mv_Tdo-mv_Tf"), "K", wt=d["lmtd_d"], fmt=F3)
    MV.baris("mv_Ahd", "Luas HX distilat", "A_hd", "Q_hd / (U_hx·LMTD)", "=mv_Qhd*1000/(mv_Uhx*mv_LMd)", "m²", "out", d["Ahd"] * k,
             total="F", fmt=F1)
    MV.baris("mv_Qhb", "Beban HX brine", "Q_hb", "(1−R)·ṁ_f·c_p·(T_c,b − T_f)", "=(1-mv_R)*mv_mf/3600*mv_cpf*(mv_Tcb-mv_Tf)", "kW",
             wt=d["Qhb"] / 1000 * k, total="F", fmt=F1)
    MV.baris("mv_LMb", "LMTD HX brine (Chen)", "", "ΔT1 = T_b − T_c,b ; ΔT2 = T_b,out − T_f", "=" + chen("mv_Tb-mv_Tcb", "mv_Tbo-mv_Tf"),
             "K", wt=d["lmtd_b"], fmt=F3)
    MV.baris("mv_Ahb", "Luas HX brine", "A_hb", "Q_hb / (U_hx·LMTD)", "=mv_Qhb*1000/(mv_Uhx*mv_LMb)", "m²", "out", d["Ahb"] * k,
             total="F", fmt=F1)

    MV.bagian("B4. PERHITUNGAN — POMPA & ENERGI")
    MV.kepala()
    pm = lambda m, rho, dp: f"={m}/{rho}/3600*{dp}*1000/mv_ep/1000"  # noqa: E731
    MV.baris("mv_Wpf", "Pompa umpan", "W_pf", "(ṁ_f/ρ_f)·ΔP/η", pm("mv_mf", "mv_rf", "mv_dPf"), "kW", wt=d["Wpf"] / 1000 * k, total="F",
             fmt=F2)
    MV.baris("mv_Wpb", "Pompa brine", "W_pb", "(ṁ_b/ρ_b)·ΔP/η", pm("mv_mb", "mv_rb", "mv_dPb"), "kW", wt=d["Wpb"] / 1000 * k, total="F",
             fmt=F2)
    MV.baris("mv_Wpd", "Pompa distilat", "W_pd", "(ṁ_d/ρ_d)·ΔP/η", pm("mv_md", "mv_rd", "mv_dPd"), "kW", wt=d["Wpd"] / 1000 * k,
             total="F", fmt=F2)
    MV.baris("mv_W", "Daya total MVC", "W", "W_c + Σ pompa", "=mv_Wc+mv_Wpf+mv_Wpb+mv_Wpd", "kW", "out", h.daya_kw, total="F", fmt=F1)
    MV.baris("mv_Qd", "Debit distilat", "Q_d", "ṁ_d / ρ_d,produk", "=mv_md/mv_rdp", "m³/jam", wt=_kali(d["Qd"], 3600 * k), total="F",
             fmt=F2)
    MV.baris("mv_SEC", "Konsumsi energi spesifik", "SEC", "W / Q_d", "=mv_W/mv_Qd", "kWh/m³", "out", h.sec_kwh_m3, fmt=F2)
    MV.baris("mv_COP", "Rasio panas dipindahkan / kerja kompresor (info)", "COP", "Q_ev / W_c", "=mv_Qev/mv_Wc", "-", fmt=F1)
    MV.baris("mv_rv", "Densitas uap masuk kompresor (gas ideal)", "ρ_v", "P·M_w/(R·T)", "=mv_Pev*1000*0.018015/(c_R*mv_TK)", "kg/m³",
             fmt=F4)
    MV.baris("mv_Qv", "Debit volumetrik uap masuk kompresor", "Q_v", "ṁ_d / ρ_v", "=mv_md/3600/mv_rv", "m³/s", total="F", fmt=F1)

    MV.bagian("C. OUTPUT — ALIRAN KELUAR")
    MV.kepala()
    MV.baris(None, "Distilat MVC (air tawar)", "", "= ṁ_d", "=mv_md", "kg/jam", "link", h.produk.air_kg_jam, total="F", fmt=F1)
    MV.baris(None, "Brine → Tahap 5 Kristalisasi: air", "", "= ṁ_w,b", "=mv_mbw", "kg/jam", "link", h.konsentrat.air_kg_jam, total="F",
             fmt=F1)
    MV.baris(None, "Brine → Tahap 5 Kristalisasi: TDS", "", "= ṁ_s", "=mv_ms", "kg/jam", "link", h.konsentrat.tds_kg_jam, total="F",
             fmt=F1)

    MV.bagian("D. JUMLAH & UKURAN EQUIPMENT (per train aktual = basis × beban)")
    MV.kepala()
    MV.baris(None, "Evaporator falling-film per train", "", "1 unit", 1, "unit/train", "in", total="N", fmt=F0)
    MV.baris(None, "Luas evaporator per unit", "", "A_ev × beban", "=mv_Aev*b_beban", "m²", "out", fmt=F1)
    MV.baris(None, "Kompresor uap (turbo-fan/sentrifugal) per train", "", "1 unit", 1, "unit/train", "in", total="N", fmt=F0)
    MV.baris(None, "Laju uap per kompresor", "", "ṁ_d × beban", "=mv_md*b_beban/3600", "kg/s", fmt=F2)
    MV.baris(None, "Debit volumetrik uap per kompresor", "", "Q_v × beban", "=mv_Qv*b_beban", "m³/s", fmt=F1)
    MV.baris(None, "Daya kompresor per unit", "", "W_c × beban", "=mv_Wc*b_beban", "kW", "out", fmt=F1)
    MV.baris(None, "HX pelat (distilat + brine) per train", "", "2 unit", 2, "unit/train", "in", total="N", fmt=F0)
    MV.baris(None, "Luas HX distilat per unit", "", "A_hd × beban", "=mv_Ahd*b_beban", "m²", fmt=F1)
    MV.baris(None, "Luas HX brine per unit", "", "A_hb × beban", "=mv_Ahb*b_beban", "m²", fmt=F1)
    MV.baris(None, "Pompa (umpan, brine, distilat) per train", "", "3 unit", 3, "unit/train", "in", total="N", fmt=F0)

    MV.bagian("E. BIAYA (metode costing WaterTAP, USD 2018)")
    MV.kepala()
    ce = "c_CE18/c_CE20"
    MV.baris("mv_Cev", "CAPEX evaporator", "", "TIC·c_ev·f_m·A_ev·CEPCI18/20", f"=mv_TIC*mv_hev*mv_fmev*mv_Aev*{ce}", "USD",
             wt=d["C_ev"] * k, total="F", fmt=F0)
    MV.baris("mv_Chd", "CAPEX HX distilat", "", "TIC·c_hx·f_m·A·CEPCI18/20", f"=mv_TIC*mv_hhx*mv_fmhx*mv_Ahd*{ce}", "USD",
             wt=d["C_hd"] * k, total="F", fmt=F0)
    MV.baris("mv_Chb", "CAPEX HX brine", "", "TIC·c_hx·f_m·A·CEPCI18/20", f"=mv_TIC*mv_hhx*mv_fmhx*mv_Ahb*{ce}", "USD", wt=d["C_hb"] * k,
             total="F", fmt=F0)
    MV.baris("mv_Ccp", "CAPEX kompresor", "", "TIC·c_c·ṁ_v[kg/s]·PR·(η/(1−η))^x·CEPCI18/01",
             "=mv_TIC*mv_hcp*(mv_md/3600)*mv_PR*(mv_eta/(1-mv_eta))^mv_xcp*c_CE18/c_CE01", "USD", wt=d["C_cp"] * k, total="F", fmt=F0)
    MV.baris("mv_Cmx", "CAPEX mixer umpan", "", "TIC·c_mix·Q[L/s]", "=mv_TIC*mv_hmx*mv_mf/mv_rmx/3.6", "USD", wt=d["C_mx"] * k,
             total="F", fmt=F0)
    MV.baris("mv_Cpp", "CAPEX pompa (3)", "", "TIC·c_HP·ΣW[W]", "=mv_TIC*mv_hp*(mv_Wpf+mv_Wpb+mv_Wpd)*1000", "USD", wt=d["C_pp"] * k,
             total="F", fmt=F0)
    MV.baris("mv_TCC", "CAPEX tahap MVC", "CAPEX", "Σ", "=mv_Cev+mv_Chd+mv_Chb+mv_Ccp+mv_Cmx+mv_Cpp", "USD", "out", h.capex_usd, total="F",
             fmt=F0)
    MV.baris("mv_OPf", "OPEX tetap", "", "f_MLC·CAPEX", "=mv_MLC*mv_TCC", "USD/tahun", "out", h.opex_lain_usd_thn, total="F", fmt=F0)
    MV.baris("mv_OPa", "Biaya aliran non-listrik", "", "tidak ada", 0, "USD/jam operasi", fmt=F2)
    MV.baris("mv_daya", "Daya listrik tahap MVC", "", "= W", "=mv_W", "kW", "out", h.daya_kw, total="F", fmt=F1)

    MV.bagian("F. PEMERIKSAAN DESAIN & CATATAN KONSULTAN")
    MV.kepala()
    MV.baris(None, "Rasio tekanan ≤ 2 (1 kompresor sentrifugal)?", "", "", '=IF(mv_PR<=2,"OK","PERLU KOMPRESOR BERTINGKAT")', "",
             fmt="General")
    MV.baris(None, "Porsi CAPEX evaporator", "", "C_ev / CAPEX", "=mv_Cev/mv_TCC", "-", fmt=FP1)
    MV.catatan("• Evaporator mendominasi CAPEX MVC karena faktor material (paduan tahan klorida). Brine mendekati jenuh NaCl → "
               "risiko kerak; kendalikan dengan suhu & seeding. Debit volumetrik uap besar → verifikasi kompresor ke vendor.", 28)
    MV.selesai()


def _kristal(bk, h, sk):
    d = h.detail
    KR = Lembar(bk, bk.lembar["kr"], f"TAHAP {bk.no['kr']} · Crystallizer NaCl (forced-circulation, model Crystallization WaterTAP)",
                "Disolve pada debit per train-basis (faktor skala 1) karena biaya kristalisator berskala ekonomi. WaterTAP "
                "menganggap seluruh TDS = NaCl; yield dibatasi fraksi NaCl dari komposisi ion permeat NF.")
    KR.bagian("A. INPUT")
    KR.kepala()
    KR.baris("kr_mw", "Air umpan (brine MVC)", "ṁ_w,f", "link", "=mv_mbw", "kg/jam", "link", total="F", fmt=F1)
    KR.baris("kr_ms", "TDS umpan (dianggap NaCl di model)", "ṁ_s,f", "link", "=mv_ms", "kg/jam", "link", total="F", fmt=F1)
    for kode in ("Na", "Cl", "Ca", "SO4"):
        KR.baris(f"kr_x{kode}", f"Fraksi {kode} dalam TDS (komposisi permeat NF)", f"x_{kode}", f"link {bk.lembar['nf']}", f"=nf_xp_{kode}", "-", "link",
                 fmt=F5)
    KR.baris("kr_Y", "Yield NaCl (fraksi NaCl tersedia yang mengkristal)", "Y", "input skenario", sk.konfig.param.yield_nacl, "-", "in",
             fmt=FP1)
    KR.baris("kr_Top", "Temperatur operasi", "T_op", "WaterTAP", d["Top"], "°C", "in", fmt=F1)
    KR.baris("kr_Tin", "Temperatur umpan model", "T_in", "WaterTAP", d["Tin"], "°C", "in", fmt=F1)
    KR.baris("kr_Pop", "Tekanan operasi (P jenuh larutan jenuh)", "P_op", "WaterTAP", d["Pop"], "kPa", "wt", fmt=F3)
    KR.baris("kr_rML", "Densitas cairan induk (mother liquor)", "ρ_L", "WaterTAP", d["rL"], "kg/m³", "wt", fmt=F1)
    KR.baris("kr_rcr", "Densitas kristal NaCl", "ρ_s", "WaterTAP", d["rs"], "kg/m³", "in", fmt=F0)
    KR.baris("kr_cpL", "Kalor spesifik larutan", "c_p,L", "WaterTAP", d["cpL"], "kJ/(kg·K)", "wt", fmt=F4)
    KR.baris("kr_cps", "Kalor spesifik kristal", "c_p,s", "WaterTAP", d["cps"], "kJ/(kg·K)", "wt", fmt=F4)
    KR.baris("kr_dHc", "Kalor kristalisasi NaCl", "ΔH_cr", "WaterTAP", d["dHc"], "kJ/kg", "in", fmt=F0)
    KR.baris("kr_hf", "Entalpi umpan brine pada T_in", "h_f", "WaterTAP (sifat larutan NaCl)", d["hf"], "kJ/kg", "wt", fmt=F2)
    KR.baris("kr_hL", "Entalpi cairan induk jenuh pada T_op", "h_L", "WaterTAP", d["hL"], "kJ/kg", "wt", fmt=F2)
    KR.baris("kr_hs", "Entalpi kristal NaCl pada T_op", "h_s", "WaterTAP", d["hs"], "kJ/kg", "wt", fmt=F2)
    KR.baris("kr_L", "Ukuran median kristal", "L", "WaterTAP", d["L"], "mm", "in", fmt=F2)
    KR.baris("kr_G", "Laju pertumbuhan kristal", "G", "WaterTAP", d["G"], "m/s", "in", fmt=FE)
    KR.baris("kr_KSB", "Konstanta Souders-Brown", "K_SB", "WaterTAP", d["KSB"], "m/s", "in", fmt=F3)
    KR.baris("kr_dTa", "Approach temperature HX sirkulasi", "ΔT_app", "WaterTAP", d["dTa"], "K", "in", fmt=F1)
    KR.baris("kr_hp", "Head pompa sirkulasi", "h", "costing WaterTAP", d["head"], "m", "in", fmt=F1)
    KR.baris("kr_ep", "Efisiensi pompa sirkulasi", "η", "costing WaterTAP", d["ep"], "-", "in", fmt=FP1)
    KR.baris("kr_Pst", "Tekanan uap pemanas (gauge)", "P_st", "costing WaterTAP", d["Pst"], "bar g", "in", fmt=F1)
    KR.baris("kr_cst", "Harga uap", "c_st", "costing WaterTAP", d["hst"], "USD/kg", "in", fmt=F4)
    KR.baris("kr_fob", "Biaya FOB kristalisator acuan", "C_ref", "Woods 2007 (USD 2007)", d["fob"], "USD", "in", fmt=F0)
    KR.baris("kr_ref", "Kapasitas acuan", "ṁ_ref", "Woods 2007", d["ref"], "kg/s", "in", fmt=F2)
    KR.baris("kr_iec", "Faktor instalasi peralatan", "IEC", "Diab & Gerogiorgis 2017", d["iec"], "×", "in", fmt=F2)
    KR.baris("kr_exp", "Eksponen kapasitas", "n", "Woods 2007", d["exp"], "-", "in", fmt=F2)
    KR.baris("kr_TIC", "Faktor instalasi (TIC)", "TIC", "costing WaterTAP", d["TIC"], "×", "in", fmt=F2)
    KR.baris("kr_MLC", "Faktor perawatan-tenaga kerja-kimia", "f_MLC", "costing WaterTAP", d["MLC"], "/tahun × CAPEX", "in", fmt=FP1)
    KR.baris("kr_carry", "Cairan induk terbawa per massa kristal", "", "input skenario (ASUMSI)", sk.konfig.param.cairan_terbawa, "-",
             "in", fmt=FP1)

    KR.bagian("B. PERHITUNGAN — NERACA MASSA & ENERGI")
    KR.kepala()
    KR.baris("kr_fN", "Fraksi TDS yang dapat menjadi NaCl", "f_NaCl", "min(x_Na/22,99 ; x_Cl/35,45)·58,44",
             "=MIN(kr_xNa/22.99,kr_xCl/35.45)*58.44", "-", fmt=F5)
    KR.baris("kr_YW", "Yield yang dimasukkan ke WaterTAP", "Y_WT", "Y·f_NaCl", "=kr_Y*kr_fN", "-", wt=d["Y"], fmt=F5)
    KR.baris("kr_cr", "Produksi kristal NaCl", "ṁ_cr", "Y_WT · ṁ_s,f", "=kr_YW*kr_ms", "kg/jam", "out", h.kristal_kg_jam, total="F", fmt=F1)
    KR.baris("kr_MLs", "NaCl terlarut di cairan induk", "ṁ_s,L", "ṁ_s,f − ṁ_cr", "=kr_ms-kr_cr", "kg/jam", wt=d["MLs"] * 3600, total="F",
             fmt=F1)
    KR.baris("kr_wsat", "Kelarutan NaCl pada T_op", "w_sat", "Sparrow 2003: 0,2628 + 62,75e-6·T + 1,084e-6·T²",
             "=0.2628+62.75E-6*kr_Top+1.084E-6*kr_Top^2", "-", wt=d["wsat"], fmt=F5)
    KR.baris("kr_MLw", "Air di cairan induk (jenuh)", "ṁ_w,L", "ṁ_s,L·(1 − w_sat)/w_sat", "=kr_MLs*(1-kr_wsat)/kr_wsat", "kg/jam",
             wt=d["MLw"] * 3600, total="F", fmt=F1)
    KR.baris("kr_mv", "Air diuapkan (kondensat)", "ṁ_v", "ṁ_w,f − ṁ_w,L", "=kr_mw-kr_MLw", "kg/jam", "out", d["mv"] * 3600, total="F",
             fmt=F1)
    KR.baris("kr_dh", "Kalor laten pada T_op", "Δh_vap", "Sharqawy", "=" + dhvap("kr_Top") + "/1000", "kJ/kg", wt=_kali(d["dh"], 1 / 1000),
             fmt=F2)
    KR.baris("kr_hv", "Entalpi uap air pada T_op", "h_v", "h_w(T) + Δh_vap(T) (Sharqawy)", "=" + hv("kr_Top"), "kJ/kg",
             wt=_kali(d["hv"], 1 / 1000), fmt=F2)
    KR.baris("kr_Q", "Kebutuhan panas kristalisator (neraca entalpi)", "Q", "Q = ṁ_v·h_v + ṁ_L·h_L + ṁ_cr·h_s − ṁ_f·h_f + ṁ_cr·ΔH_cr",
             "=(kr_mv*kr_hv+(kr_MLw+kr_MLs)*kr_hL+kr_cr*kr_hs-(kr_mw+kr_ms)*kr_hf+kr_cr*kr_dHc)/3600", "kW_th", "out", h.panas_kw,
             total="F", ket="Persamaan energi model Crystallization WaterTAP", fmt=F1)
    KR.baris("kr_Qapx", "Pendekatan cepat (info): c_p·ΔT + Δh_vap + ΔH_cr", "Q≈", "ṁ_f·c_p,L·(T_op−T_in) + ṁ_v·Δh_vap + ṁ_cr·ΔH_cr",
             "=((kr_mw+kr_ms)*kr_cpL*(kr_Top-kr_Tin)+kr_mv*kr_dh+kr_cr*kr_dHc)/3600", "kW_th", wt=h.panas_kw,
             ket="Selisih ±1 % karena entalpi larutan pekat ≠ c_p·ΔT", fmt=F1)
    KR.baris("kr_ssat", "Supersaturasi relatif (info)", "σ", "(w_setelah_uap − w_sat)/w_sat", "=(kr_ms/(kr_ms+kr_mw-kr_mv)-kr_wsat)/kr_wsat",
             "-", wt=d["ssat"], fmt=F3)

    KR.bagian("B2. PERHITUNGAN — UKURAN KRISTALISATOR")
    KR.kepala()
    KR.baris("kr_tres", "Waktu tinggal", "t_res", "L / (3,67·G)", "=kr_L/1000/(3.67*kr_G)/3600", "jam", wt=d["tres"], fmt=F3)
    KR.baris("kr_Qsv", "Debit volume kristal", "Q_s", "ṁ_cr / ρ_s", "=kr_cr/kr_rcr", "m³/jam", fmt=F3)
    KR.baris("kr_QLv", "Debit volume cairan induk", "Q_L", "(ṁ_w,L+ṁ_s,L)/ρ_L", "=(kr_MLw+kr_MLs)/kr_rML", "m³/jam", fmt=F3)
    KR.baris("kr_phi", "Fraksi volume padatan", "φ", "Q_s/(Q_s+Q_L)", "=kr_Qsv/(kr_Qsv+kr_QLv)", "-", wt=d["phi"], fmt=F4)
    KR.baris("kr_V", "Volume suspensi", "V", "(Q_s + Q_L)·t_res", "=(kr_Qsv+kr_QLv)*kr_tres", "m³", "out", d["V"], fmt=F2)
    KR.baris("kr_rmag", "Densitas magma", "", "φ·ρ_s", "=kr_phi*kr_rcr", "kg/m³", wt=d["rmag"], fmt=F1)
    KR.baris("kr_rsl", "Densitas slurry", "ρ_sl", "φ·ρ_s + (1−φ)·ρ_L", "=kr_phi*kr_rcr+(1-kr_phi)*kr_rML", "kg/m³", wt=d["rsl"], fmt=F1)
    KR.baris("kr_rv", "Densitas uap", "ρ_v", "P_op·M_w/(R·T_op)", "=kr_Pop*1000*0.018015/(c_R*(kr_Top+273.15))", "kg/m³", wt=d["rv"],
             fmt=F5)
    KR.baris("kr_vmax", "Kecepatan uap maksimum (Souders-Brown)", "v_max", "K_SB·√(ρ_L/ρ_v)", "=kr_KSB*SQRT(kr_rML/kr_rv)", "m/s", fmt=F3)
    KR.baris("kr_Qv", "Debit volume uap", "Q_v", "ṁ_v / ρ_v", "=kr_mv/3600/kr_rv", "m³/s", fmt=F2)
    KR.baris("kr_D", "Diameter kristalisator", "D", "√(4·Q_v/(π·v_max))", "=SQRT(4*kr_Qv/(PI()*kr_vmax))", "m", "out", d["D"], fmt=F3)
    KR.baris("kr_hsl", "Tinggi slurry", "h_sl", "4V/(π·D²)", "=4*kr_V/(PI()*kr_D^2)", "m", wt=d["hsl"], fmt=F3)
    KR.baris("kr_H", "Tinggi kristalisator", "H", "max(h_sl + 0,75D ; 1,5D)", "=MAX(kr_hsl+0.75*kr_D,1.5*kr_D)", "m", "out", d["H"], fmt=F3)
    KR.baris("kr_Qci", "Debit sirkulasi magma (HX)", "Q_circ", "Q / [ΔT_app·(φ·ρ_s·c_p,s + (1−φ)·ρ_L·c_p,L)]",
             "=kr_Q*1000/(kr_dTa*(kr_phi*kr_rcr*kr_cps*1000+(1-kr_phi)*kr_rML*kr_cpL*1000))", "m³/s", wt=d["Qcirc"], fmt=F4)
    KR.baris("kr_Wp", "Daya pompa sirkulasi", "W_p", "Q_circ·ρ_sl·g·h/η", "=kr_Qci*kr_rsl*c_g*kr_hp/kr_ep/1000", "kW", "out",
             d["W"] / 1000, total="F", fmt=F2)
    KR.baris("kr_Tst", "T jenuh uap pemanas", "T_st", "El-Dessouky, P = P_st + 1,01325 bar", "=" + tsat("(kr_Pst*100+101.325)"), "K",
             fmt=F2)
    KR.baris("kr_dhst", "Kalor laten uap pemanas", "Δh_st", "Sharqawy", "=" + dhvap("(kr_Tst-273.15)") + "/1000", "kJ/kg", fmt=F1)
    KR.baris("kr_mst", "Kebutuhan uap pemanas", "ṁ_st", "Q / Δh_st", "=kr_Q/kr_dhst*3600", "kg/jam", wt=_kali(d["steam"], 3600),
             total="F", fmt=F0)

    KR.bagian("C. OUTPUT — PRODUK & KEMURNIAN (metode aplikasi)")
    KR.kepala()
    KR.baris("kr_bit", "Bittern (cairan induk) total", "ṁ_bit", "ṁ_w,L + ṁ_s,L", "=kr_MLw+kr_MLs", "kg/jam", total="F", fmt=F1)
    KR.baris("kr_Qbit", "Debit bittern", "Q_bit", "ṁ/(997+750·w)", "=kr_bit/(997+750*kr_MLs/kr_bit)", "m³/jam", "out", h.konsentrat.debit,
             total="F", fmt=F3)
    KR.baris("kr_mCa", "Mol Ca dalam TDS umpan", "", "ṁ_s·x_Ca/40,08", "=kr_ms*kr_xCa/40.08", "kmol/jam", fmt=F4)
    KR.baris("kr_mSO", "Mol SO₄ dalam TDS umpan", "", "ṁ_s·x_SO4/96,06", "=kr_ms*kr_xSO4/96.06", "kmol/jam", fmt=F4)
    KR.baris("kr_gyp", "Gipsum ikut mengendap", "ṁ_gip", "min(mol Ca, mol SO₄)·172,17", "=MIN(kr_mCa,kr_mSO)*172.17", "kg/jam", fmt=F2)
    KR.baris("kr_nonN", "Garam non-NaCl di bittern", "", "ṁ_s·(1 − f_NaCl) − min(mol)·136,14", "=MAX(0,kr_ms*(1-kr_fN)-MIN(kr_mCa,kr_mSO)*136.14)",
             "kg/jam", fmt=F1)
    KR.baris("kr_imp", "Pengotor dari cairan induk terbawa", "", "carry·ṁ_cr·non-NaCl/ṁ_bit", "=kr_carry*kr_cr*kr_nonN/kr_bit", "kg/jam",
             fmt=F2)
    KR.baris("kr_pur", "Perkiraan kemurnian NaCl (berat kering)", "", "ṁ_cr/(ṁ_cr + gipsum + pengotor)", "=kr_cr/(kr_cr+kr_gyp+kr_imp)", "-",
             "out", None if h.kemurnian_persen is None else h.kemurnian_persen / 100, fmt=FP)

    KR.bagian("D. JUMLAH & UKURAN EQUIPMENT")
    KR.kepala()
    KR.baris(None, "Kristalisator forced-circulation per train", "", "1 unit (D × H di atas, per train-basis)", 1, "unit/train", "in",
             total="N", fmt=F0)
    KR.baris(None, "Pompa sirkulasi magma per train", "", "1 unit", 1, "unit/train", "in", total="N", fmt=F0)
    KR.baris(None, "Kapasitas pompa sirkulasi per unit", "", "Q_circ × beban", "=kr_Qci*3600*b_beban", "m³/jam", fmt=F0)
    KR.baris(None, "Pemanas uap (HX sirkulasi) beban per unit", "", "Q × beban", "=kr_Q*b_beban", "kW_th", fmt=F0)
    KR.baris(None, "Sentrifus + pengering garam per train (tidak dimodelkan)", "", "rekomendasi", 1, "unit/train", "in", total="N", fmt=F0)

    KR.bagian("E. BIAYA (metode costing WaterTAP berbasis massa kristal, USD 2018)")
    KR.kepala()
    KR.baris("kr_C", "CAPEX kristalisator", "", "TIC·IEC·C_ref·(ṁ_cr[kg/s]/ṁ_ref)^n·CEPCI18/07",
             "=kr_TIC*kr_iec*kr_fob*((kr_cr/3600)/kr_ref)^kr_exp*c_CE18/c_CE07", "USD", "out", h.capex_usd, total="F", fmt=F0)
    KR.baris("kr_OPf", "OPEX tetap", "", "f_MLC·CAPEX", "=kr_MLC*kr_C", "USD/tahun", "out", h.opex_lain_usd_thn, total="F", fmt=F0)
    KR.baris("kr_OPa", "Biaya uap pemanas", "", "ṁ_st·c_st·8766/8760", "=kr_mst*kr_cst*c_jamWT/8760", "USD/jam operasi", "out",
             h.opex_aliran_usd_jam, total="F", fmt=F2)
    KR.baris("kr_daya", "Daya listrik tahap kristalisasi", "", "= W_p", "=kr_Wp", "kW", "out", h.daya_kw, total="F", fmt=F2)
    KR.baris("kr_panas", "Energi termal tahap kristalisasi", "", "= Q", "=kr_Q", "kW_th", "out", h.panas_kw, total="F", fmt=F1)

    KR.bagian("F. CATATAN KONSULTAN")
    KR.catatan("• Kristalisator memakai uap (lihat kebutuhan uap di atas) — penyumbang OPEX non-listrik terbesar. Opsi hemat energi: "
               "kristalisator MVR atau pemanfaatan panas buangan.", 28)
    KR.catatan('=IF(kr_pur<0.995,"• Kemurnian "&FIXED(kr_pur*100,1)&" % belum memenuhi garam industri ≥ 99,5 % NaCl tanpa pencucian; '
               'tambahkan washing/elutriation.","• Kemurnian memenuhi ≥ 99,5 % NaCl.")', 18)
    KR.catatan("• Sentrifus, pengering, dan penanganan bittern belum dimodelkan. CAPEX berskala ekonomi: dihitung per train-basis lalu ×F "
               "seperti aplikasi.", 28)
    KR.selesai()


def _ekonomi(bk, sk, P):
    e = sk.ekonomi
    EK = Lembar(bk, bk.lembar["ek"], f"{bk.lembar['ek'].split()[0]} · Ekonomi & lingkungan plant (Rupiah) — sama dengan core/ekonomi.py",
                "Nilai default bertanda ASUMSI — ganti sel kuning dengan data terbaru (kurs, tarif PLN, harga garam & air).")
    EK.bagian("A. INPUT EKONOMI")
    EK.kepala()
    EK.baris("ek_kurs", "Kurs", "", "skenario (ASUMSI)", e.kurs_rp_per_usd, "Rp/USD", "in", fmt=F0)
    EK.baris("ek_tarif", "Tarif listrik industri", "", "skenario (ASUMSI)", e.tarif_listrik_rp_kwh, "Rp/kWh", "in", fmt=F0)
    EK.baris("ek_hg", "Harga garam", "", "skenario (ASUMSI)", e.harga_garam_rp_t, "Rp/t", "in", fmt=F0)
    EK.baris("ek_ha", "Harga air tawar", "", "skenario (ASUMSI)", e.harga_air_rp_m3, "Rp/m³", "in", fmt=F0)
    EK.baris("ek_ef", "Faktor emisi listrik jaringan", "", "skenario (ASUMSI)", e.faktor_emisi_kg_kwh, "kg CO₂/kWh", "in", fmt=F2)
    EK.baris("ek_efp", "Faktor emisi panas (boiler)", "", "skenario (ASUMSI)", e.faktor_emisi_panas_kg_kwh, "kg CO₂/kWh_th", "in", fmt=F2)
    EK.baris("ek_i", "Suku bunga", "i", "skenario (ASUMSI)", e.suku_bunga, "/tahun", "in", fmt=FP1)
    EK.baris("ek_n", "Umur plant", "n", "skenario (ASUMSI)", e.umur_tahun, "tahun", "in", fmt=F0)
    EK.baris("ek_jam", "Jam operasi", "t_op", f"link {bk.lembar['basis']}", "=b_jam", "jam/tahun", "link", fmt=F0)

    EK.bagian("B. RINCIAN PER TAHAP (per train-basis → plant)")
    EK.sel_kepala(EK.r, ["No", "Tahap", "CAPEX basis (USD)", "Daya basis (kW)", "Panas basis (kW_th)", "OPEX tetap basis (USD/thn)",
                         "OPEX aliran basis (USD/jam)", "CAPEX plant (Rp miliar)", "Daya plant (MW)", "Energi (kWh/t NaCl)",
                         "Panas (kWh_th/t NaCl)", "Modal tahunan (Rp/t)", "Listrik (Rp/t)", "OPEX lain (Rp/t)", "Total (Rp/t NaCl)",
                         "Website Total (Rp/t)", "Selisih"], 42)
    EK.r += 1
    g = bk.g
    no = bk.no
    tahap = [(f"{h.posisi} {rn.MODEL[h.model_id].singkat}", f"p{j}_TCC", f"p{j}_daya", "0", f"p{j}_OPf", f"p{j}_OPa")
             for j, h in enumerate(bk.pt, start=1)]
    tahap += [(f"{no['nf']} NF", "nf_TCC", "nf_daya", "0", "nf_OPf", "nf_OPa"),
              (f"{no['ro']} SWRO + PX", "ro_TCC", "ro_daya", "0", "ro_OPf", "ro_OPa"),
              (f"{no['ls']} LSRRO", "ls_TCC", "ls_daya", "0", "ls_OPf", "ls_OPa"),
              (f"{no['mv']} MVC", "mv_TCC", "mv_daya", "0", "mv_OPf", "mv_OPa"),
              (f"{no['kr']} Kristalisator", "kr_C", "kr_daya", "kr_panas", "kr_OPf", "kr_OPa")]
    awal = EK.r
    for j, (lbl, cap, dy, pn, opf, opa) in enumerate(tahap):
        r = EK.r
        EK.no += 1
        isi = [EK.no, lbl, f"={cap}", f"={dy}", f"={pn}", f"={opf}", f"={opa}", f"=C{r}*b_F*ek_kurs/1E9", f"=D{r}*b_F/1000",
               f"=D{r}*b_F*ek_jam/ek_garam", f"=E{r}*b_F*ek_jam/ek_garam", f"=H{r}*1E9*ek_CRF/ek_garam",
               f"=D{r}*b_F*ek_jam*ek_tarif/ek_garam", f"=(F{r}+G{r}*ek_jam)*b_F*ek_kurs/ek_garam", f"=L{r}+M{r}+N{r}",
               P.rincian[j]["Total (Rp/t NaCl)"], f'=IFERROR(O{r}/P{r}-1,"")']
        for i, (x, fm) in enumerate(zip(isi, [None, None, F0, F1, F1, F0, F2, F1, F2, F1, F1, F0, F0, F0, F0, F0, FP]), start=1):
            c = EK.ws.cell(r, i, x)
            c.font, c.border = (g["LINK"] if 3 <= i <= 7 else g["N"]), g["GARIS"]
            if fm:
                c.number_format = fm
        EK.r += 1
    rT = EK.r
    EK.ws.cell(rT, 2, "TOTAL").font = g["B"]
    for col in "CDEFGHIJKLMNOP":
        c = EK.ws[f"{col}{rT}"]
        c.value, c.font, c.border = f"=SUM({col}{awal}:{col}{rT - 1})", g["B"], g["GARIS"]
        c.number_format = EK.ws[f"{col}{awal}"].number_format
    EK.ws[f"Q{rT}"], EK.ws[f"Q{rT}"].number_format = f'=IFERROR(O{rT}/P{rT}-1,"")', FP
    for nm, col in [("ek_capb", "C"), ("ek_dayab", "D"), ("ek_panb", "E"), ("ek_opfb", "F"), ("ek_opab", "G")]:
        EK.namai(nm, f"{col}{rT}")
    EK.r += 1
    for col, w in {"K": 14, "L": 14, "M": 14, "N": 14, "O": 16, "P": 16, "Q": 10}.items():
        EK.ws.column_dimensions[col].width = w

    EK.bagian("C. PERHITUNGAN PLANT")
    EK.kepala()
    EK.baris("ek_garam", "Produksi garam", "P_NaCl", "ṁ_cr·F·t_op/1000", "=kr_cr*b_F*ek_jam/1000", "t/tahun", "out", P.garam_t_thn, fmt=F0)
    EK.baris("ek_air", "Produksi air tawar", "V_air", "(SWRO + LSRRO + distilat MVC + kondensat kristalisator)·F·t_op/1000",
             "=(ro_mwp+ro_msp+ls_pw1+ls_ps1+mv_md+kr_mv)/1000*b_F*ek_jam", "m³/tahun", "out", P.air_tawar_m3_thn, fmt=F0)
    EK.baris("ek_CRF", "Capital recovery factor", "CRF", "i(1+i)ⁿ / ((1+i)ⁿ − 1)", "=IF(ek_i>0,ek_i*(1+ek_i)^ek_n/((1+ek_i)^ek_n-1),1/ek_n)",
             "/tahun", fmt=F5)
    EK.baris("ek_capex", "CAPEX plant", "CAPEX", "Σ CAPEX_basis·F·kurs", "=ek_capb*b_F*ek_kurs", "Rp", "out", P.capex_rp, fmt=F0)
    EK.baris("ek_capt", "Modal tahunan", "", "CAPEX·CRF", "=ek_capex*ek_CRF", "Rp/tahun", wt=P.capex_tahunan_rp, fmt=F0)
    EK.baris("ek_daya", "Daya listrik plant", "W", "Σ daya_basis·F", "=ek_dayab*b_F/1000", "MW", "out", P.daya_mw, fmt=F2)
    EK.baris("ek_E", "Energi listrik", "E", "W·t_op", "=ek_daya*1000*ek_jam", "kWh/tahun", wt=P.energi_mwh_thn * 1000, fmt=F0)
    EK.baris("ek_opl", "OPEX listrik", "", "E·tarif", "=ek_E*ek_tarif", "Rp/tahun", wt=P.opex_listrik_rp_thn, fmt=F0)
    EK.baris("ek_opo", "OPEX lain (tetap + uap + pembuangan)", "", "Σ(OPEX tetap + OPEX aliran·t_op)·F·kurs",
             "=(ek_opfb+ek_opab*ek_jam)*b_F*ek_kurs", "Rp/tahun", wt=P.opex_lain_rp_thn, fmt=F0)
    EK.baris("ek_tot", "Biaya total tahunan", "", "modal tahunan + OPEX listrik + OPEX lain", "=ek_capt+ek_opl+ek_opo", "Rp/tahun",
             wt=P.biaya_total_rp_thn, fmt=F0)
    EK.baris("ek_pg", "Pendapatan garam", "", "P_NaCl·harga", "=ek_garam*ek_hg", "Rp/tahun", wt=P.pendapatan_garam_rp_thn, fmt=F0)
    EK.baris("ek_pa", "Pendapatan air", "", "V_air·harga", "=ek_air*ek_ha", "Rp/tahun", wt=P.pendapatan_air_rp_thn, fmt=F0)
    EK.baris("ek_cpt", "Biaya per ton NaCl", "", "biaya total / P_NaCl", "=ek_tot/ek_garam", "Rp/t", "out", P.biaya_per_t_rp, fmt=F0)
    EK.baris("ek_cnet", "Biaya bersih per ton NaCl (setelah pendapatan air)", "", "(biaya total − pendapatan air)/P_NaCl",
             "=(ek_tot-ek_pa)/ek_garam", "Rp/t", "out", P.biaya_bersih_per_t_rp, fmt=F0)
    EK.baris("ek_laba", "Laba operasi", "", "pendapatan − OPEX listrik − OPEX lain", "=ek_pg+ek_pa-ek_opl-ek_opo", "Rp/tahun", fmt=F0)
    EK.baris("ek_pb", "Payback sederhana", "", "CAPEX / laba operasi", '=IF(ek_laba>0,ek_capex/ek_laba,"tidak balik modal")', "tahun",
             "out", P.payback_thn, fmt=F2)
    EK.baris("ek_kwht", "Energi listrik spesifik", "", "E / P_NaCl", "=ek_E/ek_garam", "kWh/t NaCl", "out", P.energi_kwh_per_t, fmt=F1)
    EK.baris("ek_panas", "Energi termal plant", "", "Σ panas_basis·F", "=ek_panb*b_F/1000", "MW_th", wt=P.panas_mw, fmt=F2)
    EK.baris("ek_kwhth", "Energi termal spesifik", "", "panas·t_op / P_NaCl", "=ek_panas*1000*ek_jam/ek_garam", "kWh_th/t NaCl", "out",
             P.energi_panas_kwh_per_t, fmt=F1)
    EK.baris("ek_co2", "Emisi CO₂", "", "(E·EF_listrik + E_th·EF_panas)/1000", "=(ek_E*ek_ef+ek_panas*1000*ek_jam*ek_efp)/1000", "t/tahun",
             "out", P.co2_t_thn, fmt=F0)
    EK.baris("ek_bit", "Bittern", "", "Q_bit·F·t_op", "=kr_Qbit*b_F*ek_jam", "m³/tahun", "out", P.bittern_m3_thn, fmt=F0)
    EK.baris("ek_knf", "Konsentrat NF dibuang", "", "Q_r,NF·F·t_op", "=nf_Qbuang*b_F*ek_jam", "m³/tahun", "out", P.konsentrat_nf_m3_thn,
             fmt=F0)
    if bk.pt:
        EK.baris("ek_lpt", "Limbah pretreatment (lumpur/backwash)", "", "Σ Q_limbah·F·t_op",
                 "=(" + "+".join(f"p{j}_Qw" for j in range(1, len(bk.pt) + 1)) + ")*b_F*ek_jam", "m³/tahun", "out",
                 P.limbah_pretreatment_m3_thn, fmt=F0)
    EK.selesai()


def _ringkasan(bk, sk, P, n_ls):
    g = bk.g
    no, npt = bk.no, len(bk.pt)
    RS = Lembar(bk, bk.lembar["rs"], f"{bk.lembar['rs'].split()[0]} · RINGKASAN OVERALL — Garam NaCl {sk.target_nacl_t_thn:,.0f} t/tahun "
                "+ air tawar (produk samping)",
                f"Semua angka terhubung ke sheet perhitungan; ubah input di sheet 0–{bk.lembar['ek'].split()[0]} dan ringkasan ikut berubah.")
    RS.bagian("A. KINERJA UTAMA PLANT")
    RS.kepala()
    jam = sk.ekonomi.jam_operasi
    for nm, p, f, sat, wtv, fm in [
        ("rs_garam", "Produksi garam NaCl", "=ek_garam", "t/tahun", P.garam_t_thn, F0),
        ("rs_garamj", "Produksi garam NaCl per jam operasi", "=ek_garam/ek_jam", "t/jam", P.garam_t_thn / jam, F2),
        ("rs_air", "Produksi air tawar (produk samping)", "=ek_air", "m³/tahun", P.air_tawar_m3_thn, F0),
        ("rs_airh", "Produksi air tawar per hari operasi", "=ek_air/ek_jam*24", "m³/hari", P.air_tawar_m3_thn / jam * 24, F0),
        ("rs_sw", "Kebutuhan air laut", "=b_Qplant", "m³/jam", P.debit_air_laut_m3_jam, F0),
        ("rs_N", "Jumlah train", "=b_N", "train", P.jumlah_train, F0),
        ("rs_W", "Daya listrik total", "=ek_daya", "MW", P.daya_mw, F2),
        ("rs_kwh", "Energi listrik spesifik", "=ek_kwht", "kWh/t NaCl", P.energi_kwh_per_t, F1),
        ("rs_th", "Energi termal (uap kristalisator)", "=ek_panas", "MW_th", P.panas_mw, F1),
        ("rs_thk", "Energi termal spesifik", "=ek_kwhth", "kWh_th/t NaCl", P.energi_panas_kwh_per_t, F0),
        ("rs_capex", "CAPEX plant", "=ek_capex/1E12", "Rp triliun", P.capex_rp / 1e12, F3),
        ("rs_cpt", "Biaya per ton NaCl", "=ek_cpt", "Rp/t", P.biaya_per_t_rp, F0),
        ("rs_cnet", "Biaya bersih per ton NaCl (setelah pendapatan air)", "=ek_cnet", "Rp/t", P.biaya_bersih_per_t_rp, F0),
        ("rs_pb", "Payback sederhana", "=ek_pb", "tahun", P.payback_thn, F1),
        ("rs_co2", "Emisi CO₂", "=ek_co2", "t/tahun", P.co2_t_thn, F0),
        ("rs_pur", "Perkiraan kemurnian NaCl", "=kr_pur", "-", None if P.kemurnian_persen is None else P.kemurnian_persen / 100, FP),
        ("rs_bit", "Bittern", "=ek_bit", "m³/tahun", P.bittern_m3_thn, F0),
        ("rs_knf", "Konsentrat NF dibuang ke laut", "=ek_knf", "m³/tahun", P.konsentrat_nf_m3_thn, F0),
    ] + ([("rs_lpt", "Limbah pretreatment (lumpur/backwash)", "=ek_lpt", "m³/tahun", P.limbah_pretreatment_m3_thn, F0)]
         if npt else []):
        RS.baris(nm, p, "", "link", f, sat, "out", wtv, fmt=fm)
    RS.baris("rs_recN", "Recovery NaCl dari air laut", "", "ṁ_cr / (ṁ_TDS,sw·f_NaCl)", "=kr_cr/(b_mtds*b_fNaCl)", "-", fmt=FP1)
    RS.baris("rs_recW", "Recovery air tawar dari air laut", "", "Σ air tawar / ṁ_w,sw", "=(ro_mwp+ls_pw1+mv_md+kr_mv)/b_mw", "-", fmt=FP1)

    RS.bagian("B. NERACA ALIRAN PER TAHAP (plant penuh)")
    RS.sel_kepala(RS.r, ["No", "Tahap", "Konfigurasi", "Umpan (t/jam)", "Fraksi TDS umpan", "Air tawar / produk (t/jam)",
                         "Kristal NaCl (t/jam)", "Brine / buangan (t/jam)", "Fraksi TDS brine", "Daya listrik (MW)",
                         "CAPEX (Rp miliar)"], 30)
    RS.r += 1
    aliran = [(f"{h.posisi} {rn.MODEL[h.model_id].singkat}", "zero-order WaterTAP", f"p{j}_mw+p{j}_ms", f"p{j}_ms",
               f"p{j}_mwo+p{j}_mso", "0", f"p{j}_mwb+p{j}_msb", f"p{j}_msb", f"p{j}_daya", f"p{j}_TCC")
              for j, h in enumerate(bk.pt, start=1)]
    aliran += [
        (f"{no['nf']} NF", "1 stage", "nf_mw+nf_mtds", "nf_mtds", "nf_mwp+nf_tdsp", "0", "nf_mwr+nf_tdsr", "nf_tdsr", "nf_daya", "nf_TCC"),
        (f"{no['ro']} SWRO + PX", "1 stage, 1 pass", "ro_mw+ro_ms", "ro_ms", "ro_mwp+ro_msp", "0", "ro_mwb+ro_msb", "ro_msb", "ro_daya", "ro_TCC"),
        (f"{no['ls']} LSRRO", f"{n_ls} tahap + daur ulang", "ls_fw+ls_fs", "ls_fs", "ls_pw1+ls_ps1", "0", "ls_bwN+ls_bsN", "ls_bsN", "ls_daya",
         "ls_TCC"),
        (f"{no['mv']} MVC", "1 efek + kompresor", "mv_mf", "mv_ms", "mv_md", "0", "mv_mb", "mv_ms", "mv_daya", "mv_TCC"),
        (f"{no['kr']} Kristalisator", "forced-circulation", "kr_mw+kr_ms", "kr_ms", "kr_mv", "kr_cr", "kr_bit", "kr_MLs", "kr_daya", "kr_C"),
    ]
    awal = RS.r
    for lbl, konf, um, tu, pr, kr, br, tb, dy, cx in aliran:
        r = RS.r
        RS.no += 1
        isi = [RS.no, lbl, konf, f"=({um})*b_F/1000", f"=({tu})/({um})", f"=({pr})*b_F/1000", f"=({kr})*b_F/1000", f"=({br})*b_F/1000",
               f"=({tb})/({br})", f"=({dy})*b_F/1000", f"=({cx})*b_F*ek_kurs/1E9"]
        for i, x in enumerate(isi, start=1):
            c = RS.ws.cell(r, i, x)
            c.font, c.border = g["N"], g["GARIS"]
            c.alignment = g["WRAP"] if i in (2, 3) else g["ATAS"]
        RS.ws.row_dimensions[r].height = 27
        if br == "0" or "_mwb" in br:
            RS.ws[f"I{r}"] = f'=IFERROR(({tb})/({br}),0)'
        for col, fm in zip("DEFGHIJK", [F1, F4, F1, F2, F1, F4, F2, F1]):
            RS.ws[f"{col}{r}"].number_format = fm
        RS.r += 1
    r = RS.r
    RS.ws.cell(r, 2, "TOTAL plant").font = g["B"]
    RS.ws.cell(r, 3, "umpan = air laut").font = g["N"]
    RS.ws.cell(r, 4, "=b_Qplant*b_rho/1000").number_format = F1
    for col, fm in [("F", F1), ("G", F2), ("J", F2), ("K", F1)]:
        c = RS.ws[f"{col}{r}"]
        c.value, c.font, c.number_format, c.border = f"=SUM({col}{awal}:{col}{r - 1})", g["B"], fm, g["GARIS"]
    RS.r += 1
    RS.catatan((f"Tahap 1–{npt} (pretreatment): kolom 'Air tawar / produk' = air terolah yang diteruskan, kolom 'Brine / buangan' = "
                "lumpur/backwash yang dibuang. " if npt else "")
               + f"Permeat NF (baris tahap {no['nf']}) menjadi umpan SWRO, bukan produk akhir. Brine tahap {no['ro']}–{no['mv']} menjadi "
               "umpan tahap berikutnya; yang meninggalkan plant hanya " + ("limbah pretreatment, " if npt else "")
               + "konsentrat NF dan bittern.", 28)

    RS.bagian("C. AIR TAWAR PER SUMBER (plant)")
    RS.kepala(["No", "Sumber", "", "Massa basis (kg/jam)", "Debit plant (m³/jam)", "Satuan", "Debit plant (m³/hari)", "TDS (mg/L)",
               "Porsi", "Keterangan"])
    sumber = [("SWRO (permeat)", "ro_mwp", "ro_msp"), ("LSRRO (permeat tahap 1)", "ls_pw1", "ls_ps1"), ("MVC (distilat)", "mv_md", "0"),
              ("Kristalisator (kondensat)", "kr_mv", "0")]
    awal = RS.r
    for lbl, w, s in sumber:
        r = RS.r
        RS.no += 1
        isi = [RS.no, lbl, "", f"={w}+{s}", f"=D{r}/1000*b_F", "m³/jam", f"=E{r}*24", f"=IFERROR({s}/({w}+{s})*1E6,0)",
               f"=D{r}/SUM(D${awal}:D${awal + 3})", ""]
        for i, x in enumerate(isi, start=1):
            c = RS.ws.cell(r, i, x)
            c.font, c.border = g["N"], g["GARIS"]
        for col, fm in zip("DEGHI", [F1, F1, F0, F1, FP1]):
            RS.ws[f"{col}{r}"].number_format = fm
        RS.r += 1
    r = RS.r
    RS.no += 1
    isi = [RS.no, "Campuran (produk air tawar)", "", f"=SUM(D{awal}:D{r - 1})", f"=SUM(E{awal}:E{r - 1})", "m³/jam",
           f"=SUM(G{awal}:G{r - 1})", "=(ro_msp+ls_ps1)/(ro_mwp+ro_msp+ls_pw1+ls_ps1+mv_md+kr_mv)*1E6", "",
           f'=IF(H{r}<=ro_TDSmax,"Memenuhi batas TDS air minum (setelah remineralisasi & desinfeksi)","PERLU PERLAKUAN")']
    for i, x in enumerate(isi, start=1):
        c = RS.ws.cell(r, i, x)
        c.font, c.border = g["B"], g["GARIS"]
    for col, fm in zip("DEGH", [F1, F1, F0, F1]):
        RS.ws[f"{col}{r}"].number_format = fm
    RS.namai("rs_tdsmix", f"H{r}")
    RS.r += 1

    RS.bagian("D. NERACA MASSA PLANT (masuk = keluar)")
    RS.kepala()
    RS.baris("rs_inw", "Air masuk (air laut)", "", "ṁ_w,sw·F", "=b_mw*b_F", "kg/jam", fmt=F0)
    lw = "".join(f"+p{j}_mwb" for j in range(1, npt + 1))
    ls_ = "".join(f"+p{j}_msb" for j in range(1, npt + 1))
    RS.baris("rs_outw", "Air keluar", "", ("limbah pretreatment + " if npt else "") + "konsentrat NF + air tawar + bittern",
             f"=(nf_mwr+ro_mwp+ls_pw1+mv_md+kr_mv+kr_MLw{lw})*b_F", "kg/jam", fmt=F0)
    RS.baris(None, "Galat neraca air", "", "(keluar − masuk)/masuk", "=rs_outw/rs_inw-1", "-", fmt="0.0000%")
    RS.baris("rs_ins", "TDS masuk", "", "ṁ_TDS,sw·F", "=b_mtds*b_F", "kg/jam", fmt=F0)
    RS.baris("rs_outs", "TDS keluar", "", ("limbah pretreatment + " if npt else "") + "konsentrat NF + TDS air tawar + bittern + kristal",
             f"=(nf_tdsr+ro_msp+ls_ps1+kr_MLs+kr_cr{ls_})*b_F", "kg/jam", fmt=F0)
    RS.baris(None, "Galat neraca TDS", "", "(keluar − masuk)/masuk", "=rs_outs/rs_ins-1", "-", fmt="0.0000%")

    RS.bagian("E. DAFTAR EQUIPMENT UTAMA (jumlah stage & elemen)")
    RS.kepala(["No", "Tahap / equipment", "", "Ukuran / kapasitas per unit", "Nilai", "Satuan", "Unit per train", "Total terpasang", "",
               "Catatan"])
    eq = []
    for j, h in enumerate(bk.pt, start=1):
        for q, u in enumerate(h.detail["unit"], start=1):
            eq.append((f"{h.posisi} {u['label']}", "Kapasitas (debit masuk per train-basis)", f"=p{j}_Q", "m³/jam", 1, "=b_N",
                       "unit zero-order WaterTAP"))
    eq += [
        (f"{no['nf']} NF (1 stage) — pressure vessel 6 elemen 8\"", "Luas membran plant", "=nf_A*b_F", "m²", "=nf_PVtr", "=nf_PVtr*b_N", "elemen 37 m²"),
        (f"{no['nf']} NF — pompa umpan NF", "Daya per pompa", "=nf_W*b_beban", "kW", 1, "=b_N", "+ standby disarankan"),
        (f"{no['ro']} SWRO (1 stage) — PV 7 elemen (luas WaterTAP)", "Luas membran plant", "=ro_Aa*b_F", "m²", "=ro_PVtr", "=ro_PVtr*b_N",
         "fluks model WaterTAP"),
        (f"{no['ro']} SWRO — PV 7 elemen (fluks desain)", "Luas membran plant", "=ro_Ad*b_F", "m²", "=ro_PVd", "=ro_PVd*b_N", "rekomendasi konsultan"),
        (f"{no['ro']} SWRO — pompa HP", "Daya per pompa", "=ro_Whp*b_beban", "kW", 1, "=b_N", ""),
        (f"{no['ro']} SWRO — pressure exchanger", "Kapasitas per unit", "=ro_Qpxu", "m³/jam", "=ro_nPX", "=ro_nPX*b_N", ""),
        (f"{no['ro']} SWRO — pompa booster", "Daya per pompa", "=ro_Wbp*b_beban", "kW", 1, "=b_N", ""),
    ]
    for i in range(1, n_ls + 1):
        eq.append((f"{no['ls']} LSRRO — PV tahap {i}", "Luas membran plant", f"=ls_A{i}*b_F", "m²", f"=ls_PV{i}", f"=ls_PV{i}*b_N", ""))
    eq += [
        (f"{no['ls']} LSRRO — pompa primer 1", "Daya per pompa", "=ls_Wpp1*b_beban", "kW", 1, "=b_N", ""),
        (f"{no['ls']} LSRRO — pompa booster & primer 2..n", "Jumlah per train", 2 * (n_ls - 1), "unit", 2 * (n_ls - 1), f"={2 * (n_ls - 1)}*b_N", ""),
        (f"{no['mv']} MVC (1 efek) — evaporator", "Luas per unit", "=mv_Aev*b_beban", "m²", 1, "=b_N", ""),
        (f"{no['mv']} MVC — kompresor uap", "Daya per unit", "=mv_Wc*b_beban", "kW", 1, "=b_N", ""),
        (f"{no['mv']} MVC — HX pelat distilat", "Luas per unit", "=mv_Ahd*b_beban", "m²", 1, "=b_N", ""),
        (f"{no['mv']} MVC — HX pelat brine", "Luas per unit", "=mv_Ahb*b_beban", "m²", 1, "=b_N", ""),
        (f"{no['mv']} MVC — pompa umpan/brine/distilat", "Daya total per train", "=(mv_Wpf+mv_Wpb+mv_Wpd)*b_beban", "kW", 3, "=3*b_N", ""),
        (f"{no['kr']} Kristalisator forced-circulation", "Diameter (train-basis)", "=kr_D", "m", 1, "=b_N", f"tinggi = sheet {bk.lembar['kr']}"),
        (f"{no['kr']} Kristalisator — pemanas uap", "Beban per unit", "=kr_Q*b_beban", "kW_th", 1, "=b_N", ""),
        (f"{no['kr']} Kristalisator — pompa sirkulasi", "Debit per unit", "=kr_Qci*3600*b_beban", "m³/jam", 1, "=b_N", ""),
        (f"{no['kr']} Sentrifus + pengering (tidak dimodelkan)", "Kapasitas garam per train", "=kr_cr*b_beban/1000", "t/jam", 1, "=b_N", "rekomendasi"),
    ]
    for lbl, uk, nilai, sat, per, tot, ctt in eq:
        r = RS.r
        RS.no += 1
        for i, x in enumerate([RS.no, lbl, "", uk, nilai, sat, per, tot, "", ctt], start=1):
            c = RS.ws.cell(r, i, x)
            c.font, c.border = g["N"], g["GARIS"]
            c.alignment = g["WRAP"] if i in (2, 4, 10) else g["ATAS"]
        for col in "EGH":
            RS.ws[f"{col}{r}"].number_format = F0
        RS.ws.row_dimensions[r].height = 27
        RS.r += 1

    RS.bagian("F. TEMUAN KONSULTAN (dihitung dari kasus ini)")
    for t in [
        '="1. Neraca massa: galat air "&FIXED(rs_outw/rs_inw*100-100,4)&" %, galat TDS "&FIXED(rs_outs/rs_ins*100-100,4)&" %. '
        'Kolom Selisih tiap sheet menunjukkan kesesuaian Excel dengan WaterTAP."',
        '="2. Konsentrat NF membuang "&FIXED(nf_loss*100,0)&" % TDS air laut → hanya "&FIXED(rs_recN*100,0)&" % NaCl air laut menjadi '
        'kristal; intake "&FIXED(b_Qplant,0)&" m³/jam. Recovery NF adalah tuas terbesar untuk menurunkan ukuran intake dan CAPEX."',
        '="3. Fluks SWRO model "&FIXED(ro_Jlmh,1)&" LMH vs desain praktik "&FIXED(ro_Jd,0)&" LMH → PV per train: "&ro_PVtr&" (WaterTAP) '
        'vs "&ro_PVd&" (fluks desain)."',
        '="4. LSRRO tahap 1 di "&FIXED(ls_P1,0)&" bar ("&IF(ls_P1>ro_Pmax,"butuh elemen UHP","elemen standar cukup")&"). Daya bersih '
        'LSRRO "&FIXED(ls_SEC,2)&" kWh/m³."',
        '="5. Biaya produksi "&FIXED(ek_cpt,0)&" Rp/t vs harga garam "&FIXED(ek_hg,0)&" Rp/t; biaya bersih setelah pendapatan air '
        '"&FIXED(ek_cnet,0)&" Rp/t; payback "&IF(ISNUMBER(ek_pb),FIXED(ek_pb,1)&" tahun","tidak balik modal")&"."',
        ("6. Pretreatment zero-order (tahap 1–" + str(npt) + ") sudah termasuk dengan koefisien & kurva biaya database WaterTAP. "
         if npt else "6. Belum termasuk: pretreatment sebelum NF. ")
        + "Belum termasuk: intake & outfall, remineralisasi air minum, sentrifus/pengering, utilitas, owner's cost → CAPEX setara "
        "estimasi kelas konsep (AACE kelas 4–5).",
    ]:
        RS.catatan(t, 28)
    RS.selesai()


def _petunjuk(bk, sk, label, versi):
    L, no = bk.lembar, bk.no
    pt = "".join(f"{h.posisi} {rn.MODEL[h.model_id].singkat} → " for h in bk.pt)
    g, ws = bk.g, bk.wb.create_sheet("Petunjuk", 0)
    from openpyxl.styles import Alignment

    ws.sheet_view.showGridLines = False
    for col, w in {"A": 3, "B": 30, "C": 95}.items():
        ws.column_dimensions[col].width = w
    ws["B1"], ws["B1"].font = "Perhitungan Equipment Rantai Desalinasi → Garam NaCl", g["TITLE"]
    ws["B2"], ws["B2"].font = (f"Skenario: {sk.nama} — {label}. Target {sk.target_nacl_t_thn:,.0f} t/tahun NaCl + air tawar. "
                               f"Dibuat {datetime.now():%d-%m-%Y %H:%M} oleh Desalination Plant Simulator v{versi} (WaterTAP 1.8.0)."), g["SUB"]
    baris = [
        ("Rantai proses", f"Air laut → {pt}{no['nf']} NF → {no['ro']} SWRO + PX → {no['ls']} LSRRO → {no['mv']} MVC → "
                          f"{no['kr']} Kristalisator → NaCl. Sheet: " + "; ".join(L[k] for k in L if k in L) + "."),
        ("Aliran utama", ("Air laut → unit pretreatment zero-order (air terolah diteruskan, lumpur/backwash dibuang) → " if bk.pt else "")
                         + "permeat NF masuk SWRO; brine SWRO → LSRRO → MVC → kristalisator. Produk air tawar: permeat SWRO, permeat "
                         "LSRRO, distilat MVC, kondensat kristalisator. Buangan: " + ("limbah pretreatment, " if bk.pt else "")
                         + "konsentrat NF & bittern."),
        ("Basis perhitungan", "Semua tahap dihitung per 1 train-basis (kapasitas train skenario). Faktor plant F = target ÷ produksi "
                              f"NaCl per train-basis (sheet {L['basis']}). Kolom 'Total plant' = nilai × F; jumlah train N = ROUNDUP(F)."),
        ("Susunan tiap sheet", "A. INPUT → B. PERHITUNGAN (rumus) → C. OUTPUT (aliran ke tahap berikut) → D. JUMLAH EQUIPMENT → "
                               "E. BIAYA (metode costing WaterTAP) → F. PEMERIKSAAN DESAIN & CATATAN."),
        ("Kolom", "Parameter | Simbol | Rumus (teks) | Nilai (rumus Excel hidup) | Satuan | Total plant | WaterTAP (website) | "
                  "Selisih | Keterangan. Klik sel Nilai untuk melihat rumus — sel memakai nama (mis. =nf_Qf*nf_dP/nf_eta); "
                  "daftar nama: Formulas → Name Manager."),
        ("Pembanding WaterTAP", "Kolom WaterTAP berisi hasil model aplikasi untuk kasus yang sama (per train-basis). Selisih kuning "
                                "> 1 %, merah > 5 %."),
        ("Batas reproduksi", "WaterTAP menyelesaikan sistem persamaan nonlinier sekaligus (DSPM-DE untuk NF, optimasi LCOW untuk LSRRO "
                             "& MVC). Variabel hasil solver/optimasi (rejeksi ion NF, tekanan & luas optimum, CP, suhu optimum) "
                             "dimasukkan sebagai parameter oranye; sisanya dihitung eksplisit dengan persamaan yang sama."),
        ("Bila kasus berubah", "• Ekonomi (kurs, tarif, harga, bunga, umur, faktor emisi) dan asumsi equipment (luas elemen, fluks "
                               "desain, kapasitas PX): ubah sel kuning langsung — semua hasil ikut berubah dan tetap valid.\n"
                               "• Parameter proses (ion air laut, recovery, tekanan, jumlah tahap LSRRO, target, kapasitas train, "
                               "yield): jalankan kasus baru di aplikasi (Rantai Proses → Jalankan), lalu klik 'Buat Excel perhitungan' "
                               "untuk workbook baru dengan nilai oranye yang sesuai. Alternatif lokal: python tools/buat_excel.py "
                               "--konfigurasi file.json."),
        ("Sumber korelasi", "WaterTAP 1.8.0 (unit zero-order & ZeroOrderCosting, NaCl_prop_pack, nanofiltration_DSPMDE_0D, "
                            "reverse_osmosis_0D/1D, LSRRO, MVC, Crystallization & costing); McGivney & Kawamura 2008 dan Texas Water "
                            "Development Board IT3P (kurva biaya zero-order); Sharqawy dkk. 2010; El-Dessouky & Ettouney 2002; Chen 1987 (LMTD); "
                            "Woods 2007 (biaya kristalisator); katalog elemen 8\" 37 m² & PX ±68 m³/jam."),
    ]
    r = 4
    for k_, t in baris:
        ws.cell(r, 2, k_).font = g["B"]
        ws.cell(r, 2).alignment = Alignment(vertical="top")
        c = ws.cell(r, 3, t)
        c.font, c.alignment = g["N"], g["WRAP"]
        ws.row_dimensions[r].height = 14 * max(1, len(t) // 100 + 1 + t.count("\n"))
        r += 1
    r += 1
    ws.cell(r, 2, "Legenda warna").font = g["SEC"]
    r += 1
    for teks, font, fill in [("Input pengguna / asumsi desain (boleh diubah)", g["IN"], g["fIN"]),
                             ("Parameter dari solusi WaterTAP (hasil solver/optimasi)", g["IN"], g["fWT"]),
                             ("Rumus (dihitung Excel)", g["N"], None), ("Tautan dari sheet lain", g["LINK"], None),
                             ("Output utama", g["B"], g["fOUT"])]:
        c = ws.cell(r, 2, "123,45")
        c.font, c.border = font, g["GARIS"]
        if fill:
            c.fill = fill
        ws.cell(r, 3, teks).font = g["N"]
        r += 1
    r += 1
    ws.cell(r, 2, "Hasil utama (terhubung)").font = g["SEC"]
    r += 1
    for lbl, f, fm in [("Produksi garam (t/tahun)", "=rs_garam", F0), ("Air tawar (m³/hari)", "=rs_airh", F0),
                       ("Kebutuhan air laut (m³/jam)", "=rs_sw", F0), ("Jumlah train", "=rs_N", F0), ("Daya listrik (MW)", "=rs_W", F2),
                       ("Energi termal (MW_th)", "=rs_th", F1), ("CAPEX (Rp triliun)", "=rs_capex", F3),
                       ("Biaya per ton NaCl (Rp/t)", "=rs_cpt", F0), ("Biaya bersih per ton (Rp/t)", "=rs_cnet", F0),
                       ("Payback (tahun)", "=rs_pb", F1)]:
        ws.cell(r, 2, lbl).font = g["N"]
        c = ws.cell(r, 3, f)
        c.font, c.number_format, c.alignment = g["B"], fm, g["KIRI"]
        r += 1


# ================================================================== BOM & sumber harga
DOK = "https://watertap.readthedocs.io/en/latest/technical_reference/costing/"
TGL_AKSES = "29-11-2026"
URL_SW = "https://www.xylem.com/en-us/catalog/parts--consumables/ecommerce/membranes/seawater-membranes/8-seawater-membranes/"
URL_NF = "https://prod.xylem.com/en-us/catalog/parts--consumables/ecommerce/membranes/nanofiltration-membranes/8-nf-membranes/"
URL_PV = "https://www.xylem.com/en-us/catalog/parts--consumables/ecommerce/pressure-vessels/seawater-vessels/8-seawater-vessels/"
URL_PVCN = ("https://chengdashuichuli.en.made-in-china.com/product/BGpUjZzTglVA/"
            "China-Hot-Selling-8040-RO-Membrane-Shell-Filer-Pressure-Vessel-FRP-Housing.html")
URL_UHP = "https://www.dupont.com/products/dupontspecialtymembranesxus180808ultrahighpressureroelement.html"
URL_PX = "https://energyrecovery.com/wp-content/uploads/2023/11/Q-Series_Product-Brochure.pdf"

# (nama sel, item, harga USD, satuan, sumber, url, catatan) — harga daftar, dapat diperbarui di sheet 9
HARGA_PASAR = [
    ("pr_sw", "Elemen SWRO 8\"×40\" DuPont FilmTec SW30HRLE-440i (41 m², 8.200 gpd, rejeksi 99,80 %)", 1049.00, "USD/elemen",
     "Xylem/Evoqua e-catalog, list price", URL_SW, "Harga daftar untuk ≤ 12 elemen; pembelian proyek lewat penawaran (biasanya lebih murah)."),
    ("pr_sw2", "Elemen SWRO 8\" Suez AD-400 34 (pembanding)", 1164.00, "USD/elemen", "Xylem/Evoqua e-catalog, list price", URL_SW, ""),
    ("pr_nf", "Elemen NF 8\"×40\" DuPont FilmTec NF270-400/34i (37 m²)", 1047.00, "USD/elemen", "Xylem/Evoqua e-catalog, list price",
     URL_NF, "Versi dry & wet sama harganya."),
    ("pr_nf2", "Elemen NF 8\" DuPont FilmTec NF90-400/34i (pembanding)", 1050.00, "USD/elemen", "Xylem/Evoqua e-catalog, list price",
     URL_NF, ""),
    ("pr_pv", "Pressure vessel FRP 8\" Codeline, end entry, 1000 psi", 2730.00, "USD/vessel", "Xylem/Evoqua e-catalog, list price", URL_PV,
     "Kelas air laut; jumlah elemen per vessel sesuai pesanan."),
    ("pr_pvcn", "Pressure vessel/housing FRP 8\" side port (pabrikan Tiongkok)", 750.00, "USD/vessel", "Made-in-China, FOB US$26–750",
     URL_PVCN, "Nilai atas rentang FOB; rating tekanan & jumlah elemen wajib dikonfirmasi ke penjual."),
]
# (item, nilai/parameter, sumber, url)
DOKUMEN_HARGA = [
    ("Ringkasan sumber (diberikan pengguna)", "WaterTAP — Getting Started", "Dokumentasi resmi WaterTAP",
     "https://watertap.readthedocs.io/en/latest/getting_started.html"),
    ("Faktor TIC, f_MLC, faktor utilisasi", "TIC 2; f_MLC 0,03/tahun; f_toti 1,0", "WaterTAP Costing Package", DOK + "watertap_costing.html"),
    ("Membran RO", "30 USD₂₀₁₈/m² (standar), 75 USD₂₀₁₈/m² (tekanan tinggi); ganti 20 %/tahun", "Bartholomew dkk. 2018; Lu dkk. 2007",
     DOK + "reverse_osmosis.html"),
    ("Membran LSRRO (override flowsheet)", "30 USD/m² tahap 1; 50 USD/m² tahap ≥ 2; ganti 15 %/tahun", "flowsheet LSRRO WaterTAP",
     DOK + "reverse_osmosis.html"),
    ("Membran NF", "15 USD₂₀₁₈/m²; ganti 20 %/tahun", "WaterTAP nanofiltration costing", DOK + "nanofiltration.html"),
    ("Pompa tekanan tinggi", "1,908 USD₂₀₁₈/W daya mekanik (pompa rendah 889 USD/(L/s))", "Bartholomew dkk. 2018; Malek dkk. 1996",
     DOK + "pump.html"),
    ("Pressure exchanger / ERD", "535 USD₂₀₁₈/(m³/jam)", "WaterTAP PX & ERD costing", DOK + "pressure_exchanger.html"),
    ("Mixer", "361 USD₂₀₁₈/(L/s)", "WaterTAP mixer costing", DOK + "mixer.html"),
    ("Evaporator MVC", "1.000 USD₂₀₂₀/m² × faktor material", "WaterTAP evaporator costing", DOK + "evaporator.html"),
    ("Heat exchanger MVC", "300 USD₂₀₂₀/m² × faktor material", "WaterTAP heat exchanger costing", DOK + "heat_exchanger.html"),
    ("Kompresor uap MVC", "7.364 USD₂₀₀₁ × ṁ_uap · PR · (η/(1−η))^0,7", "El-Sayed 2001, Desalination 134", DOK + "compressor.html"),
    ("Kristalisator", "FOB 675.000 USD₂₀₀₇ × (ṁ_kristal/1 kg/s)^0,53 × IEC 1,43; uap 0,004 USD/kg", "Woods 2007; Diab & Gerogiorgis 2017",
     DOK + "crystallizer.html"),
    ("Spesifikasi elemen UHP RO (≤ 120 bar)", "DuPont Specialty Membranes XUS180808", "DuPont (harga lewat penawaran)", URL_UHP),
    ("Spesifikasi PX Q-Series", "PX-Q300 dst.", "Energy Recovery Inc. (harga lewat penawaran)", URL_PX),
]


def _tautan(c, url, g):
    from openpyxl.styles import Font

    c.hyperlink = url
    c.font = Font(name=g["N"].name, size=9, color="0563C1", underline="single")


def _sumber(bk):
    g = bk.g
    S = Lembar(bk, bk.lembar["src"], f"{bk.lembar['src'].split()[0]} · Sumber harga & rumus biaya (dengan tautan)",
               f"Harga pasar = harga daftar (list price) yang tercantum di halaman sumber saat diakses {TGL_AKSES}; belum termasuk ongkos "
               "kirim, pajak, bea masuk, dan diskon proyek. Ganti sel kuning bila mendapat penawaran baru.")
    for col, w in {"B": 52, "C": 14, "D": 14, "E": 34, "F": 50, "G": 12, "H": 50}.items():
        S.ws.column_dimensions[col].width = w
    S.bagian(f"A. HARGA REFERENSI PASAR (dipakai di sheet {bk.lembar['bom']})")
    S.sel_kepala(S.r, ["No", "Item", "Harga (USD)", "Satuan", "Sumber", "Tautan", "Diakses", "Catatan"])
    S.r += 1
    for nama, item, harga, sat, sumber, url, ctt in HARGA_PASAR:
        r = S.r
        S.no += 1
        for i, x in enumerate([S.no, item, harga, sat, sumber, url, TGL_AKSES, ctt], start=1):
            c = S.ws.cell(r, i, x)
            c.font, c.border, c.alignment = g["N"], g["GARIS"], g["WRAP"]
        S.ws.cell(r, 3).number_format = F2
        S.ws.cell(r, 3).font, S.ws.cell(r, 3).fill = g["IN"], g["fIN"]
        _tautan(S.ws.cell(r, 6), url, g)
        S.namai(nama, f"C{r}")
        S.ws.row_dimensions[r].height = 30
        S.r += 1
    S.bagian("B. RUMUS BIAYA WATERTAP & SPESIFIKASI PABRIKAN")
    S.sel_kepala(S.r, ["No", "Komponen", "", "", "Parameter / rumus", "Tautan dokumentasi", "", "Rujukan literatur / catatan"])
    S.r += 1
    for item, nilai, sumber, url in DOKUMEN_HARGA:
        r = S.r
        S.no += 1
        for i, x in enumerate([S.no, item, "", "", nilai, url, "", sumber], start=1):
            c = S.ws.cell(r, i, x)
            c.font, c.border, c.alignment = g["N"], g["GARIS"], g["WRAP"]
        _tautan(S.ws.cell(r, 6), url, g)
        S.ws.row_dimensions[r].height = 30
        S.r += 1
    S.catatan(f"Konversi mata uang di WaterTAP memakai CEPCI (2001: 394,3; 2007: 525,4; 2018: 603,1; 2020: 596,2) — lihat sheet {bk.lembar['basis']}. "
              "Biaya model WaterTAP = biaya terpasang (× TIC), sedangkan harga pasar = harga peralatan saja.", 28)
    S.ws.freeze_panes = "C4"


def _bom(bk, h):
    g = bk.g
    no = bk.no
    ws_l = Lembar(bk, bk.lembar["bom"], f"{bk.lembar['bom'].split()[0]} · BILL OF MATERIAL — spesifikasi, jumlah, harga model WaterTAP & harga pasar",
                  "Jumlah & spesifikasi terhubung ke sheet perhitungan (ikut berubah bila kasus berubah). Harga model = CAPEX terpasang "
                  "WaterTAP (× TIC); harga peralatan per unit = CAPEX ÷ TIC ÷ jumlah, sebanding dengan harga pasar.")
    ws = ws_l.ws
    for col, w in {"A": 5, "B": 11, "C": 32, "D": 46, "E": 12, "F": 9, "G": 9, "H": 10, "I": 9, "J": 15, "K": 14, "L": 12, "M": 12,
                   "N": 14, "O": 9, "P": 30, "Q": 30, "R": 46}.items():
        ws.column_dimensions[col].width = w
    kol = ["No", "Tahap", "Item / equipment", "Spesifikasi", "Ukuran / kapasitas per unit", "Satuan ukuran", "Jumlah per train",
           "Jumlah total", "Satuan", "CAPEX model terpasang (USD)", "Harga peralatan model per unit (USD)", "CAPEX model (Rp miliar)",
           "Harga pasar per unit (USD)", "Total harga pasar peralatan (USD)", "Rasio pasar / model", "Sumber harga pasar",
           "Rumus & sumber WaterTAP", "Catatan"]
    baris_item = []

    def tulis(tahap, item, spek, ukuran, sat_ukuran, per_train, total, satuan, capex, tic, pasar, url_pasar, ket_pasar, url_wt, ctt,
              hitung_total=True):
        r = ws_l.r
        ws_l.no += 1
        isi = [ws_l.no, tahap, item, spek, ukuran, sat_ukuran, per_train, total, satuan, capex,
               f'=IF(AND(ISNUMBER(J{r}),J{r}>0,H{r}>0),J{r}/{tic}/H{r},"")' if tic else "",
               f'=IF(ISNUMBER(J{r}),J{r}*ek_kurs/1E9,"")', pasar, f'=IF(ISNUMBER(M{r}),M{r}*H{r},"")',
               f'=IF(AND(ISNUMBER(M{r}),ISNUMBER(K{r})),M{r}/K{r},"")', ket_pasar or "", "WaterTAP costing" if url_wt else "", ctt]
        for i, x in enumerate(isi, start=1):
            c = ws.cell(r, i, x)
            c.font, c.border = g["N"], g["GARIS"]
            c.alignment = g["WRAP"] if i in (2, 3, 4, 16, 17, 18) else g["ATAS"]
        for col, fm in zip("EGHJKLMNO", [F1, F0, F0, F0, F0, F2, F0, F0, F2]):
            ws[f"{col}{r}"].number_format = fm
        if isinstance(pasar, str) and pasar.startswith("="):
            ws[f"M{r}"].font = g["LINK"]
        if url_pasar:
            _tautan(ws.cell(r, 16), url_pasar, g)
        if url_wt:
            _tautan(ws.cell(r, 17), url_wt, g)
        ws.row_dimensions[r].height = 40
        if hitung_total:
            baris_item.append(r)
        ws_l.r += 1

    ws_l.bagian("A. EQUIPMENT YANG DIMODELKAN (dihitung dalam CAPEX)")
    ws_l.sel_kepala(ws_l.r, kol, 42)
    ws_l.r += 1
    pq = "Penawaran vendor (harga tidak dipublikasikan)"
    # ---- pretreatment zero-order
    for j, hp in enumerate(bk.pt, start=1):
        for q, u in enumerate(hp.detail["unit"], start=1):
            spek, ukuran, sat_u = _spek_zo(j, q, u)
            tulis(f"{hp.posisi} {rn.MODEL[hp.model_id].singkat}", LABEL_ZO.get(u["kelas"], u["label"]),
                  spek, ukuran, sat_u, 1, "=b_N", "unit", f"=p{j}u{q}_C*b_F", f"p{j}u{q}_fk", "", None, pq, DOK_ZO.get(u["kelas"]),
                  CATATAN_ZO.get(u["kelas"], ""))
        tulis(f"{hp.posisi} {rn.MODEL[hp.model_id].singkat}", "Lahan & modal kerja (ZeroOrderCosting)",
              '="Lahan "&FIXED(pt_land*100,2)&" % + modal kerja "&FIXED(pt_wc*100,1)&" % × Σ biaya unit"', "", "", "", "", "lot",
              f"=p{j}_Cu*(pt_fcap-1)*b_F", None, "", None, "", DOK + "zero_order_costing.html",
              "Bagian total capital cost zero-order WaterTAP di luar biaya unit.")
    # ---- 1 NF
    tulis(f"{no['nf']} NF", "Elemen membran NF 8\"", '="8 in × 40 in, NF poliamida (kelas NF270-400/34i), "&FIXED(nf_Ael,0)&" m²/elemen, '
          'operasi "&FIXED(nf_P,0)&" bar"', "=nf_Ael", "m²", "=nf_ELtr", "=nf_ELtr*b_N", "elemen", "=nf_Cmem*b_F", "nf_TIC", "=pr_nf", URL_NF,
          "Xylem/Evoqua: NF270-400/34i", DOK + "nanofiltration.html", "WaterTAP: 15 USD/m² × luas. Harga model per elemen = biaya luas total ÷ elemen terpasang.")
    tulis(f"{no['nf']} NF", "Pressure vessel FRP 8\" (NF)", '="FRP 8 in, "&nf_nPV&" elemen/vessel, kelas 600 psi (operasi "&FIXED(nf_P,0)&" bar)"',
          "=nf_nPV", "elemen", "=nf_PVtr", "=nf_PVtr*b_N", "vessel", 0, "nf_TIC", "=pr_pvcn", URL_PVCN, "Made-in-China, FOB",
          "", f"Tidak dihitung terpisah oleh WaterTAP (tercakup kasar dalam TIC). Alternatif bermerek: Codeline 1000 psi US$2.730 (sheet {bk.lembar['src']}).")
    tulis(f"{no['nf']} NF", "Pompa umpan NF (tekanan tinggi)", '="Sentrifugal multistage, Q "&FIXED(nf_Qf*b_beban,0)&" m³/jam, ΔP "&FIXED(nf_dP,1)&" bar, '
          'η "&FIXED(nf_eta*100,0)&" %"', "=nf_W*b_beban", "kW", 1, "=b_N", "unit", "=nf_Cp*b_F", "nf_TIC", "", None, pq,
          DOK + "pump.html", "WaterTAP: 1,908 USD/W (≈ 1.900 USD/kW) — cenderung tinggi untuk pompa sentrifugal; verifikasi dengan penawaran. Tambahkan 1 unit standby per train (belum dihitung).")
    # ---- 2 SWRO
    tulis(f"{no['ro']} SWRO", "Elemen membran SWRO 8\" (luas WaterTAP)", '="8 in × 40 in, SWRO poliamida (kelas SW30HRLE-400/440i), "&FIXED(ro_Ael,0)&'
          '" m²/elemen, "&FIXED(ro_P,0)&" bar"', "=ro_Ael", "m²", "=ro_PVtr*ro_nPV", "=ro_PVtr*ro_nPV*b_N", "elemen", "=ro_Cmem*b_F", "ro_TIC",
          "=pr_sw", URL_SW, "Xylem/Evoqua: SW30HRLE-440i", DOK + "reverse_osmosis.html",
          '="WaterTAP: 30 USD/m². Fluks model "&FIXED(ro_Jlmh,0)&" LMH — lihat bagian B untuk jumlah pada fluks desain."')
    tulis(f"{no['ro']} SWRO", "Pressure vessel FRP 8\" (SWRO)", '="FRP 8 in, "&ro_nPV&" elemen/vessel, kelas 1000–1200 psi (operasi "&FIXED(ro_P,1)&" bar)"',
          "=ro_nPV", "elemen", "=ro_PVtr", "=ro_PVtr*b_N", "vessel", 0, "ro_TIC", "=pr_pv", URL_PV, "Xylem/Evoqua: Codeline 1000 psi", "",
          "Tidak dihitung terpisah oleh WaterTAP. Pilih 1200 psi bila tekanan > 69 bar dengan margin.")
    tulis(f"{no['ro']} SWRO", "Pompa tekanan tinggi SWRO", '="Pompa HP (sentrifugal/aksial), Q "&FIXED(ro_Qhp*b_beban,0)&" m³/jam, ΔP "&FIXED(ro_dPhp,1)&" bar, '
          'η "&FIXED(ro_eHP*100,0)&" %"', "=ro_Whp*b_beban", "kW", 1, "=b_N", "unit", "=ro_Chp*b_F", "ro_TIC", "", None, pq, DOK + "pump.html",
          "WaterTAP: 1,908 USD/W (≈ 1.900 USD/kW) — verifikasi dengan penawaran pompa HP SWRO.")
    tulis(f"{no['ro']} SWRO", "Pressure exchanger (ERD)", '="Pressure exchanger rotari kelas PX-Q300 (±"&FIXED(ro_Qpxu,0)&" m³/jam/unit), η "&FIXED(ro_ePX*100,0)&" %"',
          "=ro_Qpxu", "m³/jam", "=ro_nPX", "=ro_nPX*b_N", "unit", "=ro_Cpx*b_F", "ro_TIC", "", URL_PX, "Spesifikasi ERI Q-Series (harga via penawaran)",
          DOK + "pressure_exchanger.html", "WaterTAP: 535 USD per m³/jam aliran brine.")
    tulis(f"{no['ro']} SWRO", "Pompa booster PX", '="Booster sirkulasi tekanan tinggi, Q "&FIXED(ro_Qpx*b_beban,0)&" m³/jam, ΔP "&FIXED(ro_dPbp,1)&" bar"',
          "=ro_Wbp*b_beban", "kW", 1, "=b_N", "unit", "=ro_Cbp*b_F", "ro_TIC", "", None, pq, DOK + "pump.html", "WaterTAP: 1,908 USD/W.")
    # ---- 3 LSRRO
    st = h["LSRRO"].detail["stage"]
    n = len(st)
    for i, s in enumerate(st, start=1):
        if i == 1:
            spek = ('="8 in, RO tekanan ultra-tinggi (operasi "&FIXED(ls_P1,0)&" bar; mis. DuPont XUS180808 ≤ 120 bar), "&FIXED(ls_Ael,0)&'
                    '" m²/elemen"')
            url_p, ket_p = URL_UHP, "Spesifikasi DuPont XUS180808 (harga via penawaran)"
        else:
            spek = (f'="8 in, membran RO rejeksi rendah (B ≈ "&FIXED(ls_B{i},1)&" LMH, rejeksi "&FIXED(ls_rej{i}*100,0)&" %), '
                    f'"&FIXED(ls_P{i},0)&" bar"')
            url_p, ket_p = None, "Produk khusus — penawaran pabrikan membran"
        tulis(f"{no['ls']} LSRRO", f"Elemen membran LSRRO tahap {i}", spek, "=ls_Ael", "m²", f"=ls_PV{i}*ls_nPV", f"=ls_PV{i}*ls_nPV*b_N", "elemen",
              f"=ls_Cmem{i}*b_F", "ls_TIC", "", url_p, ket_p, DOK + "reverse_osmosis.html",
              "WaterTAP LSRRO: 30 USD/m² tahap 1, 50 USD/m² tahap ≥ 2.")
        tulis(f"{no['ls']} LSRRO", f"Pressure vessel FRP 8\" LSRRO tahap {i}",
              f'="FRP 8 in, "&ls_nPV&" elemen/vessel, "&IF(ls_P{i}>ro_Pmax,"kelas 1500 psi (UHP)","kelas 1000–1200 psi")&" (operasi "&FIXED(ls_P{i},0)&" bar)"',
              "=ls_nPV", "elemen", f"=ls_PV{i}", f"=ls_PV{i}*b_N", "vessel", 0, "ls_TIC", f'=IF(ls_P{i}>ro_Pmax,"",pr_pv)', URL_PV,
              "Xylem/Evoqua: Codeline 1000 psi (vessel UHP: penawaran)", "", "Tidak dihitung terpisah oleh WaterTAP.")
    tulis(f"{no['ls']} LSRRO", "Pompa primer tahap 1 (tekanan tinggi)", '="Pompa HP, Q "&FIXED(ls_Qfeed*b_beban,0)&" m³/jam, P keluar "&FIXED(ls_P1,0)&" bar"',
          "=ls_Wpp1*b_beban", "kW", 1, "=b_N", "unit", "=ls_Cpp1*b_F", "ls_TIC", "", None, pq, DOK + "pump.html",
          "WaterTAP LSRRO: biaya = 1,908 USD/W × P_keluar × Q (bukan daya).")
    for i, s in enumerate(st, start=1):
        if i >= 2:
            tulis(f"{no['ls']} LSRRO", f"Pompa primer tahap {i}", f'="Pompa tekanan tinggi (head kecil), Q "&FIXED(ls_Qb{i - 1}*b_beban,0)&" m³/jam, P "&FIXED(ls_P{i},0)&" bar"',
                  f"=ls_Wpp{i}*b_beban", "kW", 1, "=b_N", "unit", f"=ls_Cpp{i}*b_F", "ls_TIC", "", None, pq, DOK + "pump.html",
                  "Dihargai WaterTAP dari P_keluar × Q walau dayanya bisa ≈ 0 → kemungkinan estimasi berlebih.")
            tulis(f"{no['ls']} LSRRO", f"Pompa booster permeat tahap {i}", f'="Booster permeat, Q "&FIXED(ls_Qbp{i}*b_beban,1)&" m³/jam, ke "&FIXED(ls_P{i - 1},0)&" bar"',
                  f"=ls_Wbp{i}*b_beban", "kW", 1, "=b_N", "unit", f"=ls_Cbp{i}*b_F", "ls_TIC", "", None, pq, DOK + "pump.html", "")
        if "erd_eta" in s:
            tulis(f"{no['ls']} LSRRO", f"ERD brine tahap {i}", f'="Pemulih energi brine tahap {i}, Q "&FIXED(ls_Qb{i}*b_beban,1)&" m³/jam, η "&FIXED(ls_eE{i}*100,0)&" %"',
                  f"=-ls_Werd{i}*b_beban", "kW pulih", 1, "=b_N", "unit", f"=ls_Ce{i}*b_F", "ls_TIC", "", URL_PX,
                  "Spesifikasi ERI Q-Series (harga via penawaran)", DOK + "energy_recovery_device.html", "WaterTAP: 535 USD per m³/jam.")
    # ---- 4 MVC
    tulis(f"{no['mv']} MVC", "Evaporator falling-film", '="Paduan tahan klorida (faktor material "&FIXED(mv_fmev,0)&"), U "&FIXED(mv_Uev,0)&" W/m²K, '
          'brine "&FIXED(mv_Tb,0)&" °C, beban "&FIXED(mv_Qev*b_beban/1000,1)&" MW"', "=mv_Aev*b_beban", "m²", 1, "=b_N", "unit", "=mv_Cev*b_F",
          "mv_TIC", "", None, pq, DOK + "evaporator.html", "WaterTAP: 1.000 USD₂₀₂₀/m² × faktor material.")
    tulis(f"{no['mv']} MVC", "Kompresor uap", '="Turbo-fan/sentrifugal, PR "&FIXED(mv_PR,2)&", uap "&FIXED(mv_md*b_beban/3600,2)&" kg/s ('
          '"&FIXED(mv_Qv*b_beban,0)&" m³/s), η "&FIXED(mv_eta*100,0)&" %"', "=mv_Wc*b_beban", "kW", 1, "=b_N", "unit", "=mv_Ccp*b_F", "mv_TIC",
          "", None, pq, DOK + "compressor.html", "WaterTAP (El-Sayed 2001): 7.364 USD₂₀₀₁ × ṁ × PR × (η/(1−η))^0,7.")
    tulis(f"{no['mv']} MVC", "HX pelat distilat", '="HX pelat titanium (faktor material "&FIXED(mv_fmhx,0)&"), U "&FIXED(mv_Uhx,0)&" W/m²K, beban '
          '"&FIXED(mv_Qhd*b_beban,0)&" kW"', "=mv_Ahd*b_beban", "m²", 1, "=b_N", "unit", "=mv_Chd*b_F", "mv_TIC", "", None, pq,
          DOK + "heat_exchanger.html", "WaterTAP: 300 USD₂₀₂₀/m² × faktor material.")
    tulis(f"{no['mv']} MVC", "HX pelat brine", '="HX pelat titanium (faktor material "&FIXED(mv_fmhx,0)&"), U "&FIXED(mv_Uhx,0)&" W/m²K, beban '
          '"&FIXED(mv_Qhb*b_beban,0)&" kW"', "=mv_Ahb*b_beban", "m²", 1, "=b_N", "unit", "=mv_Chb*b_F", "mv_TIC", "", None, pq,
          DOK + "heat_exchanger.html", "WaterTAP: 300 USD₂₀₂₀/m² × faktor material.")
    tulis(f"{no['mv']} MVC", "Mixer umpan evaporator", '="Mixer statis, Q "&FIXED(mv_mf/mv_rmx*b_beban,0)&" m³/jam"', "=mv_mf/mv_rmx*b_beban", "m³/jam", 1,
          "=b_N", "unit", "=mv_Cmx*b_F", "mv_TIC", "", None, pq, DOK + "mixer.html", "WaterTAP: 361 USD per L/s.")
    tulis(f"{no['mv']} MVC", "Pompa umpan, brine, distilat", '="3 pompa sentrifugal; ΔP "&FIXED(mv_dPf,0)&" / "&FIXED(mv_dPb,0)&" / "&FIXED(mv_dPd,0)&" kPa"',
          "=(mv_Wpf+mv_Wpb+mv_Wpd)*b_beban", "kW total", 3, "=3*b_N", "unit", "=mv_Cpp*b_F", "mv_TIC", "", None, pq, DOK + "pump.html",
          "WaterTAP: 1,908 USD/W.")
    # ---- 5 Kristalisator
    tulis(f"{no['kr']} Kristal", "Kristalisator forced-circulation", '="D "&FIXED(kr_D,2)&" m × H "&FIXED(kr_H,2)&" m (train-basis), "&FIXED(kr_Top,0)&'
          '" °C, "&FIXED(kr_cr*b_beban/1000,2)&" t/jam NaCl; uap "&FIXED(kr_Pst,0)&" bar g"', "=kr_cr*b_beban/1000", "t/jam NaCl", 1, "=b_N",
          "unit", "=kr_C*b_F", "kr_TIC", "", None, pq, DOK + "crystallizer.html",
          "Woods 2007: FOB 675.000 USD₂₀₀₇ × (ṁ/1 kg/s)^0,53 × IEC 1,43; termasuk pompa sirkulasi & pemanas.")
    r_awal, r_akhir = baris_item[0], baris_item[-1]
    r = ws_l.r
    ws.cell(r, 3, "TOTAL equipment yang dimodelkan").font = g["B"]
    for col, f, fm in [("J", f"=SUM(J{r_awal}:J{r_akhir})", F0), ("L", f"=SUM(L{r_awal}:L{r_akhir})", F2),
                       ("N", f"=SUM(N{r_awal}:N{r_akhir})", F0)]:
        c = ws[f"{col}{r}"]
        c.value, c.font, c.number_format, c.border, c.fill = f, g["B"], fm, g["GARIS"], g["fOUT"]
    ws_l.namai("bom_capex", f"J{r}")
    ws_l.r += 1
    r = ws_l.r
    ws.cell(r, 3, f"Cek: Σ BOM ÷ CAPEX sheet {bk.lembar['ek']} − 1").font = g["N"]
    ws.cell(r, 10, "=bom_capex/(ek_capex/ek_kurs)-1").number_format = "0.000%"
    ws_l.namai("bom_selisih", f"J{r}")
    ws.cell(r, 18, "Harus 0 % (BOM memuat semua komponen CAPEX WaterTAP)").font = g["NOTE"]
    ws_l.r += 1

    ws_l.bagian("B. ALTERNATIF KONSULTAN — SWRO PADA FLUKS DESAIN (tidak dijumlahkan di atas)")
    ws_l.sel_kepala(ws_l.r, kol, 42)
    ws_l.r += 1
    tulis(f"{no['ro']} SWRO", "Elemen SWRO 8\" pada fluks desain", '="Kelas SW30HRLE-400/440i, fluks desain "&FIXED(ro_Jd,0)&" LMH"', "=ro_Ael", "m²",
          "=ro_PVd*ro_nPV", "=ro_PVd*ro_nPV*b_N", "elemen", "=ro_hm*ro_Ael*ro_TIC*ro_PVd*ro_nPV*b_N", "ro_TIC", "=pr_sw", URL_SW,
          "Xylem/Evoqua: SW30HRLE-440i", DOK + "reverse_osmosis.html", "Harga model = 30 USD/m² × luas elemen × TIC.", hitung_total=False)
    tulis(f"{no['ro']} SWRO", "Pressure vessel 8\" pada fluks desain", '="FRP 8 in, "&ro_nPV&" elemen/vessel, kelas 1000–1200 psi"', "=ro_nPV", "elemen",
          "=ro_PVd", "=ro_PVd*b_N", "vessel", 0, "ro_TIC", "=pr_pv", URL_PV, "Xylem/Evoqua: Codeline 1000 psi", "", "", hitung_total=False)

    ws_l.bagian("C. DI LUAR LINGKUP MODEL (perlu penawaran / estimasi terpisah)")
    ws_l.sel_kepala(ws_l.r, kol, 42)
    ws_l.r += 1
    for item, spek in [("Intake air laut & pompa intake", '="Q "&FIXED(b_Qplant,0)&" m³/jam (plant)"'),
                       (("Screen intake & penanganan lumpur pretreatment (thickener/dewatering)" if bk.pt else
                         "Pretreatment sebelum NF (saringan, UF/DAF, antiscalant)"),
                        ('="Lumpur/backwash "&FIXED(ek_lpt/ek_jam,1)&" m³/jam (plant)"' if bk.pt else "Kapasitas = debit air laut plant")),
                       ("Sentrifus & pengering garam", '="Kapasitas "&FIXED(kr_cr*b_beban/1000,2)&" t/jam per train"'),
                       ("Remineralisasi & desinfeksi air minum", '="Produk air tawar "&FIXED(rs_airh,0)&" m³/hari"'),
                       ("Outfall konsentrat NF & penanganan bittern", '="Konsentrat "&FIXED(nf_Qbuang*b_F,0)&" m³/jam"'),
                       ("Listrik, instrumentasi & kontrol, pipa, sipil", '="Daya terpasang ±"&FIXED(ek_daya,1)&" MW"')]:
        tulis("Lainnya", item, spek, "", "", "", "", "lot", "", None, "", None, "Penawaran / estimasi EPC", None,
              "Belum termasuk dalam CAPEX aplikasi.", hitung_total=False)
    ws_l.catatan(f"Kolom M (harga pasar) diambil dari sheet {bk.lembar['src']} — perbarui di sana bila mendapat penawaran. Harga pasar adalah harga daftar "
                 "peralatan (tanpa instalasi, pajak, kirim); bandingkan dengan kolom K (harga peralatan model = CAPEX ÷ TIC).", 28)
    ws.freeze_panes = "D4"


# ================================================================== API
def buat_excel(r: rn.HasilRantai, sk, label: str = "", versi: str = "") -> bytes:
    """Workbook .xlsx (bytes) untuk hasil rantai `r` dan skenario `sk` (Skenario, ekonomi & target)."""
    alasan = alasan_tidak_didukung(r)
    if alasan:
        raise ValueError(alasan)
    if not versi:
        from core.versi import VERSI_APLIKASI as versi
    P = hitung_plant(r, sk.target_nacl_t_thn, r.umpan.debit, sk.ekonomi)
    pt, inti = susunan(r)
    h = {x.model_id: x for x in inti}
    bk = Buku()
    bk.pt = pt
    bk.no = {k: h[mid].posisi or i + 1 for i, (k, mid) in enumerate(zip(("nf", "ro", "ls", "mv", "kr"), INTI))}
    akhir = bk.no["kr"]
    bk.lembar = {"basis": "0 Basis", "nf": f"{bk.no['nf']} NF", "ro": f"{bk.no['ro']} SWRO", "ls": f"{bk.no['ls']} LSRRO",
                 "mv": f"{bk.no['mv']} MVC", "kr": f"{bk.no['kr']} Kristalisasi", "ek": f"{akhir + 1} Ekonomi",
                 "rs": f"{akhir + 2} Ringkasan", "bom": f"{akhir + 3} BOM", "src": f"{akhir + 4} Sumber harga"}
    if pt:
        a, b = pt[0].posisi, pt[-1].posisi
        bk.lembar = {"basis": "0 Basis", "pt": f"{a}-{b} Pretreatment" if b > a else f"{a} Pretreatment", **{
            k: v for k, v in bk.lembar.items() if k != "basis"}}
    _basis(bk, r, sk, P)
    if pt:
        _pretreatment(bk, pt)
    _nf(bk, h["NF_LAUT"], (f"p{len(pt)}_mwo", f"p{len(pt)}_mso") if pt else ("b_mw", "b_mtds"))
    _swro(bk, h["RO_PX"])
    _lsrro(bk, h["LSRRO"])
    _mvc(bk, h["MVC"], sk)
    _kristal(bk, h["KRISTAL_WT"], sk)
    _ekonomi(bk, sk, P)
    _ringkasan(bk, sk, P, h["LSRRO"].detail["n"])
    _bom(bk, h)
    _sumber(bk)
    _petunjuk(bk, sk, label or " → ".join(rn.MODEL[x.model_id].singkat for x in pt + inti), versi)
    return bk.simpan()
