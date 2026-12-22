"""Langkah 3 · Teknologi & Kapasitas — simulasi rantai proses air laut -> tahap 1 -> ... -> tahap n -> NaCl.

Susunan tahap diatur pengguna (tambah, hapus, geser, ganti model). Satu posisi boleh berisi lebih
dari satu model untuk dibandingkan -> beberapa skenario, lalu satu skenario dipilih untuk detail,
laporan PDF, dan Excel. Tampilan mengikuti design system di core/ui.py.
"""
from __future__ import annotations

import zlib
from dataclasses import replace

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from core import flowsheet_ui as fu
from core import rantai as rn
from core import sesi_rantai as sr
from core import skenario as skn
from core import fs_komponen as fk
from core import ui
from core.ekonomi import ParameterEkonomi, hitung_plant
from core.form_input import form_input, form_opsi
from core.preset import Skenario, dari_json, daftar_preset, ke_json, muat_preset
from core.sweep import label_skenario
from core.tampilan import format_angka, kunci_solver, status_solver
from core.terjemahan import t

ION_LABEL = {"Na_+": "Na⁺", "K_+": "K⁺", "Ca_2+": "Ca²⁺", "Mg_2+": "Mg²⁺",
             "SO4_2-": "SO₄²⁻", "HCO3_-": "HCO₃⁻", "Cl_-": "Cl⁻"}
OPSI_OTOMATIS = {"FeedNaClConcentration", "FeedFlowRate"}
ID_PILIH = [m.id for k, _ in rn.KELOMPOK for m in rn.model_untuk_kelompok(k)]
ID_TAMBAH = [x for x in ID_PILIH if not rn.lewati(x)]
TERUSKAN = {"produk": "air terolah / permeat", "konsentrat": "konsentrat / brine"}

WARNA_ION = {"Na_+": "#0B6E7F", "K_+": "#7DBAC6", "Ca_2+": "#E8892B", "Mg_2+": "#8A5200", "SO4_2-": "#1FA2B8",
             "HCO3_-": "#A7B3BA", "Cl_-": "#1E6B45"}
CHIP_KELOMPOK = {"pretreatment": ("Pretreatment", "netral"), "softening": ("Softening (NF)", "sim"),
                 "desal": ("Desalinasi RO", "sim"), "pemekatan": ("Pemekatan brine", "sim"),
                 "termal": ("Evaporasi termal", "warn"), "kristal": ("Kristalisasi NaCl", "warn"), "lewati": ("Lewati", "netral")}
CSS_RANTAI = """
.st-key-hero-rantai{background:radial-gradient(circle at 88% 0%,rgba(255,255,255,.10),transparent 38%),
  linear-gradient(120deg,#0F2A35 0%,#0C4A58 48%,#0E8494 100%);border-radius:18px;padding:22px 26px 24px;
  box-shadow:0 10px 28px rgba(11,74,88,.22);gap:12px}
.hr-jejak{font-size:12.5px;color:rgba(230,244,247,.82)}
.st-key-hero-rantai h1{color:#fff!important;font-size:28px!important;margin:-6px 0 -10px!important}
.hr-sub{font-size:13.5px;color:rgba(230,244,247,.9);line-height:1.5;max-width:820px;margin-top:6px}
.st-key-hero-rantai [data-testid="stPopoverButton"]{background:rgba(255,255,255,.07)!important;color:#fff!important;
  border:1px solid rgba(255,255,255,.35)!important}
.st-key-hero-rantai [data-testid="stPopoverButton"] *{color:#fff!important}
.st-key-hero-rantai .stButton button[kind="primary"]{background:#fff!important;color:#0F2A35!important;border:none!important}
.st-key-hero-rantai .stButton button[kind="primary"] *{color:#0F2A35!important}
.st-key-hero-rantai .stButton button:disabled{opacity:.6}
.hr-strip{display:grid;grid-template-columns:150px repeat(5,minmax(0,1fr));gap:10px;align-items:stretch;margin-top:4px}
.hr-strip .jd{display:flex;flex-direction:column;justify-content:center;gap:6px;font-size:11px;font-weight:700;
  letter-spacing:.08em;text-transform:uppercase;color:#BFE6EC}
.hr-tile{background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.18);border-radius:12px;padding:10px 14px}
.hr-tile .l{font-size:12px;color:rgba(230,244,247,.85)}
.hr-tile .v{font-size:24px;font-weight:700;color:#fff;line-height:1.25}
.hr-tile .v span{font-size:12px;font-weight:500;color:rgba(230,244,247,.8);margin-left:5px}
@media (max-width:1100px){.hr-strip{grid-template-columns:repeat(3,minmax(0,1fr))}}
.hr-garis{display:inline-flex;align-items:center;gap:10px;border-left:4px solid var(--accent);padding-left:10px}
.hr-chip{display:inline-block;font-size:12px;font-weight:600;border-radius:999px;padding:2px 10px;background:var(--source-sim-bg);
  color:var(--source-sim-fg)}
.hr-chip.warn{background:var(--warn-bg);color:var(--warn-fg)}
/* tab bernomor (hanya tab utama; tab di dalamnya tidak ikut) */
.st-key-tab-rantai [role="tablist"]:not(.st-key-tab-rantai [data-testid="stTabs"] [data-testid="stTabs"] [role="tablist"]){counter-reset:tabno;background:#fff;border:1px solid var(--border)!important;border-radius:14px;padding:6px;gap:6px;
  box-shadow:0 1px 2px rgba(20,33,43,.04);margin-bottom:6px}
.st-key-tab-rantai [role="tablist"]:not(.st-key-tab-rantai [data-testid="stTabs"] [data-testid="stTabs"] [role="tablist"]) > [data-testid="stTab"]{counter-increment:tabno;flex:1 1 0;display:flex;align-items:center;justify-content:flex-start;
  gap:8px;border-radius:10px;padding:9px 12px!important;text-align:left}
.st-key-tab-rantai [role="tablist"]:not(.st-key-tab-rantai [data-testid="stTabs"] [data-testid="stTabs"] [role="tablist"]) > [data-testid="stTab"] p{font-size:13.5px!important;line-height:1.25}
.st-key-tab-rantai [role="tablist"]:not(.st-key-tab-rantai [data-testid="stTabs"] [data-testid="stTabs"] [role="tablist"]) > [data-testid="stTab"]::before{content:counter(tabno);flex:none;width:22px;height:22px;border-radius:50%;
  background:var(--neutral-bg);color:var(--slate);font-size:12px;font-weight:700;display:inline-flex;align-items:center;
  justify-content:center}
.st-key-tab-rantai [role="tablist"]:not(.st-key-tab-rantai [data-testid="stTabs"] [data-testid="stTabs"] [role="tablist"]) > [data-testid="stTab"][aria-selected="true"]{background:linear-gradient(120deg,#0B6E7F,#1497A8);
  box-shadow:0 4px 12px rgba(11,110,127,.25)}
.st-key-tab-rantai [role="tablist"]:not(.st-key-tab-rantai [data-testid="stTabs"] [data-testid="stTabs"] [role="tablist"]) > [data-testid="stTab"][aria-selected="true"] p{color:#fff!important}
.st-key-tab-rantai [role="tablist"]:not(.st-key-tab-rantai [data-testid="stTabs"] [data-testid="stTabs"] [role="tablist"]) > [data-testid="stTab"][aria-selected="true"]::before{background:rgba(255,255,255,.22);color:#fff}
.st-key-tab-rantai [role="tablist"]:not(.st-key-tab-rantai [data-testid="stTabs"] [data-testid="stTabs"] [role="tablist"]) .react-aria-SelectionIndicator{display:none}
/* KPI hasil: garis atas berwarna */
.st-key-tab-rantai .ui-kpi{border-top:4px solid var(--accent)}
.st-key-tab-rantai .ui-kpi:nth-child(2){border-top-color:#E8892B}
.st-key-tab-rantai .ui-kpi:nth-child(3){border-top-color:#1FA2B8}
.st-key-tab-rantai .ui-kpi:nth-child(4){border-top-color:#1E8A6E}
/* baris susunan tahap */
[class*="st-key-baris-tahap-"]{border:1px solid var(--border);border-radius:12px;padding:6px 10px;background:#fff}
[class*="st-key-baris-tahap-"]:hover{border-color:#B6DAE1}
.hr-no{width:28px;height:28px;border-radius:50%;background:#0B5566;color:#fff;font-weight:700;font-size:13px;
  display:inline-flex;align-items:center;justify-content:center}
.hr-alir{background:var(--canvas);border:1px solid var(--border);border-radius:10px;padding:10px 14px;font-size:13.5px}
/* porsi ion */
.hr-ion{display:flex;height:12px;border-radius:999px;overflow:hidden;gap:2px;background:#fff;margin:6px 0 8px}
.hr-ion i{display:block;height:100%}
.hr-leg{display:flex;flex-wrap:wrap;gap:4px 14px;font-size:12px;color:var(--slate)}
.hr-leg b{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px;vertical-align:-1px}
/* kotak train */
.hr-train{background:var(--accent-tint);border:1px solid #D3E8EC;border-radius:12px;padding:12px 14px;margin-top:6px}
.hr-train .r{display:flex;justify-content:space-between;align-items:baseline;font-size:12.5px;color:var(--slate);padding:4px 0}
.hr-train .r b{color:var(--ink);font-size:13.5px}
.hr-train .r b.besar{font-size:28px;color:#0B5566}
.hr-bar{height:8px;border-radius:999px;background:#fff;overflow:hidden;margin:2px 0 6px}
.hr-bar i{display:block;height:100%;background:#0B5566;border-radius:999px}
/* kartu kecil (dampak, neraca) */
.hr-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px}
.hr-mini{border:1px solid var(--border);border-radius:12px;padding:10px 14px;background:linear-gradient(180deg,#fff,#FAFCFD)}
.hr-mini .l{font-size:12.5px;color:var(--slate)}
.hr-mini .v{font-size:20px;font-weight:700;color:var(--ink);margin-top:2px}
.hr-mini .k{font-size:12px;color:var(--slate);margin-top:2px}
.hr-mini .pil{display:inline-block;font-size:11.5px;font-weight:600;border-radius:999px;padding:1px 8px;margin:3px 4px 0 0}
"""


