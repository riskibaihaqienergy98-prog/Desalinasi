"""Design system aplikasi (mengikuti referensi UI "FS Pabrik Garam"): tokens, CSS, dan komponen Streamlit.

Komponen
--------
* `pasang_gaya()`      — CSS global (dipanggil sekali di app.py, berlaku di semua halaman).
* `kepala()`           — PageHeader: breadcrumb, judul h1, keterangan, kolom aksi di kanan.
* `kartu()`            — kartu putih (radius 14, border tipis); `judul_kartu()` untuk h2 kartu.
* `kpi()/baris_kpi()`  — KPI tile: label, angka + satuan, pil pembanding (selalu ada pembanding).
* `badge()`            — StatusBadge ok | warn | bad | netral | sim (status tidak hanya warna, selalu ada teks).
* `spanduk()`          — banner status hasil.
* `strip_kpi()`        — strip KPI ringkas (pratinjau hasil di atas halaman simulasi).
* `ringkasan()`        — ringkasan eksekutif (KESIMPULAN / CATATAN / REKOMENDASI).
* `grafik()`           — tema Plotly sesuai tokens.
* `halaman_kosong()`   — langkah FS yang belum punya logika perhitungan (kartu putih kosong).
"""
from __future__ import annotations

import html
import re

import streamlit as st

# ---------------------------------------------------------------- tokens
T = {
    "ink": "#14212B", "slate": "#5B6B76", "border": "#E3E8EB", "border_input": "#CBD5DA", "surface": "#FFFFFF",
    "canvas": "#F3F6F7", "sidebar": "#0F2A35", "sidebar_aktif": "#1B4453", "sidebar_teks": "#CFE3EA",
    "sidebar_redup": "#8FB0BC", "accent": "#0B6E7F", "accent_tint": "#EAF5F7", "focus": "#CFE6EA",
    "ok_bg": "#E3F3EA", "ok_fg": "#14653D", "warn_bg": "#FFF1D6", "warn_fg": "#8A5200", "warn_border": "#B7791F",
    "bad_bg": "#FCE4E1", "bad_fg": "#A3201A", "netral_bg": "#EEF2F4", "netral_fg": "#3E4C56",
    "sim_bg": "#D8EEF2", "sim_fg": "#08525F", "chart_bad": "#C0392B", "chart_good": "#0B6E7F", "marker": "#8A5200",
}
SERI = ["#0B6E7F", "#3A93A3", "#7DBAC6", "#B6DAE1", "#5B6B76", "#A7B3BA"]
STATUS = ("ok", "warn", "bad", "netral", "sim")

