"""Mesin studi kelayakan (FS) — port Python dari kertas kerja Excel FS pengguna.

Struktur perhitungan mengikuti sheet "2. PERHITUNGAN" (Versi 1) dan "2. PERHITUNGAN V2" (Versi 2):

1. Jadwal investasi: dibayar 4 triwulan di tahun konstruksi (tahun 0), porsi ekuitas/kredit.
2. Kredit investasi (KI): angsuran rata selama `tenor_ki` tahun, dibayar per triwulan,
   bunga triwulanan atas saldo awal triwulan. IDC dihitung bila `aktif_idc` (lihat catatan).
3. Produksi & penjualan: produksi garam = volume produk garam aktif × utilisasi; sebagian
   produksi disimpan sebagai persediaan produk (hari persediaan ÷ hari operasi).
4. Biaya produksi = bahan baku & utilitas + biaya variabel per ton + handling + kemasan +
   tenaga kerja + overhead TK + R&M (% EPC) + biaya tetap + biaya proses produk + asuransi.
5. HPP = biaya produksi + persediaan awal − persediaan akhir produk.
6. Laba rugi → EBITDA → EBIT → EBT (bunga KI + KMK) → pajak → EAT.
7. Modal kerja (kas minimum, uang muka, hutang dagang, persediaan, piutang, persediaan produk);
   KMK = porsi kredit × kebutuhan modal kerja tahun 1.
8. Arus kas proyek (unlevered): EBIT − pajak atas EBIT + depresiasi + amortisasi − Δmodal kerja,
   tahun 0 = −investasi, tahun terakhir + nilai sisa aset fisik. NPV pada WACC, IRR, payback.

Semua nilai uang dalam **Rp juta** kecuali disebut lain (harga input dalam Rp per satuan).

Beberapa perilaku Excel sengaja direplikasi agar hasil sama persis; masing-masing bisa
dimatikan lewat flag dan dicatat di `HasilFS.catatan`:

* `eskalasi_sekali` per item — di Excel, harga steam, Na2SO4, NaOH, HCl hanya naik sekali
  (tahun 2) lalu datar.
* Biaya pemasaran & administrasi memakai harga/gaji dua kolom sebelumnya (lag 2 tahun).
* IDC: di Excel baris drawdown dikali 0 sehingga IDC selalu 0. Di sini IDC dihitung benar
  bila `aktif_idc=True` (bunga selama konstruksi atas saldo kredit triwulanan).
"""

from __future__ import annotations

import copy
import math
from dataclasses import dataclass, field, fields, asdict

HORIZON = 20  # kolom tahun operasi di Excel (E..X)


# ---------------------------------------------------------------- data masukan


@dataclass
class Produk:
    nama: str
    kategori: str = "Garam"  # Garam | Air | Mineral
    satuan: str = "ton"
    volume: float = 0.0  # per tahun
    harga: float = 0.0  # Rp per satuan
    eskalasi: float = 0.0  # per tahun
    biaya_proses: float = 0.0  # Rp per satuan
    aktif: bool = True
    standar: str = ""
    sumber: str = ""  # sumber harga referensi
    harga_referensi: float = 0.0  # harga lokal / referensi, Rp/satuan (perhitungan memakai `harga` = harga dipakai)
    harga_impor: float = 0.0  # Rp/satuan
    basis: str = "Lokal"  # Lokal | Impor | Custom — asal `harga` dipakai
    kelompok: str = ""  # A existing · B trending · C mineral & air laut · D custom
    segmen: str = ""
    spek_kunci: str = ""  # ringkasan spesifikasi (mis. "NaCl ≥97 %")
    offtaker: str = ""


@dataclass
class ItemKonsumsi:
    """Bahan baku/utilitas yang dibeli per ton produk garam (gaya tabel Excel)."""

    nama: str
    satuan: str
    per_ton: float  # satuan per ton garam
    harga: float  # Rp per satuan
    eskalasi: float = 0.0
    eskalasi_sekali: bool = False
    ikut_persediaan: bool = False  # punya persediaan bahan baku (hari persediaan BB)
    listrik: bool = False  # dikalikan pengali sensitivitas harga listrik
    sumber: str = ""


@dataclass
class ItemPerTon:
    """Biaya variabel Rp/ton produk (gaya Lampiran 1)."""

    nama: str
    rp_per_ton: float
    eskalasi: float = 0.0
    pos: str = "hpp"  # hpp | distribusi
    ikut_persediaan: bool = False
    kelompok: str = ""
    sumber: str = ""
    aktif: bool = True  # kolom "Dipakai? (1/0)" Lampiran Excel


@dataclass
class ItemTetap:
    """Biaya tetap Rp juta/tahun (gaya Lampiran 2)."""

    nama: str
    rp_juta: float
    eskalasi: float = 0.0
    kelompok: str = ""
    sumber: str = ""
    aktif: bool = True  # kolom "Dipakai? (1/0)" Lampiran Excel