def _strip_hero(item: list[tuple[str, str, str]], teks_badge: str, status: str) -> None:
    isi = "".join(f'<div class="hr-tile"><div class="l">{ui.esc(lb)}</div><div class="v">{ui.esc(nl)}'
                  f'<span>{ui.esc(sat)}</span></div></div>' for lb, nl, sat in item)
    st.html(f'<div class="hr-strip"><div class="jd"><div>Hasil simulasi</div>{ui.badge(teks_badge, status, kecil=True)}</div>'
            f'{isi}</div>')


def _mini(label: str, nilai: str, ket: str = "", pil: str = "") -> str:
    return (f'<div class="hr-mini"><div class="l">{ui.esc(label)}</div><div class="v">{ui.esc(nilai)}</div>'
            + (f'<div class="k">{ui.esc(ket)}</div>' if ket else "") + pil + "</div>")


def rp(x: float) -> str:
    if x is None:
        return "–"
    for batas, akhiran in ((1e12, "T"), (1e9, "M"), (1e6, "jt")):
        if abs(x) >= batas:
            return f"Rp {format_angka(x / batas, 2)} {akhiran}"
    return f"Rp {format_angka(x, 0)}"


def rp_tile(x: float) -> tuple[str, str]:
    """(angka, satuan) untuk KPI tile, mis. ('1,23', 'juta Rp/t')."""
    for batas, akhiran in ((1e9, "miliar Rp"), (1e6, "juta Rp"), (1e3, "ribu Rp")):
        if abs(x) >= batas:
            return format_angka(x / batas, 2), akhiran
    return format_angka(x, 0), "Rp"


def label_model(mid: str) -> str:
    m = rn.MODEL[mid]
    return f"{rn.NAMA_KELOMPOK[m.kelompok]} · {m.nama}"


def judul_slot(i: int, slot: dict) -> str:
    m = rn.MODEL[slot["pilihan"][0]]
    tambahan = f" (+{len(slot['pilihan']) - 1})" if len(slot["pilihan"]) > 1 else ""
    return f"{i + 1} · {m.singkat if not rn.lewati(m.id) else 'Lewati'}{tambahan}"


def _ringkas_bom_fs() -> None:
    """Kartu penghubung: angka BOM yang dipakai halaman CAPEX & OPEX Versi 2 (mesin FS tidak berubah)."""
    from core import fs_sesi as ss

    d = ss.data()
    h = ss.hasil()
    inp, L = h.masukan(2), h.versi(2)
    b = L.baris
    opex = b["hpp"][2] + b["pemasaran"][2] + b["admin"][2]
    with ui.kartu("bom-fs"):
        st.html('<div class="ui-kartu-judul"><span class="h hr-garis">BOM · estimasi CAPEX dan OPEX resmi</span>'
                '<span class="hr-chip">dasar Versi 2</span></div><div class="ui-ket" style="margin:2px 0 8px">Daftar biaya hasil '
                'simulasi per tahap dibawa ke halaman CAPEX dan OPEX Versi 2. Sumber yang dipakai FS saat ini: '
                f'{ui.esc(ss.sumber_sim(d)[1])} (ganti di halaman CAPEX Versi 2).</div><div class="hr-grid">'
                + _mini("CAPEX Versi 2 dipakai FS", ss.n(inp.capex), "Rp juta")
                + _mini("Total investasi Th0 Versi 2", ss.n(L.investasi), "Rp juta · CAPEX + pra-proyek")
                + _mini("Biaya operasi Th2", ss.n(opex), "Rp juta · HPP + pemasaran + administrasi")
                + _mini("Kapasitas garam", ss.n(inp.kapasitas_salt), "ton/tahun")
                + "</div>")
        c1, c2, _ = st.columns([1, 1, 2])
        c1.page_link("halaman/fs/capex_v2.py", label="Buka CAPEX Versi 2", icon=":material/arrow_forward:")
        c2.page_link("halaman/fs/opex_v2.py", label="Buka OPEX Versi 2", icon=":material/arrow_forward:")


s = sr.keadaan()
sk: Skenario = s["skenario"]
k = sk.konfig
v = s["versi"]
kombinasi = sr.daftar_kombinasi(s)
terlalu_banyak = len(kombinasi) > sr.BATAS_SKENARIO
kosong = not s["tahap"]

# ------------------------------------------------------------------ header (hero mock-up)
fk.pasang()
st.html(f"<style>{CSS_RANTAI}</style>")
hero = st.container(key="hero-rantai")
with hero:
    st.html(f'<div class="hr-jejak">Proyek / Desalinasi air laut → NaCl {format_angka(sk.target_nacl_t_thn, 0)} ton per tahun '
            '/ Langkah 3 dari 9</div>')
    st.title("Simulasi Teknologi & Kapasitas", anchor=False)
    st.html('<div class="hr-sub">Pilih teknologi tiap tahap, atur parameter, jalankan model WaterTAP, lalu tinjau hasil teknis, '
            'biaya, dan gambar proses. Umpan tiap tahap diisi otomatis dari tahap sebelumnya.</div>')
    aksi = st.container(horizontal=True, gap="small")
    area_strip = st.container()
if not status_solver().tersedia:
    st.error("Solver IPOPT belum tersedia. Buka **Panduan & status sistem** untuk melihat log.")
    st.stop()

# ------------------------------------------------------------------ skenario (wajib sebelum simulasi)
sken = skn.keadaan()
with ui.kartu("skenario"):
    st.html('<div class="ui-kartu-judul"><span class="h hr-garis">Skenario FS '
            + (f'<span class="hr-chip">aktif: {ui.esc(sken["aktif"])}</span>' if sken["aktif"] else
               '<span class="hr-chip warn">belum ada skenario</span>')
            + '</span><span class="k">Menyimpan susunan rantai &amp; hasil simulasinya agar bisa dibuka kembali; hasil '
              'skenario aktif dapat dipakai sebagai sumber BOM Versi 2 (langkah 4–5).</span></div>')
    c1, c2, c3, _, c4, c5 = st.columns([1.5, 0.95, 1.2, 0.6, 0.45, 0.45], vertical_alignment="bottom")
    usul = f"Skenario {len(sken['skenario']) + 1}"
    nama_baru = c1.text_input("Nama skenario baru", key="sken_nama_baru", placeholder=usul)
    if c2.button("Buat skenario", icon=":material/add:", width="stretch", key="sken_buat", type="primary"):
        try:
            skn.buat_skenario(nama_baru or usul)
        except ValueError as exc:
            st.error(str(exc))
        else:
            st.rerun()
    if sken["skenario"]:
        daftar = list(sken["skenario"])
        pilih = c3.selectbox("Skenario tersimpan", daftar, index=daftar.index(sken["aktif"]) if sken["aktif"] in daftar else 0,
                             key="sken_pilih",
                             format_func=lambda n: f"{n} · {sken['skenario'][n]['dibuat']}")
        if c4.button("Buka", key="sken_buka", width="stretch", disabled=pilih == sken["aktif"]):
            skn.buka_skenario(pilih)
            st.rerun()
        if c5.button("Hapus", key="sken_hapus", width="stretch", help="Hapus skenario terpilih dari sesi"):
            skn.hapus_skenario(pilih)
            st.rerun()
    else:
        c3.html(ui.badge("Simulasi terkunci sampai skenario dibuat", "warn"))

