"""Jembatan BOM aplikasi → asumsi FS, dan asumsi umum bila Excel belum diunggah.

Versi 2 (BOM): CAPEX fisik teknologi, OPEX variabel (bahan baku, utilitas, bahan kimia) dan biaya
tetap teknologi (pemeliharaan, penggantian membran & cartridge, laboratorium) diambil dari BOM hasil
simulasi. Pos yang tidak ada di BOM tetap dari Excel/asumsi dasar: organisasi & gaji, overhead TK,
administrasi, pemasaran, handling, kemasan, transport & distribusi, bagging & warehousing, biaya
non-teknologi CAPEX (PMT, engineering, sipil), konsultan, pendanaan, pajak, modal kerja.

Nilai di modul ini adalah ASUMSI umum (bukan data perusahaan) dan dapat diubah di aplikasi.
"""

from __future__ import annotations

import copy
import re
from collections import defaultdict

from core.fs_model import AsumsiFS, ItemKonsumsi, ItemPerTon, ItemTetap, Jabatan, PosRincian

KELOMPOK_BOM = "Mechanical, Instrument, Electrical, Piping (BOM aplikasi)"
# Kode Excel teknologi (Mechanical, Instrument, Electrical, Piping): engineering T-E, procurement T-P, instalasi T-C.
POLA_TEKNOLOGI = re.compile(r"\[T-[EPC]-\d+\]")
KODE_BOM = "BOM"  # kode baris CAPEX hasil BOM


def kode_pos(p: PosRincian) -> str:
    """Kode Excel pos CAPEX (field `kode`, atau "[T-P-01]" di nama untuk berkas lama)."""
    if p.kode:
        return p.kode
    m = re.search(r"\[([A-Z]+-[A-Z]+-\d+)\]", p.nama)
    return m.group(1) if m else ""


def diganti_bom(p: PosRincian, instalasi: bool = True) -> str:
    """'' bila pos Excel tetap dipakai; selain itu alasan penggantian oleh BOM."""
    k = kode_pos(p)
    if k.startswith("T-P-"):
        return "diganti BOM (procurement teknologi)"
    if k.startswith("T-E-"):
        return "dari BOM (engineering = rasio Excel × CAPEX BOM)"
    if k.startswith("T-C-") and instalasi:
        return "termasuk harga terpasang BOM"
    return ""
# Item variabel Lampiran 1 yang tetap dipakai V2-BOM (tidak ada di BOM).
POLA_NON_BOM = re.compile(r"bagging|transport", re.I)
# Alokasi biaya non-teknologi bila tidak ada Excel (× CAPEX teknologi BOM) — ASUMSI kelas studi.
ALOKASI_UMUM = (
    ("I. General", "Project Management Team (PMT)", 0.05),
    ("II. Engineering", "Engineering sipil, struktur & arsitektur", 0.01),
    ("II. Engineering", "Engineering mekanikal, instrumen, elektrikal, perpipaan", 0.02),
    ("IV. Construction", "Persiapan lahan, pondasi, bangunan, jalan & drainase", 0.12),
)


def organisasi_umum() -> list[Jabatan]:
    """Struktur organisasi generik pabrik garam ±500 ribu t/tahun (ASUMSI, dapat diedit)."""
    return [
        Jabatan("Direksi", 2, 45_000_000, 14),
        Jabatan("Kepala divisi", 4, 25_000_000, 14),
        Jabatan("Manajer", 8, 15_000_000, 14),
        Jabatan("Supervisor", 16, 9_000_000, 14, ikut_skala=True),
        Jabatan("Staf", 40, 6_000_000, 14, ikut_skala=True),
        Jabatan("Operator & helper", 110, 4_500_000, 13, ikut_skala=True),
    ]


