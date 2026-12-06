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
[class*="st-key-segmen"] [role="radiogroup"]{gap:6px;flex-wrap:wrap}
[class*="st-key-segmen"] [data-testid="stRadioOption"]{border:1px solid var(--border-input);border-radius:10px;
  padding:8px 14px;margin:0!important;background:#fff;min-height:40px;align-items:center}
[class*="st-key-segmen"] [data-testid="stRadioOption"]:hover{border-color:var(--accent)}
[class*="st-key-segmen"] [data-testid="stRadioOption"][data-selected="true"]{background:var(--sidebar);border-color:var(--sidebar)}
[class*="st-key-segmen"] [data-testid="stRadioOption"][data-selected="true"] p{color:#fff!important}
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
"""


def esc(x) -> str:
    return html.escape(str(x), quote=True)


def pasang_gaya() -> None:
    st.html(f"<style>{CSS % T}</style>")


def _html(isi: str) -> None:
    st.html(isi)


# ---------------------------------------------------------------- header & kartu
def kepala(judul: str, sub: str = "", jejak: str = "Proyek / Desalinasi air laut → NaCl", aksi: bool = False):
    """PageHeader. Bila `aksi`, kembalikan kolom kanan untuk tombol aksi."""
    kiri, kanan = (st.columns([1.55, 1], vertical_alignment="bottom") if aksi else (st.container(), None))
    with kiri:
        _html(f'<div class="ui-jejak">{esc(jejak)}</div>')
        st.title(judul, anchor=False)
        if sub:
            _html(f'<div class="ui-sub">{esc(sub)}</div>')
    return kanan


def kartu(kunci: str):
    """Kartu putih (container ber-key 'kartu-…' yang diberi gaya CSS)."""
    return st.container(key=f"kartu-{kunci}")


def judul_kartu(judul: str, kanan: str = "", ket: str = "") -> None:
    teks = (f'<div class="ui-kartu-judul"><span class="h">{esc(judul)}</span>'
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
            + (f'<span class="ui-pil ui-{status}">{esc(pil)}</span>' if pil else "") + "</div>")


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
    kepala(judul, f"Langkah {nomor} dari 8", jejak=f"Proyek / Desalinasi air laut → NaCl / Langkah {nomor}")
    with kartu(f"kosong-{nomor}"):
        _html(f'<div class="ui-kosong">{badge("Belum diisi", "netral")}'
              '<div>Langkah ini belum aktif — logika perhitungannya belum tersedia.</div></div>')