with aksi:
    with st.popover("Preset & file", icon=":material/folder_open:"):
        nama_preset = st.selectbox("Preset skenario", list(daftar_preset()), key=f"preset_{v}")
        if st.button("Muat preset", icon=":material/restart_alt:", width="stretch"):
            st.session_state["rantai"] = sr.dari_skenario(muat_preset(nama_preset))
            st.rerun()
        berkas = st.file_uploader("Konfigurasi rantai (.json)", type=["json"], key=f"unggah_{v}")
        if berkas is not None and st.button("Terapkan file", width="stretch"):
            try:
                st.session_state["rantai"] = sr.dari_skenario(dari_json(berkas.getvalue().decode("utf-8")))
                st.rerun()
            except (ValueError, KeyError, TypeError) as exc:
                st.error(f"File tidak valid: {exc}")
        if sk.deskripsi:
            st.caption(sk.deskripsi)
    jalan = st.button("Jalankan simulasi" if len(kombinasi) == 1 else f"Jalankan {len(kombinasi)} skenario",
                      type="primary", icon=":material/play_arrow:", disabled=terlalu_banyak or kosong or not sken["skenario"],
                      help=("Buat skenario terlebih dahulu. " if not sken["skenario"] else "") + f"{len(s['tahap'])} tahap, {len(kombinasi)} skenario. Run pertama ±3–5 menit; run berikutnya "
                           "lebih cepat (warm start).")

area_run = st.container()
if terlalu_banyak:
    area_run.error(f"{len(kombinasi)} kombinasi melebihi batas {sr.BATAS_SKENARIO}. Kurangi pilihan model pembanding.")


# ------------------------------------------------- callback susunan tahap
def _ubah_utama(slot: dict, kunci: str) -> None:
    baru = st.session_state[kunci]
    slot["pilihan"] = [baru] + [x for x in slot["pilihan"][1:] if x != baru]
    sr.pastikan_input(slot, baru)


def _ubah_alternatif(slot: dict, kunci: str) -> None:
    alt = [x for x in st.session_state[kunci] if x != slot["pilihan"][0]]
    slot["pilihan"] = [slot["pilihan"][0]] + alt
    for x in alt:
        sr.pastikan_input(slot, x)


def _geser(i: int, arah: int) -> None:
    t_ = s["tahap"]
    t_[i], t_[i + arah] = t_[i + arah], t_[i]


def _hapus(i: int) -> None:
    s["tahap"].pop(i)


def _lewati(slot: dict, kunci: str) -> None:
    """Tombol Lewati: ganti model utama dengan pass-through; Pulihkan mengembalikan model sebelumnya."""
    if rn.lewati(slot["pilihan"][0]):
        baru = slot.pop("_sebelum", None)
        if not baru:
            return
    else:
        slot["_sebelum"], baru = slot["pilihan"][0], "LEWATI"
    slot["pilihan"] = [baru] + [x for x in slot["pilihan"][1:] if x != baru]
    sr.pastikan_input(slot, baru)
    st.session_state[kunci] = baru


def _tambah(kunci_model: str, kunci_posisi: str) -> None:
    posisi = int(st.session_state[kunci_posisi])
    baru = sr.slot_baru(s, st.session_state[kunci_model])
    s["tahap"].insert(posisi - 1, baru)
    s["tahap_aktif"] = baru["uid"]


with st.container(key="tab-rantai"):
    TAB = st.tabs(["Umpan & target", "Susunan & parameter", "Ekonomi & lingkungan", "Hasil", "Flowchart",
                   "BOM (CAPEX & OPEX resmi)", "Laporan & ekspor"])
TAB_UMPAN, TAB_SUSUN, TAB_EKONOMI, TAB_HASIL, TAB_FLOWCHART, TAB_BOM, TAB_LAPORAN = TAB

# ------------------------------------------------------------------ tab umpan & target
with TAB_UMPAN:
    kiri, kanan = st.columns([2, 1], gap="medium")
    with kiri, ui.kartu("umpan"):
        ui.judul_kartu("Komposisi air laut", "mg/L", "Ion utama air laut untuk model NF multi-ion dan neraca garam.")
        kol = st.columns(4)
        for i, ion in enumerate(rn.ION_NF):
            k.ion_mg_L[ion] = kol[i % 4].number_input(ION_LABEL[ion], min_value=0.0, value=float(k.ion_mg_L.get(ion, 0.0)),
                                                      step=1.0, key=f"ion_{ion}_{v}")
        k.tss_mg_L = kol[len(rn.ION_NF) % 4].number_input(
            "TSS (mg/L)", min_value=0.0, max_value=5000.0, value=float(k.tss_mg_L), step=1.0, key=f"tss_{v}",
            help="Padatan tersuspensi. Disisihkan oleh unit pretreatment (clarifier, UF, cartridge); tahap membran memberi "
                 "peringatan bila TSS umpannya > 1 mg/L.")
        total = sum(k.ion_mg_L.values())
        cl_seimbang = rn.cl_neraca_muatan(k.ion_mg_L)

        def _seimbangkan():
            k.ion_mg_L["Cl_-"] = round(cl_seimbang, 1)
            s["versi"] += 1

        if total > 0:
            porsi = [(ion, 100 * k.ion_mg_L.get(ion, 0.0) / total) for ion in rn.ION_NF]
            st.html('<div class="ui-label" style="color:var(--accent)">Porsi ion terhadap TDS</div><div class="hr-ion">'
                    + "".join(f'<i style="width:{x:.3f}%;background:{WARNA_ION[ion]}" title="{ION_LABEL[ion]} '
                              f'{format_angka(x, 1)} %"></i>' for ion, x in porsi if x > 0)
                    + '</div><div class="hr-leg">'
                    + "".join(f'<span><b style="background:{WARNA_ION[ion]}"></b>{ION_LABEL[ion]} {format_angka(x, 1)}%</span>'
                              for ion, x in porsi) + "</div>")
        cl = k.ion_mg_L.get("Cl_-", 0.0)
        selisih = 100 * (cl - cl_seimbang) / cl_seimbang if cl_seimbang else 0.0
        st_sel = "ok" if abs(selisih) < 1 else "warn" if abs(selisih) < 5 else "bad"
        c1, c2 = st.columns([1.5, 1], vertical_alignment="center")
        c1.html(
            f'<div class="ui-ket" style="border-top:1px solid var(--border);padding-top:8px">TDS dari ion: '
            f'<b>{format_angka(total, 0)} mg/L</b>'
            + (f" · TDS terukur: {format_angka(sk.tds_terukur_mg_L, 0)} mg/L (model hanya memakai ion di atas)"
               if sk.tds_terukur_mg_L else "")
            + f" · Cl⁻ dari neraca muatan: <b>{format_angka(cl_seimbang, 0)} mg/L</b> · selisih muatan "
            + f'<span class="ui-pil ui-{st_sel}" style="margin-top:0">{format_angka(selisih, 2)} %</span></div>'
        )
        c2.button("Hitung Cl⁻ dari neraca muatan", on_click=_seimbangkan, width="stretch")
    with kanan, ui.kartu("target"):
        ui.judul_kartu("Target & kapasitas", ket="Jumlah train dihitung otomatis agar produksi NaCl tepat sama dengan "
                                                 "target; setiap tahap = modul identik yang dipasang paralel.")
        sk.target_nacl_t_thn = st.number_input("Target produksi NaCl (ton/tahun)", min_value=1.0,
                                               value=float(sk.target_nacl_t_thn), step=10_000.0, key=f"target_{v}")
        k.debit_basis_m3_jam = st.number_input("Kapasitas satu train (m³/jam air laut)", min_value=10.0,
                                               value=float(k.debit_basis_m3_jam), step=50.0, key=f"train_{v}")
        ruang_train = st.empty()          # diisi setelah hasil terpilih diketahui (lihat bawah)

# ------------------------------------------------------------------ tab susunan & parameter
sudah_tampil: set[str] = set()   # parameter rantai global hanya dirender sekali per run


def _param_global(nama: str, i: int) -> bool:
    """True bila blok parameter global `nama` belum dirender pada run ini."""
    if nama in sudah_tampil:
        st.caption(f"Parameter {nama} berlaku untuk semua tahap sejenis dan diatur di atas.")
        return False
    sudah_tampil.add(nama)
    return True


