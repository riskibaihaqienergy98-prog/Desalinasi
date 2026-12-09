"""Pembaca kertas kerja Excel FS milik pengguna (diunggah lewat aplikasi).

Data dibaca dari nilai tersimpan (cache) workbook: named range `inp_*` di sheet INPUT, tabel
produk di sheet PRODUK, organisasi di INPUT, tabel Lampiran Versi 2 di INPUT bagian "KHUSUS
VERSI 2", dan rincian CAPEX di sheet "1. ASUMSI V2". Hasilnya `AsumsiFS` untuk Versi 1 dan 2.

Berkas Excel tidak disimpan di repo; pembacaan terjadi di memori sesi.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

from core.fs_model import (
    AsumsiFS,
    ItemKonsumsi,
    ItemPerTon,
    ItemTetap,
    Jabatan,
    KomponenBiaya,
    PosRincian,
    Produk,
)

SHEET_INPUT = "INPUT"
SHEET_PRODUK = "PRODUK"
SHEET_ASUMSI = "1. ASUMSI"
SHEET_ASUMSI2 = "1. ASUMSI V2"
SHEET_HITUNG = "2. PERHITUNGAN"

# Urutan item konsumsi Excel (V1 dan V2), nama range konsumsi/harga/eskalasi.
_KONSUMSI = [
    ("Air laut", "m3", "AirLaut"),
    ("Steam", "ton", "Steam"),
    ("CNG", "MMBtu", "CNG"),
    ("Listrik", "kWh", "Listrik"),
    ("Make-up water", "m3", "MakeUpWater"),
    ("Packing bag", "pcs", "PackingBag"),
    ("Na2SO4", "kg", "Na2SO4"),
    ("NaOH 32%", "kg", "NaOH"),
    ("HCl 30%", "kg", "HCl"),
]


class ExcelFSError(ValueError):
    pass


@dataclass
class RuteTransport:
    asal: str
    tujuan: str
    rp_ton: float
    transporter: str

    @property
    def label(self) -> str:
        return f"{self.asal} – {self.tujuan} ({self.transporter})"


@dataclass
class DataExcelFS:
    v1: AsumsiFS
    v2: AsumsiFS
    versi_aktif: int
    rute: list[RuteTransport]
    acuan: dict  # nilai keluaran Excel (cache) untuk pembanding
    spesifikasi: list[dict]  # tabel standar spesifikasi produk (Kelompok, Syarat, Parameter, Satuan, <standar>…)
    nama_berkas: str = ""
    spesifikasi_grup: dict = field(default_factory=dict)  # nama kolom standar → kelompok sumber (SNI, CODEX, …)
    catatan_produk: list = field(default_factory=list)  # catatan sheet PRODUK


def _num(v, default: float = 0.0) -> float:
    if v is None or v == "":
        return default
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(",", ""))
    except ValueError:
        return default


class _Buku:
    def __init__(self, wb):
        self.wb = wb
        self.nama = {}
        for n, dn in wb.defined_names.items():
            try:
                dest = list(dn.destinations)
            except Exception:
                continue
            if dest:
                self.nama[n] = dest[0]

    def sel(self, sheet: str, ref: str):
        return self.wb[sheet][ref].value

    def rng(self, nama: str, default=None):
        if nama not in self.nama:
            return default
        sh, ref = self.nama[nama]
        ref = ref.replace("$", "")
        if ":" in ref:
            return [[c.value for c in row] for row in self.wb[sh][ref]]
        return self.wb[sh][ref].value

    def f(self, nama: str, default: float = 0.0) -> float:
        return _num(self.rng(nama), default)


def _cari_baris(ws, kolom: str, pola: str, mulai: int = 1, akhir: int | None = None) -> int | None:
    akhir = akhir or ws.max_row
    rx = re.compile(pola, re.I)
    for r in range(mulai, akhir + 1):
        v = ws[f"{kolom}{r}"].value
        if isinstance(v, str) and rx.search(v):
            return r
    return None


def _eskalasi_sekali(ws, baris_harga: int) -> list[bool]:
    """Deteksi pola 'naik sekali lalu datar' dari nilai cache kolom F (th1), G (th2), H (th3)."""
    hasil = []
    for i in range(len(_KONSUMSI)):
        r = baris_harga + i
        f, g, h = (_num(ws[f"{c}{r}"].value) for c in "FGH")
        hasil.append(bool(g and g != f and abs(h - g) < 1e-15))
    return hasil


def _produk(bk: _Buku) -> list[Produk]:
    ws = bk.wb[SHEET_PRODUK]
    out = []
    for r in range(6, 18):
        nama = ws[f"C{r}"].value
        if not nama:
            continue
        out.append(
            Produk(
                nama=str(nama).strip(),
                kategori=str(ws[f"D{r}"].value or "Garam").strip(),
                satuan=str(ws[f"E{r}"].value or ""),
                volume=_num(ws[f"F{r}"].value),
                harga=_num(ws[f"I{r}"].value),
                eskalasi=_num(ws[f"J{r}"].value),
                biaya_proses=_num(ws[f"K{r}"].value),
                aktif=_num(ws[f"B{r}"].value) == 1,
                standar=str(ws[f"L{r}"].value or ""),
                sumber=str(ws[f"H{r}"].value or "Excel PRODUK"),
                harga_referensi=_num(ws[f"G{r}"].value),
            )
        )
    return out


KOLOM_SPEK = ("Kelompok", "Syarat", "Parameter", "Satuan")


def _spesifikasi(bk: _Buku) -> tuple[list[dict], dict, list[str]]:
    """Tabel E sheet PRODUK: baris parameter × kolom standar/pelanggan/internal, peta kolom → kelompok sumber, catatan."""
    ws = bk.wb[SHEET_PRODUK]
    r_kpl = _cari_baris(ws, "C", r"^Parameter", 20, 120)
    if not r_kpl:
        return [], {}, []
    akhir_kol = ws.max_column
    kepala = {c: str(ws.cell(r_kpl, c).value).strip() for c in range(5, akhir_kol + 1) if ws.cell(r_kpl, c).value}
    grup, kini = {}, ""
    for c in range(5, akhir_kol + 1):
        g = ws.cell(r_kpl - 1, c).value
        if g:
            kini = re.sub(r"^\d+\.\s*", "", str(g).strip())
        if c in kepala:
            grup[kepala[c]] = kini
    baris, kel = [], ""
    for r in range(r_kpl + 1, r_kpl + 40):
        a, param = ws[f"A{r}"].value, ws[f"C{r}"].value
        if a and str(a).strip().upper().startswith("CATATAN"):
            break
        if a:
            kel = str(a).strip()
        if not param:
            if not a:
                break
            continue
        rec = {"Kelompok": kel, "Syarat": str(ws[f"B{r}"].value or ""), "Parameter": str(param).strip(),
               "Satuan": str(ws[f"D{r}"].value or "")}
        for c, k in kepala.items():
            v = ws.cell(r, c).value
            rec[k] = "" if v is None else v
        baris.append(rec)
    catatan = []
    r_cat = _cari_baris(ws, "A", r"^CATATAN", r_kpl, r_kpl + 60)
    if r_cat:
        for r in range(r_cat + 1, r_cat + 30):
            t = ws[f"B{r}"].value
            if not t:
                break
            catatan.append(str(t).strip())
    return baris, grup, catatan


SPEK_KOLOM = ("Parameter", "Satuan", "Syarat", "Batas standar", "Standar / sumber", "Kualitas rencana")


def _spek_tambahan(bk: _Buku, pola: str) -> list[dict]:
    """Tabel F (air) / G (mineral) sheet PRODUK: No, Parameter, Satuan, Syarat, Batas, Standar, Kualitas rencana."""
    ws = bk.wb[SHEET_PRODUK]
    r0 = _cari_baris(ws, "A", pola, 30, ws.max_row)
    if not r0:
        return []
    r_kpl = _cari_baris(ws, "A", r"^No$", r0, r0 + 5)
    if not r_kpl:
        return []
    out = []
    for r in range(r_kpl + 1, r_kpl + 30):
        if ws[f"A{r}"].value is None or not str(ws[f"A{r}"].value).strip().isdigit():
            break
        nilai = [ws.cell(r, c).value for c in range(2, 8)]
        if not nilai[0]:
            continue
        out.append({k: ("" if v is None else v) for k, v in zip(SPEK_KOLOM, nilai)})
    return out


def _status_aktif(bk: _Buku, n: int) -> list[bool]:
    """Jabatan yang dihitung di 'Jumlah Tenaga Kerja' (1. ASUMSI): kolom Status (L) terisi, mis. 'Fix Cost'.

    Excel menjumlah pegawai hanya untuk baris berstatus (Direksi & Kadiv tanpa status = tidak dihitung), tetapi gaji
    semua jabatan tetap masuk total gaji. Bila tabel tidak ditemukan, semua jabatan dianggap aktif.
    """
    if SHEET_ASUMSI not in bk.wb.sheetnames:
        return [True] * n
    ws = bk.wb[SHEET_ASUMSI]
    kepala = _cari_baris(ws, "F", r"^\s*jabatan\s*$", 60, 120)
    total = _cari_baris(ws, "F", r"^\s*total\s*$", kepala or 60, 130) if kepala else None
    if not kepala or not total:
        return [True] * n
    baris = [r for r in range(kepala + 1, total) if ws[f"F{r}"].value not in (None, "")]
    if len(baris) != n:
        return [True] * n
    return [ws[f"L{r}"].value not in (None, "") for r in baris]


def _organisasi(bk: _Buku) -> list[Jabatan]:
    ws = bk.wb[SHEET_INPUT]
    out = []
    for r in range(110, 118):
        nama = ws[f"B{r}"].value
        if not nama:
            continue
        out.append(
            Jabatan(
                nama=str(nama).strip(),
                jumlah=_num(ws[f"H{r}"].value),
                gaji_bulan=_num(ws[f"F{r}"].value),
                kali_gaji=_num(ws[f"G{r}"].value, 12.0),
                ikut_skala=_num(ws[f"D{r}"].value) == 1,
            )
        )
    for j, aktif in zip(out, _status_aktif(bk, len(out))):
        j.aktif = aktif
    return out


def _rute(bk: _Buku) -> list[RuteTransport]:
    tabel = bk.rng("inp_V2_TransportTabel") or []
    out = []
    for row in tabel:
        if len(row) < 5 or not row[2]:
            continue
        out.append(RuteTransport(str(row[1] or ""), str(row[2]), _num(row[3]), str(row[4] or "")))
    return out


def _konsumsi(bk: _Buku, awalan: str, ws_asumsi, hari_bb: list[bool]) -> list[ItemKonsumsi]:
    r_harga = _cari_baris(ws_asumsi, "A", r"^Harga Bahan Baku", 100, 200)
    sekali = _eskalasi_sekali(ws_asumsi, r_harga + 1) if r_harga else [False] * len(_KONSUMSI)
    out = []
    for i, (nama, satuan, kunci) in enumerate(_KONSUMSI):
        per_ton = bk.f(f"inp_{awalan}{kunci}")
        harga = bk.f(f"inp_{awalan}Harga{kunci}")
        esk = bk.f(f"inp_{awalan}Esk{kunci}")
        out.append(
            ItemKonsumsi(
                nama=nama,
                satuan=satuan,
                per_ton=per_ton,
                harga=harga,
                eskalasi=esk,
                eskalasi_sekali=sekali[i],
                ikut_persediaan=hari_bb[i],
                listrik=(kunci == "Listrik"),
                sumber="Excel INPUT",
            )
        )
    return out


def _hari_bb(ws_asumsi) -> list[bool]:
    """Item mana yang punya hari persediaan BB (>0) di blok 'Persediaan Bahan Baku & Utilitas'."""
    r = _cari_baris(ws_asumsi, "A", r"^Persediaan Bahan Baku", 200, 360)
    if not r:
        return [False] * len(_KONSUMSI)
    return [_num(ws_asumsi[f"D{r + 1 + i}"].value) > 0 for i in range(len(_KONSUMSI))]


def _lampiran(bk: _Buku):
    """Baca tabel Lampiran V2 di INPUT: commissioning (A), variabel (B), fixed (C)."""
    ws = bk.wb[SHEET_INPUT]
    r0 = _cari_baris(ws, "A", r"^KHUSUS VERSI 2", 100, 200) or 125
    r_akhir = _cari_baris(ws, "A", r"^KHUSUS VERSI 2 – TRANSPORT", r0 + 1, 300) or (r0 + 80)
    bagian = None
    grup = None
    grup_esk = 0.0
    grup_anak: list = []
    komisi: list[PosRincian] = []
    variabel: list[ItemPerTon] = []
    tetap: list[ItemTetap] = []

    def tutup_grup():
        nonlocal grup, grup_anak
        if grup is None:
            return
        kode, nama, row = grup
        daun = grup_anak or [row]
        for rr in daun:
            nm = str(ws[f"B{rr}"].value or "").strip()
            pakai = _num(ws[f"F{rr}"].value, 1.0)
            if bagian == "B":
                rp_t = _num(ws[f"E{rr}"].value)
                pos = "distribusi" if re.search(r"transport", nama, re.I) else "hpp"
                variabel.append(
                    ItemPerTon(
                        nama=nm if grup_anak else nama,
                        rp_per_ton=rp_t,
                        eskalasi=grup_esk,
                        pos=pos,
                        ikut_persediaan=bool(re.search(r"chemical", nama, re.I)),
                        kelompok=f"{kode} {nama}",
                        sumber="Excel Lampiran 1",
                        aktif=pakai == 1,
                    )
                )
            elif bagian == "C":
                tetap.append(
                    ItemTetap(
                        nama=nm if grup_anak else nama,
                        rp_juta=_num(ws[f"G{rr}"].value),
                        eskalasi=grup_esk,
                        kelompok=f"{kode} {nama}",
                        sumber="Excel Lampiran 2",
                        aktif=pakai == 1,
                    )
                )
        grup = None
        grup_anak = []

    for r in range(r0, r_akhir):
        a = ws[f"A{r}"].value
        b = ws[f"B{r}"].value
        a_s = str(a).strip() if a is not None else ""
        if a_s in ("A", "B", "C"):
            tutup_grup()
            bagian = a_s
            continue
        if bagian is None:
            continue
        if re.match(r"^[BC]\.\d+$", a_s):
            tutup_grup()
            grup = (a_s, str(b or "").strip(), r)
            grup_esk = _num(ws[f"H{r}"].value)
            continue
        if not a_s and b and str(b).startswith(" "):
            if bagian == "A":
                komisi.append(
                    PosRincian("Commissioning (Lampiran)", str(b).strip(), _num(ws[f"G{r}"].value), "Excel Lampiran")
                )
            elif grup is not None:
                grup_anak.append(r)
            continue
        if b and str(b).startswith("Catatan"):
            break
    tutup_grup()
    return komisi, variabel, tetap


def _umum(bk: _Buku, nama: str, versi: int) -> AsumsiFS:
    ws_a = bk.wb[SHEET_ASUMSI]
    kap = bk.f("inp_Kapasitas")
    jam = bk.f("inp_JamEfektif", 8000)
    ton_jam = kap / jam if jam else 0.0
    handling = 0.0
    if ton_jam:
        handling = (
            bk.f("inp_HandlingBBM") + bk.f("inp_HandlingWheelLoader") + bk.f("inp_HandlingForklift") * bk.f("inp_AktifForklift")
        ) / ton_jam
    kemasan = (
        bk.f("inp_KarungQty") * bk.f("inp_KarungHarga")
        + bk.f("inp_BenangQty") * bk.f("inp_BenangHarga")
        + bk.f("inp_PaletQty") * bk.f("inp_PaletHarga")
    ) * bk.f("inp_AktifPengemasan")
    r_gaji = _cari_baris(ws_a, "A", r"^Gaji Tenaga Kerja", 150, 220)
    esk_gaji = _num(ws_a[f"C{r_gaji}"].value, 0.05) if r_gaji else 0.05
    tenor = 6
    try:
        ws_h = bk.wb[SHEET_HITUNG]
        r_ang = _cari_baris(ws_h, "A", r"^Prosentase Angsuran KI", 60, 100)
        if r_ang:
            tenor = sum(1 for c in range(5, 25) if _num(ws_h.cell(r_ang, c).value) > 0) or 6
    except KeyError:
        pass
    aktif_kms = bk.f("inp_AktifPengemasan") == 1
    return AsumsiFS(
        nama=nama,
        versi=versi,
        produk=_produk(bk),
        hari_operasi=bk.f("inp_HariOperasi", 330),
        jam_operasi=jam,
        umur_proyek=int(bk.f("inp_UmurProyek", 15)),
        kapasitas_garam=kap,
        kapasitas_air=bk.f("inp_KapasitasAir"),
        spek_air=_spek_tambahan(bk, r"^F\. SPESIFIKASI"),
        spek_mineral=_spek_tambahan(bk, r"^G\. SPESIFIKASI"),
        epc_ref_usd=bk.f("inp_InvestasiUSD"),
        kurs_usd=bk.f("inp_KursUSD", 16_000),
        epc_kap_acuan=bk.f("inp_KapasitasAcuan"),
        epc_tahun_dasar=int(bk.f("inp_EPC_TahunDasar", 2026)),
        epc_tahun_bangun=int(bk.f("inp_EPC_TahunBangun", 2027)),
        epc_eskalasi=bk.f("inp_EPC_Eskalasi"),
        epc_eksponen=bk.f("inp_EPC_Eksponen", 0.6),
        handling_rp_ton=handling,
        kemasan_rp_ton=kemasan,
        komponen_handling=[
            KomponenBiaya("Bahan bakar", 1.0, bk.f("inp_HandlingBBM"), "Rp/jam"),
            KomponenBiaya("Wheel loader", 1.0, bk.f("inp_HandlingWheelLoader"), "Rp/jam"),
            KomponenBiaya("Forklift", 1.0, bk.f("inp_HandlingForklift"), "Rp/jam", bk.f("inp_AktifForklift") == 1),
        ],
        komponen_kemasan=[
            KomponenBiaya("Karung", bk.f("inp_KarungQty"), bk.f("inp_KarungHarga"), "pcs", aktif_kms),
            KomponenBiaya("Benang", bk.f("inp_BenangQty"), bk.f("inp_BenangHarga"), "unit", aktif_kms),
            KomponenBiaya("Palet", bk.f("inp_PaletQty"), bk.f("inp_PaletHarga"), "pcs", aktif_kms),
        ],
        organisasi=_organisasi(bk),
        eskalasi_gaji=esk_gaji,
        overhead_tk=bk.f("inp_OverheadTK"),
        asuransi_pct=bk.f("inp_Asuransi"),
        pemasaran_pct=bk.f("inp_Pemasaran"),
        admin_pct=bk.f("inp_Admin"),
        porsi_equity=bk.f("inp_PorsiEquity"),
        cost_of_equity=bk.f("inp_CostOfEquity"),
        cost_of_debt=bk.f("inp_CostOfDebt"),
        bunga_ki=bk.f("inp_BungaInvestasi"),
        tenor_ki=tenor,
        bunga_kmk=bk.f("inp_BungaKMK"),
        tenor_kmk=tenor,
        bunga_idc=bk.f("inp_BungaIDC"),
        aktif_idc=bk.f("inp_AktifIDC") == 1,
        pajak=bk.f("inp_Pajak"),
        umur_depresiasi=int(bk.f("inp_UmurDepresiasi", 20)),
        umur_amortisasi=int(bk.f("inp_UmurAmortisasi", 15)),
        hari_min_cash=bk.f("inp_HariMinCash"),
        hari_uang_muka=bk.f("inp_HariUangMuka"),
        hari_hutang=bk.f("inp_HariHutang"),
        hari_persediaan_bb=bk.f("inp_HariPersediaanBB"),
        hari_piutang=bk.f("inp_HariPiutang"),
        hari_persediaan_produk=bk.f("inp_HariPersediaanProduk"),
        sumber_data="excel",
    )


def baca_excel(sumber, nama_berkas: str = "") -> DataExcelFS:
    """Baca workbook dari path atau bytes. Melempar ExcelFSError bila struktur tidak dikenali."""
    import openpyxl

    if isinstance(sumber, (bytes, bytearray)):
        sumber = io.BytesIO(sumber)
    try:
        wb = openpyxl.load_workbook(sumber, data_only=True)
    except Exception as e:  # noqa: BLE001
        raise ExcelFSError(f"Berkas tidak bisa dibuka sebagai Excel: {e}") from e
    for sh in (SHEET_INPUT, SHEET_PRODUK, SHEET_ASUMSI):
        if sh not in wb.sheetnames:
            raise ExcelFSError(f"Sheet '{sh}' tidak ditemukan — pastikan memakai kertas kerja FS yang sesuai.")
    bk = _Buku(wb)
    if "inp_Kapasitas" not in bk.nama:
        raise ExcelFSError("Named range inp_* tidak ditemukan di workbook.")

    ws_a = wb[SHEET_ASUMSI]
    ws_a2 = wb[SHEET_ASUMSI2] if SHEET_ASUMSI2 in wb.sheetnames else ws_a
    konsultan = bk.f("inp_BiayaKonsultan") / 1e6
    r_su = _cari_baris(ws_a, "D", r"^Asumsi start up", 40, 80)
    hari_su = _num(ws_a[f"F{r_su}"].value, 30) if r_su else 30.0

    # ---------------- Versi 1
    v1 = _umum(bk, "Excel – Versi 1", 1)
    v1.konsumsi = _konsumsi(bk, "", ws_a, _hari_bb(ws_a))
    v1.epc = bk.f("inp_EPC_Manual")
    v1.rm_pct = bk.f("inp_RepairMaint")
    v1.pra_proyek = konsultan
    v1.hari_startup = hari_su
    v1.rincian_pra = [
        PosRincian("Konsultan", "Biaya konsultan (FS, perizinan, sertifikasi)", konsultan, "Excel INPUT"),
    ]
    v1.rincian_capex = [PosRincian("EPC + PMC pabrik + sipil + gudang", "Nilai EPC manual (Versi 1)", v1.epc, "Excel INPUT")]

    # ---------------- Versi 2
    v2 = _umum(bk, "Excel – Versi 2", 2)
    v2.konsumsi = _konsumsi(bk, "V2_", ws_a2, _hari_bb(ws_a2))
    transport_aktif = bk.f("inp_V2_TransportAktif") == 1
    v2.transport_ganti_lampiran = bk.f("inp_V2_TransportPerlakuan", 1) == 1
    komisi, variabel, tetap = _lampiran(bk)
    v2.per_ton = variabel
    # Asuransi cukup sekali: Excel V2 menghitung Lampiran C (Insurance) DAN asuransi % × EPC. Dipakai % × EPC
    # (sama dengan V1 dan V2-BOM, ikut sensitivitas investasi); pos Insurance Lampiran C dibuang.
    v2.tetap = [x for x in tetap if not re.search(r"insurance|asuransi", f"{x.kelompok} {x.nama}", re.I)]
    v2.rm_pct = 0.0
    rute = _rute(bk)
    if transport_aktif:
        pilih = str(bk.rng("inp_V2_TransportRute") or "")
        tarif = bk.f("inp_V2_TransportCustom") if pilih == "Custom" else next((r.rp_ton for r in rute if r.label == pilih), 0.0)
        v2.transport_rp_ton = tarif
        v2.rute_transport = pilih
    v2.eskalasi_transport = bk.f("inp_V2_EskTransport")

    capex = []
    if SHEET_ASUMSI2 in wb.sheetnames:
        r_cap = _cari_baris(ws_a2, "A", r"^Uraian", 250, 330)
        grup = ""
        if r_cap:
            for r in range(r_cap + 1, r_cap + 40):
                a = ws_a2[f"A{r}"].value
                kode = str(ws_a2[f"B{r}"].value or "").strip()
                if a and str(a).startswith("GRAND TOTAL"):
                    break
                if not a:
                    continue
                if not str(a).startswith(" "):
                    grup = str(a).strip()
                    continue
                capex.append(PosRincian(
                    grup, str(a).strip(), _num(ws_a2[f"E{r}"].value) / 1e6, "Excel 1. ASUMSI V2", kode=kode,
                    referensi=_num(ws_a2[f"C{r}"].value) / 1e6, ikut_skala=_num(ws_a2[f"D{r}"].value, 1) == 1,
                    catatan=str(ws_a2[f"F{r}"].value or "").strip()))
        # Skala kapasitas tabel A2 (kapasitas referensi, kondisi, eksponen, faktor dipakai)
        def _nilai_label(pola, default):
            rr = _cari_baris(ws_a2, "A", pola, 250, 330)
            return _num(ws_a2[f"B{rr}"].value, default) if rr else default
        v2.capex_kap_ref = _nilai_label(r"^Kapasitas referensi", 0.0)
        v2.capex_kondisi = _nilai_label(r"^Kondisi kapasitas", 0.0)
        v2.capex_eksponen = _nilai_label(r"^Eksponen skala", 1.0)
        v2.capex_faktor_kondisi = _nilai_label(r"^Faktor skala", 1.0)
    v2.rincian_capex = capex
    v2.epc = sum(p.nilai for p in capex) if capex else bk.f("out_CapexDetail")
    v2.hari_startup = hari_su
    v2.startup_per_ton = True
    for v, ws in ((v1, ws_a), (v2, ws_a2)):
        v.wc_hari_bahan = hari_su
        r_loss = _cari_baris(ws, "D", r"^Losses Material", 30, 120)
        if r_loss:
            v.wc_losses = _num(ws[f"G{r_loss}"].value, 0.4)
    v2.rincian_pra = [
        PosRincian("Konsultan", "Biaya konsultan (FS, perizinan, sertifikasi)", konsultan, "Excel INPUT"),
    ] + komisi
    v2.pra_proyek = sum(p.nilai for p in v2.rincian_pra)

    acuan = {}
    if "OUTPUT" in wb.sheetnames:
        wo = wb["OUTPUT"]
        for r in range(28, 42):
            k = wo[f"B{r}"].value
            if k:
                acuan[str(k)] = {"V1": wo[f"C{r}"].value, "V2": wo[f"D{r}"].value}
    try:
        spes, grup_spes, catatan = _spesifikasi(bk)
    except Exception:  # noqa: BLE001
        spes, grup_spes, catatan = [], {}, []
    return DataExcelFS(
        v1=v1,
        v2=v2,
        versi_aktif=int(bk.f("inp_VersiAktif", 1)),
        rute=rute,
        acuan=acuan,
        spesifikasi=spes,
        nama_berkas=nama_berkas,
        spesifikasi_grup=grup_spes,
        catatan_produk=catatan,
    )