@dataclass
class Jabatan:
    nama: str
    jumlah: float
    gaji_bulan: float  # Rp
    kali_gaji: float = 13.0  # kali gaji per tahun (termasuk THR/bonus)
    ikut_skala: bool = False
    aktif: bool = True  # dihitung di jumlah pegawai pabrik; gaji tetap masuk biaya (sama dengan Excel)

    @property
    def gaji_tahun_juta(self) -> float:
        return self.jumlah * self.gaji_bulan * self.kali_gaji / 1e6


@dataclass
class KomponenBiaya:
    """Komponen input biaya handling (Rp/jam) atau kemasan (jumlah/ton × Rp/satuan)."""

    nama: str
    jumlah: float  # handling: 1 · kemasan: satuan per ton garam
    harga: float  # handling: Rp/jam · kemasan: Rp/satuan
    satuan: str = ""
    aktif: bool = True

    @property
    def nilai(self) -> float:
        return self.jumlah * self.harga if self.aktif else 0.0


@dataclass
class PosRincian:
    """Baris rincian untuk tampilan (CAPEX / pra proyek); tidak dihitung ulang oleh mesin."""

    kelompok: str
    nama: str
    nilai: float  # Rp juta (biaya disesuaikan / dipakai)
    sumber: str = ""
    kode: str = ""  # kode Excel (O-G-01, T-P-01, …)
    referensi: float = 0.0  # Rp juta pada kapasitas referensi Excel (0 = tidak diskalakan)
    ikut_skala: bool = True
    catatan: str = ""  # remarks Excel


@dataclass
class Pengali:
    """Pengali skenario (sheet 3. SENSITIVITAS); nilai dasar 1."""

    harga_garam: float = 1.0  # B1
    harga_air: float = 1.0  # H1 (pendapatan produk non-garam)
    investasi: float = 1.0  # B15 (EPC)
    pendapatan: float = 1.0  # H15
    utilisasi: float = 1.0  # H29
    listrik: float = 1.0  # H43
    produk: dict = field(default_factory=dict)  # nama produk → pengali harga (pivot harga produk A × B)