def _form_model(slot: dict, mid: str, i: int) -> None:
    m = rn.MODEL[mid]
    uid = slot["uid"]
    st.caption(m.keterangan)
    if rn.lewati(mid):
        return
    if mid == "MVC" and _param_global("MVC", i):
        k.param = replace(k.param, target_brine_mvc=st.number_input(
            "Target salinitas brine keluar MVC (fraksi massa TDS)", 0.05, 0.30,
            float(k.param.target_brine_mvc), 0.01, key=f"brine_{v}",
            help="Recovery MVC dihitung otomatis dari salinitas umpan dan target ini. NaCl jenuh ≈ 0,264."))
    if m.kelompok == "kristal" and _param_global("kristalisasi", i):
        ui.label_bagian("Parameter kristalisasi (berlaku untuk semua model kristalisasi)")
        c = st.columns(2)
        k.param = replace(
            k.param,
            yield_nacl=c[0].number_input("Yield NaCl (fraksi NaCl tersedia yang mengkristal)", 0.1, 0.99,
                                         float(k.param.yield_nacl), 0.05, key=f"yield_{v}"),
            cairan_terbawa=c[1].number_input("Cairan induk terbawa (fraksi massa kristal) — untuk kemurnian", 0.0, 0.5,
                                             float(k.param.cairan_terbawa), 0.01, key=f"terbawa_{v}"),
        )
    if mid == "KRISTAL_SEDERHANA" and _param_global("kristalisasi sederhana", i):
        st.warning("Model sederhana berbasis ASUMSI (pembanding cepat).", icon=":material/info:")
        c = st.columns(3)
        k.param = replace(
            k.param,
            energi_kristal_kwh_t=c[0].number_input("Energi (kWh/t NaCl)", 0.0, 2000.0,
                                                   float(k.param.energi_kristal_kwh_t), 10.0, key=f"ekr_{v}"),
            capex_kristal_usd_per_t_thn=c[1].number_input("CAPEX (USD per t/tahun)", 0.0, 5000.0,
                                                          float(k.param.capex_kristal_usd_per_t_thn), 10.0, key=f"ckr_{v}"),
            fraksi_bittern=c[2].number_input("TDS bittern (fraksi)", 0.27, 0.45, float(k.param.fraksi_bittern), 0.01, key=f"bit_{v}"),
        )
    if mid == "TAMBAK_SURYA" and _param_global("tambak surya", i):
        st.warning("Model sederhana buatan sendiri, **bukan WaterTAP**. Semua parameter ASUMSI — ganti dengan data "
                   "iklim dan biaya lokasi.", icon=":material/info:")
        c = st.columns(5)
        k.param = replace(
            k.param,
            evaporasi_bersih_m_thn=c[0].number_input("Evaporasi bersih (m/tahun)", 0.05, 5.0,
                                                     float(k.param.evaporasi_bersih_m_thn), 0.05, key=f"evap_{v}",
                                                     help="Evaporasi tahunan dikurangi curah hujan."),
            efisiensi_tambak=c[1].number_input("Efisiensi tambak", 0.1, 1.0, float(k.param.efisiensi_tambak), 0.05, key=f"eft_{v}"),
            capex_tambak_usd_m2=c[2].number_input("Biaya tambak (USD/m²)", 0.0, 200.0,
                                                  float(k.param.capex_tambak_usd_m2), 1.0, key=f"ctb_{v}"),
            energi_tambak_kwh_m3=c[3].number_input("Energi pompa (kWh/m³ brine)", 0.0, 10.0,
                                                   float(k.param.energi_tambak_kwh_m3), 0.1, key=f"etb_{v}"),
            fraksi_bittern=c[4].number_input("TDS bittern (fraksi)", 0.27, 0.45, float(k.param.fraksi_bittern), 0.01, key=f"bit2_{v}"),
        )
    if not m.katalog:
        return
    kat = sr.katalog(m.katalog)
    if not kat or kat.get("status") != "ok":
        st.error(f"Katalog {m.katalog} belum tersedia.")
        return
    masukan = sr.pastikan_input(slot, mid)
    opsi = {n: o for n, o in kat.get("build_options", {}).items() if n not in OPSI_OTOMATIS and n != "ERD_type"}
    if opsi:
        ui.label_bagian("Opsi konfigurasi")
        pilih = slot["opsi"].setdefault(mid, {})
        pilih.update(form_opsi(m.fid, opsi, pilih, kunci=lambda nama: f"op_{mid}_{nama}_{uid}_{v}"))
        if mid == "LSRRO":
            st.caption("🔒 Konsentrasi dan debit umpan LSRRO diisi otomatis dari brine tahap sebelumnya.")
    ui.label_bagian("Parameter model")
    mode = st.segmented_control("Tampilan input", ["Ringkas", "Lengkap"], default="Ringkas", key=f"mode_{mid}_{uid}_{v}")
    form_input(f"rt_{mid}_{uid}", m.katalog, kat["exports"], masukan, v, set(m.terkunci), mode or "Ringkas")


with TAB_SUSUN:
    with ui.kartu("susunan"):
        ui.judul_kartu("Susunan tahap", f"{len(s['tahap'])} tahap · {len(kombinasi)} skenario",
                       "Urutan dari air laut (atas) sampai produk (bawah). Pretreatment & NF meneruskan air terolah/"
                       "permeat; RO, LSRRO, OARO, ED, MD, MVC, kristalisator meneruskan konsentrat/brine. Kolom "
                       "Bandingkan dengan membuat skenario tambahan untuk posisi itu.")
        n_tahap = len(s["tahap"])
        for i, slot in enumerate(s["tahap"]):
            uid = slot["uid"]
            mid0 = slot["pilihan"][0]
            nama_chip, st_chip = CHIP_KELOMPOK.get(rn.MODEL[mid0].kelompok, ("–", "netral"))
            with st.container(key=f"baris-tahap-{uid}"):
                c = st.columns([0.32, 1.05, 3.1, 1.25, 0.62, 0.36, 0.36, 0.36], vertical_alignment="center")
                c[0].html(f'<span class="hr-no">{i + 1}</span>')
                c[1].html(f'<span class="ui-pil ui-{st_chip}" style="margin-top:0">{ui.esc(nama_chip)}</span>')
                ku = f"slot_{uid}_{v}"
                c[2].selectbox("Model", ID_PILIH, index=ID_PILIH.index(mid0), key=ku,
                               format_func=lambda x: rn.MODEL[x].nama, on_change=_ubah_utama, args=(slot, ku),
                               label_visibility="collapsed")
                ka = f"alt_{uid}_{v}"
                n_alt = len(slot["pilihan"]) - 1
                with c[3].popover(f"Bandingkan: {n_alt if n_alt else '—'}", width="stretch"):
                    st.multiselect("Bandingkan dengan (opsional)", ID_PILIH, default=slot["pilihan"][1:], key=ka,
                                   format_func=label_model, on_change=_ubah_alternatif, args=(slot, ka), placeholder="—")
                    st.caption("Tiap model pembanding menambah skenario untuk posisi ini.")
                dilewati = rn.lewati(mid0)
                c[4].button("Pulihkan" if dilewati else "Lewati", key=f"lewati_{uid}_{v}", on_click=_lewati,
                            args=(slot, ku), disabled=dilewati and not slot.get("_sebelum"), width="stretch",
                            help="Kembalikan model sebelum dilewati" if dilewati else
                                 "Teruskan aliran tanpa proses (pembanding dengan vs tanpa tahap ini)")
                c[5].button("↑", key=f"naik_{uid}_{v}", on_click=_geser, args=(i, -1), disabled=i == 0, help="Geser ke atas")
                c[6].button("↓", key=f"turun_{uid}_{v}", on_click=_geser, args=(i, 1), disabled=i == n_tahap - 1,
                            help="Geser ke bawah")
                c[7].button("✕", key=f"hapus_{uid}_{v}", on_click=_hapus, args=(i,), disabled=n_tahap == 1,
                            help="Hapus tahap")

        c = st.columns([3.6, 1.2, 1.4], vertical_alignment="bottom")
        km, kp = f"tambah_model_{v}", f"tambah_posisi_{v}_{n_tahap}"
        c[0].selectbox("Tambah tahap", ID_TAMBAH, key=km, format_func=label_model)
        c[1].number_input("di posisi", 1, n_tahap + 1, n_tahap + 1, key=kp)
        c[2].button("Tambah tahap", icon=":material/add:", on_click=_tambah, args=(km, kp), type="primary",
                    disabled=n_tahap >= sr.BATAS_TAHAP, width="stretch")

        utama = sr.model_utama(s)
        st.html('<div class="hr-alir"><b>Diagram alir (model utama):</b> Air laut → ' + " → ".join(
            f"{i + 1}. {ui.esc(rn.MODEL[mid].singkat)}" for i, mid in enumerate(utama) if not rn.lewati(mid))
            + " → NaCl</div>")
        for tingkat, pesan in rn.periksa_urutan(utama):
            {"error": st.error, "warning": st.warning, "info": st.info}[tingkat](pesan)

    if s["tahap"]:
        with ui.kartu("parameter"):
            uids = [sl["uid"] for sl in s["tahap"]]
            aktif_uid = s.get("tahap_aktif") if s.get("tahap_aktif") in uids else uids[0]
            ui.judul_kartu("Parameter tahap", "pilih tahap yang ingin diatur")
            pilih_uid = st.radio(
                "Tahap", uids, index=uids.index(aktif_uid), horizontal=True, label_visibility="collapsed",
                format_func=lambda u: judul_slot(uids.index(u), s["tahap"][uids.index(u)]),
                key=f"segmen-tahap-{v}-{zlib.crc32('|'.join(map(str, uids)).encode())}")
            s["tahap_aktif"] = pilih_uid
            i_aktif = uids.index(pilih_uid)
            slot = s["tahap"][i_aktif]
            mid0 = slot["pilihan"][0]
            st.html(f'<div class="ui-kartu-judul" style="margin-top:6px"><span class="h">Tahap {i_aktif + 1} · '
                    f'{ui.esc(rn.MODEL[mid0].nama)}</span>'
                    + (ui.badge("diteruskan: " + TERUSKAN[rn.MODEL[mid0].teruskan], "sim", kecil=True)
                       if not rn.lewati(mid0) else "") + "</div>")
            if len(slot["pilihan"]) == 1:
                _form_model(slot, mid0, i_aktif)
            else:
                for sub, mid in zip(st.tabs([rn.MODEL[x].nama for x in slot["pilihan"]]), slot["pilihan"]):
                    with sub:
                        _form_model(slot, mid, i_aktif)