def asumsi_default() -> AsumsiFS:
    """Asumsi umum (tanpa Excel): katalog produk ilustrasi; Versi 1 memakai EPC manual — isi dari aplikasi."""
    from core.fs_produk import katalog

    produk = katalog()
    return AsumsiFS(
        nama="Asumsi umum",
        produk=produk,
        organisasi=organisasi_umum(),
        konsumsi=[],
        per_ton=[
            ItemPerTon("Bagging & warehousing", 30_000, 0.005, "hpp", False, "Bagging & Warehousing", "ASUMSI"),
            ItemPerTon("Transport ke pelanggan", 150_000, 0.002, "distribusi", False, "Transport to Client", "ASUMSI"),
        ],
        handling_rp_ton=900,
        kemasan_rp_ton=0,
        rm_pct=0.03,
        asuransi_pct=0.002,
        pemasaran_pct=0.02,
        admin_pct=0.10,
        overhead_tk=0.20,
        eskalasi_gaji=0.05,
        rincian_pra=[PosRincian("Konsultan", "Konsultan FS, AMDAL, perizinan & sertifikasi (ASUMSI)", 25_000, "ASUMSI")],
        pra_proyek=25_000,
        umur_proyek=20,
        umur_depresiasi=20,
        umur_amortisasi=10,
        porsi_equity=0.30,
        cost_of_equity=0.15,
        cost_of_debt=0.09,
        bunga_ki=0.09,
        bunga_kmk=0.095,
        bunga_idc=0.09,
        hari_piutang=30,
        hari_hutang=30,
        lag_pemasaran_admin=False,
        sumber_data="default",
    )


def _esk(dasar: AsumsiFS, pola: str, default: float = 0.0) -> float:
    for it in dasar.konsumsi:
        if re.search(pola, it.nama, re.I):
            return it.eskalasi
    return default


def _esk_tetap(dasar: AsumsiFS, pola: str, default: float = 0.0) -> float:
    for it in dasar.tetap:
        if re.search(pola, it.kelompok or it.nama, re.I):
            return it.eskalasi
    return default


POLA_UTIL = (  # kode BOM → (pola nama item Excel untuk eskalasi, nama tampilan)
    ("air_laut", r"air laut", "Air laut"),
    ("uap", r"steam|uap", "Steam (uap)"),
    ("cng", r"cng", "CNG"),
    ("listrik", r"listrik", "Listrik"),
    ("air_makeup", r"make", "Make-up water"),
)