@dataclass
class AsumsiFS:
    nama: str = "Skenario"
    versi: int = 1

    # Produk & operasi
    produk: list[Produk] = field(default_factory=list)
    hari_operasi: float = 330.0
    jam_operasi: float = 8000.0
    umur_proyek: int = 15
    kapasitas_garam: float = 0.0  # t/tahun, kapasitas pabrik untuk cek volume (0 = sama dengan volume garam)
    kapasitas_air: float = 0.0  # m3/tahun
    spek_air: list = field(default_factory=list)  # baris dict spesifikasi air (sheet PRODUK bagian F)
    spek_mineral: list = field(default_factory=list)  # baris dict spesifikasi mineral (bagian G)
    spek_offtaker: dict = field(default_factory=dict)  # kolom offtaker matriks spesifikasi: nama → {parameter: nilai}

    # Investasi (Rp juta)
    epc: float = 0.0
    lahan: float = 0.0
    ppn: float = 0.0
    pra_proyek: float = 0.0  # pra proyek di luar start-up bahan (konsultan, commissioning, dll.)
    hari_startup: float = 0.0  # start-up: biaya bahan & utilitas N hari, dihitung mesin
    startup_per_ton: bool = False  # start-up ikut biaya variabel per ton (Lampiran 1)
    rincian_capex: list[PosRincian] = field(default_factory=list)
    rincian_pra: list[PosRincian] = field(default_factory=list)
    # Prediksi nilai EPC (informasi, tidak masuk perhitungan — sama dengan Excel INPUT)
    epc_ref_usd: float = 0.0  # nilai investasi EPC referensi (USD)
    kurs_usd: float = 16_000.0  # Rp/USD
    epc_kap_acuan: float = 0.0  # kapasitas pabrik acuan (t/tahun); 0 = kapasitas model
    epc_tahun_dasar: int = 2026
    epc_tahun_bangun: int = 2027
    epc_eskalasi: float = 0.05  # per tahun
    epc_eksponen: float = 0.6  # six-tenths rule
    # Skala rincian CAPEX V2 (Excel 1. ASUMSI V2 A2): nilai = referensi × faktor, faktor pada kondisi Excel
    capex_kap_ref: float = 0.0  # kapasitas referensi tabel (t/tahun)
    capex_kondisi: float = 0.0  # kondisi kapasitas Excel (t/tahun) tempat `capex_faktor_kondisi` berlaku
    capex_faktor_kondisi: float = 1.0
    capex_eksponen: float = 1.0
    bom_ganti_instalasi: bool = True  # V2-BOM: harga BOM sudah terpasang → pos instalasi T-C ikut digantikan
    # Working capital (rumus Excel 1. ASUMSI B33): modal kerja th-1 + bahan & utilitas N hari × (1 − losses)
    wc_hari_bahan: float = 30.0
    wc_losses: float = 0.4

    # Biaya operasi
    konsumsi: list[ItemKonsumsi] = field(default_factory=list)
    per_ton: list[ItemPerTon] = field(default_factory=list)
    tetap: list[ItemTetap] = field(default_factory=list)
    handling_rp_ton: float = 0.0  # dipakai bila komponen_handling kosong
    kemasan_rp_ton: float = 0.0  # dipakai bila komponen_kemasan kosong
    komponen_handling: list[KomponenBiaya] = field(default_factory=list)  # Rp/jam → Rp/t = Σ ÷ (t/jam)
    komponen_kemasan: list[KomponenBiaya] = field(default_factory=list)  # Σ jumlah/ton × harga
    organisasi: list[Jabatan] = field(default_factory=list)
    eskalasi_gaji: float = 0.05
    overhead_tk: float = 0.20  # × biaya tenaga kerja
    rm_pct: float = 0.0  # × EPC (Repair & Maintenance; V2 memakai biaya tetap)
    asuransi_pct: float = 0.002  # × EPC
    pemasaran_pct: float = 0.03  # × penjualan garam
    admin_pct: float = 0.10  # × gaji
    transport_rp_ton: float = 0.0  # tarif rute dipakai (Rp/ton), masuk biaya distribusi
    eskalasi_transport: float = 0.0
    rute_transport: str = ""  # kosong = transport rute non aktif
    transport_ganti_lampiran: bool = True  # rute aktif menggantikan item per ton "transport" (Lampiran B.5)

    # Pendanaan & pajak
    porsi_equity: float = 0.30
    cost_of_equity: float = 0.15
    cost_of_debt: float = 0.09
    bunga_ki: float = 0.09
    tenor_ki: int = 6
    bunga_kmk: float = 0.09
    tenor_kmk: int = 6
    bunga_idc: float = 0.09
    aktif_idc: bool = False
    pajak: float = 0.22
    umur_depresiasi: int = 20
    umur_amortisasi: int = 15

    # Modal kerja (hari)
    hari_min_cash: float = 15.0
    hari_uang_muka: float = 0.0
    hari_hutang: float = 0.0
    hari_persediaan_bb: float = 15.0
    hari_piutang: float = 0.0
    hari_persediaan_produk: float = 10.0

    # Perilaku Excel
    lag_pemasaran_admin: bool = True

    pengali: Pengali = field(default_factory=Pengali)
    sumber_data: str = "default"

    # ------------------------------------------------------------ turunan
    @property
    def porsi_debt(self) -> float:
        return 1.0 - self.porsi_equity

    @property
    def wacc(self) -> float:
        return self.porsi_debt * self.cost_of_debt * (1 - self.pajak) + self.porsi_equity * self.cost_of_equity

    @property
    def total_gaji(self) -> float:
        return sum(j.gaji_tahun_juta for j in self.organisasi)

    @property
    def jumlah_pegawai(self) -> float:
        return sum(j.jumlah for j in self.organisasi if j.aktif)

    @property
    def volume_garam(self) -> float:
        return sum(p.volume for p in self.produk if p.aktif and p.kategori == "Garam")

    @property
    def kapasitas_garam_efektif(self) -> float:
        return self.kapasitas_garam or self.volume_garam

    @property
    def handling_efektif(self) -> float:
        """Rp/ton garam: komponen Rp/jam ÷ (kapasitas ÷ jam efektif); tanpa komponen = `handling_rp_ton`."""
        if not self.komponen_handling:
            return self.handling_rp_ton
        ton_jam = self.kapasitas_garam_efektif / self.jam_operasi if self.jam_operasi else 0.0
        return sum(k.nilai for k in self.komponen_handling) / ton_jam if ton_jam else 0.0

    @property
    def kemasan_efektif(self) -> float:
        """Rp/ton garam: Σ jumlah per ton × harga komponen aktif; tanpa komponen = `kemasan_rp_ton`."""
        if not self.komponen_kemasan:
            return self.kemasan_rp_ton
        return sum(k.nilai for k in self.komponen_kemasan)

    @property
    def faktor_capex(self) -> float:
        """Faktor skala rincian CAPEX pada kapasitas FS (= faktor Excel bila kapasitas sama dengan kondisi Excel)."""
        kap = self.kapasitas_garam_efektif
        if kap <= 0:
            return self.capex_faktor_kondisi
        if self.capex_kap_ref > 0:  # Excel: (kapasitas ÷ kapasitas referensi)^eksponen
            return (kap / self.capex_kap_ref) ** self.capex_eksponen
        if self.capex_kondisi > 0:
            return self.capex_faktor_kondisi * (kap / self.capex_kondisi) ** self.capex_eksponen
        return 1.0

    def sesuaikan_capex(self) -> None:
        """Hitung ulang nilai rincian CAPEX ber-referensi pada kapasitas FS, lalu EPC = Σ rincian."""
        if not any(p.referensi for p in self.rincian_capex):
            return
        f = self.faktor_capex
        for p in self.rincian_capex:
            if p.referensi or p.kode:
                p.nilai = p.referensi * (f if p.ikut_skala else 1.0)
        self.epc = sum(p.nilai for p in self.rincian_capex)

    @property
    def prediksi_epc(self) -> tuple[float, float]:
        """(USD, Rp juta) — six-tenths rule × eskalasi ke tahun bangun (informasi, seperti Excel)."""
        kap = self.kapasitas_garam_efektif
        acuan = self.epc_kap_acuan or kap
        skala = (kap / acuan) ** self.epc_eksponen if acuan > 0 and kap > 0 else 1.0
        usd = self.epc_ref_usd * skala * (1 + self.epc_eskalasi) ** (self.epc_tahun_bangun - self.epc_tahun_dasar)
        return usd, usd * self.kurs_usd / 1e6

    def salin(self, **ubah) -> "AsumsiFS":
        baru = copy.deepcopy(self)
        for k, v in ubah.items():
            setattr(baru, k, v)
        return baru

    def ke_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def dari_dict(cls, d: dict) -> "AsumsiFS":
        d = dict(d)
        sub = {
            "produk": Produk,
            "konsumsi": ItemKonsumsi,
            "per_ton": ItemPerTon,
            "tetap": ItemTetap,
            "organisasi": Jabatan,
            "rincian_capex": PosRincian,
            "rincian_pra": PosRincian,
            "komponen_handling": KomponenBiaya,
            "komponen_kemasan": KomponenBiaya,
        }
        for k, kls in sub.items():
            if k in d:
                d[k] = [kls(**_saring(kls, x)) for x in d[k]]
        if "pengali" in d and isinstance(d["pengali"], dict):
            d["pengali"] = Pengali(**_saring(Pengali, d["pengali"]))
        return cls(**_saring(cls, d))


