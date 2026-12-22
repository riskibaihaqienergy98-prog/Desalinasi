"""Mesin lini masa studi kelayakan — port Python sheet "Panduan NPV-IRR-PP" (langkah 7–16, bagian D).

Satu mesin untuk pil 1 dan pil 2: keduanya memakai rumus lini masa yang sama di Excel, yang berbeda hanya
parameternya (pil 2 mengambil CAPEX, bahan baku & utilitas, dan R&M dari BOM hasil simulasi).

Semua nilai uang dalam **Rp juta**. Kolom tahun t = 0..25 (Excel kolom E..AD untuk pil 1, AK..BJ untuk pil 2);
t = 0 adalah tahun konstruksi. Nomor baris Excel dicantumkan di komentar agar mudah ditelusuri.
"""
from __future__ import annotations

from dataclasses import dataclass, field

KOLOM = 26  # tahun 0..25 (umur proyek maksimum 25 tahun)


@dataclass
class Bahan:
    """Satu baris tabel bahan baku & utilitas per ton garam (Langkah 4, baris 181–190)."""

    nama: str
    satuan: str
    konsumsi: float          # satuan per ton garam (kolom E / P)
    harga: float             # Rp juta per satuan, tahun 1 (kolom F / Q)
    eskalasi: float = 0.0    # per tahun (G / R)
    eskalasi_sd: int = 25    # eskalasi berlaku sampai tahun ke- (H / S)
    hari_persediaan: float = 0.0   # (I / T)
    hari_uang_muka: float = 0.0    # (J / U)
    hari_utang: float = 0.0        # (K / V)
    ikut_tarif_listrik: bool = False   # harga × faktor sensitivitas tarif listrik (baris 293)


@dataclass
class InputLini:
    """Parameter yang dipakai lini masa satu pil (pil 1 kolom E, pil 2 kolom M/O/P)."""

    # Langkah 1 — pengaturan & faktor sensitivitas (dipakai bersama)
    umur: int = 25                       # E49
    f_harga_salt: float = 1.0            # E51
    f_harga_air: float = 1.0             # E52
    f_pendapatan: float = 1.0            # E53
    f_utilisasi: float = 1.0             # E54
    f_listrik: float = 1.0               # E55
    # Langkah 2 — investasi & pendanaan
    capex: float = 0.0                   # CAPEX dipakai (E87 / M87), sudah × faktor investasi
    lahan: float = 0.0                   # E88
    pra_proyek: float = 0.0              # E131 / O131
    ppn: float = 0.0                     # E132
    idc: float = 0.0                     # E133
    porsi_ki: float = 0.0                # E135
    bunga_ki: float = 0.0                # E137
    tenor_ki: int = 1                    # E138
    porsi_kmk: float = 0.0               # E139
    bunga_kmk: float = 0.0               # E140
    tenor_kmk: int = 1                   # E141
    # Langkah 3 — produksi, harga jual & modal kerja
    hari_operasi: float = 330.0          # E166
    kapasitas_salt: float = 0.0          # t/tahun (E167 / M42)
    kapasitas_air: float = 0.0           # m³/tahun (E168 / M45)
    utilisasi: float = 1.0               # E169
    harga_salt: float = 0.0              # Rp juta/t tahun 1 (E170)
    eskalasi_salt: float = 0.0           # E171
    harga_air: float = 0.0               # Rp juta/m³ tahun 1 (E172)
    eskalasi_air: float = 0.0            # E173
    hari_persediaan_produk: float = 0.0  # E174
    hari_piutang_salt: float = 0.0       # E175
    hari_piutang_air: float = 0.0        # E176
    hari_kas_minimum: float = 0.0        # E177
    # Langkah 4 — bahan baku & utilitas
    bahan: list[Bahan] = field(default_factory=list)
    # Langkah 5 — biaya operasi lainnya
    handling: float = 0.0                # Rp juta/t (E232 + E233)
    jumlah_tk: float = 0.0               # orang (E234 / M50)
    gaji_per_orang: float = 0.0          # Rp juta/tahun (E235)
    eskalasi_gaji: float = 0.0           # E236
    overhead_tk: float = 0.0             # E237
    rm_pct: float = 0.0                  # % CAPEX (E238 / P242)
    rm_tambahan: list[float] = field(default_factory=lambda: [0.0] * KOLOM)  # Rp juta per tahun (pil 2: ganti membran per umur)
    asuransi_pct: float = 0.0            # E239
    pemasaran_pct: float = 0.0           # E240 (% penjualan salt)
    admin_pct: float = 0.0               # E241 (% total gaji)
    # Langkah 6 — pajak, depresiasi & WACC
    pajak: float = 0.0                   # E245
    umur_depresiasi: int = 25            # E246
    umur_amortisasi: int = 25            # E247
    wacc: float = 0.0                    # E260 (WACC dipakai)