CSS = """
:root{--ink:%(ink)s;--slate:%(slate)s;--border:%(border)s;--border-input:%(border_input)s;--surface:#fff;
--canvas:%(canvas)s;--sidebar:%(sidebar)s;--sidebar-active:%(sidebar_aktif)s;--sidebar-text:%(sidebar_teks)s;
--sidebar-muted:%(sidebar_redup)s;--accent:%(accent)s;--accent-tint:%(accent_tint)s;--focus-ring:%(focus)s;
--ok-bg:%(ok_bg)s;--ok-fg:%(ok_fg)s;--warn-bg:%(warn_bg)s;--warn-fg:%(warn_fg)s;--warn-border:%(warn_border)s;
--bad-bg:%(bad_bg)s;--bad-fg:%(bad_fg)s;--neutral-bg:%(netral_bg)s;--neutral-fg:%(netral_fg)s;
--source-sim-bg:%(sim_bg)s;--source-sim-fg:%(sim_fg)s}
[data-testid="stAppViewContainer"]{font-variant-numeric:tabular-nums}
[data-testid="stHeader"]{background:transparent}
[data-testid="stMainBlockContainer"]{padding:1.5rem 1.75rem 4rem;max-width:1480px}
[data-testid="stMainBlockContainer"] h1{font-size:26px!important;font-weight:700!important;letter-spacing:-.01em;
  color:var(--ink);padding:0!important;line-height:1.25}
[data-testid="stMainBlockContainer"] h2{font-size:20px!important;font-weight:700!important;padding-top:.4rem!important}
[data-testid="stMainBlockContainer"] h3{font-size:16px!important;font-weight:600!important;padding-top:.2rem!important}
/* header halaman */
.ui-jejak{font-size:12.5px;color:var(--slate);margin-bottom:-.55rem}
.ui-sub{font-size:13px;color:var(--slate);margin-top:-.15rem;line-height:1.45}
/* kartu */
[class*="st-key-kartu"]{background:var(--surface);border:1px solid var(--border);border-radius:14px;
  padding:18px 20px 20px;box-shadow:0 1px 2px rgba(20,33,43,.04)}
.ui-kartu-judul{display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap}
.ui-kartu-judul .h{font-size:16px;font-weight:600;color:var(--ink)}
.ui-kartu-judul .k{font-size:12.5px;color:var(--slate)}
.ui-label{font-size:12px;font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:var(--slate)}
.ui-ket{font-size:12.5px;color:var(--slate);line-height:1.5}
/* status */
.ui-pil,.ui-badge{display:inline-block;border-radius:999px;font-weight:600;white-space:nowrap}
.ui-pil{font-size:12px;padding:3px 10px;margin-top:10px}
.ui-badge{font-size:12px;letter-spacing:.05em;text-transform:uppercase;padding:6px 14px;font-weight:700}
.ui-badge.kecil{font-size:11px;padding:3px 9px;letter-spacing:.03em}
.ui-ok{background:var(--ok-bg);color:var(--ok-fg)}.ui-warn{background:var(--warn-bg);color:var(--warn-fg)}
.ui-bad{background:var(--bad-bg);color:var(--bad-fg)}.ui-netral{background:var(--neutral-bg);color:var(--neutral-fg)}
.ui-sim{background:var(--source-sim-bg);color:var(--source-sim-fg)}
/* KPI tile */
.ui-kpi-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(215px,1fr));gap:14px}
.ui-kpi{background:#fff;border:1px solid var(--border);border-radius:14px;padding:16px 18px 14px}
.ui-kpi .lbl{font-size:13px;color:var(--slate)}
.ui-kpi .nilai{font-size:32px;font-weight:700;line-height:1.15;color:var(--ink);margin-top:6px;letter-spacing:-.01em}
.ui-kpi .sat{font-size:14px;font-weight:500;color:var(--slate);margin-left:5px;letter-spacing:0}
/* strip KPI */
.ui-strip{display:flex;align-items:center;gap:26px;background:#fff;border:1px solid var(--border);border-radius:14px;
  padding:12px 20px;flex-wrap:wrap}
.ui-strip .jd{font-size:11px;font-weight:700;letter-spacing:.07em;text-transform:uppercase;color:var(--slate);
  line-height:1.35;max-width:120px}
.ui-strip .it .lbl{font-size:12px;color:var(--slate)}
.ui-strip .it .nl{font-size:22px;font-weight:700;color:var(--ink);line-height:1.2}
.ui-strip .it .sat{font-size:12.5px;font-weight:500;color:var(--slate);margin-left:4px}
.ui-strip .ujung{margin-left:auto}
/* spanduk */
.ui-spanduk{display:flex;gap:18px;align-items:center;background:#fff;border:1px solid var(--border);border-radius:14px;
  padding:16px 20px}
.ui-spanduk .jd{font-weight:600;font-size:15px;color:var(--ink)}
.ui-spanduk .isi{font-size:13.5px;color:var(--slate);margin-top:2px;line-height:1.45}
/* ringkasan eksekutif */
.ui-ringkas .blok+.blok{margin-top:14px}
.ui-ringkas p{margin:3px 0 0;font-size:14px;line-height:1.5;color:var(--ink)}
/* langkah kosong */
.ui-kosong{min-height:460px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;
  color:var(--slate);font-size:13px;text-align:center}
/* tab */
[data-testid="stTabs"] [data-baseweb="tab-list"]{gap:2px;border-bottom:1px solid var(--border)}
[data-testid="stTab"]{padding:10px 14px!important;height:auto!important}
[data-testid="stTab"] p{font-size:14px!important;font-weight:600!important}
/* tombol */
.stButton button,.stDownloadButton button,[data-testid="stPopoverButton"],.stFormSubmitButton button{
  min-height:42px;border-radius:10px;font-weight:600}
.stButton button p,.stDownloadButton button p{font-weight:600}
/* metrik sekunder */
[data-testid="stMetric"]{background:#fff;border:1px solid var(--border);border-radius:12px;padding:12px 14px}
[data-testid="stMetricLabel"] p{font-size:12.5px!important;color:var(--slate)!important}
[data-testid="stMetricValue"]{font-size:21px!important;font-weight:700!important;color:var(--ink)}
/* tabel */
[data-testid="stDataFrame"]{border-radius:10px}
/* radio sebagai segmented control */
[class*="st-key-segmen"] [role="radiogroup"]{gap:0;flex-wrap:wrap;display:inline-flex;width:auto;border:1px solid #D5DEE2;
  border-radius:10px;overflow:hidden;background:#fff}
[class*="st-key-segmen"] [data-testid="stRadioOption"]{border:0;border-right:1px solid #E3E8EB;border-radius:0;
  padding:0 16px;margin:0!important;background:#fff;min-height:44px;align-items:center}
[class*="st-key-segmen"] [data-testid="stRadioOption"]:last-child{border-right:0}
[class*="st-key-segmen"] [data-testid="stRadioOption"]{display:flex!important;align-items:center!important}
[class*="st-key-segmen"] [data-testid="stRadioOption"] p{margin:0!important}
[class*="st-key-segmen"] [data-testid="stRadioOption"]:hover{background:#F4F8F9}
[class*="st-key-segmen"] [data-testid="stRadioOption"][data-selected="true"]{background:#EAF5F7}
[class*="st-key-segmen"] [data-testid="stRadioOption"][data-selected="true"] p{color:#08525F!important}
[class*="st-key-segmen"] [data-testid="stRadioOption"]>div>div:first-child{display:none}
[class*="st-key-segmen"] [data-testid="stRadioOption"] p{font-weight:600;font-size:13.5px}
/* login */
[class*="st-key-kartu-login"]{max-width:440px;margin:8vh auto 0}
/* ---------------- sidebar */
[data-testid="stSidebar"]{min-width:268px!important;max-width:268px!important}
[data-testid="stSidebarUserContent"]{padding-top:0!important}
[data-testid="stSidebarHeader"]{height:1.5rem;min-height:1.5rem;padding-top:.6rem}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] [data-testid="stIconMaterial"]{font-size:22px!important;color:var(--sidebar-muted)!important}
[class*="st-key-lk-"][class*="-aktif"] [data-testid="stIconMaterial"]{color:#fff!important}
[data-testid="stSidebarUserContent"] [data-testid="stVerticalBlock"]{gap:2px}
[data-testid="stSidebar"] hr{border-color:rgba(207,227,234,.14);margin:14px 4px}
.ui-merek{display:flex;gap:12px;align-items:center;padding:0 4px 16px}
.ui-merek .logo{width:40px;height:40px;border-radius:10px;background:var(--accent);display:flex;align-items:center;
  justify-content:center;color:#fff;font-size:21px;font-weight:700;flex:none}
.ui-merek .nm{font-weight:700;color:#fff;font-size:15px;line-height:1.25}
.ui-merek .sb{color:var(--sidebar-muted);font-size:12px}
.ui-sb-label{font-size:11.5px;letter-spacing:.08em;text-transform:uppercase;color:var(--sidebar-muted);margin:4px 6px 6px}
.ui-sb-kaki{font-size:12px;color:var(--sidebar-muted);margin:4px 6px}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]{display:flex!important;align-items:center;gap:10px;
  border-radius:10px;padding:9px 12px;min-height:44px;margin:0}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] p,[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] span{
  color:var(--sidebar-text)!important;font-size:14.5px;font-weight:500}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]:hover{background:rgba(207,227,234,.07)}
[class*="st-key-lk-"][class*="-aktif"] [data-testid="stPageLink-NavLink"]{background:var(--sidebar-active)}
[class*="st-key-lk-"][class*="-aktif"] [data-testid="stPageLink-NavLink"] p{color:#fff!important;font-weight:700}
[class*="st-key-lk-"] [data-testid="stPageLink-NavLink"]::after{content:"";width:8px;height:8px;border-radius:50%%;
  margin-left:auto;flex:none;background:#6B8794}
[class*="st-key-lk-"][class*="-ok"] [data-testid="stPageLink-NavLink"]::after{background:#3DBE7A}
[class*="st-key-lk-"][class*="-warn"] [data-testid="stPageLink-NavLink"]::after{background:#F2B33D}
[class*="st-key-lk-"][class*="-bad"] [data-testid="stPageLink-NavLink"]::after{background:#E5674F}
[class*="st-key-sub-"] [data-testid="stPageLink-NavLink"]{padding:6px 12px 6px 46px;min-height:36px}
[class*="st-key-sub-"] [data-testid="stPageLink-NavLink"] p{font-size:13.5px!important}
[class*="st-key-sub-"][class*="-aktif"] [data-testid="stPageLink-NavLink"] p{color:#fff!important;font-weight:700}
[class*="st-key-sub-"][class*="-aktif"] [data-testid="stPageLink-NavLink"]{background:rgba(207,227,234,.09)}
[class*="st-key-ref-"] [data-testid="stPageLink-NavLink"]{min-height:38px}
[class*="st-key-ref-"] [data-testid="stPageLink-NavLink"] p{font-size:14px!important}
[class*="st-key-ref-"][class*="-aktif"] [data-testid="stPageLink-NavLink"]{background:var(--sidebar-active)}
[data-testid="stSidebar"] .stButton button{background:transparent;color:var(--sidebar-text);
  border:1px solid rgba(207,227,234,.25);min-height:38px}
/* ================= TEMA v3 (mock-up "FS Pabrik Garam") ================= */
[data-testid="stApp"]{background:radial-gradient(900px 460px at 94%% -8%%,rgba(20,184,200,.16),transparent 70%%),
  radial-gradient(720px 420px at -6%% 34%%,rgba(238,143,43,.07),transparent 70%%),#EDF3F6}
[data-testid="stMainBlockContainer"]{padding:1.4rem 1.75rem 4rem}
[data-testid="stMainBlockContainer"] [data-testid="stVerticalBlock"]{gap:1.1rem}
[class*="st-key-kartu"]{border:1px solid #D9E5EA;border-radius:18px;padding:18px 20px 20px;
  box-shadow:0 1px 2px rgba(15,42,53,.05),0 16px 32px -20px rgba(15,42,53,.28)}
[class*="st-key-kartu"] [data-testid="stVerticalBlock"]{gap:.8rem}
.ui-kartu-judul{align-items:center}
.ui-kartu-judul .h{display:inline-flex;align-items:center;gap:10px;font-size:16.5px;font-weight:700;letter-spacing:-.005em;color:#0F1F2A}
.ui-kartu-judul .t{display:inline-flex;align-items:center;gap:10px}
.ui-kartu-judul .t::before{content:"";flex:0 0 5px;width:5px;height:18px;border-radius:3px;background:linear-gradient(180deg,#1FC3D4,#0B6E7F)}
.ui-kartu-judul .k{font-size:12.5px;color:#566A76}
.ui-ket{color:#566A76}
.ui-label{color:#0B6E7F;letter-spacing:.09em;font-weight:700}
.ui-badge,.ui-pil{box-shadow:inset 0 0 0 1px rgba(15,42,53,.07)}
.ui-ok{background:#DAF4E6;color:#0E6B3E}.ui-warn{background:#FFEDCB;color:#8A4B00}.ui-bad{background:#FFDFDA;color:#A3201A}
.ui-netral{background:#E8EEF2;color:#364853}.ui-sim{background:#D3EFF4;color:#075A68}
/* KPI */
.ui-kpi-grid{display:flex;flex-wrap:wrap}.ui-kpi-grid>.ui-kpi{flex:1 1 170px}
.ui-kpi{border:1px solid #D9E5EA;border-radius:18px;padding:14px 16px;
  box-shadow:0 1px 2px rgba(15,42,53,.05),0 16px 32px -20px rgba(15,42,53,.28)}
.ui-kpi .lbl{font-size:12.5px;color:#566A76}
.ui-kpi .nilai{font-size:25px;margin-top:4px;white-space:nowrap}
.ui-kpi .sat{font-size:12.5px;white-space:nowrap;display:inline-block}
.ui-kpi .ket{font-size:12.5px;color:#566A76;margin-top:6px;line-height:1.4}
/* catatan status penuh (di bawah KPI) */
.ui-status{border-radius:12px;padding:10px 16px;font-size:13.5px;line-height:1.5;box-shadow:inset 0 0 0 1px rgba(15,42,53,.06)}
/* tombol */
.stButton button,.stDownloadButton button,[data-testid="stPopoverButton"],.stFormSubmitButton button{border-radius:12px;
  border:1px solid #C9D9E0;box-shadow:0 1px 2px rgba(15,42,53,.07);transition:transform .15s ease,box-shadow .15s ease,border-color .15s ease}
.stButton button:hover:not(:disabled),.stDownloadButton button:hover,[data-testid="stPopoverButton"]:hover{border-color:#0B6E7F;color:#0B6E7F;
  box-shadow:0 8px 16px -8px rgba(11,110,127,.45);transform:translateY(-1px)}
.stButton button[kind="primary"],.stDownloadButton button[kind="primary"],.stFormSubmitButton button[kind="primaryFormSubmit"]{
  background:linear-gradient(135deg,#12A0B4 0%%,#0B6E7F 55%%,#095C6B 100%%);border-color:#095C6B;color:#fff;
  box-shadow:0 8px 18px -8px rgba(11,110,127,.8)}
.stButton button[kind="primary"]:hover:not(:disabled),.stDownloadButton button[kind="primary"]:hover{color:#fff;filter:brightness(1.07)}
/* input angka & teks */
[data-testid="stNumberInputContainer"],[data-testid="stTextInputRootElement"],[data-baseweb="select"]>div,[data-testid="stDateInput"] [data-baseweb="input"]{
  border-radius:12px!important;border-color:#C9D9E0!important;background:#fff!important}
[data-testid="stNumberInputContainer"] input{font-weight:600;font-size:14.5px}
[data-testid="stNumberInputContainer"] button{background:#F1F7F9!important;border-left:1px solid #E3E8EB!important;width:40px}
[data-testid="stNumberInputContainer"] button:hover{background:#D3EFF4!important;color:#075A68!important}
[data-testid="stWidgetLabel"] p{font-size:13px;font-weight:500;color:#14212B}
/* tabel & metrik */
[data-testid="stDataFrame"],[data-testid="stDataEditor"]{border:1px solid #D9E5EA;border-radius:14px;overflow:hidden}
[data-testid="stMetric"]{border:1px solid #D9E8EC;border-radius:14px;background:linear-gradient(180deg,#FFFFFF,#F4FAFB)}
[data-testid="stExpander"] details{border:1px solid #D9E5EA;border-radius:12px;background:#fff}
/* tab biasa (bukan tab bernomor) */
[data-testid="stTab"][aria-selected="true"]{background:#EAF6F8;border-radius:10px 10px 0 0}
[data-testid="stTab"]:hover{background:#EAF5F7}
/* ---------------- sidebar v3 */
[data-testid="stSidebar"]{background:linear-gradient(185deg,#0A2430 0%%,#0E3442 55%%,#0D4350 100%%)!important;
  box-shadow:inset -1px 0 0 rgba(255,255,255,.06);min-width:272px!important;max-width:272px!important}
[data-testid="stSidebar"]>div{background:transparent!important}
[data-testid="stSidebarContent"]{padding:0!important}
[data-testid="stSidebarUserContent"]{padding:0 4px 24px!important}
.ui-merek{flex-direction:column;align-items:flex-start;gap:10px;padding:0 6px 16px}
.ui-merek .baris{display:flex;align-items:center;gap:11px}
.ui-merek .nama{font-size:23px;font-weight:600;letter-spacing:.14em;line-height:1;color:#fff}
.ui-merek .nama span{color:#5FD0E0}
.ui-merek .sb{color:#8FB0BC;font-size:12px;line-height:1.3}
.ui-sb-label{color:#8FB0BC;font-size:11px;letter-spacing:.08em;margin:0 10px 6px}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]{padding:8px 10px;min-height:44px;border-radius:8px;gap:10px}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] p{font-size:14px!important;font-weight:500}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]:hover{background:rgba(255,255,255,.08)!important}
[class*="st-key-lk-"] [data-testid="stPageLink-NavLink"]::before{width:24px;height:24px;flex:0 0 24px;border-radius:50%%;
  border:1.5px solid #6F8C98;font-size:12px;color:#CFE3EA;display:flex;align-items:center;justify-content:center;box-sizing:border-box}
[class*="st-key-lk-1-"] [data-testid="stPageLink-NavLink"]::before{content:"1"}
[class*="st-key-lk-2-"] [data-testid="stPageLink-NavLink"]::before{content:"2"}
[class*="st-key-lk-3-"] [data-testid="stPageLink-NavLink"]::before{content:"3"}
[class*="st-key-lk-4-"] [data-testid="stPageLink-NavLink"]::before{content:"4"}
[class*="st-key-lk-5-"] [data-testid="stPageLink-NavLink"]::before{content:"5"}
[class*="st-key-lk-6-"] [data-testid="stPageLink-NavLink"]::before{content:"6"}
[class*="st-key-lk-7-"] [data-testid="stPageLink-NavLink"]::before{content:"7"}
[class*="st-key-lk-8-"] [data-testid="stPageLink-NavLink"]::before{content:"8"}
[class*="st-key-lk-9-"] [data-testid="stPageLink-NavLink"]::before{content:"9"}
[class*="st-key-lk-"] [data-testid="stPageLink-NavLink"]::after{width:9px;height:9px;flex:0 0 9px}
[class*="st-key-lk-"][class*="-ok"] [data-testid="stPageLink-NavLink"]::after{background:#3FB27F}
[class*="st-key-lk-"][class*="-aktif"] [data-testid="stPageLink-NavLink"]{
  background:linear-gradient(90deg,rgba(20,184,200,.28),rgba(20,184,200,.08))!important;box-shadow:inset 3px 0 0 #3FD3E2}
[class*="st-key-lk-"][class*="-aktif"] [data-testid="stPageLink-NavLink"]::before{border-color:#5FC0D1;color:#fff}
[class*="st-key-lk-"][class*="-aktif"] [data-testid="stPageLink-NavLink"] p{font-weight:600}
[class*="st-key-sub-"] [data-testid="stPageLink-NavLink"]{padding:6px 10px 6px 44px;min-height:40px}
[class*="st-key-sub-"] [data-testid="stPageLink-NavLink"]::before{content:"";width:13px;height:13px;flex:0 0 13px;border-radius:50%%;
  border:1.8px solid #CFE3EA;box-sizing:border-box;margin:0 3px 0 2px}
[class*="st-key-sub-"] [data-testid="stPageLink-NavLink"] p{font-size:13.5px!important}
[class*="st-key-sub-"][class*="-aktif"] [data-testid="stPageLink-NavLink"]{
  background:linear-gradient(90deg,rgba(20,184,200,.24),rgba(20,184,200,.06))!important;box-shadow:inset 3px 0 0 #3FD3E2}
[class*="st-key-sub-"][class*="-aktif"] [data-testid="stPageLink-NavLink"] p{color:#fff!important;font-weight:600}
[data-testid="stSidebar"] hr{border-color:#244955;margin:12px 6px}
[class*="st-key-lk-"] [data-testid="stPageLink-NavLink"] span:has([data-testid="stIconMaterial"]),
[class*="st-key-sub-"] [data-testid="stPageLink-NavLink"] span:has([data-testid="stIconMaterial"]),
[class*="st-key-lk-"] [data-testid="stIconMaterial"],[class*="st-key-sub-"] [data-testid="stIconMaterial"],
[class*="st-key-lk-"] [data-testid="stPageLink-NavLink"] img,[class*="st-key-sub-"] [data-testid="stPageLink-NavLink"] img{display:none!important}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] *{white-space:normal!important;overflow:visible!important;
  text-overflow:clip!important}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] p{line-height:1.25}
[data-testid="stSidebar"] [data-testid="stPageLink"],[data-testid="stSidebar"] [data-testid="stPageLink"] div{width:100%%}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"]{width:100%%;box-sizing:border-box}
[data-testid="stSidebar"] [data-testid="stPageLink-NavLink"] span:has([data-testid="stMarkdownContainer"]){flex:1 1 auto;min-width:0}
.ui-merek .baris img{width:42px;height:42px;flex:0 0 42px}
/* input angka gaya mock-up: tanpa tombol +/- */
[data-testid="stMain"] [data-testid="stNumberInputContainer"] button{display:none!important}
.ui-sb-kaki{font-size:12px;color:#8FB0BC;margin:2px 10px 8px}
[data-testid="stSidebar"] .stButton button{border:1px solid #3A5C69;color:#fff;margin-left:6px;box-shadow:none}
/* ---------------- hero halaman (semua langkah) */
[class*="st-key-hero-"]{position:relative;overflow:hidden;border-radius:22px;padding:22px 26px 24px;gap:14px;
  background:linear-gradient(120deg,#0A2430 0%%,#0B5566 52%%,#0E93A7 100%%);box-shadow:0 24px 44px -26px rgba(11,85,102,.85)}
[class*="st-key-hero-"]::after{content:"";position:absolute;right:-90px;top:-110px;width:360px;height:360px;border-radius:50%%;
  background:radial-gradient(circle,rgba(255,255,255,.2),transparent 68%%);pointer-events:none}
[class*="st-key-hero-"] [data-testid="stVerticalBlock"]{gap:10px}
.hr-jejak{font-size:12.5px;color:rgba(230,244,247,.85)}
[class*="st-key-hero-"] h1{color:#fff!important;font-size:28px!important;margin:-4px 0 -8px!important}
.hr-sub{font-size:13.5px;color:rgba(230,244,247,.92);line-height:1.5;max-width:860px}
.hr-sub b{color:#fff}
[class*="st-key-hero-"] .stButton button,[class*="st-key-hero-"] .stDownloadButton button{background:#fff;color:#0F2A35;border:none}
[class*="st-key-hero-"] .stButton button *,[class*="st-key-hero-"] .stDownloadButton button *{color:#0F2A35}
[class*="st-key-hero-"] .stButton button[kind="primary"],[class*="st-key-hero-"] .stDownloadButton button[kind="primary"]{
  background:linear-gradient(135deg,#12A0B4 0%%,#0B6E7F 55%%,#095C6B 100%%);border:1px solid rgba(255,255,255,.35)}
[class*="st-key-hero-"] .stButton button[kind="primary"] *,[class*="st-key-hero-"] .stDownloadButton button[kind="primary"] *{color:#fff}
[class*="st-key-hero-"] .stButton button:disabled,[class*="st-key-hero-"] .stDownloadButton button:disabled{opacity:.92;
  background:#fff!important;border:none!important;cursor:default}
[class*="st-key-hero-"] .stButton button:disabled *,[class*="st-key-hero-"] .stDownloadButton button:disabled *{color:#0F2A35!important}
[class*="st-key-hero-"] [data-testid="stPopoverButton"]{background:rgba(255,255,255,.07)!important;border:1px solid rgba(255,255,255,.35)!important}
[class*="st-key-hero-"] [data-testid="stPopoverButton"] *{color:#fff!important}
/* segmen versi di hero: grup putih, versi aktif tint */
[class*="st-key-versi-"]{background:#fff;border-radius:10px;padding:0;gap:0!important;flex:0 0 auto!important;width:auto!important;overflow:hidden}
[class*="st-key-versi-"] [data-testid="stPageLink-NavLink"]{min-height:44px;padding:0 16px;border-radius:0;margin:0;border-right:1px solid #E3E8EB}
[class*="st-key-versi-"] [data-testid="stPageLink-NavLink"] p{color:#14212B!important;font-weight:600;font-size:13.5px}
[class*="st-key-versi-"] [class*="st-key-va-"] [data-testid="stPageLink-NavLink"]{background:#EAF5F7}
[class*="st-key-versi-"] [class*="st-key-va-"] [data-testid="stPageLink-NavLink"] p{color:#08525F!important}
.hr-status{display:inline-block;font-size:12px;font-weight:700;letter-spacing:.04em;text-transform:uppercase;border-radius:999px;padding:5px 12px}
"""