def asumsi_v2_bom(dasar: AsumsiFS, hb, nama: str = "Versi 2 – BOM") -> AsumsiFS:
    """Bangun AsumsiFS Versi 2: pos teknologi dari HasilBOM `hb`, sisanya dari `dasar`."""
    a = copy.deepcopy(dasar)
    a.nama = nama
    a.versi = 2
    a.sumber_data = "bom"
    kap = hb.kapasitas_t or 1.0

    # ---------------- CAPEX: ganti procurement & instalasi teknologi dengan BOM
    bom_rows = [
        PosRincian(KELOMPOK_BOM, f"{b.tahap} · {b.item}", b.total_rp / 1e6, f"BOM · {b.kategori}", kode=KODE_BOM)
        for b in hb.capex
        if b.kode != "gudang" or not dasar.rincian_capex
    ]
    teknologi = sum(p.nilai for p in bom_rows)
    a.sesuaikan_capex()  # pos Excel ber-referensi diskalakan ke kapasitas FS
    if any(kode_pos(p).startswith("T-") for p in a.rincian_capex):
        lain = []
        proc = sum(p.referensi or p.nilai for p in a.rincian_capex if kode_pos(p).startswith("T-P-"))
        for p in a.rincian_capex:
            alasan = diganti_bom(p, a.bom_ganti_instalasi)
            if not alasan:
                lain.append(p)
            elif kode_pos(p).startswith("T-E-") and proc > 0:
                # Engineering MIEP ikut CAPEX BOM dengan rasio engineering/procurement teknologi Excel.
                rasio = (p.referensi or p.nilai) / proc
                lain.append(PosRincian(p.kelompok, p.nama, rasio * teknologi, f"BOM × {rasio * 100:.2f} % (rasio Excel)",
                                       kode=p.kode, catatan=alasan))
    else:
        lain = [PosRincian(k, n, f * teknologi, f"ASUMSI {f * 100:g} % × CAPEX teknologi") for k, n, f in ALOKASI_UMUM]
    a.rincian_capex = lain + bom_rows
    a.epc = sum(p.nilai for p in a.rincian_capex)

    # ---------------- Pra proyek: konsultan (Excel/asumsi) + pra-operasi BOM
    konsultan = [p for p in dasar.rincian_pra if p.kelompok == "Konsultan"]
    a.rincian_pra = konsultan + [
        PosRincian(b.tahap, b.item, b.total_rp / 1e6, "BOM · pra-operasi", catatan=b.spesifikasi)
        for b in hb.praoperasi
    ]
    a.pra_proyek = sum(p.nilai for p in a.rincian_pra)
    a.hari_startup = 0.0
    a.startup_per_ton = False

    # ---------------- OPEX variabel: bahan baku & utilitas BOM (per ton produk)
    konsumsi = []
    for u in hb.utilitas:
        kode = u["kode"]
        if kode == "packing":
            continue
        pola, tampil = next(((p, t) for k, p, t in POLA_UTIL if kode.startswith(k)), (None, u["item"]))
        konsumsi.append(ItemKonsumsi(
            nama=tampil if pola else u["item"], satuan=u["satuan"], per_ton=u["jumlah"] / kap, harga=u["harga_rp"],
            eskalasi=_esk(dasar, pola) if pola else 0.0, listrik=kode.startswith("listrik"), sumber="BOM · " + u["item"]))
    kemasan = next((i for i in dasar.konsumsi if re.search(r"packing", i.nama, re.I)), None)
    if kemasan is not None:
        konsumsi.append(copy.deepcopy(kemasan))
    else:
        pk = next((u for u in hb.utilitas if u["kode"] == "packing"), None)
        if pk:
            konsumsi.append(ItemKonsumsi("Packing bag", "t", pk["jumlah"] / kap, pk["harga_rp"], 0.005, sumber="BOM"))
    esk_kimia = _esk(dasar, r"naoh", 0.005)
    for k in hb.kimia:
        if k.t_thn <= 0:
            continue
        konsumsi.append(ItemKonsumsi(
            nama=f"{k.zat.split(' (')[0]} — {k.fungsi}", satuan="t", per_ton=k.t_thn / kap, harga=k.rp_thn / k.t_thn,
            eskalasi=esk_kimia, ikut_persediaan=True, sumber="BOM · bahan kimia"))
    a.konsumsi = konsumsi

    # Lampiran Excel yang tidak ada di BOM: bagging & warehousing, transport ke pelanggan.
    a.per_ton = [copy.deepcopy(i) for i in dasar.per_ton if POLA_NON_BOM.search(i.kelompok or i.nama)]

    # ---------------- Biaya tetap teknologi dari BOM
    peta_esk = {
        "Pemeliharaan": _esk_tetap(dasar, r"maintenance", 0.005),
        "Penggantian membran": _esk_tetap(dasar, r"membran", 0.005),
        "Cartridge filter": _esk_tetap(dasar, r"cartridge", 0.005),
        "Lain-lain": _esk_tetap(dasar, r"other", 0.005),
    }
    tetap = []
    for o in hb.opex:
        if o.kelompok != "Tetap" or o.sub in ("Tenaga kerja", "Overhead", "Asuransi"):
            continue
        tetap.append(ItemTetap(o.item, o.rp_thn / 1e6, peta_esk.get(o.sub, 0.0), o.sub, "BOM · " + o.dasar))
    a.tetap = tetap
    a.rm_pct = 0.0
    return a


def ringkas_kelompok(rincian: list[PosRincian]) -> dict[str, float]:
    out: dict[str, float] = defaultdict(float)
    for p in rincian:
        out[p.kelompok] += p.nilai
    return dict(out)