def _saring(kls, d: dict) -> dict:
    nama = {f.name for f in fields(kls)}
    return {k: v for k, v in d.items() if k in nama}


# ---------------------------------------------------------------- hasil


@dataclass
class HasilFS:
    asumsi: AsumsiFS
    tahun: list[int]  # 0..HORIZON
    baris: dict[str, list[float]]  # nama baris → nilai per tahun (indeks = tahun)
    investasi: dict[str, float]
    npv: float
    irr: float | None
    wacc: float
    payback: float | None
    kredit: dict[str, float]
    catatan: list[str]

    @property
    def layak(self) -> bool:
        return self.npv > 0 and self.irr is not None and self.irr > self.wacc

    @property
    def status(self) -> str:
        return "LAYAK" if self.layak else "TIDAK LAYAK"

    @property
    def total_investasi(self) -> float:
        return self.investasi["total"]

    def nilai(self, nama: str, t: int) -> float:
        return self.baris[nama][t]

    def ringkas(self) -> dict[str, float | None]:
        return {
            "NPV": self.npv,
            "IRR": self.irr,
            "WACC": self.wacc,
            "Payback": self.payback,
            "Total investasi": self.total_investasi,
        }


# ---------------------------------------------------------------- utilitas finansial


def npv(rate: float, arus: list[float]) -> float:
    """NPV dengan arus[0] di tahun 0 (tidak didiskon), sama dengan D465+NPV(r, E:X) di Excel."""
    return arus[0] + sum(a / (1 + rate) ** t for t, a in enumerate(arus) if t > 0)


def irr(arus: list[float], tebakan: float = 0.1) -> float | None:
    """IRR dengan bisection yang kokoh (fallback bila tidak ada pergantian tanda: None)."""
    if not any(a > 0 for a in arus) or not any(a < 0 for a in arus):
        return None

    def f(r: float) -> float:
        return sum(a / (1 + r) ** t for t, a in enumerate(arus))

    lo, hi = -0.99, 1.0
    flo, fhi = f(lo), f(hi)
    while flo * fhi > 0 and hi < 1e6:
        hi *= 2
        fhi = f(hi)
    if flo * fhi > 0:
        return None
    for _ in range(300):
        mid = (lo + hi) / 2
        fm = f(mid)
        if abs(fm) < 1e-9 or hi - lo < 1e-14:
            return mid
        if flo * fm < 0:
            hi, fhi = mid, fm
        else:
            lo, flo = mid, fm
    return (lo + hi) / 2


# ---------------------------------------------------------------- mesin


def _idx(e: float, t: int, sekali: bool = False) -> float:
    """Indeks eskalasi tahun operasi t (t=1 → 1)."""
    if t < 1:
        t = 1
    n = min(t, 2) - 1 if sekali else t - 1
    return (1 + e) ** n


def _kredit_triwulan(pokok: float, bunga: float, tenor: int, n: int, sebelum_angsuran: bool) -> tuple[list, list]:
    """Bunga & angsuran tahunan kredit berangsur rata per triwulan.

    sebelum_angsuran=True  → bunga triwulan atas saldo awal triwulan (pola KI di Excel).
    sebelum_angsuran=False → bunga atas saldo setelah angsuran triwulan itu (pola KMK di Excel).
    """
    bunga_th = [0.0] * (n + 1)
    angs_th = [0.0] * (n + 1)
    if pokok <= 0 or tenor <= 0:
        return bunga_th, angs_th
    a_th = pokok / tenor
    saldo = pokok
    for t in range(1, n + 1):
        if t > tenor or saldo <= 1e-9:
            break
        b = 0.0
        for q in range(4):
            if sebelum_angsuran:
                b += max(saldo - q * a_th / 4, 0.0) * bunga / 4
            else:
                b += max(saldo - (q + 1) * a_th / 4, 0.0) * bunga / 4
        bunga_th[t] = b
        angs_th[t] = min(a_th, saldo)
        saldo -= a_th
    return bunga_th, angs_th