def esc(x) -> str:
    return html.escape(str(x), quote=True)


def pasang_gaya() -> None:
    st.html(f"<style>{CSS % T}</style>")


def _html(isi: str) -> None:
    st.html(isi)


# ---------------------------------------------------------------- header & kartu
def teks_tebal(s: str) -> str:
    """Escape lalu ubah **x** menjadi <b>x</b> (untuk keterangan header)."""
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", esc(s))


def kepala(judul: str, sub: str = "", jejak: str = "Proyek / Desalinasi air laut → NaCl", aksi: bool = False,
           kunci: str | None = None):
    """Header halaman gaya mock-up (hero gelap): breadcrumb, judul h1, keterangan. Bila `aksi`, kembalikan baris
    horizontal di dalam hero untuk tombol aksi."""
    nama = kunci or re.sub(r"[^a-z0-9]+", "-", judul.lower()).strip("-")
    with st.container(key=f"hero-{nama}"):
        _html(f'<div class="hr-jejak">{esc(jejak)}</div>')
        st.title(judul, anchor=False)
        if sub:
            _html(f'<div class="hr-sub">{teks_tebal(sub)}</div>')
        return st.container(horizontal=True, gap="small", vertical_alignment="center") if aksi else None


def status(teks: str, status_: str = "ok") -> None:
    """Catatan status selebar halaman (mis. di bawah baris KPI)."""
    _html(f'<div class="ui-status ui-{status_ if status_ in STATUS else "netral"}">{teks_tebal(teks)}</div>')