# ------------------------------------------------------------------ tab ekonomi
with TAB_EKONOMI, ui.kartu("ekonomi"):
    e = sk.ekonomi
    st.html('<div class="ui-kartu-judul"><span class="h">Parameter ekonomi & lingkungan</span>'
            + ui.badge("ASUMSI — ganti dengan data terbaru", "warn", kecil=True) + "</div>"
            '<div class="ui-ket">Hasil ekonomi dihitung ulang seketika tanpa menjalankan WaterTAP lagi.</div>')
    c = st.columns(4)
    sk.ekonomi = ParameterEkonomi(
        kurs_rp_per_usd=c[0].number_input("Kurs (Rp/USD)", 1.0, value=float(e.kurs_rp_per_usd), step=100.0, key=f"kurs_{v}"),
        tarif_listrik_rp_kwh=c[1].number_input("Tarif listrik (Rp/kWh)", 0.0, value=float(e.tarif_listrik_rp_kwh), step=10.0, key=f"tarif_{v}"),
        harga_garam_rp_t=c[2].number_input("Harga garam (Rp/ton)", 0.0, value=float(e.harga_garam_rp_t), step=50_000.0, key=f"hg_{v}"),
        harga_air_rp_m3=c[3].number_input("Harga air tawar (Rp/m³)", 0.0, value=float(e.harga_air_rp_m3), step=500.0, key=f"ha_{v}"),
        faktor_emisi_kg_kwh=c[0].number_input("Faktor emisi listrik (kg CO₂/kWh)", 0.0, value=float(e.faktor_emisi_kg_kwh), step=0.01, key=f"fe_{v}"),
        suku_bunga=c[1].number_input("Suku bunga / diskonto (fraksi)", 0.0, 0.5, float(e.suku_bunga), 0.01, key=f"sb_{v}"),
        umur_tahun=int(c[2].number_input("Umur plant (tahun)", 1, 50, int(e.umur_tahun), key=f"umur_{v}")),
        jam_operasi=c[3].number_input("Jam operasi (jam/tahun)", 1.0, 8760.0, float(e.jam_operasi), 100.0, key=f"jam_{v}"),
        faktor_emisi_panas_kg_kwh=c[0].number_input("Faktor emisi panas (kg CO₂/kWh termal)", 0.0,
                                                    value=float(e.faktor_emisi_panas_kg_kwh), step=0.01, key=f"fep_{v}",
                                                    help="Untuk uap kristalisator. Contoh: boiler gas alam ±0,2–0,25."),
    )
with TAB_EKONOMI:
    ruang_dampak = st.container()

# ---------------------------------------------------------- jalankan
if jalan:
    hasil_semua = []
    with area_run, st.status("Menjalankan rantai WaterTAP…", expanded=True) as status:
        bar = st.progress(0.0)
        with kunci_solver():
            for n, model in enumerate(kombinasi):
                label = label_skenario(model)

                def kemajuan(teks, f, n=n, label=label):
                    bar.progress(min(1.0, (n + f) / len(kombinasi)), text=f"[{n + 1}/{len(kombinasi)}] {label} · {teks}")

                r = rn.jalankan_rantai(sr.konfigurasi_run(s, model), kemajuan, jalankan=s["pelari"])
                hasil_semua.append((label, model, r))
        berhasil = sum(1 for _, _, r in hasil_semua if r.sukses)
        status.update(label=f"{berhasil}/{len(hasil_semua)} skenario berhasil",
                      state="complete" if berhasil else "error")
    s["hasil"], s["tanda_hasil"] = hasil_semua, sr.tanda(s)
    ringkas = [(i, hitung_plant(r, sk.target_nacl_t_thn, k.debit_basis_m3_jam, sk.ekonomi).biaya_bersih_per_t_rp)
               for i, (_, _, r) in enumerate(hasil_semua) if r.sukses and rn.kristal_kg_jam(r) > 0]
    s["terpilih"] = s["terpilih_awal"] = min(ringkas, key=lambda x: x[1])[0] if ringkas else 0
    s["run_ke"] = s.get("run_ke", 0) + 1
    st.rerun()                    # segarkan status langkah di sidebar & strip KPI


def kosong_hasil(teks: str, kunci: str) -> None:
    with ui.kartu(f"kosong-{kunci}"):
        st.html(f'<div class="ui-kosong" style="min-height:260px">{ui.badge("Belum dijalankan", "netral")}'
                f'<div>{ui.esc(teks)}</div></div>')


berubah = bool(s.get("hasil")) and s.get("tanda_hasil") != sr.tanda(s)