@dataclass
class HasilLini:
    baris: dict[str, list[float]]        # nama baris → nilai tahun 0..25
    investasi: float
    kredit_ki: float
    npv: float
    irr: float | None
    pot: float | None                    # payback metode model (EAT + D&A), tahun
    payback: float | None                # payback arus kas bersih
    payback_diskonto: float | None
    pi: float
    bcr: float


# ---------------------------------------------------------------- fungsi keuangan (setara Excel)
def npv_excel(rate: float, arus: list[float]) -> float:
    """=NPV(rate; arus): arus pertama didiskonto satu periode."""
    return sum(x / (1 + rate) ** (i + 1) for i, x in enumerate(arus))


def irr(arus: list[float]) -> float | None:
    """=IRR(arus) — akar NPV(r) = 0 dengan Newton, cadangan bisection."""
    def f(r):
        return sum(x / (1 + r) ** i for i, x in enumerate(arus))

    def df(r):
        return sum(-i * x / (1 + r) ** (i + 1) for i, x in enumerate(arus))

    if not (any(x > 0 for x in arus) and any(x < 0 for x in arus)):
        return None                                  # tanpa pergantian tanda: Excel #NUM!
    r = 0.1
    for _ in range(100):
        try:
            d = df(r)
        except (OverflowError, ZeroDivisionError):
            break
        if d == 0:
            break
        baru = r - f(r) / d
        if not -0.999999 < baru < 1e3:
            break
        if abs(baru - r) < 1e-14:
            return baru
        r = baru
    lo, hi = -0.99, 10.0
    try:
        tanda = f(lo) * f(hi)
    except OverflowError:
        return None
    if tanda > 0:
        return None
    for _ in range(300):
        mid = (lo + hi) / 2
        if f(lo) * f(mid) <= 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def _titik_balik(t: list[int], kum: list[float], pembagi: list[float]) -> float | None:
    """Tahun pertama kumulatif berbalik ≥ 0: t−1 + |kumulatif t−1| ÷ pembagi(t) (baris 416–418)."""
    for i in range(1, len(t)):
        if kum[i - 1] < 0 <= kum[i]:
            return t[i - 1] + (-kum[i - 1]) / pembagi[i]
    return None


