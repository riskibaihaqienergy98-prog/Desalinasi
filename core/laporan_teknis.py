"""Laporan Teknis A4 (8 halaman) sesuai mock-up langkah 8, disusun dari hasil simulasi langkah 3.

Bagian: Sampul, Ringkasan eksekutif, 1 Konfigurasi proses, 2 Neraca massa, 3 Peralatan utama, 4 Energi dan biaya,
5 Keekonomian, 6 Verifikasi dan langkah berikutnya. Halaman dirender dengan mesin A4 yang sama dengan Laporan FS
(core/laporan_fs_a4: PDF, pratinjau HTML) agar format dan tampilannya seragam. Semua angka dibaca dari HasilRantai
dan RingkasanPlant; kalimat judul dan temuan disusun dari aturan sederhana atas angka tersebut.
"""
from __future__ import annotations

from core import rantai as rn
from core.ekonomi import RingkasanPlant, faktor_pemulihan_modal
from core.laporan_fs_a4 import Hal, n, pct

BAGIAN = [("sampul", "Sampul", 1), ("ringkasan", "Ringkasan eksekutif", 1), ("konfigurasi", "1 · Konfigurasi proses", 1),
          ("neraca", "2 · Neraca massa", 1), ("peralatan", "3 · Peralatan utama", 1), ("energi", "4 · Energi dan biaya", 1),
          ("ekonomi", "5 · Keekonomian", 1), ("verifikasi", "6 · Verifikasi dan langkah berikutnya", 1)]
ION = {"Na_+": "Na⁺", "K_+": "K⁺", "Ca_2+": "Ca²⁺", "Mg_2+": "Mg²⁺", "SO4_2-": "SO₄²⁻", "HCO3_-": "HCO₃⁻", "Cl_-": "Cl⁻"}
WARNA = ["#0B6E7F", "#1FA2B5", "#5FC0D1", "#F2B33D", "#EE8F2B", "#8AA3AE"]


def _rp(x: float, kata: bool = True) -> str:
    """Rupiah ringkas: 'Rp 1,84 juta' (kata) atau 'Rp 1,84 jt'; negatif ditulis 'minus Rp …' / '−Rp …'."""
    tanda = ("minus " if kata else "−") if x < 0 else ""
    x = abs(x)
    for batas, akhir, d in ((1e12, ("triliun", "T"), 2), (1e9, ("miliar", "mlr"), 0), (1e6, ("juta", "jt"), 2), (1e3, ("ribu", "rb"), 0)):
        if x >= batas:
            return f"{tanda}Rp {n(x / batas, d)} {akhir[0 if kata else 1]}"
    return f"{tanda}Rp {n(x)}"


def _nama(h) -> str:
    m = rn.MODEL.get(h.model_id)
    return m.singkat if m else h.nama_model


def keuangan(p: RingkasanPlant, e) -> dict:
    """Indikator sederhana sebelum pajak, tanpa eskalasi: NPV & IRR arus kas operasi konstan, titik impas satu variabel."""
    crf = faktor_pemulihan_modal(e.suku_bunga, e.umur_tahun)
    opex = p.opex_listrik_rp_thn + p.opex_lain_rp_thn
    arus = p.pendapatan_garam_rp_thn + p.pendapatan_air_rp_thn - opex
    npv = -p.capex_rp + arus / crf

    def npv_pada(i: float) -> float:
        return -p.capex_rp + sum(arus / (1 + i) ** t for t in range(1, e.umur_tahun + 1))

    irr = None
    if arus > 0 and npv_pada(-0.99) > 0 > npv_pada(1.0):
        lo, hi = -0.99, 1.0
        for _ in range(200):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if npv_pada(mid) > 0 else (lo, mid)
        irr = (lo + hi) / 2
    air = p.air_tawar_m3_thn
    return dict(crf=crf, opex=opex, arus=arus, npv=npv, irr=irr,
                impas_garam=p.biaya_bersih_per_t_rp,
                impas_air=(p.biaya_total_rp_thn - p.pendapatan_garam_rp_thn) / air if air > 0 else None,
                impas_capex=(p.pendapatan_garam_rp_thn + p.pendapatan_air_rp_thn - opex) / crf)