# ------------------------------------------------------------------- hasil
def tampil_hasil():
    """Isi tab Hasil; kembalikan (label, model, r, p) skenario terpilih atau None."""
    daftar = s["hasil"]
    if len(daftar) > 1:
        with ui.kartu("banding"):
            ui.judul_kartu("Perbandingan skenario", "★ = biaya bersih terendah")
            baris = []
            for label, _, r in daftar:
                b = {"Skenario": label, "Status": "Berhasil" if r.sukses else f"Gagal: {r.pesan[:60]}"}
                if r.sukses:
                    try:
                        p = hitung_plant(r, sk.target_nacl_t_thn, k.debit_basis_m3_jam, sk.ekonomi)
                        b.update({"Biaya bersih (Rp/t)": p.biaya_bersih_per_t_rp, "Biaya (Rp/t)": p.biaya_per_t_rp,
                                  "Energi (kWh/t)": p.energi_kwh_per_t, "CAPEX (Rp miliar)": p.capex_rp / 1e9,
                                  "Air laut (m³/jam)": p.debit_air_laut_m3_jam, "Air tawar (m³/hari)": p.air_tawar_m3_thn / 365,
                                  "CO₂ (t/thn)": p.co2_t_thn, "Payback (thn)": p.payback_thn,
                                  "Panas (kWh_th/t)": p.energi_panas_kwh_per_t, "Kemurnian (%)": p.kemurnian_persen})
                    except ValueError:
                        pass
                baris.append(b)
            df = pd.DataFrame(baris)
            st.dataframe(df.style.format(precision=1, thousands=".", decimal=",", na_rep="–")
                         .highlight_min(subset=[c for c in ("Biaya bersih (Rp/t)", "Energi (kWh/t)") if c in df],
                                        color=ui.T["ok_bg"]), hide_index=True, width="stretch")
            if "Biaya bersih (Rp/t)" in df:
                g1, g2 = st.columns(2)
                g1.plotly_chart(ui.grafik(px.bar(df, x="Skenario", y="Biaya bersih (Rp/t)", title="Biaya bersih per ton NaCl"),
                                          340), width="stretch")
                g2.plotly_chart(ui.grafik(px.bar(df, x="Skenario", y="Energi (kWh/t)", title="Energi per ton NaCl"), 340),
                                width="stretch")
            s["terpilih"] = st.selectbox(
                "Skenario terpilih (untuk detail, gambar proses, dan laporan)", range(len(daftar)),
                index=min(s["terpilih"], len(daftar) - 1),
                format_func=lambda i: daftar[i][0] + ("  ★ biaya bersih terendah" if i == s.get("terpilih_awal", -1) else ""),
                key=f"terpilih_{v}_{s.get('run_ke', 0)}",
            )

    label, model_terpilih, r = sr.hasil_terpilih(s)
    if not r.sukses:
        ui.spanduk("bad", "Gagal", f"Simulasi skenario {label} gagal", r.pesan)
        st.dataframe(pd.DataFrame([{"Tahap": h.posisi or i + 1, "Model": h.nama_model,
                                    "Status": "Berhasil" if h.sukses else "Gagal", "Pesan": h.pesan}
                                   for i, h in enumerate(r.tahap)]), hide_index=True, width="stretch")
        return None
    try:
        p = hitung_plant(r, sk.target_nacl_t_thn, k.debit_basis_m3_jam, sk.ekonomi)
    except ValueError as exc:
        ui.spanduk("bad", "Tidak lengkap", "Ekonomi plant tidak dapat dihitung", str(exc))
        return None

    neraca = pd.DataFrame(rn.neraca_massa(r))
    maks = float(neraca[["Galat air (%)", "Galat TDS (%)"]].abs().max().max())
    beban = 100 * p.faktor / p.jumlah_train
    isi = (f"{p.jumlah_train} train paralel · beban tiap train {format_angka(beban, 1)} % · galat neraca massa maks "
           f"{format_angka(maks, 3)} %" + (f" · skenario {label}" if len(s['hasil']) > 1 else ""))
    if berubah:
        ui.spanduk("warn", "Perlu dijalankan ulang", "Input berubah sejak run terakhir",
                   "Angka di bawah masih memakai hasil run sebelumnya. Klik Jalankan simulasi untuk memperbarui. " + isi)
    elif maks > 1:
        ui.spanduk("warn", "Periksa neraca", f"Simulasi berhasil, tetapi galat neraca massa {format_angka(maks, 2)} %", isi)
    else:
        ui.spanduk("ok", "Berhasil", f"Simulasi {len([h for h in r.tahap if not rn.lewati(h.model_id)])} tahap berhasil "
                   "dan neraca massa tertutup", isi)

    # ---- KPI utama (selalu dengan pembanding)
    selisih_target = p.garam_t_thn / sk.target_nacl_t_thn - 1
    harga = sk.ekonomi.harga_garam_rp_t
    b_nilai, b_sat = rp_tile(p.biaya_bersih_per_t_rp)
    if harga > 0:
        margin = 1 - p.biaya_bersih_per_t_rp / harga
        pil_biaya = (f"harga garam {rp(harga)}/t · {'margin' if margin >= 0 else 'rugi'} "
                     f"{format_angka(abs(100 * margin), 0)} %")
        st_biaya = "ok" if margin >= 0.1 else "warn" if margin >= 0 else "bad"
    else:
        pil_biaya, st_biaya = "harga garam belum diisi", "netral"
    ui.baris_kpi([
        ui.kpi("Produksi NaCl", format_angka(p.garam_t_thn, 0), "t/tahun",
               f"target {format_angka(sk.target_nacl_t_thn, 0)} · "
               + ("tepat" if abs(selisih_target) < 0.005 else f"{format_angka(100 * selisih_target, 1)} %"),
               "ok" if abs(selisih_target) < 0.005 else "warn"),
        ui.kpi("Biaya bersih per ton NaCl", b_nilai, b_sat + "/t", pil_biaya, st_biaya),
        ui.kpi("Energi spesifik (listrik)", format_angka(p.energi_kwh_per_t, 0), "kWh/t",
               f"+ termal {format_angka(p.energi_panas_kwh_per_t, 0)} kWh/t" if p.energi_panas_kwh_per_t else
               "tanpa energi termal", "netral"),
        ui.kpi("Emisi CO₂", format_angka(p.co2_t_thn / 1000, 1), "ribu t/tahun",
               f"{format_angka(1000 * p.co2_t_thn / p.garam_t_thn, 0)} kg CO₂ per ton NaCl", "netral"),
    ])

    with ui.kartu("rincian"):
        ui.judul_kartu("Rincian plant", "total plant per tahun kecuali disebut lain")
        buangan = p.konsentrat_nf_m3_thn + p.limbah_pretreatment_m3_thn + p.brine_buang_m3_thn
        isi = [
            ("Air tawar", f"{format_angka(p.air_tawar_m3_thn / 365, 0)} m³/hari", None),
            ("Air laut", f"{format_angka(p.debit_air_laut_m3_jam, 0)} m³/jam", f"{p.jumlah_train} train paralel"),
            ("Biaya per ton NaCl", rp(p.biaya_per_t_rp), "Sebelum dikurangi pendapatan air tawar."),
            ("CAPEX", rp(p.capex_rp), None),
            ("Payback sederhana", "–" if p.payback_thn is None else f"{format_angka(p.payback_thn, 1)} tahun", None),
            ("Daya listrik", f"{format_angka(p.daya_mw, 1)} MW", None),
            ("Bittern", f"{format_angka(p.bittern_m3_thn / 365, 0)} m³/hari", None),
            ("Buangan cair", f"{format_angka(buangan / 365, 0)} m³/hari",
             f"Konsentrat NF {format_angka(p.konsentrat_nf_m3_thn / 365, 0)} m³/hari · limbah pretreatment "
             f"(lumpur/backwash) {format_angka(p.limbah_pretreatment_m3_thn / 365, 0)} m³/hari · brine keluar plant "
             f"{format_angka(p.brine_buang_m3_thn / 365, 0)} m³/hari."),
            ("Kemurnian NaCl", "–" if p.kemurnian_persen is None else f"{format_angka(p.kemurnian_persen, 1)} %",
             "Perkiraan kasar: gipsum ikut mengendap + cairan induk yang menempel pada kristal (ASUMSI)."),
            ("Energi termal", f"{format_angka(p.energi_panas_kwh_per_t, 0)} kWh_th/t",
             "Panas untuk kristalisator (uap). Biaya uap sudah termasuk dalam OPEX."),
            ("Panas terpasang", f"{format_angka(p.panas_mw, 1)} MW_th", None),
            ("Luas tambak surya", "–" if p.luas_tambak_ha is None else f"{format_angka(p.luas_tambak_ha, 0)} ha", None),
        ]
        for n in range(0, len(isi), 4):
            for kol, (lb, nl, ket) in zip(st.columns(4), isi[n:n + 4]):
                kol.metric(lb, nl, help=ket)

    # ---- aliran massa + ringkasan
    f = p.faktor
    node, link = ["Air laut"], {"source": [], "target": [], "value": [], "label": [], "color": []}
    TUJUAN = {"air_tawar": "Air tawar", "limbah": "Limbah / konsentrat dibuang", "brine": "Brine keluar plant",
              "bittern": "Bittern", "penguapan": "Penguapan ke atmosfer", "diluat": "Diluat (payau)",
              "proses": "Aliran keluar lain"}
    WARNA_LINK = {"Air tawar": "rgba(8,145,178,.35)", "NaCl (kristal)": "rgba(138,82,0,.45)",
                  "Penguapan ke atmosfer": "rgba(234,88,12,.3)"}

    def _id(n):
        if n not in node:
            node.append(n)
        return node.index(n)

    def _hub(a, b, kg_jam):
        if kg_jam > 0:
            link["source"].append(_id(a))
            link["target"].append(_id(b))
            link["value"].append(kg_jam * f / 1000)
            link["label"].append(f"{format_angka(kg_jam * f / 1000, 1)} t/jam")
            buang = b in ("Limbah / konsentrat dibuang", "Brine keluar plant", "Bittern")
            link["color"].append("rgba(192,57,43,.28)" if buang else WARNA_LINK.get(b, "rgba(11,110,127,.22)"))

    asal = "Air laut"
    for h in r.tahap:
        if rn.lewati(h.model_id):
            continue
        nama = f"{h.posisi} · {rn.MODEL[h.model_id].singkat or h.nama_model.split(' (')[0]}"
        _hub(asal, nama, h.umpan.massa_kg_jam)
        if h.kristal_kg_jam:
            _hub(nama, "NaCl (kristal)", h.kristal_kg_jam)
        lanjut = rn.aliran_ke_tahap_berikut(h) if h is not r.tahap[-1] else None
        for a in (h.produk, h.konsentrat):
            if a is not None and a is not lanjut:
                _hub(nama, TUJUAN.get(a.jenis, a.nama), a.massa_kg_jam)
        if lanjut is not None:
            asal = nama
    kiri, kanan = st.columns([1.8, 1], gap="medium")
    with kiri, ui.kartu("sankey"):
        ui.judul_kartu("Aliran massa plant", "t/jam · total plant")
        fig = go.Figure(go.Sankey(
            node={"label": node, "pad": 18, "thickness": 14, "color": ui.T["accent"], "line": {"width": 0}},
            link={**link, "hovertemplate": "%{source.label} → %{target.label}<br>%{value:.1f} t/jam<extra></extra>"},
        ))
        st.plotly_chart(ui.grafik(fig, 430, legenda_atas=False).update_layout(margin={"l": 4, "r": 4, "t": 8, "b": 4}),
                        width="stretch")
    rinci = pd.DataFrame(p.rincian)
    pendek = {rn.label_tahap(h): f"{h.posisi} · {rn.MODEL[h.model_id].singkat or h.nama_model}" for h in r.tahap}
    with kanan, ui.kartu("ringkasan"):
        ui.judul_kartu("Ringkasan eksekutif")
        kol_biaya = ["Modal tahunan (Rp/t NaCl)", "Listrik (Rp/t NaCl)", "OPEX lain (Rp/t NaCl)"]
        blok = [("Kesimpulan", f"{format_angka(p.garam_t_thn, 0)} t/tahun NaCl dari {format_angka(p.debit_air_laut_m3_jam, 0)} "
                               f"m³/jam air laut dengan {p.jumlah_train} train paralel; air tawar "
                               f"{format_angka(p.air_tawar_m3_thn / 365, 0)} m³/hari, CAPEX {rp(p.capex_rp)}.")]
        if not rinci.empty and all(c in rinci for c in kol_biaya):
            total = rinci[kol_biaya].sum(axis=1)
            jb = int(total.idxmax())
            je = int((rinci["Energi (kWh/t NaCl)"] + rinci["Panas (kWh_th/t NaCl)"]).idxmax())
            blok.append(("Penyumbang terbesar",
                         f"Biaya terbesar di {pendek.get(rinci.loc[jb, 'Tahap'], rinci.loc[jb, 'Tahap'])} ({rp(total[jb])}/t, "
                         f"{format_angka(100 * total[jb] / total.sum(), 0)} % biaya per ton). Energi terbesar di "
                         f"{pendek.get(rinci.loc[je, 'Tahap'], rinci.loc[je, 'Tahap'])}."))
            saran = (f"Biaya bersih di atas harga garam — uji parameter {pendek.get(rinci.loc[jb, 'Tahap'], rinci.loc[jb, 'Tahap'])} di Sensitivitas proses."
                     if harga and p.biaya_bersih_per_t_rp > harga else
                     "Uji ketahanan hasil terhadap tarif listrik, harga garam, dan recovery tahap utama di "
                     "Sensitivitas proses.")
            blok.append(("Rekomendasi", saran))
        ui.ringkasan(blok)
        st.page_link("halaman/analisis.py", label="Buka sensitivitas proses", icon=":material/arrow_forward:")

    # ---- energi & biaya per tahap
    with ui.kartu("energi"):
        ui.judul_kartu("Energi & biaya per tahap", "per ton NaCl")
        g1, g2 = st.columns(2)
        grafik_rinci = rinci.assign(Tahap=rinci["Tahap"].map(lambda x: pendek.get(x, x)))
        energi = grafik_rinci.melt(id_vars="Tahap", value_vars=["Energi (kWh/t NaCl)", "Panas (kWh_th/t NaCl)"],
                            var_name="Jenis", value_name="kWh/t NaCl")
        energi["Jenis"] = energi["Jenis"].map({"Energi (kWh/t NaCl)": "Listrik", "Panas (kWh_th/t NaCl)": "Panas (termal)"})
        with g1:
            ui.label_bagian("Energi per ton NaCl")
            st.plotly_chart(ui.grafik(px.bar(energi, x="Tahap", y="kWh/t NaCl", color="Jenis", barmode="group",
                                             color_discrete_map={"Listrik": "#0B6E7F", "Panas (termal)": "#E8892B"}), 340)
                            .update_layout(margin={"t": 30}), width="stretch")
        biaya = grafik_rinci.melt(id_vars="Tahap", value_vars=["Modal tahunan (Rp/t NaCl)", "Listrik (Rp/t NaCl)",
                                                        "OPEX lain (Rp/t NaCl)"], var_name="Komponen", value_name="Rp/t NaCl")
        biaya["Komponen"] = biaya["Komponen"].str.replace(" (Rp/t NaCl)", "", regex=False)
        with g2:
            ui.label_bagian("Biaya per ton NaCl")
            st.plotly_chart(ui.grafik(px.bar(biaya, x="Tahap", y="Rp/t NaCl", color="Komponen", color_discrete_map={
                "Modal tahunan": "#0B6E7F", "Listrik": "#1FA2B8", "OPEX lain": "#A9CED6"}), 340)
                            .update_layout(margin={"t": 30}), width="stretch")
        with st.expander("Tabel energi & biaya per tahap"):
            st.dataframe(rinci.style.format(precision=2, thousands=".", decimal=","), hide_index=True, width="stretch")

    # ---- aliran & neraca
    baris = []
    for h in r.tahap:
        for a in (h.produk, h.konsentrat):
            if a is None or rn.lewati(h.model_id):
                continue
            baris.append({"Tahap": rn.label_tahap(h), "Aliran": a.nama, "Debit (m³/jam)": a.debit * f,
                          "Air (t/jam)": a.air_kg_jam * f / 1000, "TDS (t/jam)": a.tds_kg_jam * f / 1000,
                          "Konsentrasi (g/L)": a.konsentrasi_g_L, "Fraksi massa TDS (%)": 100 * a.fraksi_massa,
                          "TSS (mg/L)": a.tss_mg_L})
    with ui.kartu("aliran"):
        ui.judul_kartu("Aliran tiap tahap", "total plant")
        st.dataframe(pd.DataFrame(baris).style.format(precision=2, thousands=".", decimal=","), hide_index=True,
                     width="stretch")
        st.download_button("Unduh tabel aliran (CSV)", fu.tabel_ke_csv(baris), file_name="aliran_rantai.csv",
                           mime="text/csv", icon=":material/table:")
    with ui.kartu("neraca"):
        ui.judul_kartu("Pemeriksaan neraca massa", "galat per tahap")
        if maks > 1:
            st.warning(f"Galat neraca massa maksimum {format_angka(maks, 2)} % (> 1 %). Periksa tahap dengan galat terbesar.",
                       icon=":material/warning:")
        else:
            st.success(f"Neraca massa tertutup: galat maksimum {format_angka(maks, 3)} %.", icon=":material/balance:")
        def _pil_galat(nama, x):
            s_ = "ok" if abs(x) < 0.1 else "warn" if abs(x) < 1 else "bad"
            return f'<span class="pil ui-{s_}">{nama} {format_angka(x, 3)}</span>'

        st.html('<div class="hr-grid" style="grid-template-columns:repeat(auto-fit,minmax(150px,1fr))">' + "".join(
            f'<div class="hr-mini"><div class="l">{ui.esc(pendek.get(b_["Tahap"], b_["Tahap"]))}</div>'
            + _pil_galat("air", b_["Galat air (%)"]) + _pil_galat("TDS", b_["Galat TDS (%)"]) + "</div>"
            for b_ in neraca.to_dict("records")) + "</div>")
        with st.expander("Tabel galat neraca massa"):
            st.dataframe(neraca.style.format(precision=3, decimal=","), hide_index=True, width="stretch")

    # ---- detail tiap tahap
    with ui.kartu("detail"):
        ui.judul_kartu("Detail model per tahap", "nilai WaterTAP basis 1 train")
        for i, h in enumerate(r.tahap):
            if rn.lewati(h.model_id):
                continue
            status_h = ":green-badge[Berhasil]" if h.sukses else ":red-badge[Gagal]"
            with st.expander(f"{rn.label_tahap(h)}  {status_h}  :gray[{format_angka(h.waktu_detik, 1)} detik]"):
                if h.pesan:
                    st.caption(h.pesan)
                c = st.columns(4)
                c[0].metric("SEC (WaterTAP)", "–" if h.sec_kwh_m3 is None else f"{format_angka(h.sec_kwh_m3, 2)} kWh/m³")
                c[1].metric("LCOW (WaterTAP)", "–" if h.lcow_usd_m3 is None else f"{format_angka(h.lcow_usd_m3, 3)} USD/m³",
                            help="Dihitung WaterTAP dengan harga listrik bawaan model; ekonomi plant memakai parameter Rupiah.")
                c[2].metric("Modul paralel (basis)", format_angka(h.faktor_skala, 1))
                c[3].metric("Daya (basis)", f"{format_angka(h.daya_kw, 0)} kW")
                for pesan in h.peringatan:
                    st.warning(pesan)
                if h.asumsi:
                    st.caption("ASUMSI: " + "; ".join(h.asumsi))
                keluaran = [e for e in h.keluaran if e["is_output"]]
                if keluaran:
                    st.dataframe(pd.DataFrame([
                        {"Kategori": t(e["output_category"] or "Lainnya"), "Parameter": t(e["name"]),
                         "Nilai": format_angka(e["value"], max(2, int(e["rounding"] or 0))) if e["value"] is not None else "–",
                         "Satuan": t(e["display_units"])} for e in keluaran
                    ]), hide_index=True, width="stretch")
        if sk.asumsi:
            with st.expander("Asumsi skenario"):
                for a in sk.asumsi:
                    st.markdown(f"- {a}")
    return label, model_terpilih, r, p