def _idc(pokok_kredit: float, porsi_debt: float, bunga: float) -> float:
    """IDC selama tahun konstruksi: penarikan 25% per triwulan, IDC porsi kredit ikut dibiayai.

    Mengikuti struktur baris 40–47 Excel tanpa pengali ×0: bunga triwulan = saldo kumulatif
    (penarikan + IDC kredit triwulan sebelumnya) × bunga/4.
    """
    total = 0.0
    saldo = 0.0
    idc_kredit_lalu = 0.0
    for _ in range(4):
        saldo += pokok_kredit * 0.25 + idc_kredit_lalu
        idc_q = saldo * bunga / 4
        total += idc_q
        idc_kredit_lalu = idc_q * porsi_debt
    return total


def _kunci_unik(item, terpakai: set) -> str:
    """Nama baris unik: item bernama sama (mis. HCl di dua kelompok) diberi akhiran kelompok."""
    k = item.nama
    if k in terpakai:
        k = f"{item.nama} ({getattr(item, 'kelompok', '') or 'lain'})"
    n = 2
    dasar = k
    while k in terpakai:
        k = f"{dasar} #{n}"
        n += 1
    terpakai.add(k)
    return k


def _item_transport(it: ItemPerTon) -> bool:
    return "transport" in (it.kelompok + " " + it.nama).lower()


def per_ton_dipakai(a: AsumsiFS) -> list[ItemPerTon]:
    """Item biaya per ton yang dihitung (item transport Lampiran gugur bila rute aktif & menggantikan)."""
    pakai = [i for i in a.per_ton if i.aktif]
    if a.rute_transport and a.transport_ganti_lampiran:
        return [i for i in pakai if not _item_transport(i)]
    return pakai


def rincian_startup(a: AsumsiFS) -> dict[str, float]:
    """Biaya bahan & utilitas selama start-up (`hari_startup` hari pada kapasitas penuh), Rp juta.

    Mengikuti 1. ASUMSI H61:H70 dan 1. ASUMSI V2 B300 (OPEX variabel Lampiran 1).
    Harga listrik ikut pengali sensitivitas listrik, seperti di Excel.
    """
    if a.hari_startup <= 0:
        return {}
    vol = a.volume_garam
    f = vol * a.hari_startup / (a.hari_operasi or 1.0) / 1e6
    out = {}
    for it in a.konsumsi:
        mult = a.pengali.listrik if it.listrik else 1.0
        out[it.nama] = out.get(it.nama, 0.0) + it.per_ton * it.harga * mult * f
    if a.startup_per_ton:
        out["OPEX variabel per ton"] = sum(i.rp_per_ton for i in per_ton_dipakai(a)) * f
    return out


