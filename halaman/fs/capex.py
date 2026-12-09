"""Langkah 4 · CAPEX — bagian INPUT (investasi, rincian CAPEX V2, pra proyek, working capital, IDC, prediksi EPC) lalu
HASIL (ringkasan investasi format Excel, rincian EPC + PMC pabrik + sipil + gudang, detail teknologi BOM, working capital).

Versi 1: EPC manual Excel. Versi 2: pos engineering & procurement Mechanical, Instrument, Electrical, Piping dari BOM
teknologi hasil simulasi; pos lain dari tabel referensi Excel (1. ASUMSI V2 A2) yang diskalakan ke kapasitas FS."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import bom, bom_ui, fs_bom
from core import fs_ui as fu
from core import sesi_fs as sf
from core import ui
from core.tampilan import format_angka

fu.kepala(4, "CAPEX", "Investasi pembangunan: [EPC + PMC pabrik + sipil + gudang], pra proyek (start-up + konsultan), "
          "working capital, lahan, PPN, dan IDC. Bagian INPUT berisi isian yang dapat diubah; bagian HASIL dihitung "
          "otomatis.")
s = sf.keadaan()
versi = fu.bar_skenario()
fu.wajib_skenario()
t = sf.target()
kunci = sf.kunci_widget()
pakai_bom = versi == 2 and sf.v2_pakai_bom()
tv = t[f"v{versi}"]
v2 = t["v2"]
hb, kurs = None, 0.0
if pakai_bom:
    hb, _ = sf.hasil_bom(sf.skenario_aktif(), v2.volume_garam or 1.0)
    kurs = bom.Buku(bom_ui._parameter(), bom_ui._timpaan()).kurs


def rp(x_juta: float) -> str:
    return format_angka(x_juta * 1e6, 0)


fu.bagian("INPUT", f"Input CAPEX · Versi {versi}",
          "Versi 1: nilai EPC manual Excel. Versi 2: engineering & procurement Mechanical, Instrument, Electrical, Piping "
          "dari BOM teknologi" + (" (simulasi aktif)" if pakai_bom else " (belum ada simulasi → nilai Excel)")
          + "; pos lain dari tabel referensi Excel, diskalakan ke kapasitas FS.")

# ------------------------------------------------------------------ input 1: investasi pembangunan
with ui.kartu("capex-input"):
    ui.judul_kartu("1. Investasi pembangunan", "EPC + PMC pabrik + sipil + gudang · lahan · PPN")
    c = st.columns(4)
    if versi == 1:
        epc = c[0].number_input("EPC + PMC + sipil + gudang (Rp juta)", 0.0, value=float(t["v1"].epc), step=10_000.0,
                                format="%.0f", key=f"fs_epc_{kunci}", help="Excel INPUT: nilai EPC manual (Versi 1)")
        if epc != t["v1"].epc:
            def _epc(a, epc=epc):
                a.epc = epc
                if len(a.rincian_capex) == 1:  # V1 Excel: satu baris EPC manual
                    a.rincian_capex[0].nilai = epc
            sf.ubah(_epc, ("v1",))
    lahan = c[1].number_input("Lahan / storage (Rp juta)", 0.0, value=float(tv.lahan), step=1_000.0, format="%.0f",
                              key=f"fs_lahan_{kunci}", help="Berlaku V1 & V2. Excel: Storage = 0.")
    ppn = c[2].number_input("PPN atas investasi (Rp juta)", 0.0, value=float(tv.ppn), step=1_000.0, format="%.0f",
                            key=f"fs_ppn_{kunci}", help="Berlaku V1 & V2. Excel: PPN × 0.")
    if (lahan, ppn) != (tv.lahan, tv.ppn):
        sf.ubah(lambda a: (setattr(a, "lahan", lahan), setattr(a, "ppn", ppn)))

    if versi == 2 and v2.rincian_capex:
        ui.label_bagian("Tabel referensi CAPEX Versi 2 (Excel 1. ASUMSI V2 · A2)")
        c = st.columns(4)
        kref = c[0].number_input("Kapasitas referensi tabel (t/tahun)", 0.0, value=float(v2.capex_kap_ref), step=10_000.0,
                                 format="%.0f", key=f"fs_capref_{kunci}", help="Basis kolom Biaya referensi")
        eks = c[1].number_input("Eksponen skala", 0.0, 1.5, float(v2.capex_eksponen), 0.05, key=f"fs_capeks_{kunci}",
                                help="1 = rasio linier (Excel)")
        if (kref, eks) != (v2.capex_kap_ref, v2.capex_eksponen):
            def _skala(a, kref=kref, eks=eks):
                a.capex_kap_ref, a.capex_eksponen = kref, eks
                a.sesuaikan_capex()
            sf.ubah(_skala, ("v2",))
        c[2].metric("Faktor skala", f"{format_angka(t['v2'].faktor_capex, 3)} ×",
                    f"kapasitas FS {format_angka(t['v2'].kapasitas_garam_efektif, 0)} t/th", delta_color="off")
        if pakai_bom:
            inst = c[3].toggle("Instalasi T-C ikut BOM", value=v2.bom_ganti_instalasi, key=f"fs_inst_{kunci}",
                               help="Harga BOM = harga terpasang (sudah termasuk faktor instalasi). Matikan untuk tetap "
                                    "memakai Mechanical & Piping / Electrical & Instrument Installation dari Excel.")
            if inst != v2.bom_ganti_instalasi:
                sf.ubah(lambda a: setattr(a, "bom_ganti_instalasi", inst), ("v2",))

        def _df_ref():
            return pd.DataFrame([{
                "Kelompok": p.kelompok, "Uraian": p.nama, "Kode": fs_bom.kode_pos(p), "Biaya referensi (Rp)": p.referensi * 1e6,
                "Ikut skala": p.ikut_skala, "Remarks": p.catatan} for p in v2.rincian_capex])
        ed = fu.editor(f"fs_capex_ref_{kunci}", _df_ref, hide_index=True, width="stretch",
                       disabled=["Kelompok", "Uraian", "Kode", "Remarks"],
                       column_config={"Biaya referensi (Rp)": st.column_config.NumberColumn(format="localized", min_value=0.0)})
        baru = [(fu.angka(r["Biaya referensi (Rp)"]) / 1e6, bool(r["Ikut skala"])) for _, r in ed.iterrows()]
        if baru != [(p.referensi, p.ikut_skala) for p in v2.rincian_capex]:
            def _set(a, baru=baru):
                for p, (ref, sk) in zip(a.rincian_capex, baru):
                    p.referensi, p.ikut_skala = ref, sk
                    if not p.kode:
                        p.kode = fs_bom.kode_pos(p) or "-"
                a.sesuaikan_capex()
            sf.ubah(_set, ("v2",))
        st.caption("Biaya disesuaikan = biaya referensi × faktor skala (bila ikut skala). "
                   + ("Pos T-E/T-P (dan T-C bila toggle aktif) digantikan BOM — lihat tabel rincian di bagian HASIL."
                      if pakai_bom else "Jalankan simulasi agar pos Mechanical, Instrument, Electrical, Piping memakai BOM."))

# ------------------------------------------------------------------ input 2: pra proyek
with ui.kartu("capex-pra"):
    ui.judul_kartu("2. Pra proyek", "konsultan · start-up / commissioning" + (" · pra-operasi BOM" if pakai_bom else ""))
    c = st.columns(3)
    kons = next((p for p in tv.rincian_pra if p.kelompok == "Konsultan"), None)
    if kons is not None:
        nk = c[0].number_input("Biaya konsultan (Rp juta)", 0.0, value=float(kons.nilai), step=1_000.0, format="%.0f",
                               key=f"fs_kons_{kunci}", help="FS, AMDAL/UKL-UPL, perizinan, sertifikasi — berlaku V1 & V2")
        if nk != kons.nilai:
            def _kons(a, nilai=nk):
                for p in a.rincian_pra:
                    if p.kelompok == "Konsultan":
                        a.pra_proyek += nilai - p.nilai
                        p.nilai = nilai
            sf.ubah(_kons)
    if not pakai_bom:
        hari = c[1].number_input("Start-up: bahan & utilitas (hari)", 0.0, 365.0, float(tv.hari_startup), 1.0,
                                 key=f"fs_su_{kunci}",
                                 help="Biaya bahan baku & utilitas selama start-up pada kapasitas penuh"
                                      + (" (V2: + biaya variabel per ton Lampiran 1)" if versi == 2 else ""))
        if hari != tv.hari_startup:
            sf.ubah(lambda a: setattr(a, "hari_startup", hari), (f"v{versi}",))
    kom = [p for p in v2.rincian_pra if p.kelompok != "Konsultan"]
    if versi == 2 and not pakai_bom and kom:
        ui.label_bagian("Commissioning tahun pertama (Excel Lampiran A, sekali)")
        ed = fu.editor(f"fs_komisi_v2_{kunci}", lambda: pd.DataFrame([{"Uraian": p.nama, "Nilai (Rp juta)": p.nilai}
                                                                     for p in kom]),
                       hide_index=True, width="stretch", disabled=["Uraian"],
                       column_config={"Nilai (Rp juta)": st.column_config.NumberColumn(format="localized", min_value=0.0)})
        nilai = [fu.angka(x) for x in ed["Nilai (Rp juta)"]]
        if nilai != [p.nilai for p in kom]:
            def _kom(a, nilai=nilai):
                for p, v in zip([p for p in a.rincian_pra if p.kelompok != "Konsultan"], nilai):
                    p.nilai = v
                a.pra_proyek = sum(p.nilai for p in a.rincian_pra)
            sf.ubah(_kom, ("v2",))
    if pakai_bom and hb is not None:
        dfp = bom_ui._df_praoperasi(hb, kurs)
        ui.label_bagian(f"Biaya pra-operasi BOM — {fu.rp(hb.praoperasi_rp / 1e6)} (ubah durasi & persentase di "
                        "langkah 3 › tab BOM)")
        fu.tabel(dfp.groupby("Fase", sort=False, as_index=False)[["Total (Rp juta)", "Porsi (%)"]].sum(),
                 {"Total (Rp juta)": 0})
        st.dataframe(dfp, hide_index=True, width="stretch", height=min(36 * len(dfp) + 40, 460),
                     column_config={"Tautan": st.column_config.LinkColumn(display_text="buka"),
                                    "Jumlah": st.column_config.NumberColumn(format="localized"),
                                    "Harga satuan (Rp)": st.column_config.NumberColumn(format="localized"),
                                    "Total (Rp juta)": st.column_config.NumberColumn(format="localized"),
                                    "Porsi (%)": st.column_config.NumberColumn(format="%.1f")})

# ------------------------------------------------------------------ input 3: working capital
with ui.kartu("capex-wc"):
    ui.judul_kartu("3. Working capital", "rumus Excel 1. ASUMSI B33",
                   "Working capital = total modal kerja tahun 1 (kas minimum, uang muka, persediaan, piutang, persediaan "
                   "produk − hutang dagang) + bahan baku & utilitas N hari − losses material. Hari modal kerja diisi di "
                   "langkah 6 · Modal kerja & Pendanaan.")
    c = st.columns(3)
    whari = c[0].number_input("Bahan baku & utilitas (hari)", 0.0, 365.0, float(tv.wc_hari_bahan), 1.0,
                              key=f"fs_wchari_{kunci}")
    wloss = c[1].number_input("Losses material (%)", 0.0, 100.0, float(tv.wc_losses) * 100, 5.0, key=f"fs_wcloss_{kunci}")
    if (whari, wloss / 100) != (tv.wc_hari_bahan, tv.wc_losses):
        sf.ubah(lambda a: (setattr(a, "wc_hari_bahan", whari), setattr(a, "wc_losses", wloss / 100)))

# ------------------------------------------------------------------ input 4: IDC
with ui.kartu("capex-idc"):
    ui.judul_kartu("4. IDC (interest during construction)", "aktif" if t["v1"].aktif_idc else "non aktif · 0")
    c = st.columns([1, 2])
    idc = c[0].toggle("Hitung IDC", value=t["v1"].aktif_idc, key=f"fs_idc_{kunci}",
                      help="Bunga selama konstruksi atas penarikan kredit triwulanan (dikapitalisasi, diamortisasi).")
    if idc != t["v1"].aktif_idc:
        sf.ubah(lambda a: setattr(a, "aktif_idc", idc))
    c[1].caption("IDC diasumsikan 0 (non aktif), sama dengan Excel. Bila dinyalakan, aplikasi menghitung bunga selama "
                 "konstruksi atas penarikan kredit triwulanan. Bunga pinjaman IDC diisi di langkah 6 · Pendanaan.")

# ------------------------------------------------------------------ input 5: prediksi EPC (informasi)
with ui.kartu("capex-prediksi"):
    a0 = t["v1"]
    ui.judul_kartu("5. Prediksi nilai investasi EPC", "informasi — tidak masuk perhitungan",
                   "Six-tenths rule: EPC acuan (USD) × (kapasitas ÷ kapasitas acuan)^eksponen × (1 + eskalasi)^(tahun "
                   "bangun − tahun dasar) × kurs. Sama dengan bagian 'Prediksi nilai investasi EPC' di Excel INPUT.")
    c = st.columns(4)
    usd = c[0].number_input("EPC acuan (USD)", 0.0, value=float(a0.epc_ref_usd), step=1e6, format="%.0f",
                            key=f"fs_epcusd_{kunci}")
    kurs_p = c[1].number_input("Kurs (Rp/USD)", 1.0, value=float(a0.kurs_usd), step=100.0, format="%.0f",
                               key=f"fs_kurs_{kunci}")
    kap_acuan = c[2].number_input("Kapasitas acuan (t/tahun)", 0.0, value=float(a0.epc_kap_acuan), step=10_000.0,
                                  format="%.0f", key=f"fs_kapacuan_{kunci}", help="0 = kapasitas model")
    eksp = c[3].number_input("Eksponen skala", 0.0, 1.5, float(a0.epc_eksponen), 0.05, key=f"fs_eksp_{kunci}")
    c = st.columns(4)
    th0 = c[0].number_input("Tahun harga dasar", 1990, 2100, int(a0.epc_tahun_dasar), 1, key=f"fs_th0_{kunci}")
    th1 = c[1].number_input("Tahun pembangunan", 1990, 2100, int(a0.epc_tahun_bangun), 1, key=f"fs_th1_{kunci}")
    esk = c[2].number_input("Eskalasi investasi (%/th)", 0.0, 50.0, float(a0.epc_eskalasi) * 100, 0.5,
                            key=f"fs_eskinv_{kunci}")
    nilai_p = {"epc_ref_usd": usd, "kurs_usd": kurs_p, "epc_kap_acuan": kap_acuan, "epc_eksponen": eksp,
               "epc_tahun_dasar": int(th0), "epc_tahun_bangun": int(th1), "epc_eskalasi": esk / 100}
    if any(abs(getattr(a0, k) - v) > 1e-12 for k, v in nilai_p.items()):
        sf.ubah(lambda a: [setattr(a, k, v) for k, v in nilai_p.items()])
    p_usd, p_idr = t["v1"].prediksi_epc
    c[3].metric("Prediksi EPC", fu.rp(p_idr), f"USD {format_angka(p_usd / 1e6, 1)} juta", delta_color="off")
    if versi == 1 and p_idr > 0 and abs(p_idr - t["v1"].epc) > 0.5:
        if st.button("Pakai prediksi sebagai EPC Versi 1", key=f"fs_pakai_pred_{kunci}", icon=":material/input:"):
            def _pakai(a, v=p_idr):
                a.epc = v
                if len(a.rincian_capex) == 1:  # V1 Excel: satu baris EPC manual
                    a.rincian_capex[0].nilai = v
            sf.ubah(_pakai, ("v1",))
            st.session_state.pop(f"fs_epc_{kunci}", None)
            st.rerun()

# ================================================================== HASIL
fu.bagian("HASIL", f"Hasil CAPEX · Versi {versi}", "Dihitung otomatis dari input di atas.")
h, ket = sf.hitung_langsung(versi)
st.caption(ket)
if h is None:
    st.warning(ket, icon=":material/warning:")
    st.stop()

a = h.asumsi
inv = h.investasi
kap = a.volume_garam
ui.baris_kpi([
    ui.kpi("EPC + PMC + sipil + gudang", *fu.tile(inv["epc"]),
           f"{format_angka(inv['epc'] * 1e6 / kap if kap else 0, 0)} Rp per (t/thn)"),
    ui.kpi("Start up + konsultan", *fu.tile(inv["pra_proyek"]), "pra proyek"),
    ui.kpi("Working capital", *fu.tile(inv["working_capital"]), "rumus Excel"),
    ui.kpi("Total investasi", *fu.tile(inv["total_dengan_wc"]),
           f"tanpa WC {fu.rp(inv['total'])}", "sim"),
])

# ------------------------------------------------------------------ ringkasan investasi (format 1. ASUMSI A26:B35)
with ui.kartu("capex-ringkas"):
    ui.judul_kartu("Ringkasan investasi", fu.rp(inv["total_dengan_wc"]), "Format tabel investasi Excel (1. ASUMSI).")
    plant = inv["epc"] + inv["lahan"]
    rows = [("EPC + PMC pabrik + Sipil + Gudang", inv["epc"], "anak"), ("Lahan / storage", inv["lahan"], "anak"),
            ("Jumlah Plant Cost", plant, "grup"), ("PPN", inv["ppn"], "anak"),
            ("Start Up + konsultan", inv["pra_proyek"], "anak"), ("Working Capital", inv["working_capital"], "anak"),
            ("IDC", inv["idc"], "anak"), ("Total Investasi", inv["total_dengan_wc"], "total")]
    tot = inv["total_dengan_wc"] or 1.0
    kiri, kanan = st.columns([1.2, 1], gap="medium")
    with kiri:
        fu.tabel_html([("u", "Uraian", ""), ("v", "Nilai (Rp juta)", "n"), ("p", "Porsi (%)", "n")],
                      [{"u": ui.esc(u), "v": format_angka(v, 0), "p": format_angka(100 * v / tot, 1) if k != "grup" else "",
                        "_kelas": k} for u, v, k in rows]
                      + [{"u": f"Total investasi di arus kas (tanpa working capital): {format_angka(inv['total'], 0)} — "
                               "modal kerja dihitung per tahun di arus kas", "_kelas": "ket"}])
        st.markdown(
            f"- Pembayaran investasi: 4 triwulan di tahun konstruksi (25 %/triwulan), dibiayai ekuitas "
            f"{fu.pct(a.porsi_equity, 0)} ({fu.rp(inv['equity'])}) dan kredit investasi {fu.pct(a.porsi_debt, 0)} "
            f"({fu.rp(inv['kredit'])}).\n"
            f"- Depresiasi aset fisik {a.umur_depresiasi} tahun = {fu.rp(h.baris['Depresiasi'][1])}/tahun; nilai sisa di "
            f"akhir umur proyek {fu.rp(h.baris['Nilai sisa'][min(a.umur_proyek, 20)])}.\n"
            f"- Amortisasi pra proyek + IDC {a.umur_amortisasi} tahun = {fu.rp(h.baris['Amortisasi'][1])}/tahun.")
    with kanan:
        kel = {k: v * a.pengali.investasi for k, v in fs_bom.ringkas_kelompok(a.rincian_capex).items()} or {"EPC": inv["epc"]}
        fig = go.Figure(go.Pie(labels=list(kel) + ["Start up + konsultan", "Working capital", "IDC"],
                               values=list(kel.values()) + [inv["pra_proyek"], inv["working_capital"], inv["idc"]],
                               hole=0.55, sort=False, textinfo="percent"))
        st.plotly_chart(ui.grafik(fig, 340), width="stretch")
    if p_idr > 0:
        st.caption(f"Pembanding: prediksi EPC (six-tenths rule) {fu.rp(p_idr)} vs EPC dipakai {fu.rp(inv['epc'])} "
                   f"({format_angka(100 * (inv['epc'] / p_idr - 1), 1)} %).")

# ------------------------------------------------------------------ rincian EPC (format 1. ASUMSI V2 A2)
KOLOM_EPC = [("u", "Uraian", ""), ("k", "Kode", ""), ("r", "Biaya referensi (Rp)", "n"), ("s", "Ikut skala? (1/0)", "n"),
             ("v", "Biaya disesuaikan (Rp)", "n"), ("m", "Remarks", "")]


def _kode_grup(kode: str) -> str:
    bagian_ = kode.split("-")
    return bagian_[0] if len(bagian_) < 3 else bagian_[1]


def _baris_epc() -> list[dict]:
    """Baris tabel EPC bergaya Excel: grup + anak, pos BOM, grand total."""
    pi = a.pengali.investasi
    if versi == 1 or not any(p.referensi or p.kode for p in v2.rincian_capex):
        out, grup = [], {}
        for p in a.rincian_capex:
            grup.setdefault(p.kelompok, []).append(p)
        for g, isi in grup.items():
            out.append({"u": ui.esc(g), "v": rp(sum(p.nilai for p in isi) * pi), "_kelas": "grup"})
            out += [{"u": ui.esc(p.nama), "k": ui.esc(fs_bom.kode_pos(p)), "v": rp(p.nilai * pi),
                     "m": ui.esc(p.sumber), "_kelas": "anak bom" if p.kode == fs_bom.KODE_BOM else "anak"} for p in isi]
        out.append({"u": "GRAND TOTAL CAPEX DETAIL", "v": rp(inv["epc"]), "_kelas": "total"})
        return out
    dasar = v2.salin()
    dasar.sesuaikan_capex()
    dipakai = {fs_bom.kode_pos(p): p for p in a.rincian_capex}
    teknologi = sum(p.nilai for p in a.rincian_capex if p.kode == fs_bom.KODE_BOM)
    out, total_ref, total = [], 0.0, 0.0
    grup: dict[str, list] = {}
    for p in dasar.rincian_capex:
        grup.setdefault(p.kelompok, []).append(p)
    bom_masuk = False
    for g, isi in grup.items():
        anak, sub_ref, sub = [], 0.0, 0.0
        for p in isi:
            alasan = fs_bom.diganti_bom(p, a.bom_ganti_instalasi) if pakai_bom else ""
            kd = fs_bom.kode_pos(p)
            b = {"u": ui.esc(p.nama), "k": ui.esc(kd), "r": rp(p.referensi), "s": "1" if p.ikut_skala else "0",
                 "_input": {"r", "s"}}
            if not alasan:
                b |= {"v": rp(p.nilai * pi), "m": ui.esc(p.catatan), "_kelas": "anak"}
                sub += p.nilai * pi
            elif kd.startswith("T-E-") and kd in dipakai:
                b |= {"v": rp(dipakai[kd].nilai * pi), "m": ui.esc(dipakai[kd].sumber), "_kelas": "anak bom"}
                sub += dipakai[kd].nilai * pi
            else:
                b |= {"v": "–", "m": ui.esc(alasan), "_kelas": "anak mati"}
            sub_ref += p.referensi
            anak.append(b)
        if pakai_bom and not bom_masuk and any(fs_bom.kode_pos(p).startswith("T-P-") for p in isi):
            anak.append({"u": "Mechanical, Instrument, Electrical, Piping — CAPEX BOM teknologi (terpasang)",
                         "k": fs_bom.KODE_BOM, "v": rp(teknologi * pi),
                         "m": "BOM simulasi: equipment, vessel & membran, fasilitas plant (lihat detail di bawah)",
                         "_kelas": "anak bom"})
            sub += teknologi * pi
            bom_masuk = True
        out.append({"u": ui.esc(g), "k": _kode_grup(fs_bom.kode_pos(isi[0])),
                    "r": rp(sub_ref), "v": rp(sub), "_kelas": "grup"})
        out += anak
        total_ref += sub_ref
        total += sub
    if pakai_bom and not bom_masuk:
        out.append({"u": "Mechanical, Instrument, Electrical, Piping — CAPEX BOM teknologi", "k": fs_bom.KODE_BOM,
                    "v": rp(teknologi * pi), "_kelas": "grup bom"})
        total += teknologi * pi
    out.append({"u": "GRAND TOTAL CAPEX DETAIL", "r": rp(total_ref), "v": rp(total), "_kelas": "total"})
    out.append({"u": "Grand total dalam Rp juta (→ EPC + PMC pabrik + Sipil + Gudang)", "r": format_angka(total_ref, 0),
                "v": format_angka(total, 0),
                "_kelas": "ket"})
    return out


with ui.kartu("capex-epc"):
    ui.judul_kartu("EPC + PMC pabrik + Sipil + Gudang — rincian", fu.rp(inv["epc"]),
                   "Versi 1: nilai EPC manual. Versi 2: tabel referensi Excel diskalakan "
                   f"(× {format_angka(a.faktor_capex, 3)} pada {format_angka(a.kapasitas_garam_efektif, 0)} t/th); "
                   "baris hijau = dari BOM teknologi, baris abu = digantikan BOM. Sel kuning = input (ubah di bagian INPUT).")
    fu.tabel_html(KOLOM_EPC, _baris_epc(), tinggi=640)
    if pakai_bom and hb is not None:
        with st.expander(f"Detail teknologi BOM — Mechanical, Instrument, Electrical, Piping "
                         f"({fu.rp(sum(p.nilai for p in a.rincian_capex if p.kode == fs_bom.KODE_BOM))})"):
            baris_bom = [b for b in hb.capex if b.kode != "gudang" or not v2.rincian_capex]
            df = bom_ui._df_capex(hb, kurs, baris_bom)
            df.insert(7, "Harga satuan (Rp)", df["Harga satuan (USD)"] * kurs)
            ui.label_bagian("Per teknologi / tahap")
            ring = df.groupby("Tahap", sort=False, as_index=False).agg(
                **{"Jumlah item": ("Item", "count"), "Total terpasang (Rp miliar)": ("Total terpasang (Rp miliar)", "sum")})
            ring["Porsi (%)"] = 100 * ring["Total terpasang (Rp miliar)"] / ring["Total terpasang (Rp miliar)"].sum()
            fu.tabel(ring, {"Jumlah item": 0, "Total terpasang (Rp miliar)": 2})
            ui.label_bagian("Rincian item: teknologi, jumlah, harga, sumber harga")
            st.dataframe(df, hide_index=True, width="stretch", height=min(36 * len(df) + 40, 560),
                         column_config={"Tautan": st.column_config.LinkColumn(display_text="buka"),
                                        "Jumlah": st.column_config.NumberColumn(format="localized"),
                                        "Harga satuan (USD)": st.column_config.NumberColumn(format="localized"),
                                        "Harga satuan (Rp)": st.column_config.NumberColumn(format="localized"),
                                        "Faktor instalasi": st.column_config.NumberColumn(format="%.2f"),
                                        "Total terpasang (Rp miliar)": st.column_config.NumberColumn(format="%.2f")})
            st.caption(f"Kurs BOM Rp {format_angka(kurs, 0)}/USD. Harga & sumber diubah di langkah 3 › tab BOM.")

# ------------------------------------------------------------------ pra proyek & working capital
kiri, kanan = st.columns(2, gap="medium")
with kiri, ui.kartu("capex-pra-hasil"):
    ui.judul_kartu("Start up + konsultan (pra proyek)", fu.rp(inv["pra_proyek"]))
    baris_pra = [{"Fase / kelompok": p.kelompok, "Uraian": p.nama, "Nilai (Rp juta)": p.nilai} for p in a.rincian_pra]
    baris_pra += [{"Fase / kelompok": "Start up", "Uraian": f"{k} ({format_angka(a.hari_startup, 0)} hari)",
                   "Nilai (Rp juta)": v} for k, v in inv["rincian_startup"].items()]
    dfp = pd.DataFrame(baris_pra)
    if not dfp.empty:
        fu.tabel(dfp.groupby("Fase / kelompok", sort=False, as_index=False)["Nilai (Rp juta)"].sum(), {"Nilai (Rp juta)": 0})
        with st.expander("Rincian item"):
            fu.tabel(dfp, {"Nilai (Rp juta)": 1})
with kanan, ui.kartu("capex-wc-hasil"):
    ui.judul_kartu("Working capital", fu.rp(inv["working_capital"]), "Rumus Excel 1. ASUMSI B33.")
    mk = inv["rincian_mk_th1"]
    total_mk = sum(mk.values())
    rows = [{"u": ui.esc(k), "v": format_angka(v, 1), "_kelas": "anak"} for k, v in mk.items()]
    rows += [{"u": "Total modal kerja tahun 1", "v": format_angka(total_mk, 1), "_kelas": "grup"},
             {"u": f"+ Bahan baku & utilitas {format_angka(a.wc_hari_bahan, 0)} hari", "v": format_angka(inv["wc_bahan"], 1),
              "_kelas": "anak"},
             {"u": f"− Losses material {format_angka(a.wc_losses * 100, 0)} %", "v": format_angka(-inv["wc_losses"], 1),
              "_kelas": "anak"},
             {"u": "Working Capital", "v": format_angka(inv["working_capital"], 1), "_kelas": "total"}]
    fu.tabel_html([("u", "Uraian", ""), ("v", "Rp juta", "n")], rows)