def kartu(kunci: str):
    """Kartu putih (container ber-key 'kartu-…' yang diberi gaya CSS)."""
    return st.container(key=f"kartu-{kunci}")


def judul_kartu(judul: str, kanan: str = "", ket: str = "") -> None:
    teks = (f'<div class="ui-kartu-judul"><span class="h"><span class="t">{esc(judul)}</span></span>'
            + (f'<span class="k">{esc(kanan)}</span>' if kanan else "") + "</div>")
    if ket:
        teks += f'<div class="ui-ket" style="margin-top:2px">{esc(ket)}</div>'
    _html(teks)


def label_bagian(teks: str) -> None:
    _html(f'<div class="ui-label">{esc(teks)}</div>')


# ---------------------------------------------------------------- status & KPI
def badge(teks: str, status: str = "netral", kecil: bool = False) -> str:
    status = status if status in STATUS else "netral"
    return f'<span class="ui-badge ui-{status}{" kecil" if kecil else ""}">{esc(teks)}</span>'


def kpi(label: str, nilai: str, satuan: str = "", pil: str | None = None, status: str = "netral") -> str:
    return (f'<div class="ui-kpi"><div class="lbl">{esc(label)}</div><div class="nilai">{esc(nilai)}'
            + (f'<span class="sat">{esc(satuan)}</span>' if satuan else "") + "</div>"
            + ((f'<span class="ui-pil ui-{"netral" if status == "abu" else status}">{esc(pil)}</span>' if status != "netral" else
                f'<div class="ket">{esc(pil)}</div>') if pil else "") + "</div>")