def hitung_fs(a: AsumsiFS) -> HasilFS:
    n = HORIZON
    T = list(range(n + 1))
    pg = a.pengali
    life = min(int(a.umur_proyek), n)
    op = a.hari_operasi or 1.0
    catatan: list[str] = []

    def nol() -> list[float]:
        return [0.0] * (n + 1)

    aktif = [1 <= t <= life for t in T]

    garam = [p for p in a.produk if p.aktif and p.kategori == "Garam"]
    lain = [p for p in a.produk if p.aktif and p.kategori != "Garam"]
    vol_garam = sum(p.volume for p in garam)

    # ---------- investasi
    startup = rincian_startup(a)
    pra = a.pra_proyek + sum(startup.values())
    epc = a.epc * pg.investasi
    pokok_dasar = (a.lahan + epc + pra + a.ppn) * a.porsi_debt
    idc = _idc(pokok_dasar, a.porsi_debt, a.bunga_ki) if a.aktif_idc else 0.0
    investasi_total = a.lahan + epc + pra + a.ppn + idc

    def kali(p: Produk) -> float:
        return pg.produk.get(p.nama, 1.0)

    def harga_garam(t: int) -> float:  # Rp juta / ton (rata-rata tertimbang)
        if vol_garam <= 0:
            return 0.0
        return sum(p.volume * p.harga * kali(p) * _idx(p.eskalasi, t) for p in garam) / vol_garam / 1e6 * pg.harga_garam

    def pend_lain(t: int) -> float:  # Rp juta
        return sum(p.volume * p.harga * kali(p) * _idx(p.eskalasi, t) for p in lain) / 1e6 * pg.harga_air

    biaya_proses = sum(p.volume * p.biaya_proses for p in a.produk if p.aktif) / 1e6

    produksi = [vol_garam * pg.utilisasi if aktif[t] else 0.0 for t in T]
    inv_qty = [produksi[t] * a.hari_persediaan_produk / op for t in T]
    terjual = nol()
    for t in T[1:]:
        if aktif[t]:
            terjual[t] = produksi[t] - inv_qty[t] + inv_qty[t - 1]

    pen_garam = [harga_garam(t) * terjual[t] if aktif[t] else 0.0 for t in T]
    pen_lain = [pend_lain(t) * pg.utilisasi if aktif[t] else 0.0 for t in T]
    penjualan = [(pen_garam[t] + pen_lain[t]) * pg.pendapatan for t in T]

    # ---------- biaya variabel
    kunci_bahan: set = set()
    kunci_var: set = set()
    kunci_tetap: set = set()
    bahan_item: dict[str, list[float]] = {}
    beli_item: dict[str, list[float]] = {}
    sedia_bb = nol()
    for it in a.konsumsi:
        mult = pg.listrik if it.listrik else 1.0
        hari_bb = a.hari_persediaan_bb if it.ikut_persediaan else 0.0
        c = nol()
        b = nol()
        for t in T:
            if aktif[t]:
                c[t] = it.per_ton * produksi[t] * it.harga * mult * _idx(it.eskalasi, t, it.eskalasi_sekali) / 1e6
                b[t] = c[t] * (1 + hari_bb / op)
                sedia_bb[t] += b[t] * hari_bb / op
        k = _kunci_unik(it, kunci_bahan)
        bahan_item[k] = c
        beli_item[k] = b

    var_hpp: dict[str, list[float]] = {}
    var_dist: dict[str, list[float]] = {}
    for it in per_ton_dipakai(a):
        c = [it.rp_per_ton * produksi[t] / 1e6 * _idx(it.eskalasi, t) if aktif[t] else 0.0 for t in T]
        (var_dist if it.pos == "distribusi" else var_hpp)[_kunci_unik(it, kunci_var)] = c
        if it.ikut_persediaan:
            for t in T:
                sedia_bb[t] += c[t] * a.hari_persediaan_bb / op
    if a.rute_transport and a.transport_rp_ton:
        var_dist["Transport rute" + (f" ({a.rute_transport})" if a.rute_transport else "")] = [
            a.transport_rp_ton * produksi[t] / 1e6 * _idx(a.eskalasi_transport, t) if aktif[t] else 0.0 for t in T
        ]

    bahan = [sum(v[t] for v in bahan_item.values()) for t in T]
    var_hpp_tot = [sum(v[t] for v in var_hpp.values()) for t in T]
    distribusi = [sum(v[t] for v in var_dist.values()) for t in T]
    beli = [sum(v[t] for v in beli_item.values()) for t in T]

    handling = [a.handling_efektif / 1e6 * produksi[t] for t in T]
    kemasan = [a.kemasan_efektif / 1e6 * produksi[t] for t in T]

    gaji0 = a.total_gaji
    tk = [gaji0 * _idx(a.eskalasi_gaji, t) if aktif[t] else 0.0 for t in T]
    overhead = [tk[t] * a.overhead_tk for t in T]
    rm = [a.rm_pct * epc if aktif[t] else 0.0 for t in T]
    tetap_item = {
        _kunci_unik(it, kunci_tetap): [it.rp_juta * _idx(it.eskalasi, t) if aktif[t] else 0.0 for t in T]
        for it in a.tetap
        if it.aktif
    }
    tetap = [sum(v[t] for v in tetap_item.values()) for t in T]
    proses = [biaya_proses * pg.utilisasi if aktif[t] else 0.0 for t in T]
    asuransi = [a.asuransi_pct * epc if aktif[t] else 0.0 for t in T]

    biaya_produksi = [
        bahan[t] + var_hpp_tot[t] + handling[t] + kemasan[t] + tk[t] + overhead[t] + rm[t] + tetap[t] + proses[t] + asuransi[t]
        for t in T
    ]
    sedia_produk = [biaya_produksi[t] * a.hari_persediaan_produk / op if aktif[t] else 0.0 for t in T]
    hpp = nol()
    for t in T[1:]:
        if aktif[t]:
            hpp[t] = biaya_produksi[t] + sedia_produk[t - 1] - sedia_produk[t]

    # ---------- beban usaha
    def lag(t: int) -> int:
        return max(1, t - 2) if a.lag_pemasaran_admin else t

    pemasaran = [a.pemasaran_pct * harga_garam(lag(t)) * terjual[t] if aktif[t] else 0.0 for t in T]
    admin = [a.admin_pct * gaji0 * _idx(a.eskalasi_gaji, lag(t)) if aktif[t] else 0.0 for t in T]

    laba_kotor = [penjualan[t] - hpp[t] for t in T]
    ebitda = [laba_kotor[t] - pemasaran[t] - distribusi[t] - admin[t] for t in T]

    # ---------- depresiasi & amortisasi
    dep = [epc / a.umur_depresiasi if (aktif[t] and t <= a.umur_depresiasi) else 0.0 for t in T]
    amort = [(pra + idc) / a.umur_amortisasi if (aktif[t] and t <= a.umur_amortisasi) else 0.0 for t in T]
    ebit = [ebitda[t] - dep[t] - amort[t] for t in T]

    # ---------- modal kerja
    kas = [(hpp[t] + pemasaran[t] + admin[t] + distribusi[t]) * a.hari_min_cash / op if aktif[t] else 0.0 for t in T]
    uang_muka = [beli[t] * a.hari_uang_muka / op for t in T]
    hutang = [beli[t] * a.hari_hutang / op for t in T]
    piutang = [(pen_garam[t] + pen_lain[t]) * a.hari_piutang / op for t in T]
    level = {
        "Kas minimum": kas,
        "Uang muka pembelian": uang_muka,
        "Persediaan bahan baku": sedia_bb,
        "Piutang dagang": piutang,
        "Persediaan produk": sedia_produk,
        "Hutang dagang": [-h for h in hutang],
    }
    delta = {k: nol() for k in level}
    for k, v in level.items():
        for t in T[1:]:
            if aktif[t]:
                delta[k][t] = v[t] - v[t - 1]
    d_mk = [sum(delta[k][t] for k in delta) for t in T]

    # ---------- pendanaan
    pokok_ki = pokok_dasar
    pokok_idc = idc * a.porsi_debt
    bunga_ki, angs_ki = _kredit_triwulan(pokok_ki, a.bunga_ki, a.tenor_ki, n, True)
    bunga_idcl, angs_idc = _kredit_triwulan(pokok_idc, a.bunga_idc, a.tenor_ki, n, True)
    pokok_kmk = a.porsi_debt * max(d_mk[1], 0.0)
    bunga_kmk, angs_kmk = _kredit_triwulan(pokok_kmk, a.bunga_kmk, a.tenor_kmk, n, False)
    bunga_inv = [bunga_ki[t] + bunga_idcl[t] for t in T]

    ebt = [ebit[t] - bunga_inv[t] - bunga_kmk[t] for t in T]
    pajak = [ebt[t] * a.pajak if ebt[t] > 0 else 0.0 for t in T]
    eat = [ebt[t] - pajak[t] for t in T]

    # ---------- arus kas proyek
    pajak_ebit = [a.pajak * ebit[t] if ebit[t] >= 0 else 0.0 for t in T]
    nilai_sisa = nol()
    if life >= 1:
        nilai_sisa[life] = epc - sum(dep[1 : life + 1])
    arus_operasi = [ebit[t] - pajak_ebit[t] + dep[t] + amort[t] - d_mk[t] for t in T]
    arus_investasi = nol()
    arus_investasi[0] = -investasi_total
    for t in T:
        arus_investasi[t] += nilai_sisa[t]
    fcf = [arus_operasi[t] + arus_investasi[t] for t in T]
    fcf[0] = arus_investasi[0]
    kum_fcf = []
    s = 0.0
    for v in fcf:
        s += v
        kum_fcf.append(s)

    wacc = a.wacc
    nilai_npv = npv(wacc, fcf)
    nilai_irr = irr(fcf)

    # Payback (POT Excel): akumulasi (depresiasi + amortisasi + EAT) vs investasi.
    pen = [dep[t] + amort[t] + eat[t] for t in T]
    saldo = []
    s = 0.0
    for t in T:
        s += pen[t]
        saldo.append(s - investasi_total)
    payback = None
    for t in range(n):
        if saldo[t] < 0 <= saldo[t + 1]:
            payback = t + abs(saldo[t]) / (saldo[t + 1] - saldo[t])
            break

    if not a.aktif_idc:
        catatan.append("IDC tidak dihitung (non aktif) — sama dengan perilaku Excel.")
    if any(i.eskalasi_sekali and i.eskalasi for i in a.konsumsi):
        nm = ", ".join(i.nama for i in a.konsumsi if i.eskalasi_sekali and i.eskalasi)
        catatan.append(f"Harga {nm} hanya naik sekali di tahun 2 lalu datar (mengikuti rumus Excel).")
    if a.lag_pemasaran_admin:
        catatan.append("Biaya pemasaran & administrasi memakai harga/gaji 2 tahun sebelumnya (mengikuti rumus Excel).")

    baris = {
        "Produksi garam (ton)": produksi,
        "Garam terjual (ton)": terjual,
        "Harga garam (Rp juta/ton)": [harga_garam(t) if aktif[t] else 0.0 for t in T],
        "Penjualan garam": [v * pg.pendapatan for v in pen_garam],
        "Penjualan produk lain": [v * pg.pendapatan for v in pen_lain],
        "Jumlah penjualan": penjualan,
        "Bahan baku & utilitas": bahan,
        "Biaya variabel per ton (HPP)": var_hpp_tot,
        "Biaya handling produk": handling,
        "Biaya kemasan": kemasan,
        "Tenaga kerja langsung": tk,
        "Overhead tenaga kerja": overhead,
        "Repair & maintenance": rm,
        "Biaya tetap (lampiran)": tetap,
        "Biaya proses tambahan produk": proses,
        "Asuransi": asuransi,
        "Biaya produksi": biaya_produksi,
        "Persediaan akhir produk": sedia_produk,
        "Beban pokok penjualan (HPP)": hpp,
        "Laba kotor": laba_kotor,
        "Biaya pemasaran": pemasaran,
        "Biaya transport & distribusi": distribusi,
        "Biaya administrasi & umum": admin,
        "EBITDA": ebitda,
        "Depresiasi": dep,
        "Amortisasi": amort,
        "EBIT": ebit,
        "Bunga kredit investasi": bunga_inv,
        "Bunga KMK": bunga_kmk,
        "EBT": ebt,
        "Pajak": pajak,
        "EAT": eat,
        "Angsuran KI": [angs_ki[t] + angs_idc[t] for t in T],
        "Angsuran KMK": angs_kmk,
        "Pajak atas EBIT": pajak_ebit,
        "Perubahan modal kerja": d_mk,
        "Nilai sisa": nilai_sisa,
        "Arus kas operasi": arus_operasi,
        "Arus kas investasi": arus_investasi,
        "Arus kas bersih (FCF)": fcf,
        "Akumulasi FCF": kum_fcf,
        "Saldo payback": saldo,
    }
    for k, v in level.items():
        baris[f"MK – {k}"] = v
    for k, v in delta.items():
        baris[f"ΔMK – {k}"] = v
    for k, v in bahan_item.items():
        baris[f"Bahan – {k}"] = v
    for k, v in var_hpp.items():
        baris[f"Variabel – {k}"] = v
    for k, v in var_dist.items():
        baris[f"Distribusi – {k}"] = v
    for k, v in tetap_item.items():
        baris[f"Tetap – {k}"] = v

    investasi = {
        "lahan": a.lahan,
        "epc": epc,
        "pra_proyek": pra,
        "startup": sum(startup.values()),
        "rincian_startup": startup,
        "ppn": a.ppn,
        "idc": idc,
        "total": investasi_total,
        "equity": investasi_total * a.porsi_equity,
        "kredit": investasi_total * a.porsi_debt,
        "modal_kerja_th1": d_mk[1],
    }
    # Working capital gaya Excel (1. ASUMSI B33 = modal kerja th-1 + bahan & utilitas N hari − losses material)
    f_wc = a.volume_garam * a.wc_hari_bahan / (a.hari_operasi or 1.0) / 1e6
    bahan_wc = sum(it.per_ton * it.harga * (pg.listrik if it.listrik else 1.0) * f_wc for it in a.konsumsi)
    investasi["rincian_mk_th1"] = {k: v[1] for k, v in delta.items()}
    investasi["wc_bahan"] = bahan_wc
    investasi["wc_losses"] = bahan_wc * a.wc_losses
    investasi["working_capital"] = d_mk[1] + bahan_wc - bahan_wc * a.wc_losses
    investasi["total_dengan_wc"] = investasi_total + investasi["working_capital"]
    kredit = {
        "pokok_ki": pokok_ki + pokok_idc,
        "pokok_kmk": pokok_kmk,
        "bunga_ki_th1": bunga_inv[1],
        "bunga_kmk_th1": bunga_kmk[1],
    }
    return HasilFS(a, T, baris, investasi, nilai_npv, nilai_irr, wacc, payback, kredit, catatan)