with TAB_HASIL:
    terpilih = tampil_hasil() if s.get("hasil") else None
    if not s.get("hasil"):
        kosong_hasil("Atur input lalu klik Jalankan simulasi. Hasil teknis, biaya, dan neraca massa tampil di sini.", "hasil")

# ---------------------------------------------------------- isi kotak train & dampak parameter (butuh hasil terpilih)
with ruang_train.container():
    if terpilih:
        p_ = terpilih[3]
        beban_ = 100 * p_.faktor / p_.jumlah_train
        st.html(f'<div class="hr-train"><div class="r"><span>Jumlah train paralel</span><b class="besar">{p_.jumlah_train}</b></div>'
                f'<div class="r"><span>Setara train-basis (F)</span><b>{format_angka(p_.faktor, 2)}</b></div>'
                f'<div class="r"><span>Beban tiap train</span><b>{format_angka(beban_, 1)}%</b></div>'
                f'<div class="hr-bar"><i style="width:{min(beban_, 100):.1f}%"></i></div>'
                f'<div class="r"><span>Air laut total</span><b>{format_angka(p_.debit_air_laut_m3_jam, 0)} m³/jam</b></div></div>')
    else:
        st.html('<div class="hr-train"><div class="r"><span>Jumlah train paralel</span><b class="besar">–</b></div>'
                '<div class="ui-ket">Dihitung setelah simulasi dijalankan.</div></div>')