# ---------------------------------------------------------------- lini masa
def hitung_lini(p: InputLini) -> HasilLini:
    n = KOLOM
    t = list(range(n))
    flag = [1.0 if 1 <= x <= p.umur else 0.0 for x in t]                                    # 264
    prod = [p.kapasitas_salt * p.utilisasi * p.f_utilisasi * f for f in flag]               # 267
    air = [p.kapasitas_air * p.utilisasi * p.f_utilisasi * f for f in flag]                  # 268
    pers_t = [x * p.hari_persediaan_produk / p.hari_operasi for x in prod]                   # 269
    jual = [prod[0] - pers_t[0]] + [prod[i] - pers_t[i] + pers_t[i - 1] for i in range(1, n)]  # 270

    def deret_harga(dasar: float, esk: float, sd: int | None = None) -> list[float]:
        h = [0.0, dasar]
        for i in range(2, n):
            naik = esk if (sd is None or t[i] <= sd) else 0.0
            h.append(h[-1] * (1 + naik))
        return h

    h_salt = deret_harga(p.harga_salt * p.f_harga_salt, p.eskalasi_salt)                    # 271
    h_air = deret_harga(p.harga_air * p.f_harga_air, p.eskalasi_air)                         # 272
    pend_salt = [a * b for a, b in zip(jual, h_salt)]                                        # 273
    pend_air = [a * b for a, b in zip(air, h_air)]                                           # 274
    pend = [(a + b) * p.f_pendapatan for a, b in zip(pend_salt, pend_air)]                   # 275

    # Langkah 9 — bahan baku & utilitas
    biaya_b, beli_b, pers_b = [], [], []
    for b in p.bahan:
        keb = [b.konsumsi * x for x in prod]                                                 # 279–288
        hrg = deret_harga(b.harga * (p.f_listrik if b.ikut_tarif_listrik else 1.0), b.eskalasi, b.eskalasi_sd)  # 290–299
        biaya = [a * c for a, c in zip(keb, hrg)]                                            # 301–310
        stok = [x * b.hari_persediaan / p.hari_operasi for x in biaya]                       # 313–322
        beli = [a + c for a, c in zip(biaya, stok)]                                          # 325–334
        pers = [x * b.hari_persediaan / p.hari_operasi for x in beli]                        # 337–346
        biaya_b.append(biaya)
        beli_b.append(beli)
        pers_b.append(pers)
    jum = (lambda daftar: [sum(k[i] for k in daftar) for i in range(n)])
    bb = jum(biaya_b) if biaya_b else [0.0] * n                                              # 311
    pers_bahan = jum(pers_b) if pers_b else [0.0] * n                                        # 347

    # Langkah 10 — biaya produksi, HPP & biaya operasi
    handling = [p.handling * x for x in prod]                                                # 351
    gaji = [flag[i] * p.jumlah_tk * p.gaji_per_orang * (1 + p.eskalasi_gaji) ** max(0, t[i] - 1) for i in t]  # 352
    overhead = [x * p.overhead_tk for x in gaji]                                             # 353
    rm = [flag[i] * p.rm_pct * p.capex + p.rm_tambahan[i] for i in t]                         # 354
    asuransi = [flag[i] * p.asuransi_pct * p.capex for i in t]                               # 355
    biaya_prod = [bb[i] + handling[i] + gaji[i] + overhead[i] + rm[i] + asuransi[i] for i in t]  # 356
    pers_prod = [x * p.hari_persediaan_produk / p.hari_operasi for x in biaya_prod]          # 357
    hpp = [biaya_prod[0] - pers_prod[0]] + [biaya_prod[i] + pers_prod[i - 1] - pers_prod[i] for i in range(1, n)]  # 358
    pemasaran = [p.pemasaran_pct * x for x in pend_salt]                                     # 359
    admin = [flag[i] * p.admin_pct * p.jumlah_tk * p.gaji_per_orang * (1 + p.eskalasi_gaji) ** max(0, t[i] - 3)
             for i in t]                                                                      # 360
    biaya_op = [hpp[i] + pemasaran[i] + admin[i] for i in t]                                 # 361
    ebitda = [pend[i] - biaya_op[i] for i in t]                                              # 362

    # Langkah 11 — depresiasi, amortisasi & EBIT
    dep = [p.capex / p.umur_depresiasi if 1 <= x <= p.umur_depresiasi else 0.0 for x in t]   # 365
    amort = [(p.pra_proyek + p.idc) / p.umur_amortisasi if 1 <= x <= p.umur_amortisasi else 0.0 for x in t]  # 366
    ebit = [ebitda[i] - dep[i] - amort[i] for i in t]                                        # 367

    # Langkah 12 — pinjaman & bunga
    investasi = p.capex + p.lahan + p.pra_proyek + p.ppn + p.idc                             # E134 / O134
    ki = p.porsi_ki * (p.capex + p.lahan + p.pra_proyek + p.ppn)                             # E136 / O136
    angs_ki = [ki / p.tenor_ki if 1 <= x <= p.tenor_ki else 0.0 for x in t]                  # 371
    awal_ki, akhir_ki = [0.0], [ki]                                                          # 370, 372
    for i in range(1, n):
        awal_ki.append(akhir_ki[-1])
        akhir_ki.append(awal_ki[i] - angs_ki[i])
    bunga_ki = [p.bunga_ki * (awal_ki[i] - 3 / 8 * angs_ki[i]) for i in t]                   # 373
    kas_min = [(hpp[i] + pemasaran[i] + admin[i] + amort[i] + dep[i] + bunga_ki[i]) * p.hari_kas_minimum / p.hari_operasi
               for i in t]                                                                    # 388
    cair = [p.porsi_kmk * (kas_min[i] + pers_bahan[i] + pers_prod[i]) if t[i] == 1 else 0.0 for i in t]  # 374
    angs_kmk = [sum(cair) / p.tenor_kmk if 1 <= x <= p.tenor_kmk else 0.0 for x in t]        # 376
    awal_kmk, akhir_kmk = [0.0], [cair[0] - angs_kmk[0]]                                     # 375, 377
    for i in range(1, n):
        awal_kmk.append(akhir_kmk[-1])
        akhir_kmk.append(awal_kmk[i] + cair[i] - angs_kmk[i])
    bunga_kmk = [p.bunga_kmk * (awal_kmk[i] + cair[i] - 5 / 8 * angs_kmk[i]) for i in t]     # 378
    bunga_kmk_beban = [0.0] + bunga_kmk[:-1]                                                 # 379
    bunga = [bunga_ki[i] + bunga_kmk_beban[i] for i in t]                                    # 380

    # Langkah 13 — laba rugi
    ebt = [ebit[i] - bunga[i] for i in t]                                                    # 383
    pajak = [0.0 if x <= 0 else x * p.pajak for x in ebt]                                    # 384
    eat = [ebt[i] - pajak[i] for i in t]                                                     # 385

    # Langkah 14 — modal kerja
    piutang = [(pend_salt[i] * p.hari_piutang_salt + pend_air[i] * p.hari_piutang_air) / p.hari_operasi for i in t]  # 389
    uang_muka = [sum(beli_b[k][i] * b.hari_uang_muka for k, b in enumerate(p.bahan)) / p.hari_operasi for i in t]  # 390
    utang = [sum(beli_b[k][i] * b.hari_utang for k, b in enumerate(p.bahan)) / p.hari_operasi for i in t]  # 391

    def naik(x):
        return [x[0]] + [x[i] - x[i - 1] for i in range(1, n)]

    d_mk = [a + b + c + d - e for a, b, c, d, e in
            zip(naik(pers_bahan), naik(pers_prod), naik(piutang), naik(uang_muka), naik(utang))]  # 392–397

    # Langkah 15 — arus kas bersih kelayakan
    inv = [investasi if x == 0 else 0.0 for x in t]
    fcf = [ebit[i] - pajak[i] + dep[i] + amort[i] - d_mk[i] - inv[i] for i in t]             # 400–405
    kum = [fcf[0]]
    for i in range(1, n):
        kum.append(kum[-1] + fcf[i])                                                         # 406

    # Langkah 16 — diskonto & payback
    df = [1 / (1 + p.wacc) ** x for x in t]                                                  # 411
    pv = [fcf[i] * df[i] for i in t]                                                         # 412
    kum_pv = [pv[0]]
    for i in range(1, n):
        kum_pv.append(kum_pv[-1] + pv[i])                                                    # 413
    terima = [eat[i] + dep[i] + amort[i] if t[i] >= 1 else 0.0 for i in t]                   # 414
    saldo_pot = [terima[0] - investasi]
    for i in range(1, n):
        saldo_pot.append(saldo_pot[-1] + terima[i])                                          # 415
    beda_pot = [0.0] + [saldo_pot[i] - saldo_pot[i - 1] for i in range(1, n)]

    bcr_bawah = investasi + npv_excel(p.wacc, biaya_prod[1:]) + npv_excel(p.wacc, pemasaran[1:]) + npv_excel(p.wacc, admin[1:])
    baris = dict(
        tahun=[float(x) for x in t], flag=flag, produksi_salt=prod, produksi_air=air, persediaan_produk_t=pers_t,
        penjualan_salt_t=jual, harga_salt=h_salt, harga_air=h_air, pendapatan_salt=pend_salt, pendapatan_air=pend_air,
        pendapatan=pend, bahan_baku=bb, persediaan_bahan=pers_bahan, handling=handling, gaji=gaji, overhead=overhead,
        rm=rm, asuransi=asuransi, biaya_produksi=biaya_prod, persediaan_produk=pers_prod, hpp=hpp, pemasaran=pemasaran,
        admin=admin, biaya_operasi=biaya_op, ebitda=ebitda, depresiasi=dep, amortisasi=amort, ebit=ebit,
        saldo_awal_ki=awal_ki, angsuran_ki=angs_ki, saldo_akhir_ki=akhir_ki, bunga_ki=bunga_ki, pencairan_kmk=cair,
        angsuran_kmk=angs_kmk, saldo_akhir_kmk=akhir_kmk, bunga_kmk_beban=bunga_kmk_beban, bunga=bunga, ebt=ebt,
        pajak=pajak, eat=eat, kas_minimum=kas_min, piutang=piutang, uang_muka=uang_muka, utang=utang,
        kenaikan_modal_kerja=d_mk, arus_kas=fcf, kumulatif=kum, faktor_diskonto=df, pv=pv, kumulatif_pv=kum_pv,
        saldo_pot=saldo_pot,
    )
    for k, b in enumerate(p.bahan):
        baris[f"biaya_bahan_{k}"] = biaya_b[k]
    return HasilLini(
        baris=baris, investasi=investasi, kredit_ki=ki,
        npv=sum(pv), irr=irr(fcf),
        pot=_titik_balik(t, saldo_pot, beda_pot),
        payback=_titik_balik(t, kum, fcf),
        payback_diskonto=_titik_balik(t, kum_pv, pv),
        pi=sum(pv[1:]) / abs(pv[0]) if pv[0] else 0.0,
        bcr=npv_excel(p.wacc, pend[1:]) / bcr_bawah if bcr_bawah else 0.0,
    )