# ---------------------------------------------------------------- sensitivitas


METRIK = {
    "IRR": lambda h, t: h.irr,
    "NPV": lambda h, t: h.npv,
    "Payback": lambda h, t: h.payback,
    "EBITDA": lambda h, t: h.baris["EBITDA"][t],
    "EBIT": lambda h, t: h.baris["EBIT"][t],
    "EAT": lambda h, t: h.baris["EAT"][t],
    "Arus kas bersih": lambda h, t: h.baris["Arus kas bersih (FCF)"][t],
    "Jumlah penjualan": lambda h, t: h.baris["Jumlah penjualan"][t],
}


def dengan_pengali(a: AsumsiFS, **ubah) -> AsumsiFS:
    """Salinan asumsi dengan pengali skenario diubah. Kunci 'produk:<nama>' = pengali harga produk itu."""
    baru = copy.deepcopy(a)
    for k, v in ubah.items():
        if k.startswith("produk:"):
            baru.pengali.produk = {**baru.pengali.produk, k[7:]: v}
        else:
            setattr(baru.pengali, k, v)
    return baru


def grid_sensitivitas(
    a: AsumsiFS,
    sumbu_x: tuple[str, list[float]],
    sumbu_y: tuple[str, list[float]],
    metrik: list[str],
    tahun: int = 1,
    tetap: dict | None = None,
) -> dict[str, list[list[float | None]]]:
    """Tabel dua arah: baris = nilai sumbu_y, kolom = nilai sumbu_x; satu tabel per metrik."""
    nx, xs = sumbu_x
    ny, ys = sumbu_y
    keluar = {m: [] for m in metrik}
    for y in ys:
        baris = {m: [] for m in metrik}
        for x in xs:
            ubah = dict(tetap or {})
            ubah[nx] = x
            ubah[ny] = y
            h = hitung_fs(dengan_pengali(a, **ubah))
            for m in metrik:
                baris[m].append(METRIK[m](h, tahun))
        for m in metrik:
            keluar[m].append(baris[m])
    return keluar


def satu_arah(a: AsumsiFS, nama: str, nilai: list[float]) -> list[HasilFS]:
    return [hitung_fs(dengan_pengali(a, **{nama: v})) for v in nilai]