with ruang_dampak, ui.kartu("dampak"):
    ui.judul_kartu("Dampak langsung parameter", "dari hasil simulasi terpilih" if terpilih else "")
    if terpilih:
        p_ = terpilih[3]
        e_ = sk.ekonomi
        hari = e_.jam_operasi / 24
        st.html('<div class="hr-grid">'
                + _mini("Biaya listrik per ton NaCl", rp(p_.energi_kwh_per_t * e_.tarif_listrik_rp_kwh),
                        f"{format_angka(p_.energi_kwh_per_t, 0)} kWh/t × tarif")
                + _mini("Emisi per ton NaCl", f"{format_angka(1000 * p_.co2_t_thn / p_.garam_t_thn, 0)} kg CO₂",
                        "listrik + panas termal")
                + _mini("Pendapatan garam", rp(e_.harga_garam_rp_t * p_.garam_t_thn) + "/th", "harga × produksi")
                + _mini("Pendapatan air tawar", rp(e_.harga_air_rp_m3 * p_.air_tawar_m3_thn) + "/th",
                        f"air tawar × harga ({format_angka(hari, 0)} hari operasi)")
                + "</div>")
    else:
        st.html('<div class="ui-ket">Jalankan simulasi untuk melihat dampak parameter terhadap biaya listrik, emisi, dan '
                'pendapatan.</div>')

# ---------------------------------------------------------- strip KPI (pratinjau di atas halaman)
with area_strip:
    if terpilih:
        _, _, _, p_ = terpilih
        _strip_hero([
            ("Produksi NaCl", format_angka(p_.garam_t_thn / 1000, 1), "ribu t/thn"),
            ("Biaya bersih", rp_tile(p_.biaya_bersih_per_t_rp)[0], rp_tile(p_.biaya_bersih_per_t_rp)[1] + "/t"),
            ("Energi", format_angka(p_.energi_kwh_per_t, 0), "kWh/t"),
            ("Air tawar", format_angka(p_.air_tawar_m3_thn / 365 / 1000, 1), "ribu m³/hari"),
            ("Train", f"{p_.jumlah_train}", "paralel"),
        ], "Perlu dijalankan ulang" if berubah else "Hasil terbaru", "warn" if berubah else "ok")
    elif s.get("hasil"):
        _strip_hero([("Status", "Gagal", "lihat tab Hasil")], "Gagal", "bad")
    else:
        _strip_hero([("Produksi NaCl", "–", ""), ("Biaya bersih", "–", ""), ("Energi", "–", ""),
                     ("Air tawar", "–", ""), ("Train", "–", "")], "Belum dijalankan", "netral")

# ---------------------------------------------------------- tab flowchart
with TAB_FLOWCHART:
    from core import flowchart as fc

    if s.get("hasil"):
        idx = st.session_state.get(f"terpilih_{v}_{s.get('run_ke', 0)}", s.get("terpilih", 0))
        label_fc, model_fc, r_fc = s["hasil"][min(idx, len(s["hasil"]) - 1)]
        try:
            p_fc = hitung_plant(r_fc, sk.target_nacl_t_thn, k.debit_basis_m3_jam, sk.ekonomi) if r_fc.sukses else None
        except ValueError:
            p_fc = None
        if berubah:
            st.warning("Susunan atau input berubah sejak run terakhir — gambar di bawah memakai hasil run terakhir. "
                       "Klik **Jalankan simulasi** untuk memperbaruinya.", icon=":material/sync_problem:")
        fc.tampilkan(r_fc, p_fc, model_fc, label_fc if len(s["hasil"]) > 1 else None)
    else:
        fc.tampilkan(None, None, sr.model_utama(s))

# ---------------------------------------------------------- tab BOM
with TAB_BOM:
    if not terpilih:
        kosong_hasil("BOM (estimasi CAPEX & OPEX bersumber) tersedia setelah simulasi berhasil dijalankan.", "bom")
    else:
        from core import bom_ui

        label_bom, _, r_bom, _ = terpilih
        if berubah:
            st.warning("Input berubah sejak run terakhir — BOM memakai hasil run terakhir.", icon=":material/sync_problem:")
        _ringkas_bom_fs()
        bom_ui.tampilkan(r_bom, label_bom, sk.ekonomi.jam_operasi, sk.ekonomi.suku_bunga, sk.ekonomi.umur_tahun,
                         sk.target_nacl_t_thn)

# ---------------------------------------------------------- tab laporan & ekspor
with TAB_LAPORAN:
    if not terpilih:
        kosong_hasil("Laporan PDF dan Excel perhitungan tersedia setelah simulasi berhasil dijalankan.", "laporan")
    else:
        label, model_terpilih, r, p = terpilih
        if berubah:
            st.warning("Input berubah sejak run terakhir — laporan dan Excel memakai hasil run terakhir.",
                       icon=":material/sync_problem:")
        kiri, kanan = st.columns(2, gap="medium")
        with kiri, ui.kartu("pdf"):
            ui.judul_kartu("Laporan PDF", "Desalination Plant Result",
                           f"Laporan berbahasa Indonesia untuk skenario {label}. File konfigurasi (.json) ikut "
                           "diunduh agar hasil dapat dihitung ulang persis.")
            judul_proyek = st.text_input("Judul proyek (opsional)", value=s.get("judul_proyek", ""), key="lap_judul")
            penyusun = st.text_input("Disusun oleh (opsional)", value=s.get("penyusun", ""), key="lap_penyusun")
            s["judul_proyek"], s["penyusun"] = judul_proyek, penyusun
            analisis = {n: s.get(n) for n in ("sweep", "tornado") if s.get(n) and s[n].get("label") == label}
            sertakan = False
            if analisis:
                sertakan = st.checkbox(f"Sertakan analisis sensitivitas ({', '.join(analisis)})", value=True)
            if st.button("Buat laporan PDF", type="primary", icon=":material/picture_as_pdf:"):
                from datetime import datetime
                from importlib import metadata

                from core.laporan import DataLaporan, buat_pdf
                from core.versi import VERSI_APLIKASI

                sekarang = datetime.now()
                with st.spinner("Menyusun laporan…"):
                    pdf = buat_pdf(DataLaporan(
                        skenario=sk, label=label, hasil=r, plant=p, versi_aplikasi=VERSI_APLIKASI,
                        versi_watertap=metadata.version("watertap"), disusun_oleh=penyusun, judul_proyek=judul_proyek,
                        sweep=analisis.get("sweep") if sertakan else None,
                        tornado=analisis.get("tornado") if sertakan else None, tanggal=sekarang,
                    ))
                nama_file = f"Desalination_Plant_Result_{sekarang:%Y%m%d_%H%M}"
                s["laporan"] = (pdf, nama_file, ke_json(replace(sk, konfig=sr.konfigurasi_run(s, model_terpilih))))
            if s.get("laporan"):
                pdf, nama_file, konfig_json = s["laporan"]
                d1, d2 = st.columns(2)
                d1.download_button("Unduh PDF", pdf, file_name=f"{nama_file}.pdf", mime="application/pdf",
                                   icon=":material/download:", type="primary", width="stretch")
                d2.download_button("Unduh file input (.json)", konfig_json, file_name=f"{nama_file}.json",
                                   mime="application/json", icon=":material/data_object:", width="stretch")
        with kanan, ui.kartu("excel"):
            ui.judul_kartu("Excel perhitungan equipment", ".xlsx · rumus hidup",
                           "Input, rumus, dan output tiap tahap, jumlah stage & elemen, ekonomi, BOM, dan sumber harga; "
                           f"tiap baris dibandingkan dengan hasil WaterTAP. Skenario: {label}.")
            from core.excel_perhitungan import alasan_tidak_didukung

            alasan_excel = alasan_tidak_didukung(r)
            if alasan_excel:
                st.info(alasan_excel, icon=":material/info:")
            else:
                if st.button("Buat Excel perhitungan", icon=":material/table_view:"):
                    from datetime import datetime

                    from core.excel_perhitungan import buat_excel
                    from core.versi import VERSI_APLIKASI

                    with st.spinner("Menyusun Excel…"):
                        data_excel = buat_excel(r, replace(sk, konfig=sr.konfigurasi_run(s, model_terpilih)), label,
                                                VERSI_APLIKASI)
                    s["excel"] = (data_excel, f"Perhitungan_Equipment_{datetime.now():%Y%m%d_%H%M}", label)
                if s.get("excel") and s["excel"][2] == label:
                    data_excel, nama_excel, _ = s["excel"]
                    st.download_button("Unduh Excel (.xlsx)", data_excel, file_name=f"{nama_excel}.xlsx", type="primary",
                                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                       icon=":material/download:")
    with ui.kartu("konfig"):
        ui.judul_kartu("Konfigurasi simulasi", ".json",
                       "Simpan susunan tahap dan semua input saat ini; muat kembali lewat tombol Preset & file.")
        st.download_button("Unduh konfigurasi (JSON)", ke_json(replace(sk, konfig=sr.konfigurasi_run(s))),
                           file_name="konfigurasi_rantai.json", mime="application/json", icon=":material/save:")
