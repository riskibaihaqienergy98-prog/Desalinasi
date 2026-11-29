"""Ekonomi & lingkungan plant (Rupiah), dihitung dari hasil rantai per basis debit.

Rantai bersifat linear terhadap debit (modul identik paralel), sehingga hasil
basis cukup dikalikan faktor agar produksi NaCl tepat sama dengan target.
Perhitungan ini instan: mengubah kurs/tarif/harga tidak perlu menjalankan WaterTAP lagi.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from core.rantai import HasilRantai, air_tawar_kg_jam, keluaran_akhir, kristal_kg_jam, label_tahap, lewati


@dataclass(frozen=True)
class ParameterEkonomi:
    kurs_rp_per_usd: float = 16_000.0
    tarif_listrik_rp_kwh: float = 1_115.0
    harga_garam_rp_t: float = 1_500_000.0
    harga_air_rp_m3: float = 12_000.0
    faktor_emisi_kg_kwh: float = 0.87
    suku_bunga: float = 0.10
    umur_tahun: int = 20
    jam_operasi: float = 8_000.0
    faktor_emisi_panas_kg_kwh: float = 0.25   # boiler gas alam, per kWh termal (ASUMSI)


def faktor_pemulihan_modal(i: float, n: int) -> float:
    if i <= 0:
        return 1 / n
    return i * (1 + i) ** n / ((1 + i) ** n - 1)


@dataclass
class RingkasanPlant:
    faktor: float                    # pengali dari basis ke plant penuh
    debit_air_laut_m3_jam: float
    jumlah_train: int
    garam_t_thn: float
    air_tawar_m3_thn: float
    capex_rp: float
    capex_tahunan_rp: float
    opex_listrik_rp_thn: float
    opex_lain_rp_thn: float
    biaya_total_rp_thn: float
    pendapatan_garam_rp_thn: float
    pendapatan_air_rp_thn: float
    biaya_per_t_rp: float
    biaya_bersih_per_t_rp: float
    payback_thn: float | None
    daya_mw: float
    energi_mwh_thn: float
    energi_kwh_per_t: float
    co2_t_thn: float
    bittern_m3_thn: float
    konsentrat_nf_m3_thn: float
    limbah_pretreatment_m3_thn: float = 0.0   # lumpur/backwash unit zero-order
    brine_buang_m3_thn: float = 0.0           # brine yang keluar plant (rantai tanpa kristalisasi akhir)
    panas_mw: float = 0.0
    energi_panas_kwh_per_t: float = 0.0
    luas_tambak_ha: float | None = None
    kemurnian_persen: float | None = None
    rincian: list[dict] = field(default_factory=list)


def hitung_plant(r: HasilRantai, target_t_thn: float, kapasitas_train_m3_jam: float,
                 e: ParameterEkonomi) -> RingkasanPlant:
    garam_basis_t_jam = kristal_kg_jam(r) / 1000
    if garam_basis_t_jam <= 0:
        raise ValueError("Rantai tidak menghasilkan NaCl, target produksi tidak bisa dihitung.")
    faktor = (target_t_thn / e.jam_operasi) / garam_basis_t_jam
    debit = r.umpan.debit * faktor
    jam = e.jam_operasi

    def koreksi_jam(h) -> float:
        """Tahap berbasis volume tahunan kontinu (tambak) diskalakan ke jam operasi plant."""
        return jam / 8760 if h.basis_8760_jam else 1.0

    capex_usd = sum(h.capex_usd * koreksi_jam(h) for h in r.tahap) * faktor
    daya_kw = sum(h.daya_kw for h in r.tahap) * faktor
    energi_kwh = daya_kw * jam
    opex_listrik = energi_kwh * e.tarif_listrik_rp_kwh
    def opex_lain_usd(h) -> float:
        """OPEX non-listrik per tahun: bagian tetap + biaya aliran (uap, bahan kimia) × jam operasi."""
        return h.opex_lain_usd_thn + h.opex_aliran_usd_jam * jam

    opex_lain = sum(opex_lain_usd(h) for h in r.tahap) * faktor * e.kurs_rp_per_usd
    capex_rp = capex_usd * e.kurs_rp_per_usd
    capex_tahunan = capex_rp * faktor_pemulihan_modal(e.suku_bunga, e.umur_tahun)
    biaya_total = capex_tahunan + opex_listrik + opex_lain

    garam = garam_basis_t_jam * faktor * jam
    air_m3 = air_tawar_kg_jam(r) / 1000 * faktor * jam
    pend_garam = garam * e.harga_garam_rp_t
    pend_air = air_m3 * e.harga_air_rp_m3
    laba_operasi = pend_garam + pend_air - opex_listrik - opex_lain
    payback = capex_rp / laba_operasi if laba_operasi > 0 else None

    akhir = keluaran_akhir(r)
    bittern = sum(a.debit for a in akhir if a.jenis == "bittern") * faktor * jam
    kons_nf = sum(a.debit for a in akhir if a.nama.startswith("Konsentrat NF")) * faktor * jam
    limbah_pre = sum(a.debit for a in akhir if a.jenis == "limbah" and not a.nama.startswith("Konsentrat NF")) * faktor * jam
    brine_buang = sum(a.debit for a in akhir if a.jenis == "brine") * faktor * jam
    panas_kw = sum(h.panas_kw for h in r.tahap) * faktor
    energi_panas = panas_kw * jam
    tambak = [h.luas_tambak_ha * koreksi_jam(h) for h in r.tahap if h.luas_tambak_ha is not None]
    murni = [h.kemurnian_persen for h in r.tahap if h.kemurnian_persen is not None]

    rincian = []
    crf = faktor_pemulihan_modal(e.suku_bunga, e.umur_tahun)
    for h in r.tahap:
        if lewati(h.model_id):
            continue
        c_rp = h.capex_usd * koreksi_jam(h) * faktor * e.kurs_rp_per_usd
        listrik = h.daya_kw * faktor * jam * e.tarif_listrik_rp_kwh
        lain = opex_lain_usd(h) * faktor * e.kurs_rp_per_usd
        rincian.append({
            "Tahap": label_tahap(h),
            "Daya (MW)": h.daya_kw * faktor / 1000,
            "Energi (kWh/t NaCl)": h.daya_kw * faktor * jam / garam,
            "Panas (kWh_th/t NaCl)": h.panas_kw * faktor * jam / garam,
            "CAPEX (Rp miliar)": c_rp / 1e9,
            "Modal tahunan (Rp/t NaCl)": c_rp * crf / garam,
            "Listrik (Rp/t NaCl)": listrik / garam,
            "OPEX lain (Rp/t NaCl)": lain / garam,
            "Total (Rp/t NaCl)": (c_rp * crf + listrik + lain) / garam,
        })

    return RingkasanPlant(
        faktor=faktor, debit_air_laut_m3_jam=debit,
        jumlah_train=max(1, math.ceil(debit / kapasitas_train_m3_jam - 1e-9)),
        garam_t_thn=garam, air_tawar_m3_thn=air_m3,
        capex_rp=capex_rp, capex_tahunan_rp=capex_tahunan,
        opex_listrik_rp_thn=opex_listrik, opex_lain_rp_thn=opex_lain,
        biaya_total_rp_thn=biaya_total, pendapatan_garam_rp_thn=pend_garam, pendapatan_air_rp_thn=pend_air,
        biaya_per_t_rp=biaya_total / garam, biaya_bersih_per_t_rp=(biaya_total - pend_air) / garam,
        payback_thn=payback, daya_mw=daya_kw / 1000, energi_mwh_thn=energi_kwh / 1000,
        energi_kwh_per_t=energi_kwh / garam,
        co2_t_thn=(energi_kwh * e.faktor_emisi_kg_kwh + energi_panas * e.faktor_emisi_panas_kg_kwh) / 1000,
        bittern_m3_thn=bittern, konsentrat_nf_m3_thn=kons_nf,
        limbah_pretreatment_m3_thn=limbah_pre, brine_buang_m3_thn=brine_buang,
        panas_mw=panas_kw / 1000, energi_panas_kwh_per_t=energi_panas / garam,
        luas_tambak_ha=sum(tambak) * faktor if tambak else None,
        kemurnian_persen=murni[-1] if murni else None, rincian=rincian,
    )