def _keluar(r: rn.HasilRantai) -> tuple[list, list, float, float]:
    """Nasib garam terlarut dan air umpan: (garam[(nama, kg/j)], air[(nama, kg/j)], total TDS masuk, total air masuk)."""
    garam, air = {}, {}
    for a in rn.keluaran_akhir(r):
        nama = "Air tawar" if a.jenis == "air_tawar" else a.nama
        garam[nama] = garam.get(nama, 0.0) + a.tds_kg_jam
        air[nama] = air.get(nama, 0.0) + a.air_kg_jam
    kr = rn.kristal_kg_jam(r)
    if kr:
        garam = {"NaCl produk": kr, **garam}
    uap = max(0.0, r.umpan.air_kg_jam - sum(air.values()))
    if uap > 1e-6 * r.umpan.air_kg_jam:
        air["Penguapan / lain-lain"] = uap
    urut = lambda d: sorted(((k, v) for k, v in d.items() if v > 1e-9), key=lambda x: -x[1])  # noqa: E731
    return urut(garam), urut(air), r.umpan.tds_kg_jam, r.umpan.air_kg_jam


def susun(sk, label: str, r: rn.HasilRantai, p: RingkasanPlant, meta: dict, pilih: list[str] | None = None) -> list[Hal]:
    """Daftar halaman Laporan Teknis. `meta`: judul, penyusun, tanggal, status."""
    pilih = pilih or [k for k, _, _ in BAGIAN]
    e, k = sk.ekonomi, sk.konfig
    f = p.faktor
    aktif = [h for h in r.tahap if h.sukses and not rn.lewati(h.model_id)]
    nt = len(aktif)
    kn = keuangan(p, e)
    g_umpan = r.umpan.konsentrasi_g_L
    g_maks = max([g_umpan] + [a.konsentrasi_g_L for h in aktif for a in (h.produk, h.konsentrat) if a is not None and a.jenis != "air_tawar"
                              and a.jenis != "bittern"])
    selisih = p.biaya_bersih_per_t_rp - e.harga_garam_rp_t
    nama_tahap = {rn.label_tahap(h): f"{h.posisi} {_nama(h)}" for h in r.tahap}
    rin = sorted(({**x, "Tahap": nama_tahap.get(x["Tahap"], x["Tahap"])} for x in p.rincian), key=lambda x: -x["Total (Rp/t NaCl)"])
    total_rpt = sum(x["Total (Rp/t NaCl)"] for x in p.rincian) or 1
    garam, air, tds_in, air_in = _keluar(r)
    hal: list[Hal] = []

    def tambah(kode, h):
        if kode in pilih:
            hal.append(h)

    # ---- sampul
    tambah("sampul", Hal("sampul", "Sampul", sampul=dict(
        merek="LAPORAN TEKNIS",
        judul=meta.get("judul") or "Pabrik Desalinasi dan Garam Terintegrasi",
        sub=f"{n(p.garam_t_thn)} ton per tahun",
        catatan="Laporan teknis: rancangan proses, neraca massa, biaya, dan kelayakan awal",
        kpi=[(f"{n(g_umpan)} → {n(g_maks)}", "g/L, air laut ke brine paling pekat"), (str(nt), "tahap proses"),
             (n(p.garam_t_thn), "t NaCl per tahun")],
        meta=[("Penyusun", meta.get("penyusun") or "–"), ("Tanggal simulasi", meta.get("tanggal") or "–"),
              ("Skenario", f"{sk.nama} · {label}"), ("Model proses", f"WaterTAP {meta.get('watertap', '1.8.0')} (IDAES/Pyomo, IPOPT)")],
        kaki=meta.get("status") or "Internal. Parameter bertanda asumsi harus diganti dengan data lokasi dan vendor sebelum dipakai "
                                   "untuk keputusan investasi.")))

    # ---- ringkasan eksekutif
    tutup = selisih <= 0
    judul_r = ("Neraca proses tertutup dan harga garam menutup biaya penuh pabrik" if tutup else
               "Neraca proses sudah tertutup, tetapi harga garam belum menutup biaya penuh pabrik")
    hilang = [(nm, v) for nm, v in garam if nm != "NaCl produk"]
    temuan = []
    air_hilang = dict(air)
    if hilang:
        nm, v = hilang[0]
        temuan.append(f"{'Lebih dari separuh' if v / tds_in > 0.5 else 'Sebagian besar'} garam hilang sebelum dipekatkan. {nm} membuang "
                      f"{pct(v / tds_in, 0)} garam terlarut dan {pct(air_hilang.get(nm, 0) / air_in, 0)} air umpan; NaCl produk hanya "
                      f"{pct(rn.kristal_kg_jam(r) / tds_in, 0)} dari garam masuk.")
    if rin:
        top = rin[:3]
        temuan.append(f"{', '.join(x['Tahap'].split(' ', 1)[-1] for x in top[:-1])}, dan {top[-1]['Tahap'].split(' ', 1)[-1]} menyerap "
                      f"{pct(sum(x['Total (Rp/t NaCl)'] for x in top) / total_rpt, 0)} biaya."
                      + (f" Panas {pct(p.energi_panas_kwh_per_t / (p.energi_panas_kwh_per_t + p.energi_kwh_per_t), 0)} dari total energi."
                         if p.panas_mw > 0 else ""))
    temuan.append(f"Payback {n(p.payback_thn, 1) + ' tahun' if p.payback_thn else 'tidak tercapai'}"
                  + (" menutupi NPV negatif" if kn["npv"] < 0 and p.payback_thn else "")
                  + f". Pada suku bunga {pct(e.suku_bunga, 0)} dan umur {e.umur_tahun} tahun, NPV sekitar {_rp(kn['npv'])}"
                  + (f" dan IRR {pct(kn['irr'])}." if kn["irr"] is not None else "; IRR tidak terdefinisi."))
    tambah("ringkasan", Hal("ring", "Ringkasan eksekutif", judul_r,
                            f"Rangkaian {nt} tahap menghasilkan {n(p.garam_t_thn)} ton NaCl per tahun dari {n(p.debit_air_laut_m3_jam)} m³/jam "
                            f"air laut, dengan air tawar sebagai produk samping. Biaya bersih garam {_rp(p.biaya_bersih_per_t_rp)} per ton, "
                            + (f"atau {_rp(selisih)} di atas" if not tutup else f"atau {_rp(-selisih)} di bawah")
                            + f" harga jual {_rp(e.harga_garam_rp_t)}.",
                            [("kpi", [(n(p.air_tawar_m3_thn / 365), "m³/hari air tawar", "inf"),
                                      (n(p.capex_rp / 1e12, 2) + " T", "CAPEX (Rp)", "neu"),
                                      (_rp(p.biaya_bersih_per_t_rp, False).replace("Rp ", ""), "Rp/ton biaya bersih", "ok" if tutup else "warn"),
                                      (n(p.payback_thn, 1) + " th" if p.payback_thn else "–", "payback sederhana", "neu"),
                                      (pct(kn["irr"]) if kn["irr"] is not None else "–",
                                       f"IRR proyek, {'di atas' if (kn['irr'] or -1) >= e.suku_bunga else 'di bawah'} {pct(e.suku_bunga, 0)}",
                                       "ok" if (kn["irr"] or -1) >= e.suku_bunga else "bad")]),
                             ("butir", "Temuan utama", temuan),
                             ("catatan", "Rekomendasi" + ("" if tutup and kn["npv"] > 0 else ": jangan lanjut ke desain dasar dengan angka ini"),
                              "1) Uji ulang kualitas air laut dan minta penawaran vendor untuk tahap utama. 2) Kunci harga air tawar dan "
                              "sumber panas" + (f"; impas menuntut harga air sekitar Rp {n(kn['impas_air'])}/m³" if kn["impas_air"] else "")
                              + ". 3) Simulasikan ulang dengan pemulihan energi, recovery lebih tinggi, dan kristalisator hemat panas.",
                              "ok" if tutup and kn["npv"] > 0 else "warn")]))

    # ---- 1 konfigurasi proses
    alur = []
    for h in aktif:
        m = rn.MODEL[h.model_id]
        out = h.produk if m.teruskan == "produk" else h.konsentrat
        alur.append([str(h.posisi), _nama(h), rn.NAMA_KELOMPOK.get(h.kelompok, h.kelompok),
                     n(out.konsentrasi_g_L, 1) if out is not None else "–", n(h.faktor_skala, 1)])
    ion = k.ion_mg_L
    semua = [[ION.get(i, i), n(c)] for i, c in ion.items()] + [["Total ion (TDS model)", n(sum(ion.values()))]] \
        + ([["TDS terukur", n(sk.tds_terukur_mg_L)]] if sk.tds_terukur_mg_L else []) + ([["TSS (asumsi)", n(k.tss_mg_L, 1)]] if k.tss_mg_L else [])
    paruh = (len(semua) + 1) // 2
    t1 = [semua[i] + (semua[i + paruh] if i + paruh < len(semua) else ["", ""]) for i in range(paruh)]
    tambah("konfigurasi", Hal("b1", "1 · Konfigurasi proses",
                              f"{nt} tahap memekatkan air laut dari {n(g_umpan)} menjadi {n(g_maks)} g/L sebelum garam dikristalkan",
                              "Pretreatment melindungi membran, NF menurunkan kesadahan dan sulfat, lalu tahap pemekatan menaikkan "
                              "konsentrasi brine bertahap. Setiap tahap pemekatan juga menghasilkan air tawar.",
                              [("tabel", "Gambar 1 · Urutan tahap proses", ["No", "Tahap", "Kelompok", "Keluar ke hilir g/L", "Modul/train"],
                                alur, {3, 4}, set()),
                               ("tabel", "Tabel 1 · Kualitas air laut umpan (mg/L)", ["Parameter", "Nilai", "Parameter", "Nilai"], t1, {1, 3},
                                set()),
                               ("tabel", "Tabel 2 · Basis desain dan ekonomi", ["Parameter", "Nilai"],
                                [["Kapasitas", f"{n(p.garam_t_thn)} t NaCl/tahun"],
                                 ["Jam operasi · jumlah train", f"{n(e.jam_operasi)} jam/tahun · {p.jumlah_train} × {n(k.debit_basis_m3_jam)} m³/jam"],
                                 ["Suku bunga / umur", f"{pct(e.suku_bunga, 0)} / {e.umur_tahun} tahun"],
                                 ["Kurs · tarif listrik", f"Rp {n(e.kurs_rp_per_usd)}/US$ · Rp {n(e.tarif_listrik_rp_kwh)}/kWh"],
                                 ["Harga garam · harga air tawar", f"Rp {n(e.harga_garam_rp_t)}/t · Rp {n(e.harga_air_rp_m3)}/m³"],
                                 ["Emisi listrik · emisi panas", f"{n(e.faktor_emisi_kg_kwh, 2)} · {n(e.faktor_emisi_panas_kg_kwh, 2)} kg CO₂/kWh"]],
                                set(), set()),
                               ("catatan", "Catatan", f"Harga, tarif, kurs, dan faktor emisi adalah nilai contoh. Dengan faktor tersebut, emisi "
                                                     f"pabrik {n(p.co2_t_thn)} t CO₂/tahun, atau {n(p.co2_t_thn / p.garam_t_thn, 2)} t per ton NaCl.",
                                "inf")]))

    # ---- 2 neraca massa
    neraca = rn.neraca_massa(r)
    galat = max((max(abs(b["Galat air (%)"]), abs(b["Galat TDS (%)"])) for b in neraca), default=0.0)
    aliran = []
    for h in aktif:
        for a in (h.produk, h.konsentrat):
            if a is not None:
                aliran.append([a.nama, n(a.debit * f, 1), n(a.tds_kg_jam * f / 1000, 2), n(a.konsentrasi_g_L, 2)])
    jud_n = (f"{hilang[0][0]} membuang {pct(hilang[0][1] / tds_in, 0)} garam sebelum sempat dipekatkan" if hilang
             else "Seluruh garam terlarut diolah sampai kristalisator")
    tambah("neraca", Hal("b2", "2 · Neraca massa", jud_n,
                         f"Dari {n(tds_in * f / 1000, 1)} t/jam garam terlarut yang masuk, {n(rn.kristal_kg_jam(r) * f / 1000, 1)} t/jam "
                         f"({pct(rn.kristal_kg_jam(r) / tds_in, 0)}) menjadi NaCl.",
                         [("batang", "Gambar 2 · Ke mana garam pergi (persen massa masuk)",
                           [(nm, v / tds_in, pct(v / tds_in), WARNA[i % len(WARNA)]) for i, (nm, v) in enumerate(garam[:6])]),
                          ("batang", "Ke mana air umpan pergi (persen massa masuk)",
                           [(nm, v / air_in, pct(v / air_in), WARNA[i % len(WARNA)]) for i, (nm, v) in enumerate(air[:6])]),
                          ("tabel", "Tabel 3 · Neraca massa per aliran (seluruh train)", ["Aliran", "Debit m³/jam", "TDS t/jam", "g/L"],
                           aliran[:14], {1, 2, 3}, set()),
                          ("catatan", "Pemeriksaan neraca",
                           f"Neraca massa {'tertutup' if galat <= 1 else 'BELUM tertutup'} dengan galat maksimum {n(galat, 4)}%.",
                           "ok" if galat <= 1 else "bad")]))

    # ---- 3 peralatan utama
    alat, catatan_alat = [], []
    for h in aktif:
        kond = []
        if h.sec_kwh_m3 is not None:
            kond.append(f"SEC {n(h.sec_kwh_m3, 2)} kWh/m³")
        if h.kristal_kg_jam:
            kond.append(f"kristal {n(h.kristal_kg_jam / 1000, 2)} t/jam")
        if h.kemurnian_persen:
            kond.append(f"kemurnian {n(h.kemurnian_persen, 1)}%")
        alat.append([f"{h.posisi} {_nama(h)}", n(h.faktor_skala, 1), n(h.daya_kw, 0), n(h.panas_kw, 0), "; ".join(kond) or "–"])
        catatan_alat += [f"Tahap {h.posisi}: {x}" for x in h.peringatan]
    train_perlu = p.debit_air_laut_m3_jam / k.debit_basis_m3_jam
    catatan_alat.insert(0, f"Produksi memerlukan {n(train_perlu, 1)} dari {p.jumlah_train} train"
                        + ("; belum ada train cadangan." if p.jumlah_train - train_perlu < 1 else "."))
    if g_maks > 100:
        catatan_alat.append(f"Brine panas berklorida tinggi (sampai {n(g_maks)} g/L) menuntut material khusus (titanium atau super duplex).")
    desal = next((h for h in aktif if h.kelompok in ("desal", "pemekatan") and h.umpan is not None), None)
    kris = next((h for h in aktif if h.kristal_kg_jam and h.umpan is not None), None)
    if desal is not None and kris is not None and kris.umpan.debit > 0:
        catatan_alat.append(f"Risiko kerak di hilir NF: volume menyusut {n(desal.umpan.debit / kris.umpan.debit)} kali sampai kristalisator; "
                            "kerak belum terhitung dalam model.")
    tambah("peralatan", Hal("b3", "3 · Peralatan utama",
                            f"Kapasitas dibagi ke {p.jumlah_train} train paralel @ {n(k.debit_basis_m3_jam)} m³/jam",
                            "Tabel merangkum titik operasi dan ukuran per train dari model WaterTAP tiap tahap.",
                            [("tabel", "Tabel 4 · Parameter desain utama per train", ["Tahap", "Modul", "Listrik kW", "Panas kW", "Kondisi operasi"],
                              alat, {1, 2, 3}, set()),
                             ("butir", "Catatan perancangan", catatan_alat[:8]),
                             ("catatan", "Lingkup yang belum termasuk",
                              "Intake dan outfall laut, pembangkit uap, gardu listrik, remineralisasi air, pengeringan dan gudang garam, "
                              "serta pengolahan lumpur perlu ditambahkan ke CAPEX pada studi berikutnya.", "warn")]))

    # ---- 4 energi dan biaya
    modal = p.capex_tahunan_rp / p.garam_t_thn
    listrik = p.opex_listrik_rp_thn / p.garam_t_thn
    lain = p.opex_lain_rp_thn / p.garam_t_thn
    tot = modal + listrik + lain or 1
    tabel_e = [[x["Tahap"], n(x["Daya (MW)"], 2), n(x["Energi (kWh/t NaCl)"]), n(x["Panas (kWh_th/t NaCl)"]),
                n(x["CAPEX (Rp miliar)"], 1), n(x["Total (Rp/t NaCl)"] / total_rpt * 100, 1)] for x in rin]
    tabel_e.append(["Total", n(p.daya_mw, 1), n(p.energi_kwh_per_t), n(p.energi_panas_kwh_per_t), n(p.capex_rp / 1e9, 1), "100,0"])
    panas_utama = max(aktif, key=lambda h: h.panas_kw, default=None)
    jud_e = ((f"{rin[0]['Tahap'].split(' ', 1)[-1]} dan {rin[1]['Tahap'].split(' ', 1)[-1]} memimpin biaya"
              + (f"; {_nama(panas_utama).lower()} memimpin energi" if panas_utama is not None and panas_utama.panas_kw > 0 else ""))
             if len(rin) > 1 else "Biaya produksi per tahap")
    tambah("energi", Hal("b4", "4 · Energi dan biaya", jud_e,
                         f"Biaya produksi {_rp(p.biaya_per_t_rp)} per ton sebelum pendapatan air. Modal tahunan mengambil {pct(modal / tot, 0)}, "
                         f"listrik {pct(listrik / tot, 0)}, dan OPEX lain {pct(lain / tot, 0)}.",
                         [("batang", "Gambar 3 · Biaya produksi per tahap (ribu rupiah per ton NaCl)",
                           [(x["Tahap"], x["Total (Rp/t NaCl)"], n(x["Total (Rp/t NaCl)"] / 1000), "#0B6E7F") for x in rin[:9]]),
                          ("tabel", "Tabel 5 · Energi, CAPEX, dan biaya per tahap", ["Tahap", "MW", "kWh/t", "Panas kWh/t", "CAPEX Rp mlr", "%"],
                           tabel_e, {1, 2, 3, 4, 5}, {len(tabel_e) - 1})]))

    # ---- 5 keekonomian
    pend_air_t = p.pendapatan_air_rp_thn / p.garam_t_thn
    sens = sorted([("CAPEX", 0.2 * modal), ("Harga air tawar", 0.2 * pend_air_t), ("Tarif listrik", 0.2 * listrik),
                   ("OPEX lain", 0.2 * lain)], key=lambda x: -x[1])
    jud_k = (f"Impas menuntut harga garam naik {pct(selisih / e.harga_garam_rp_t, 0)}"
             + (f" atau harga air naik {pct(kn['impas_air'] / e.harga_air_rp_m3 - 1, 0)}" if kn["impas_air"] and e.harga_air_rp_m3 else "")
             if selisih > 0 else f"Harga garam memberi bantalan {pct(-selisih / e.harga_garam_rp_t, 0)} di atas biaya bersih")
    tambah("ekonomi", Hal("b5", "5 · Keekonomian", jud_k,
                          f"Biaya bersih Rp {n(p.biaya_bersih_per_t_rp / 1000)} ribu per ton dibanding harga garam Rp {n(e.harga_garam_rp_t / 1000)} "
                          f"ribu. Selisihnya setara {_rp(abs(selisih) * p.garam_t_thn)} per tahun terhadap imbal hasil {pct(e.suku_bunga, 0)}.",
                          [("batang", "Gambar 4 · Dari biaya modal ke selisih harga (ribu rupiah per ton NaCl)",
                            [("Modal tahunan", modal, n(modal / 1000), "#0B6E7F"), ("Listrik", listrik, n(listrik / 1000), "#1FA2B5"),
                             ("OPEX lain", lain, n(lain / 1000), "#5FC0D1"), ("Biaya produksi", p.biaya_per_t_rp, n(p.biaya_per_t_rp / 1000), "#364853"),
                             ("Pendapatan air tawar", -pend_air_t, "−" + n(pend_air_t / 1000), "#3FB27F"),
                             ("Biaya bersih", p.biaya_bersih_per_t_rp, n(p.biaya_bersih_per_t_rp / 1000), "#364853"),
                             ("Harga garam", e.harga_garam_rp_t, n(e.harga_garam_rp_t / 1000), "#F2B33D"),
                             ("Selisih", selisih, n(selisih / 1000), "#EA5A4A" if selisih > 0 else "#3FB27F")]),
                           ("tabel", "Tabel 6 · Indikator kelayakan", ["Indikator", "Nilai"],
                            [["CAPEX", f"Rp {n(p.capex_rp / 1e9)} miliar"],
                             ["Pendapatan garam · air tawar", f"Rp {n(p.pendapatan_garam_rp_thn / 1e9)} · {n(p.pendapatan_air_rp_thn / 1e9)} miliar/tahun"],
                             ["Biaya operasi · arus kas operasi", f"Rp {n(kn['opex'] / 1e9)} · {n(kn['arus'] / 1e9)} miliar/tahun"],
                             ["Payback sederhana", f"{n(p.payback_thn, 1)} tahun" if p.payback_thn else "tidak tercapai"],
                             [f"NPV pada {pct(e.suku_bunga, 0)}, {e.umur_tahun} tahun", f"{'−' if kn['npv'] < 0 else ''}Rp {n(abs(kn['npv']) / 1e9)} miliar"],
                             ["IRR proyek", pct(kn["irr"]) if kn["irr"] is not None else "–"]], set(), set()),
                           ("tabel", "Tabel 7 · Titik impas (satu variabel diubah)", ["Variabel", "Saat ini", "Impas"],
                            [["Harga garam (Rp/t)", n(e.harga_garam_rp_t), n(kn["impas_garam"])],
                             ["Harga air (Rp/m³)", n(e.harga_air_rp_m3), n(kn["impas_air"]) if kn["impas_air"] else "–"],
                             ["CAPEX (Rp miliar)", n(p.capex_rp / 1e9), n(kn["impas_capex"] / 1e9)]], {1, 2}, set()),
                           ("batang", "Gambar 5 · Pengaruh ±20% terhadap biaya bersih (ribu rupiah per ton)",
                            [(nm, v, "±" + n(v / 1000), "#0B6E7F") for nm, v in sens]),
                           ("p", "Dihitung sebelum pajak dan tanpa eskalasi; arus kas operasi dianggap konstan selama umur proyek.")]))

    # ---- 6 verifikasi dan langkah berikutnya
    verif = []
    if sk.tds_terukur_mg_L:
        beda = sk.tds_terukur_mg_L / max(sum(ion.values()), 1) - 1
        verif.append(["Salinitas umpan", f"TDS terukur {n(sk.tds_terukur_mg_L)} vs ion {n(sum(ion.values()))} mg/L ({pct(beda, 0)})",
                      "Ukuran NF, RO, produksi"])
    verif.append(["Biaya dasar model tanpa eskalasi", "Kurva biaya WaterTAP dalam USD tahun dasar model", f"+{_rp(0.1 * modal, False)}/t per CAPEX +10%"])
    if p.jumlah_train - train_perlu > 0.05:
        verif.append(["CAPEX untuk train pecahan", f"Biaya per train × {n(train_perlu, 1)}, bukan {p.jumlah_train}",
                      f"CAPEX naik hingga {_rp(p.capex_rp * (p.jumlah_train / train_perlu - 1), False)}"])
    if p.panas_mw > 0:
        verif.append(["Harga sumber panas", f"Panas {n(p.panas_mw, 1)} MW_th; harga uap perlu kuotasi", "Biaya kristalisator/MVC"])
    for h in aktif:
        for x in h.peringatan[:1]:
            verif.append([f"Tahap {h.posisi} · {_nama(h)}", x[:90], "Perlu cek"])
    tambah("verifikasi", Hal("b6", "6 · Verifikasi dan langkah berikutnya",
                             f"{len(verif)} butir perlu diselesaikan sebelum desain dasar",
                             "Pemeriksaan ulang angka simulasi menemukan hal-hal yang memengaruhi keputusan; selisih biaya sebaiknya dibaca "
                             "sebagai batas bawah sampai butir ini tertutup.",
                             [("tabel", "Tabel 8 · Temuan verifikasi", ["Temuan", "Bukti", "Dampak"], verif[:9], set(), set()),
                              ("tabel", "Langkah berikutnya", ["Tahap", "Pekerjaan", "Syarat lanjut"],
                               [["1 Validasi data", "Uji air laut; kuotasi vendor; harga uap, listrik, air", "Temuan verifikasi tertutup"],
                                ["2 Optimasi skema", "Recovery dan ERD NF, dosis kimia, kristalisator multi-efek", "Biaya bersih < harga jual"],
                                ["3 Uji pilot", "NF dan LSRRO dengan air lokasi; uji kerak dan mutu garam", "Kinerja membran terbukti"],
                                ["4 Desain dasar", "P&ID, tata letak, intake dan outfall, estimasi biaya", "Keputusan investasi"]], set(), set()),
                              ("catatan", "Dasar dan batasan model",
                               "Tahap pretreatment memakai model zero-order dengan parameter bawaan WaterTAP. Tahap dirangkai berurutan tanpa "
                               "daur ulang dan tanpa optimasi serentak. Emisi panas dan kemurnian garam adalah perkiraan kasar.", "inf")]))
    return hal