def baris_kpi(tiles: list[str]) -> None:
    _html(f'<div class="ui-kpi-grid">{"".join(tiles)}</div>')


def spanduk(status: str, teks_badge: str, judul: str, isi: str = "") -> None:
    _html(f'<div class="ui-spanduk">{badge(teks_badge, status)}<div><div class="jd">{esc(judul)}</div>'
          + (f'<div class="isi">{esc(isi)}</div>' if isi else "") + "</div></div>")


def strip_kpi(judul: str, item: list[tuple[str, str, str]], teks_badge: str, status: str) -> None:
    isi = "".join(f'<div class="it"><div class="lbl">{esc(lb)}</div><div class="nl">{esc(nl)}'
                  f'<span class="sat">{esc(st_)}</span></div></div>' for lb, nl, st_ in item)
    _html(f'<div class="ui-strip"><div class="jd">{esc(judul)}</div>{isi}'
          f'<div class="ujung">{badge(teks_badge, status, kecil=True)}</div></div>')


def ringkasan(blok: list[tuple[str, str]]) -> None:
    _html('<div class="ui-ringkas">' + "".join(
        f'<div class="blok"><div class="ui-label">{esc(j)}</div><p>{esc(t)}</p></div>' for j, t in blok) + "</div>")


# ---------------------------------------------------------------- grafik
def grafik(fig, tinggi: int | None = None, legenda_atas: bool = True):
    """Tema Plotly sesuai tokens (font, warna seri, latar putih, grid halus)."""
    fig.update_layout(
        font={"family": "Inter, system-ui, sans-serif", "size": 12.5, "color": T["ink"]},
        paper_bgcolor="#ffffff", plot_bgcolor="#ffffff", colorway=SERI,
        title_font={"size": 15, "color": T["ink"]}, margin={"l": 10, "r": 10, "t": 48, "b": 10},
        hoverlabel={"font": {"family": "Inter, system-ui, sans-serif"}},
    )
    if legenda_atas:
        fig.update_layout(legend={"orientation": "h", "yanchor": "bottom", "y": 1.0, "xanchor": "left", "x": 0,
                                  "title": None})
    fig.update_xaxes(showgrid=False, linecolor=T["border"], tickfont={"color": T["slate"]})
    fig.update_yaxes(gridcolor="#EDF1F3", zerolinecolor=T["border"], tickfont={"color": T["slate"]})
    if tinggi:
        fig.update_layout(height=tinggi)
    return fig


# ---------------------------------------------------------------- halaman langkah FS yang belum aktif
def halaman_kosong(nomor: int, judul: str) -> None:
    kepala(judul, f"Langkah {nomor} dari 9", jejak=f"Proyek / Desalinasi air laut → NaCl / Langkah {nomor}")
    with kartu(f"kosong-{nomor}"):
        _html(f'<div class="ui-kosong">{badge("Belum diisi", "netral")}'
              '<div>Langkah ini belum aktif — isi akan ditambahkan kemudian.</div></div>')
