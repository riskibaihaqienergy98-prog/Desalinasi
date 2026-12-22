"""Halaman FS langkah 5 OPEX, 6 Modal kerja & Pendanaan, 7 FS & Sensitivitas."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import fs_hitung as fh
from core import fs_komponen as fk
from core import fs_sesi as ss
from core import ui
from core.fs_hal_a import _alur, _jk, _tag

n, pct, thn = ss.n, ss.pct, ss.thn
WARNA = ui.SERI
RM_OPSI = {1: "1 · Manual % CAPEX + ganti membran & cartridge BOM", 2: "2 · BOM tanpa membran; membran & cartridge di bahan kimia (P190)",
           3: "3 · BOM dengan membran & cartridge"}
POLA_OPSI = {1: "Opsi 1 · rata-rata per tahun", 2: "Opsi 2 · ganti serentak per N tahun (umur tiap membran)"}


def _deret(h, kunci, umur):
    return [h.baris[kunci][t] for t in range(1, umur + 1)]


def _rm_pola(prefix: str) -> None:
    """Pilihan R&M dan pola ganti membran Versi 2 (dipakai bersama halaman OPEX & Pendanaan)."""
    d = ss.data()
    h = ss.hasil()
    a, b = st.columns(2)
    with a, ui.kartu(f"{prefix}-rm"):
        ui.judul_kartu("Pilihan repair & maintenance (R&M) · Versi 2",
                       ket=f"Basis persen dari CAPEX {n(h.p2.capex_rp / 1e6)} Rp juta. Pilihan menentukan di mana biaya ganti membran dicatat.")
        ss.pilih("Pilihan R&M (Panduan P241)", ("pil2", "pilihan_rm"), RM_OPSI, horizontal=False, kunci="rm")
        ss.angka("R&M manual (pilihan 1)", ("pil2", "rm_manual"), persen=True, satuan="% CAPEX", minimum=0.0, kunci="rm-manual")
        p = h.bom.param
        st.dataframe(pd.DataFrame([{"Pilihan": 1, "R&M % CAPEX": pct(h.v2_input.rm_pct if d["pil2"]["pilihan_rm"] == 1 else None, 3)},
                                   {"Pilihan": 2, "R&M % CAPEX": pct(p.rm_pct_bom, 3)}, {"Pilihan": 3, "R&M % CAPEX": pct(p.rm_pct_bom_mem, 3)}]),
                     hide_index=True, width="stretch")
    with b, ui.kartu(f"{prefix}-pola"):
        ui.judul_kartu("Pola penggantian membran · Versi 2", kanan="mengubah R&M, EBITDA, EAT, arus kas")
        ss.pilih("Pola (Panduan U246)", ("pil2", "pola_membran"), POLA_OPSI, horizontal=False, kunci="pola")
        c = st.columns(3)
        for i, nm in enumerate(("NF", "SWRO", "LSRRO/OARO")):
            with c[i]:
                ss.angka(f"Umur {nm}", ("pil2", "umur_membran", i), bulat=True, satuan="th", minimum=1, maksimum=30, kunci=f"umur-{i}")
        st.caption(f"Biaya 1 set: NF {n(p.set_membran[0])} · SWRO {n(p.set_membran[1])} · LSRRO/OARO {n(p.set_membran[2])} Rp juta. "
                   f"Rata-rata ganti membran {n(p.rm_mem_rp / 1e6)} Rp juta/th, cartridge {n(p.rm_cart_rp / 1e6)} Rp juta/th.")


# ================================================================ 5. OPEX
def _struktur_opex(versi: int, L, inp, d: dict) -> None:
    """Rekap komponen pembentuk total biaya operasi (Th2) + komposisi biaya produksi dan biaya per ton."""
    b = L.baris
    t = 2
    total = b["hpp"][t] + b["pemasaran"][t] + b["admin"][t]
    rm_label = "R&M" + (" + ganti membran" if versi == 2 else "")
    komp = [("Bahan baku & utilitas", b["bahan_baku"][t], WARNA[0]), ("Handling", b["handling"][t], "#5B6B76"),
            ("Gaji", b["gaji"][t], WARNA[1]), ("Overhead", b["overhead"][t], "#7DBAC6"), (rm_label, b["rm"][t], "#E8892B"),
            ("Asuransi", b["asuransi"][t], "#8A5200")]
    dpers = b["hpp"][t] - b["biaya_produksi"][t]
    a, c = st.columns([1.25, 1])
    with a, ui.kartu("opex-struktur"):
        _jk("HASIL", "Struktur biaya operasi", kanan=f"{ss.VERSI[versi]} · Th2")
        baris = [[k, n(v), v / total if total else 0] for k, v, _ in komp]
        warna = [w for _, _, w in komp]
        baris.append(["Biaya produksi", n(b["biaya_produksi"][t]), b["biaya_produksi"][t] / total if total else 0])
        warna.append("#14212B")
        if abs(dpers) > 1e-9:
            baris.append([("Koreksi persediaan produk", "HPP − biaya produksi"), n(dpers), dpers / total if total else 0])
            warna.append("#A7B3BA")
        baris += [[("Pemasaran", f"{pct(d['biaya_lain']['pemasaran_pct'], 0)} dari penjualan garam"), n(b["pemasaran"][t]),
                   b["pemasaran"][t] / total if total else 0],
                  ["Administrasi", n(b["admin"][t]), b["admin"][t] / total if total else 0],
                  [("Total biaya operasi", "memakai HPP"), n(total), 1.0]]
        warna += ["#7DBAC6", "#B6DAE1", "#14212B"]
        idx_prod = len(komp)
        fk.tabel(["Komponen", "Rp juta/th", "Porsi biaya operasi"], baris, angka={1}, total={idx_prod, len(baris) - 1}, porsi=2,
                 warna_porsi=warna)
        st.caption("Total biaya operasi = HPP (biaya produksi dikoreksi selisih persediaan) + pemasaran + administrasi; "
                   "selisih pendapatan dengan total ini = EBITDA.")
    with c, ui.kartu("opex-produksi"):
        bp = b["biaya_produksi"][t]
        prod = b["produksi_salt"][t] or 1
        _jk("", "Biaya produksi", kanan=f"{n(bp)} Rp juta/th")
        isi = [(k, v, w) for k, v, w in komp if v > 0]
        k1, k2 = st.columns([1, 1.3], vertical_alignment="center")
        with k1:
            fig = go.Figure(go.Pie(labels=[k for k, _, _ in isi], values=[v for _, v, _ in isi], hole=0.66, sort=False,
                                   marker_colors=[w for _, _, w in isi], textinfo="none"))
            fig.update_layout(showlegend=False, margin={"l": 0, "r": 0, "t": 0, "b": 0},
                              annotations=[{"text": f"<b>{n(bp / prod, 2)}</b><br>jt/ton", "showarrow": False}])
            st.plotly_chart(ui.grafik(fig, 190, legenda_atas=False), width="stretch")
        with k2:
            fk.legenda([(w, k, "", pct(v / bp if bp else 0)) for k, v, w in isi])
        harga = b["harga_salt"][t]
        st.caption(f"Biaya operasi per ton garam (turunan: total biaya operasi ÷ {n(prod)} t) dibanding harga garam "
                   f"Rp {n(harga, 2)} juta/t.")
        fk.batang([("Biaya/ton", total / prod, n(total / prod, 2), "#E8892B"), ("Harga garam", harga, n(harga, 2), WARNA[0])])

def opex(versi: int) -> None:
    ss.kepala(5, "OPEX", "Biaya operasi tahunan. Versi 1 memakai angka referensi; Versi 2 memakai BOM utilitas dan bahan kimia "
                         "hasil simulasi WaterTAP.", versi)
    d = ss.data()
    h = ss.hasil()
    L, inp = h.versi(versi), h.masukan(versi)
    b = L.baris
    umur = d["umum"]["umur"]
    prod2 = b["produksi_salt"][2] or 1
    ui.baris_kpi([
        ui.kpi("Biaya produksi Th2", n(b["biaya_produksi"][2]), "Rp juta/th", f"{n(b['biaya_produksi'][2] / prod2, 2)} jt/ton"),
        ui.kpi("Bahan baku & utilitas Th2", n(b["bahan_baku"][2]), "Rp juta/th", pct(b["bahan_baku"][2] / b["pendapatan"][2]) + " pendapatan"),
        ui.kpi("R&M Th2", n(b["rm"][2]), "Rp juta/th", pct(inp.rm_pct, 2) + " CAPEX"),
        ui.kpi("EBITDA Th2", n(b["ebitda"][2]), "Rp juta", "margin " + pct(b["ebitda"][2] / b["pendapatan"][2])),
    ])
    _tag("HASIL", "Alur perhitungan: dari produksi ke EBITDA dan arus kas", f"{ss.VERSI[versi]} · Th2 · Rp juta")
    with ui.kartu("opex-air"):
        nama = ["Pendapatan", "Bahan baku & utilitas", "Handling", "Gaji", "Overhead", "R&M", "Asuransi", "Δ persediaan produk",
                "Pemasaran", "Administrasi", "EBITDA"]
        dpers = b["hpp"][2] - b["biaya_produksi"][2]
        nilai = [b["pendapatan"][2], -b["bahan_baku"][2], -b["handling"][2], -b["gaji"][2], -b["overhead"][2], -b["rm"][2],
                 -b["asuransi"][2], -dpers, -b["pemasaran"][2], -b["admin"][2], b["ebitda"][2]]
        fig = go.Figure(go.Waterfall(x=nama, y=[v / 1e3 for v in nilai], measure=["absolute"] + ["relative"] * 9 + ["total"],
                                     connector={"line": {"color": "#c9d3d8"}}, decreasing={"marker": {"color": "#E8892B"}},
                                     increasing={"marker": {"color": WARNA[0]}}, totals={"marker": {"color": WARNA[4]}}))
        ui.judul_kartu("Dari pendapatan ke EBITDA", kanan=f"pendapatan Th2 = {n(b['pendapatan'][2])} Rp juta", ket="Rp miliar")
        st.plotly_chart(ui.grafik(fig, 360, legenda_atas=False), width="stretch")
        st.dataframe(pd.DataFrame([{"Komponen": k, "Rp juta (Th2)": n(abs(v)), "Porsi pendapatan": pct(abs(v) / b["pendapatan"][2])}
                                   for k, v in zip(nama[1:-1], nilai[1:-1])]), hide_index=True, width="stretch")
    _struktur_opex(versi, L, inp, d)
    _tag("INPUT", "Bahan baku & utilitas", "Konsumsi per ton × produksi = kebutuhan; × harga × eskalasi = biaya. Ubah kolom biru.")
    with ui.kartu("opex-bahan"):
        if versi == 1:
            df = pd.DataFrame([{"Bahan": x["nama"], "Satuan": x["satuan"], "Konsumsi per ton": x["konsumsi"],
                                "Harga (Rp juta/satuan)": x["harga"], "Eskalasi %/th": x["eskalasi"] * 100, "Eskalasi s/d th": x["eskalasi_sd"],
                                "Biaya Th1 (Rp juta)": n(b[f"biaya_bahan_{i}"][1])} for i, x in enumerate(d["bahan"])])
            baru = st.data_editor(df, hide_index=True, width="stretch", key="fs-bahan-v1",
                                  disabled=["Bahan", "Satuan", "Biaya Th1 (Rp juta)"],
                                  column_config={"Konsumsi per ton": st.column_config.NumberColumn(format="%.4f"),
                                                 "Harga (Rp juta/satuan)": st.column_config.NumberColumn(format="%.6f"),
                                                 "Eskalasi %/th": st.column_config.NumberColumn(format="%.2f")})
            ubah = False
            for x, (_, r) in zip(d["bahan"], baru.iterrows()):
                for k, kol, f in (("konsumsi", "Konsumsi per ton", 1), ("harga", "Harga (Rp juta/satuan)", 1), ("eskalasi", "Eskalasi %/th", 100)):
                    v = float(r[kol]) / f
                    if abs(v - x[k]) > 1e-15 and not (k == "konsumsi" and x.get("rumus_konsumsi")) and not (k == "harga" and x.get("rumus_harga")):
                        x[k], ubah = v, True
            if ubah:
                st.rerun()
            st.caption("Listrik (konsumsi) dan CNG (harga) di Excel adalah rumus dari energi langkah 4 — tidak diubah di sini.")
        else:
            st.dataframe(pd.DataFrame([{"Bahan": x.nama, "Satuan": x.satuan, "Konsumsi per ton": n(x.konsumsi, 4),
                                        "Harga (Rp juta/satuan)": n(x.harga, 6), "Biaya Th1 (Rp juta)": n(b[f"biaya_bahan_{i}"][1])}
                                       for i, x in enumerate(inp.bahan)]), hide_index=True, width="stretch")
            st.caption("Versi 2: konsumsi & harga dari Detail BOM OPEX (simulasi WaterTAP). Baris terakhir = bahan kimia lain & consumable membran.")
    if versi == 2:
        bom = h.bom
        with ui.kartu("opex-kimia"):
            ui.judul_kartu("Rincian “Bahan kimia lain & consumable membran”", kanan=f"{len(bom.kimia)} titik dosis",
                           ket="Dosis desain manual membran / model WaterTAP, harga katalog BOM.")
            st.dataframe(pd.DataFrame([{"Titik dosis": k["titik"], "Zat": k["zat"], "Fungsi": k["fungsi"], "kg/jam per train": n(k["kg_jam"], 3),
                                        "t/tahun": n(k["t_thn"], 1), "Harga Rp/kg": n(k["harga_kg"]), "Biaya/th (Rp juta)": n(k["biaya"] / 1e6, 1),
                                        "Grup Panduan": k["grup"]} for k in bom.kimia]), hide_index=True, width="stretch")
        _rm_pola("opex")
        with ui.kartu("opex-bomopex"):
            o = bom.opex
            ui.judul_kartu("BOM OPEX dari simulasi", kanan=f"listrik {n(o['tarif'])} Rp/kWh")
            st.dataframe(pd.DataFrame([{"Item": k, "Jumlah per tahun": n(v)} for k, v in (
                ("Air laut (m³)", o["u_air"]), ("Uap / steam (t)", o["u_uap"]), ("Listrik (kWh)", o["u_lis"]), ("Air make-up (m³)", o["u_mk"]),
                ("Packing bag (pcs)", o["u_pack"]), ("Personel operasi (orang, dasar air domestik)", o["orang"]))]),
                hide_index=True, width="stretch")
        with ui.kartu("opex-tarif"):
            ui.judul_kartu("Uji tarif listrik", kanan="pratinjau", ket="Dampak tarif listrik ke biaya listrik & EBITDA Th2 Versi 2 (tidak mengubah data).")
            tarif = st.select_slider("Tarif (Rp/kWh)", [1000, 1114, 1250, 1500, 1700, 2000], value=1500, key="fs-uji-tarif")
            dasar = inp.bahan[3].harga * 1e6
            biaya_lis = b["biaya_bahan_3"][2]
            baru_lis = biaya_lis * tarif / dasar if dasar else 0
            st.html(ui.badge(f"Biaya listrik Th2 {n(baru_lis)} Rp juta", "netral") + " " +
                    ui.badge(f"EBITDA Th2 {n(b['ebitda'][2] - (baru_lis - biaya_lis))} Rp juta", "ok"))
    else:
        with ui.kartu("opex-rm1"):
            ui.judul_kartu("Repair & maintenance · Versi 1")
            ss.angka("R&M", ("biaya_lain", "rm_pct"), persen=True, satuan="% CAPEX per tahun", minimum=0.0)
    with ui.kartu("opex-ebitda"):
        e = _deret(L, "ebitda", umur)
        ui.judul_kartu(f"EBITDA per tahun, Th1–{umur}", kanan=f"Σ {n(sum(e))} Rp juta", ket="Rp miliar per tahun")
        fig = go.Figure(go.Bar(x=[f"Th {t}" for t in range(1, umur + 1)], y=[x / 1e3 for x in e], marker_color=WARNA[0]))
        st.plotly_chart(ui.grafik(fig, 300), width="stretch")
    _tag("INPUT", "Tenaga kerja & gaji", "Biaya per tahun = orang × gaji per bulan × kali gaji. Kolom 'dihitung' = masuk jumlah TK (pembagi gaji rata-rata).")
    with ui.kartu("opex-tk"):
        org = d["biaya_lain"]["organisasi"]
        df = pd.DataFrame([{"Jabatan": o["jabatan"], "Status": o["status"], "Orang": o["orang"], "Gaji/bulan (Rp)": o["gaji"],
                            "Kali gaji/th": o["kali"], "Dihitung (1/0)": o["dihitung"],
                            "Biaya/th (Rp juta)": n(o["orang"] * o["gaji"] * o["kali"] / 1e6)} for o in org])
        baru = st.data_editor(df, hide_index=True, width="stretch", key="fs-org", disabled=["Jabatan", "Status", "Biaya/th (Rp juta)"],
                              column_config={"Gaji/bulan (Rp)": st.column_config.NumberColumn(format="%.0f")})
        ubah = False
        for o, (_, r) in zip(org, baru.iterrows()):
            for k, kol in (("orang", "Orang"), ("gaji", "Gaji/bulan (Rp)"), ("kali", "Kali gaji/th"), ("dihitung", "Dihitung (1/0)")):
                v = int(r[kol]) if k == "dihitung" else float(r[kol])
                if v != o[k]:
                    o[k], ubah = v, True
        if ubah:
            st.rerun()
        c = st.columns(2)
        with c[0]:
            ss.angka("Eskalasi gaji", ("biaya_lain", "eskalasi_gaji"), persen=True, satuan="% per tahun")
        with c[1]:
            ss.angka("Overhead tenaga kerja", ("biaya_lain", "overhead_tk"), persen=True, satuan="% gaji")
        st.caption(f"Jumlah TK dipakai {ss.n(inp.jumlah_tk)} orang × gaji rata-rata {n(inp.gaji_per_orang, 2)} Rp juta/th"
                   + (" (Versi 2: diskalakan kapasitas^0,25)." if versi == 2 else "."))


# ================================================================ 6. MODAL KERJA & PENDANAAN
def _depresiasi(versi: int, h, L, inp) -> None:
    """Depresiasi aset fisik (CAPEX) dan amortisasi aset non-fisik (pra-proyek & IDC), garis lurus tanpa nilai sisa."""
    d = ss.data()
    b = L.baris
    umur = d["umum"]["umur"]
    r = fh.rincian_pra(d, versi, inp.bahan, h.p2.kapasitas_salt)
    with ui.kartu("dana-depr"):
        _jk("INPUT", "Depresiasi & amortisasi", kanan=f"{ss.VERSI[versi]} · Panduan E246–E247",
            ket="Kertas kerja memakai satu umur untuk semua aset fisik dan satu umur untuk aset non-fisik (garis lurus, tanpa nilai "
                "sisa). Depresiasi = nilai aset fisik ÷ umur; amortisasi = nilai non-fisik ÷ umur.")
        k = st.columns(2)
        with k[0]:
            ud = ss.angka("Umur depresiasi aset fisik", ("pajak_wacc", "umur_depresiasi"), bulat=True, satuan="tahun", minimum=1, maksimum=50)
        with k[1]:
            ua = ss.angka("Umur amortisasi non-fisik", ("pajak_wacc", "umur_amortisasi"), bulat=True, satuan="tahun", minimum=1, maksimum=50)
        a, c = st.columns(2)
        with a:
            ui.label_bagian("Depresiasi aset fisik (CAPEX)")
            fk.tabel(["Kelompok aset", "Nilai (Rp juta)", "Masa manfaat (th)", "Depresiasi/th"],
                     [[f"CAPEX pabrik · {'referensi' if versi == 1 else 'BOM WaterTAP'}", n(inp.capex), str(ud), n(b["depresiasi"][1])],
                      ["Total depresiasi", n(inp.capex), "", n(b["depresiasi"][1])]], angka={1, 2, 3}, total={1})
        with c:
            ui.label_bagian("Amortisasi aset non-fisik (pra-proyek & IDC)")
            nf = [("Jasa konsultan & perizinan", r["total_konsultan"]), ("Bahan baku start-up", r["total_startup"]),
                  ("Tim OCC + dinas", r["occ"]), ("IDC (bunga masa konstruksi)", d["investasi"]["idc"])]
            fk.tabel(["Komponen", "Nilai (Rp juta)", "Masa manfaat (th)", "Amortisasi/th"],
                     [[k_, n(v), str(ua), n(v / ua if ua else 0)] for k_, v in nf]
                     + [["Total amortisasi", n(sum(v for _, v in nf)), "", n(b["amortisasi"][1])]], angka={1, 2, 3}, total={len(nf)})
        ui.label_bagian("Beban depresiasi + amortisasi per tahun operasi · Rp miliar")
        fig = go.Figure()
        th = [f"Th{t}" for t in range(1, umur + 1)]
        fig.add_bar(x=th, y=[b["depresiasi"][t] / 1e3 for t in range(1, umur + 1)], name="Depresiasi", marker_color=WARNA[0])
        fig.add_bar(x=th, y=[b["amortisasi"][t] / 1e3 for t in range(1, umur + 1)], name="Amortisasi", marker_color="#E8892B")
        fig.update_layout(barmode="stack", bargap=0.08)
        st.plotly_chart(ui.grafik(fig, 260), width="stretch")


def pendanaan(versi: int, pola: int | None = None) -> None:
    d = ss.data()
    if pola is not None and d["pil2"]["pola_membran"] != pola:      # halaman "membran rata-rata" / "per N tahun" = pilihan pola
        d["pil2"]["pola_membran"] = pola
        st.session_state.pop(ss.AWAL + "pola", None)
    ss.kepala(6, "Modal kerja & Pendanaan", "Struktur pembiayaan (KI, KMK, ekuitas), beban bunga, EBITDA → EBIT → EAT → arus kas, "
                                            "dan biaya modal (WACC).", versi)
    if pola is not None:
        st.caption(f"Halaman ini memakai {POLA_OPSI[pola].lower()} untuk Versi 2.")
    h = ss.hasil()
    L, inp = h.versi(versi), h.masukan(versi)
    b = L.baris
    umur = d["umum"]["umur"]
    eq = L.investasi - L.kredit_ki
    ui.baris_kpi([
        ui.kpi("Total investasi Th0", n(L.investasi), "Rp juta"),
        ui.kpi("Kredit investasi (KI)", n(L.kredit_ki), "Rp juta", pct(inp.porsi_ki, 0) + " porsi"),
        ui.kpi("Ekuitas", n(eq), "Rp juta"),
        ui.kpi("Pencairan KMK Th1", n(b["pencairan_kmk"][1]), "Rp juta", pct(inp.porsi_kmk, 0) + " modal kerja"),
        ui.kpi("WACC", pct(inp.wacc, 2), "", "IRR " + pct(L.irr, 2), "ok" if (L.irr or 0) > inp.wacc else "bad"),
    ])
    _tag("HASIL", "Alur perhitungan: dari CAPEX dan OPEX ke arus kas", f"{ss.VERSI[versi]} · Th2 · Rp juta")
    with ui.kartu("dana-alur"):
        _alur([("EBITDA", n(b["ebitda"][2]), "Rp juta", "dari OPEX"), ("Depresiasi + amortisasi", n(b["depresiasi"][2] + b["amortisasi"][2]), "Rp juta", "dari CAPEX"),
               ("EBIT", n(b["ebit"][2]), "Rp juta", "laba rugi"), ("Bunga KI + KMK", n(b["bunga"][2]), "Rp juta", "pendanaan"),
               ("EBT", n(b["ebt"][2]), "Rp juta", "pajak"), ("Pajak", n(b["pajak"][2]), "Rp juta", "laba rugi"),
               ("EAT (laba bersih)", n(b["eat"][2]), "Rp juta", "payback model"), ("Kenaikan modal kerja", n(b["kenaikan_modal_kerja"][2]), "Rp juta", "arus kas"),
               ("Arus kas bersih (FCF)", n(b["arus_kas"][2]), "Rp juta", "NPV · IRR")])
    if versi == 2:
        _rm_pola("dana")
    _depresiasi(versi, h, L, inp)
    _tag("INPUT", "Pajak, pinjaman, WACC & modal kerja", "Berlaku untuk Versi 1 dan Versi 2.")
    a, c = st.columns(2)
    with a, ui.kartu("dana-pajak"):
        ui.judul_kartu("Pajak penghasilan")
        ss.angka("Tarif pajak", ("pajak_wacc", "pajak"), persen=True, satuan="%", minimum=0.0, maksimum=100.0)
        st.caption(f"Pajak = tarif × EBT (bila positif). Th2: {n(b['pajak'][2])} Rp juta.")
    with c, ui.kartu("dana-pinjam"):
        ui.judul_kartu("Pinjaman")
        k = st.columns(3)
        with k[0]:
            ss.angka("Porsi KI", ("investasi", "porsi_ki"), persen=True, satuan="%", minimum=0.0, maksimum=100.0)
            ss.angka("Porsi KMK", ("investasi", "porsi_kmk"), persen=True, satuan="%", minimum=0.0, maksimum=100.0)
        with k[1]:
            ss.angka("Bunga KI", ("investasi", "bunga_ki"), persen=True, satuan="%", minimum=0.0)
            ss.angka("Bunga KMK", ("investasi", "bunga_kmk"), persen=True, satuan="%", minimum=0.0)
        with k[2]:
            ss.angka("Tenor KI", ("investasi", "tenor_ki"), bulat=True, satuan="tahun", minimum=1, maksimum=25)
            ss.angka("Tenor KMK", ("investasi", "tenor_kmk"), bulat=True, satuan="tahun", minimum=1, maksimum=25)
    a, c = st.columns(2)
    with a, ui.kartu("dana-wacc"):
        ui.judul_kartu("Biaya modal (WACC)", kanan=("IRR di atas WACC · layak" if (L.irr or 0) > inp.wacc else "IRR di bawah WACC"))
        m = ss.pilih("Metode", ("umum", "metode_wacc"), {1: "Tulis langsung", 2: "Hitung CAPM"})
        if m == 1:
            ss.angka("WACC", ("pajak_wacc", "wacc_ketik"), persen=True, satuan="%", minimum=0.0)
        else:
            k = st.columns(3)
            with k[0]:
                ss.angka("Risk-free (rf)", ("pajak_wacc", "rf"), persen=True, satuan="%")
                ss.angka("Beta", ("pajak_wacc", "beta"), satuan="×")
            with k[1]:
                ss.angka("Market risk premium", ("pajak_wacc", "mrp"), persen=True, satuan="%")
                ss.angka("Biaya utang (Kd)", ("pajak_wacc", "kd"), persen=True, satuan="%")
            with k[2]:
                ss.angka("Porsi utang (D/V)", ("pajak_wacc", "porsi_utang"), persen=True, satuan="%")
        st.caption(f"WACC dipakai {pct(inp.wacc, 2)}.")
    with c, ui.kartu("dana-mk"):
        ui.judul_kartu("Modal kerja")
        k = st.columns(2)
        with k[0]:
            ss.angka("Kas minimum", ("produksi", "hari_kas_minimum"), satuan="hari", minimum=0.0)
            ss.angka("Persediaan produk", ("produksi", "hari_persediaan_produk"), satuan="hari", minimum=0.0, kunci="pers-produk-6")
        with k[1]:
            ss.angka("Piutang garam", ("produksi", "hari_piutang_salt"), satuan="hari", minimum=0.0, kunci="piutang-6")
            ss.angka("Piutang air", ("produksi", "hari_piutang_air"), satuan="hari", minimum=0.0, kunci="piutang-air-6")
    a, c = st.columns(2)
    with a, ui.kartu("dana-sumber"):
        ui.judul_kartu("Sumber dana Th0", kanan=ss.VERSI[versi])
        fig = go.Figure(go.Pie(labels=["Kredit investasi", "Ekuitas"], values=[L.kredit_ki, eq], hole=0.6, sort=False))
        st.plotly_chart(ui.grafik(fig, 280), width="stretch")
    with c, ui.kartu("dana-ki"):
        ui.judul_kartu("Saldo KI & bunga", kanan="Rp miliar")
        th = [f"Th {t}" for t in range(0, inp.tenor_ki + 2)]
        fig = go.Figure()
        fig.add_bar(x=th, y=[b["saldo_akhir_ki"][t] / 1e3 for t in range(len(th))], name="Saldo KI akhir tahun", marker_color=WARNA[1])
        fig.add_scatter(x=th, y=[b["bunga"][t] / 1e3 for t in range(len(th))], name="Bunga KI + KMK", mode="lines+markers",
                        line={"color": "#E8892B"})
        st.plotly_chart(ui.grafik(fig, 280), width="stretch")
    _tag("HASIL", f"EBITDA, EBIT, EAT & arus kas (umur proyek {umur} tahun)", f"{ss.VERSI[versi]} · Th0–{umur} · Rp juta")
    with ui.kartu("dana-tabel"):
        baris = [("Pendapatan", "pendapatan"), ("Biaya operasi", "biaya_operasi"), ("EBITDA", "ebitda"), ("Depresiasi", "depresiasi"),
                 ("Amortisasi", "amortisasi"), ("EBIT", "ebit"), ("Bunga", "bunga"), ("EBT", "ebt"), ("Pajak", "pajak"), ("EAT", "eat"),
                 ("Kenaikan modal kerja", "kenaikan_modal_kerja"), ("Arus kas bersih", "arus_kas"), ("Kumulatif", "kumulatif")]
        tab = {"Uraian": [x for x, _ in baris]}
        for t in range(0, umur + 1):
            tab[f"Th {t}"] = [n(b[k][t]) for _, k in baris]
        st.dataframe(pd.DataFrame(tab), hide_index=True, width="stretch")
    with ui.kartu("dana-dscr"):
        ds = fh.dscr(L, max(inp.tenor_ki, inp.tenor_kmk))
        ui.judul_kartu("DSCR selama tenor", kanan="indikator turunan / usulan",
                       ket="Arus kas bersih ÷ (angsuran KI + angsuran KMK + bunga). Di bawah 1,0 = arus kas belum menutup kewajiban.")
        fig = go.Figure(go.Bar(x=[f"Th {t}" for t in range(1, len(ds) + 1)], y=ds,
                               marker_color=[WARNA[0] if (x or 0) >= 1 else "#D2553F" for x in ds]))
        fig.add_hline(y=1.0, line_dash="dot", line_color=WARNA[4])
        st.plotly_chart(ui.grafik(fig, 260, legenda_atas=False), width="stretch")


# ================================================================ 7. FS & SENSITIVITAS
def fs(versi: int) -> None:
    d = ss.data()
    h = ss.hasil()
    inp = h.masukan(versi)
    ss.kepala(7, "FS & Sensitivitas", f"Kesimpulan kelayakan finansial pada kapasitas {n(inp.kapasitas_salt)} t/th, {d['umum']['umur']} "
                                      f"tahun operasi, WACC {pct(inp.wacc, 2)}. Versi 1 (referensi) dan Versi 2 (BOM WaterTAP) dibandingkan.",
              versi)
    sim = ss.sumber_sim(d)[0]
    L = h.versi(versi)
    layak = L.npv > 0 and (L.irr or 0) > inp.wacc
    ui.spanduk("ok" if layak else "bad", "LAYAK" if layak else "BELUM LAYAK",
               f"{ss.VERSI[versi]}: NPV {n(L.npv)} Rp juta · IRR {pct(L.irr, 2)}",
               f"Payback {thn(L.payback)} · PI {n(L.pi, 2)} · BCR {n(L.bcr, 2)}")
    with ui.kartu("fs-ind"):
        ui.judul_kartu("Indikator kelayakan", kanan="Versi 1 vs Versi 2")
        fmt = {"npv": lambda x: n(x), "irr": lambda x: pct(x, 2), "pi": lambda x: n(x, 3), "bcr": lambda x: n(x, 3)}
        rows = []
        for k, nama, sat, krit in fh.INDIKATOR:
            f = fmt.get(k, thn)
            rows.append({"Indikator": nama, "Kriteria": krit, ss.VERSI[1]: f(getattr(h.v1, k)), ss.VERSI[2]: f(getattr(h.v2, k))})
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    a, c = st.columns(2)
    umur = d["umum"]["umur"]
    with a, ui.kartu("fs-kum"):
        ui.judul_kartu("Arus kas kumulatif", kanan=ss.VERSI[versi], ket="Rp miliar")
        th = list(range(0, umur + 1))
        fig = go.Figure()
        fig.add_scatter(x=th, y=[L.baris["kumulatif"][t] / 1e3 for t in th], name="FCF kumulatif", line={"color": WARNA[0], "width": 2})
        fig.add_scatter(x=th, y=[L.baris["kumulatif_pv"][t] / 1e3 for t in th], name="Nilai kini kumulatif (PV)",
                        line={"color": "#E8892B", "width": 2})
        fig.add_hline(y=0, line_color=WARNA[4])
        st.plotly_chart(ui.grafik(fig, 320), width="stretch")
    with c, ui.kartu("fs-tornado"):
        tor = fh.tornado(d, versi, 0.10, sim)
        ui.judul_kartu("Tornado · NPV ±10 %", kanan=ss.VERSI[versi], ket=f"NPV dasar {n(L.npv / 1e3)} Rp miliar · dihitung ulang dengan mesin FS")
        fig = go.Figure()
        fig.add_bar(y=[t[0] for t in tor], x=[(t[1] - L.npv) / 1e3 for t in tor], base=L.npv / 1e3, orientation="h", name="−10 %",
                    marker_color="#E8892B")
        fig.add_bar(y=[t[0] for t in tor], x=[(t[2] - L.npv) / 1e3 for t in tor], base=L.npv / 1e3, orientation="h", name="+10 %",
                    marker_color=WARNA[0])
        fig.update_layout(barmode="overlay", yaxis={"autorange": "reversed"})
        st.plotly_chart(ui.grafik(fig, 320), width="stretch")
    with ui.kartu("fs-impas"):
        f = fh.titik_impas_harga(d, versi, sim)
        basis = d["produksi"]["harga_salt"] * 1000 * d["umum"]["f_harga_salt"]
        ui.judul_kartu("Titik impas (NPV = 0)")
        if f is None:
            st.write("Tidak ada harga garam yang membuat NPV = 0 pada rentang 0–3 × harga basis.")
        else:
            st.html(ui.badge(f"Harga garam impas ≈ Rp {n(f * d['produksi']['harga_salt'] * 1000)}/kg", "ok") +
                    f' <span class="ui-ket">{"+" if f >= d["umum"]["f_harga_salt"] else ""}'
                    f'{n((f / d["umum"]["f_harga_salt"] - 1) * 100, 1)} % dari harga basis {n(basis, 1)} Rp/kg</span>')
    _tag("INPUT", f"Sensitivitas dua arah · {ss.VERSI[versi]}", "Variasi ±10/20/30 % terhadap nilai dasar; setiap sel dihitung ulang mesin FS.")
    with ui.kartu("fs-dua"):
        nama = dict(fh.FAKTOR_SENS)
        k = st.columns(3)
        with k[0]:
            fx = st.selectbox("Parameter horizontal", list(nama), index=0, format_func=nama.get, key="fs-dua-x")
        with k[1]:
            fy = st.selectbox("Parameter vertikal", list(nama), index=5, format_func=nama.get, key="fs-dua-y")
        with k[2]:
            ukur = st.radio("Ukuran", ["irr", "npv"], format_func={"irr": "IRR", "npv": "NPV"}.get, horizontal=True, key="fs-dua-u")
        lv = (-0.3, -0.2, -0.1, 0.0, 0.1, 0.2, 0.3)
        tab = fh.dua_arah(d, versi, fx, fy, lv, ukur, sim)
        lab = [f"{x:+.0%}" for x in lv]
        z = [[(v or 0) * (100 if ukur == "irr" else 1e-3) for v in r] for r in tab]
        teks = [[pct(v, 1) if ukur == "irr" else n((v or 0) / 1e3) for v in r] for r in tab]
        fig = go.Figure(go.Heatmap(z=z, x=lab, y=lab, text=teks, texttemplate="%{text}", colorscale="RdYlGn",
                                   zmid=inp.wacc * 100 if ukur == "irr" else 0, showscale=False))
        fig.update_layout(xaxis_title=nama[fx], yaxis_title=nama[fy])
        st.plotly_chart(ui.grafik(fig, 420, legenda_atas=False), width="stretch")
    a, c = st.columns(2)
    with a, ui.kartu("fs-wacc"):
        ui.judul_kartu("Sensitivitas WACC", ket="NPV pada WACC lain (arus kas tetap)")
        w = st.slider("WACC (%)", 4.0, 16.0, float(round(inp.wacc * 100, 2)), 0.25, key="fs-wacc-uji")
        xs = [x / 4 for x in range(16, 65)]
        fig = go.Figure(go.Scatter(x=xs, y=[fh.npv_pada_wacc(L, x / 100) / 1e3 for x in xs], line={"color": WARNA[0]}))
        fig.add_vline(x=w, line_dash="dot")
        fig.add_hline(y=0, line_color=WARNA[4])
        st.plotly_chart(ui.grafik(fig, 260, legenda_atas=False), width="stretch")
        st.html(ui.badge(f"NPV pada WACC {n(w, 2)} % = {n(fh.npv_pada_wacc(L, w / 100))} Rp juta", "netral"))
    with c, ui.kartu("fs-faktor"):
        ui.judul_kartu("Faktor sensitivitas aktif", kanan="dari langkah 9 · Asumsi")
        st.dataframe(pd.DataFrame([{"Faktor": nm, "Nilai": n(d["umum"][k], 2)} for k, nm in fh.FAKTOR_SENS]), hide_index=True, width="stretch")
