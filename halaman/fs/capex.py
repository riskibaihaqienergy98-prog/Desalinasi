"""Langkah 4 · CAPEX — Versi 1 (Excel) atau Versi 2 (BOM teknologi + pos lain Excel); ringkasan investasi."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import fs_bom
from core import fs_ui as fu
from core import sesi_fs as sf
from core import ui
from core.tampilan import format_angka

fu.kepala(4, "CAPEX", "Investasi pembangunan: [EPC + PMC pabrik + sipil + gudang], pra proyek (start-up + konsultan), "
          "dan IDC. Versi 1 memakai nilai Excel; Versi 2 memakai CAPEX fisik teknologi dari BOM simulasi pada pos "
          "Mechanical, Instrument, Electrical, Piping, sedangkan pos lain tetap dari Excel.")
s = sf.keadaan()
versi = fu.bar_skenario()
fu.wajib_skenario()
t = sf.target()
kunci = sf.kunci_widget()

# ------------------------------------------------------------------ input yang dapat diubah
with ui.kartu("capex-input"):
    ui.judul_kartu("Pengaturan investasi", f"Versi {versi}")
    c = st.columns(4)
    if versi == 1:
        epc = c[0].number_input("EPC + PMC + sipil + gudang (Rp juta)", 0.0, value=float(t["v1"].epc), step=10_000.0,
                                format="%.0f", key=f"fs_epc_{kunci}")
        if epc != t["v1"].epc:
            sf.ubah(lambda a: setattr(a, "epc", epc), ("v1",))
        hari = c[1].number_input("Start-up: bahan & utilitas (hari)", 0.0, 365.0, float(t["v1"].hari_startup), 1.0,
                                 key=f"fs_su_{kunci}", help="Biaya bahan baku & utilitas selama start-up pada kapasitas penuh")
        if hari != t["v1"].hari_startup:
            sf.ubah(lambda a: setattr(a, "hari_startup", hari), ("v1",))
    else:
        c[0].caption("CAPEX teknologi & biaya pra-operasi Versi 2 berasal dari BOM (langkah 3 › tab BOM). "
                     "Ubah harga/parameter di sana.")
    kons = next((p for p in t["v1"].rincian_pra if p.kelompok == "Konsultan"), None)
    if kons is not None:
        nilai = c[2].number_input("Konsultan (Rp juta)", 0.0, value=float(kons.nilai), step=1_000.0, format="%.0f",
                                  key=f"fs_kons_{kunci}", help="FS, AMDAL/UKL-UPL, perizinan, sertifikasi — berlaku V1 & V2")
        if nilai != kons.nilai:
            def _kons(a, nilai=nilai):
                for p in a.rincian_pra:
                    if p.kelompok == "Konsultan":
                        a.pra_proyek += nilai - p.nilai
                        p.nilai = nilai
            sf.ubah(_kons)
    idc = c[3].toggle("Hitung IDC", value=t["v1"].aktif_idc, key=f"fs_idc_{kunci}",
                      help="Bunga selama konstruksi atas penarikan kredit triwulanan (dikapitalisasi, diamortisasi).")
    if idc != t["v1"].aktif_idc:
        sf.ubah(lambda a: setattr(a, "aktif_idc", idc))
    if s["excel"]:
        st.caption("Catatan Excel: baris 'Drawdown Kredit' di blok IDC sheet 2. PERHITUNGAN dikali 0, sehingga IDC di Excel "
                   "selalu 0 walau diaktifkan. Di aplikasi IDC dihitung benar bila tombol ini dinyalakan.")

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

# ------------------------------------------------------------------ ringkasan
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

# ------------------------------------------------------------------ edit rincian V2 (pos non-BOM)
if versi == 2 and t["v2"].rincian_capex:
    with ui.kartu("capex-edit-v2"):
        ui.judul_kartu("Edit pos CAPEX dari Excel (Versi 2)", "pos teknologi diganti BOM saat dihitung",
                       "Pos procurement & instalasi teknologi (kode T-P/T-C) digantikan CAPEX fisik BOM. Pos lain (PMT, "
                       "engineering, sipil, gudang) dapat diubah di sini.")
        ed = fu.editor(f"fs_capex_v2_{kunci}", lambda: pd.DataFrame([{"Kelompok": p.kelompok, "Uraian": p.nama,
                                                                    "Nilai (Rp juta)": p.nilai} for p in t["v2"].rincian_capex]),
                       hide_index=True, width="stretch", disabled=["Kelompok", "Uraian"],
                            column_config={"Nilai (Rp juta)": st.column_config.NumberColumn(format="localized", min_value=0.0)})
        nilai = [fu.angka(x) for x in ed["Nilai (Rp juta)"]]
        if nilai != [p.nilai for p in t["v2"].rincian_capex]:
            def _set(a, nilai=nilai):
                for p, v in zip(a.rincian_capex, nilai):
                    p.nilai = v
                a.epc = sum(p.nilai for p in a.rincian_capex)
            sf.ubah(_set, ("v2",))
            st.rerun()          # segarkan ringkasan di atas
