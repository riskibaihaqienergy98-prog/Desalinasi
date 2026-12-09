"""Langkah 4 · CAPEX — bagian INPUT (investasi, pra proyek, IDC, prediksi EPC, pos CAPEX V2) lalu HASIL (ringkasan
investasi). Versi 1 memakai nilai Excel; Versi 2 memakai CAPEX teknologi BOM + pos lain Excel."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import fs_bom
from core import fs_ui as fu
from core import sesi_fs as sf
from core import ui
from core.tampilan import format_angka

fu.kepala(4, "CAPEX", "Investasi pembangunan: [EPC + PMC pabrik + sipil + gudang], pra proyek (start-up + konsultan), "
          "lahan, PPN, dan IDC. Bagian INPUT berisi isian yang dapat diubah; bagian HASIL dihitung otomatis.")
s = sf.keadaan()
versi = fu.bar_skenario()
fu.wajib_skenario()
t = sf.target()
kunci = sf.kunci_widget()
pakai_bom = versi == 2 and sf.v2_pakai_bom()
tv = t[f"v{versi}"]

fu.bagian("INPUT", f"Input CAPEX · Versi {versi}",
          "Versi 1: nilai EPC manual Excel. Versi 2: CAPEX teknologi dari BOM simulasi"
          + (" (aktif)" if pakai_bom else " (belum ada simulasi → Lampiran Excel)") + ", pos lain dari Excel.")

# ------------------------------------------------------------------ input 1: investasi pembangunan
with ui.kartu("capex-input"):
    ui.judul_kartu("1. Investasi pembangunan", "EPC + PMC pabrik + sipil + gudang · lahan · PPN")
    c = st.columns(3)
    if versi == 1:
        epc = c[0].number_input("EPC + PMC + sipil + gudang (Rp juta)", 0.0, value=float(t["v1"].epc), step=10_000.0,
                                format="%.0f", key=f"fs_epc_{kunci}", help="Excel INPUT: nilai EPC manual (Versi 1)")
        if epc != t["v1"].epc:
            def _epc(a, epc=epc):
                a.epc = epc
                if len(a.rincian_capex) == 1:  # V1 Excel: satu baris EPC manual
                    a.rincian_capex[0].nilai = epc
            sf.ubah(_epc, ("v1",))
    else:
        c[0].caption("Versi 2: EPC = jumlah pos CAPEX di tabel bawah"
                     + (" (pos teknologi diganti CAPEX fisik BOM; ubah harga BOM di langkah 3 › tab BOM)." if pakai_bom
                        else "."))
    lahan = c[1].number_input("Lahan (Rp juta)", 0.0, value=float(tv.lahan), step=1_000.0, format="%.0f",
                              key=f"fs_lahan_{kunci}", help="Berlaku V1 & V2. Excel: tidak dihitung (0).")
    ppn = c[2].number_input("PPN atas investasi (Rp juta)", 0.0, value=float(tv.ppn), step=1_000.0, format="%.0f",
                            key=f"fs_ppn_{kunci}", help="Berlaku V1 & V2. Excel: tidak dihitung (0).")
    if (lahan, ppn) != (tv.lahan, tv.ppn):
        sf.ubah(lambda a: (setattr(a, "lahan", lahan), setattr(a, "ppn", ppn)))

    if versi == 2 and t["v2"].rincian_capex:
        ui.label_bagian("Pos CAPEX Versi 2 (Excel 1. ASUMSI V2)")
        ed = fu.editor(f"fs_capex_v2_{kunci}", lambda: pd.DataFrame([{
            "Kelompok": p.kelompok, "Uraian": p.nama, "Nilai (Rp juta)": p.nilai,
            "Status": ("diganti BOM" if pakai_bom and fs_bom.POLA_TEKNOLOGI.search(p.nama) else "dipakai")}
            for p in t["v2"].rincian_capex]),
            hide_index=True, width="stretch", disabled=["Kelompok", "Uraian", "Status"],
            column_config={"Nilai (Rp juta)": st.column_config.NumberColumn(format="localized", min_value=0.0)})
        nilai = [fu.angka(x) for x in ed["Nilai (Rp juta)"]]
        if nilai != [p.nilai for p in t["v2"].rincian_capex]:
            def _set(a, nilai=nilai):
                for p, v in zip(a.rincian_capex, nilai):
                    p.nilai = v
                a.epc = sum(p.nilai for p in a.rincian_capex)
            sf.ubah(_set, ("v2",))
        if pakai_bom:
            st.caption("Pos procurement & instalasi teknologi (kode T-P/T-C) berstatus 'diganti BOM': nilainya tidak "
                       "dipakai, diganti CAPEX fisik hasil simulasi.")

# ------------------------------------------------------------------ input 2: pra proyek
with ui.kartu("capex-pra"):
    ui.judul_kartu("2. Pra proyek", "konsultan · start-up / commissioning")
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
    if pakai_bom:
        c[1].caption("Versi 2 (BOM): start-up & biaya pra-operasi per fase dari BOM (langkah 3 › tab BOM).")
    else:
        hari = c[1].number_input("Start-up: bahan & utilitas (hari)", 0.0, 365.0, float(tv.hari_startup), 1.0,
                                 key=f"fs_su_{kunci}",
                                 help="Biaya bahan baku & utilitas selama start-up pada kapasitas penuh"
                                      + (" (V2: biaya variabel per ton Lampiran 1)" if versi == 2 else ""))
        if hari != tv.hari_startup:
            sf.ubah(lambda a: setattr(a, "hari_startup", hari), (f"v{versi}",))
    kom = [p for p in t["v2"].rincian_pra if p.kelompok != "Konsultan"]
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

# ------------------------------------------------------------------ input 3: IDC
with ui.kartu("capex-idc"):
    ui.judul_kartu("3. IDC (interest during construction)", "aktif" if t["v1"].aktif_idc else "non aktif · 0")
    c = st.columns([1, 2])
    idc = c[0].toggle("Hitung IDC", value=t["v1"].aktif_idc, key=f"fs_idc_{kunci}",
                      help="Bunga selama konstruksi atas penarikan kredit triwulanan (dikapitalisasi, diamortisasi).")
    if idc != t["v1"].aktif_idc:
        sf.ubah(lambda a: setattr(a, "aktif_idc", idc))
    c[1].caption("IDC diasumsikan 0 (non aktif), sama dengan Excel. Bila dinyalakan, aplikasi menghitung bunga selama "
                 "konstruksi atas penarikan kredit triwulanan. Bunga pinjaman IDC diisi di langkah 6 · Pendanaan.")

# ------------------------------------------------------------------ input 4: prediksi EPC (informasi)
with ui.kartu("capex-prediksi"):
    a0 = t["v1"]
    ui.judul_kartu("4. Prediksi nilai investasi EPC", "informasi — tidak masuk perhitungan",
                   "Six-tenths rule: EPC acuan (USD) × (kapasitas ÷ kapasitas acuan)^eksponen × (1 + eskalasi)^(tahun "
                   "bangun − tahun dasar) × kurs. Sama dengan bagian 'Prediksi nilai investasi EPC' di Excel INPUT.")
    c = st.columns(4)
    usd = c[0].number_input("EPC acuan (USD)", 0.0, value=float(a0.epc_ref_usd), step=1e6, format="%.0f",
                            key=f"fs_epcusd_{kunci}")
    kurs = c[1].number_input("Kurs (Rp/USD)", 1.0, value=float(a0.kurs_usd), step=100.0, format="%.0f",
                             key=f"fs_kurs_{kunci}")
    kap_acuan = c[2].number_input("Kapasitas acuan (t/tahun)", 0.0, value=float(a0.epc_kap_acuan), step=10_000.0,
                                  format="%.0f", key=f"fs_kapacuan_{kunci}", help="0 = kapasitas model")
    eksp = c[3].number_input("Eksponen skala", 0.0, 1.5, float(a0.epc_eksponen), 0.05, key=f"fs_eksp_{kunci}")
    c = st.columns(4)
    th0 = c[0].number_input("Tahun harga dasar", 1990, 2100, int(a0.epc_tahun_dasar), 1, key=f"fs_th0_{kunci}")
    th1 = c[1].number_input("Tahun pembangunan", 1990, 2100, int(a0.epc_tahun_bangun), 1, key=f"fs_th1_{kunci}")
    esk = c[2].number_input("Eskalasi investasi (%/th)", 0.0, 50.0, float(a0.epc_eskalasi) * 100, 0.5,
                            key=f"fs_eskinv_{kunci}")
    nilai_p = {"epc_ref_usd": usd, "kurs_usd": kurs, "epc_kap_acuan": kap_acuan, "epc_eksponen": eksp,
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
    ui.kpi("Pra proyek", *fu.tile(inv["pra_proyek"]), "start-up + konsultan"),
    ui.kpi("IDC", *fu.tile(inv["idc"]), "aktif" if a.aktif_idc else "non aktif", "ok" if a.aktif_idc else "netral"),
    ui.kpi("Total investasi", *fu.tile(inv["total"]),
           f"ekuitas {fu.pct(a.porsi_equity, 0)} · kredit {fu.pct(a.porsi_debt, 0)}", "sim"),
])

with ui.kartu("capex-ringkas"):
    ui.judul_kartu("Ringkasan CAPEX", fu.rp(inv["total"]), "Klik tiap kelompok untuk melihat rinciannya.")
    kel = {k: v * a.pengali.investasi for k, v in fs_bom.ringkas_kelompok(a.rincian_capex).items()}
    with st.expander(f"**[EPC + PMC pabrik + sipil + gudang]** — {fu.rp(inv['epc'])}"):
        if a.rincian_capex:
            fu.tabel(pd.DataFrame([{"Kelompok": k, "Nilai (Rp juta)": v, "Porsi (%)": 100 * v / sum(kel.values())}
                                   for k, v in kel.items()]), {"Nilai (Rp juta)": 0})
            ui.label_bagian("Rincian item")
            df = pd.DataFrame([{"Kelompok": p.kelompok, "Uraian": p.nama, "Nilai (Rp juta)": p.nilai * a.pengali.investasi,
                                "Sumber": p.sumber} for p in a.rincian_capex])
            fu.tabel(df, {"Nilai (Rp juta)": 0}, height=min(36 * len(df) + 40, 520))
        else:
            st.caption("Nilai EPC manual (tanpa rincian).")
    baris_pra = [{"Fase / kelompok": p.kelompok, "Uraian": p.nama, "Nilai (Rp juta)": p.nilai, "Sumber": p.sumber}
                 for p in a.rincian_pra]
    baris_pra += [{"Fase / kelompok": "Start up", "Uraian": f"{k} ({format_angka(a.hari_startup, 0)} hari)",
                   "Nilai (Rp juta)": v, "Sumber": "Konsumsi × harga × hari start-up"} for k, v in inv["rincian_startup"].items()]
    with st.expander(f"**Pra proyek (start-up + konsultan)** — {fu.rp(inv['pra_proyek'])}"):
        dfp = pd.DataFrame(baris_pra)
        if not dfp.empty:
            fu.tabel(dfp.groupby("Fase / kelompok", sort=False, as_index=False)["Nilai (Rp juta)"].sum(), {"Nilai (Rp juta)": 0})
            ui.label_bagian("Rincian")
            fu.tabel(dfp, {"Nilai (Rp juta)": 1}, height=min(36 * len(dfp) + 40, 480))
    ringkas = pd.DataFrame([
        {"Pos investasi": "EPC + PMC pabrik + sipil + gudang", "Nilai (Rp juta)": inv["epc"]},
        {"Pos investasi": "Pra proyek (start-up + konsultan)", "Nilai (Rp juta)": inv["pra_proyek"]},
        {"Pos investasi": "Lahan", "Nilai (Rp juta)": inv["lahan"]},
        {"Pos investasi": "PPN", "Nilai (Rp juta)": inv["ppn"]},
        {"Pos investasi": "IDC (interest during construction)", "Nilai (Rp juta)": inv["idc"]},
        {"Pos investasi": "Total investasi", "Nilai (Rp juta)": inv["total"]},
    ])
    ringkas["Porsi (%)"] = 100 * ringkas["Nilai (Rp juta)"] / inv["total"]
    kiri, kanan = st.columns([1.2, 1], gap="medium")
    with kiri:
        fu.tabel(ringkas, {"Nilai (Rp juta)": 0})
        st.markdown(
            f"- Pembayaran investasi: 4 triwulan di tahun konstruksi (25 %/triwulan), dibiayai ekuitas "
            f"{fu.pct(a.porsi_equity, 0)} ({fu.rp(inv['equity'])}) dan kredit investasi {fu.pct(a.porsi_debt, 0)} "
            f"({fu.rp(inv['kredit'])}).\n"
            f"- Depresiasi aset fisik {a.umur_depresiasi} tahun = {fu.rp(h.baris['Depresiasi'][1])}/tahun; nilai sisa di "
            f"akhir umur proyek {fu.rp(h.baris['Nilai sisa'][min(a.umur_proyek, 20)])}.\n"
            f"- Amortisasi pra proyek + IDC {a.umur_amortisasi} tahun = {fu.rp(h.baris['Amortisasi'][1])}/tahun.\n"
            f"- Modal kerja awal (tahun 1, di luar investasi): {fu.rp(inv['modal_kerja_th1'])}.")
    with kanan:
        fig = go.Figure(go.Pie(labels=list(kel) + ["Pra proyek", "IDC"], values=list(kel.values()) + [inv["pra_proyek"], inv["idc"]],
                               hole=0.55, sort=False, textinfo="percent"))
        st.plotly_chart(ui.grafik(fig, 340), width="stretch")
    if p_idr > 0:
        st.caption(f"Pembanding: prediksi EPC (six-tenths rule) {fu.rp(p_idr)} vs EPC dipakai {fu.rp(inv['epc'])} "
                   f"({format_angka(100 * (inv['epc'] / p_idr - 1), 1)} %).")
