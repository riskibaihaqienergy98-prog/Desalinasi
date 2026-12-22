"""Komponen HTML kecil bergaya mock-up FS: pita kelompok tabel, baris batang, tabel dengan batang porsi,
strip ringkasan, legenda donut. Semua teks di-escape; warna dari tokens core.ui."""
from __future__ import annotations

import base64

import streamlit as st

from core import ui

esc = ui.esc

CSS = """
.fk-pita{display:flex;align-items:center;gap:10px;padding:9px 14px;border-left:4px solid var(--c);background:var(--b);
  border-radius:8px;margin:6px 0 2px;font-size:13px}
.fk-pita .j{font-weight:700;letter-spacing:.04em;text-transform:uppercase;color:var(--c)}
.fk-pita .s{color:#3E4C56}.fk-pita .k{margin-left:auto;color:#3E4C56}
.fk-batang{display:grid;grid-template-columns:minmax(120px,1.1fr) 3fr auto;gap:6px 14px;align-items:center;font-size:13px}
.fk-batang .l{color:#14212B}.fk-batang .v{text-align:right;font-weight:600;white-space:nowrap}
.fk-batang .t{height:10px;border-radius:6px;background:#EDF1F3;overflow:hidden}
.fk-batang .t i{display:block;height:100%;border-radius:6px}
.fk-tab{width:100%;border-collapse:separate;border-spacing:0;font-size:13px;border:1px solid #E3E8EB;border-radius:10px;overflow:hidden}
.fk-tab th{background:#EEF5F7;color:#2F4C59;font-weight:600;text-align:left;padding:9px 12px}
.fk-tab td{padding:8px 12px;border-top:1px solid #EDF1F3}
.fk-tab td.n,.fk-tab th.n{text-align:right;white-space:nowrap}
.fk-tab tr.tot td{background:#F2F6F7;font-weight:700}
.fk-tab .bar{display:flex;align-items:center;gap:8px}.fk-tab .bar .t{flex:1;height:7px;border-radius:5px;background:#EDF1F3;overflow:hidden}
.fk-tab .bar .t i{display:block;height:100%;border-radius:5px}.fk-tab .bar span{min-width:46px;text-align:right;color:#5B6B76}
.fk-tab .ket{color:#5B6B76;font-size:12px;margin-left:4px}
.fk-subtot{display:flex;gap:18px;align-items:center;background:#F2F6F7;border:1px solid #E3E8EB;border-radius:10px;padding:9px 14px;
  font-weight:700;font-size:13px;color:#14212B;margin:-4px 0 6px}
.fk-subtot span:first-child{flex:1}.fk-subtot .n{min-width:110px;text-align:right;white-space:nowrap}
.fk-chipk .ui-badge{text-transform:none;letter-spacing:0;font-weight:600}
.fk-a3{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
@media (max-width:1100px){.fk-a3{grid-template-columns:repeat(2,minmax(0,1fr))}}
.fk-a3>div{border:1px solid #E3EBEE;border-radius:12px;padding:12px 14px;background:#fff}
.fk-a3>div.b{background:#EEF8FA;border-color:#9FD3DD}.fk-a3>div.k{background:#FFF7E6;border-color:#F2D08A}
.fk-a3>div.g{background:#F3FAF6;border-color:#A9DCBC}
.fk-chips{display:flex;flex-wrap:wrap;gap:8px}.fk-chips .ui-badge{text-transform:none;letter-spacing:0;font-weight:600}
.fk-scroll{overflow-x:auto;border:1px solid #E3E8EB;border-radius:10px}.fk-scroll .fk-tab{border:0;border-radius:0;width:max-content;min-width:100%}
.fk-scroll .fk-tab td:first-child,.fk-scroll .fk-tab th:first-child{position:sticky;left:0;background:#fff;z-index:1;min-width:230px}
.fk-scroll .fk-tab th:first-child{background:#EEF5F7}.fk-scroll .fk-tab td.n{min-width:84px}
.fk-scroll .fk-tab tr.tot td{background:#EAF4F6;font-weight:700}
.fk-tab tr.kew td,.fk-scroll .fk-tab tr.kew td:first-child{background:#FFF7E6;font-weight:700}
.fk-tab tr.dscr td,.fk-scroll .fk-tab tr.dscr td:first-child{background:#FDE9E6;font-weight:700}
.st-key-versi-pola{border:1px solid #D5DEE2;margin:2px 0 6px}
[class*="st-key-asf-"]{border:1px solid #E3E8EB;border-radius:12px;padding:12px 14px;position:relative;gap:8px!important;background:#fff}
[class*="st-key-asf-"] .asf-h{display:flex;justify-content:space-between;align-items:flex-start;gap:8px;min-height:24px}
[class*="st-key-asf-"] .asf-h b{font-size:13.5px;color:#14212B;line-height:1.3}
[class*="st-key-asf-"] .asf-h .ui-badge{text-transform:none;letter-spacing:0;font-weight:600;flex:0 0 auto}
[class*="st-key-asf-"] .asf-sat{position:absolute;right:14px;top:44px;font-size:12.5px;color:#5B6B76;z-index:2;pointer-events:none}
[class*="st-key-asf-"] .asf-k{font-size:12.5px;color:#5B6B76}
[class*="st-key-asf-"] [data-testid="stNumberInputStepDown"],[class*="st-key-asf-"] [data-testid="stNumberInputStepUp"]{display:none}
[class*="st-key-asf-"] input:disabled{-webkit-text-fill-color:#14212B;color:#14212B;background:#F4F7F8}
.fk-donut .fk-leg.np{grid-template-columns:auto 1fr auto}
.fk-audit td{vertical-align:middle}.fk-audit td.lk{color:#5B6B76;min-width:170px;max-width:240px;overflow-wrap:anywhere}
.fk-audit td:nth-child(2){min-width:130px}.fk-audit td:nth-child(4){min-width:300px}.fk-audit .fk-pil{white-space:nowrap}
.fk-audit td.n{white-space:nowrap}
.fk-audit .neg{color:#A3201A}.fk-audit .pos{color:#1A6B44}.fk-audit .nol{color:#5B6B76}
.fk-pil.warn{background:#FFEDCB;color:#8A4B00}.fk-pil.sim{background:#D3EFF4;color:#075A68}
[class*="st-key-pilih-"] [role="radiogroup"]{gap:8px;flex-wrap:wrap}
[class*="st-key-pilih-"] [data-testid="stRadioOption"]{border:1px solid #C9D9E0;border-radius:10px;padding:0 14px;margin:0!important;
  background:#fff;min-height:44px;align-items:center}
[class*="st-key-pilih-"] [data-testid="stRadioOption"]>div>div:first-child{display:none}
[class*="st-key-pilih-"] [data-testid="stRadioOption"] p{font-weight:600;font-size:13.5px;color:#14212B}
[class*="st-key-pilih-"] [data-testid="stRadioOption"],[class*="st-key-pilkartu"] [data-testid="stRadioOption"]{display:flex!important;align-items:center!important}
[class*="st-key-pilih-"] [data-testid="stRadioOption"] p,[class*="st-key-pilkartu"] [data-testid="stRadioOption"] p{margin:0!important}
[class*="st-key-pilih-"] [data-testid="stRadioOption"]:hover{border-color:#7DBEC9}
[class*="st-key-pilih-"] [data-testid="stRadioOption"][data-selected="true"]{background:#EAF5F7;border-color:#0B6E7F}
[class*="st-key-pilih-"] [data-testid="stRadioOption"][data-selected="true"] p{color:#08525F!important}
[class*="st-key-pilih-gelap"] [data-testid="stRadioOption"][data-selected="true"]{background:#0B2E3A;border-color:#0B2E3A}
[class*="st-key-pilih-gelap"] [data-testid="stRadioOption"][data-selected="true"] p{color:#fff!important}
.fk-vd{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
.fk-vd>div{background:#fff;border:1px solid #D9E5EA;border-left:5px solid #1F8A5B;border-radius:18px;padding:16px 22px;
  box-shadow:0 1px 2px rgba(15,42,53,.05),0 16px 32px -20px rgba(15,42,53,.28)}
.fk-vd>div.bad{border-left-color:#C0392B}
.fk-vd .hd{display:flex;justify-content:space-between;align-items:center;gap:10px}
.fk-vd .hd>span{font-size:12px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;color:#0B6E7F}
.fk-vd .st{display:flex;gap:26px;margin:10px 0 8px;flex-wrap:wrap}.fk-vd .st span{display:block;font-size:12.5px;color:#5B6B76}
.fk-vd .st b{font-size:28px;font-weight:700;color:#14212B;line-height:1.2}.fk-vd .st b.ok{color:#1A6B44}.fk-vd .st b.bad{color:#A3201A}
.fk-vd .ds{font-size:12.5px;color:#5B6B76;line-height:1.5}
.fk-pil{display:inline-block;padding:2px 10px;border-radius:999px;font-weight:600;font-size:12.5px}
.fk-pil.ok{background:#DAF4E6;color:#0E6B3E}.fk-pil.bad{background:#FFDFDA;color:#A3201A}.fk-pil.netral{background:#E8EEF2;color:#364853}
.fk-ind td.kr{color:#5B6B76}
.fk-kumket{font-size:13px;color:#14212B}.fk-kumket span{margin-left:22px}
.fk-tor{display:grid;grid-template-columns:110px 1fr 1fr;gap:8px 6px;align-items:center;font-size:13px}
.fk-tor .l{font-weight:600;color:#14212B}.fk-tor .h{font-size:12px;color:#5B6B76}
.fk-tor .kiri{display:flex;justify-content:flex-end;align-items:center;gap:6px}
.fk-tor .kanan{display:flex;justify-content:flex-start;align-items:center;gap:6px}
.fk-tor i{display:block;height:15px;min-width:3px}.fk-tor .kiri i{background:#E0564A;border-radius:8px 0 0 8px}
.fk-tor .kanan i{background:#0B6E7F;border-radius:0 8px 8px 0}.fk-tor em{font-style:normal;color:#5B6B76;font-size:12.5px;white-space:nowrap}
.fk-imp>div{border:1px solid #E3E8EB;border-radius:12px;padding:12px 16px;margin-bottom:10px}
.fk-imp span{display:block;font-size:12.5px;color:#5B6B76}.fk-imp b{display:block;font-size:19px;color:#14212B;margin:4px 0}
.fk-imp em{font-style:normal;font-size:12.5px;color:#5B6B76}
.fk-sel-h{background:#EEF2F4;border-radius:8px;text-align:center;font-weight:700;font-size:13px;padding:6px 0;color:#14212B}
.fk-sel-h.k{padding:13px 0}.fk-sel-h:empty{background:none}
.st-key-dua-grid [data-testid="stHorizontalBlock"]{gap:6px!important}
.st-key-dua-grid [data-testid="stVerticalBlock"]{gap:6px!important}
.st-key-dua-grid button{min-height:46px;border-radius:8px;box-shadow:none}
.st-key-dua-grid button p{font-weight:700;font-size:13.5px;color:#14212B}
.fk-info{background:#F0F8FA;border:1px solid #CFE6EC;border-radius:10px;padding:10px 14px;font-size:13.5px;color:#14212B;line-height:1.5}
.fk-efek{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:8px}
.fk-efek>div{border-radius:8px;padding:6px 0;text-align:center}.fk-efek>div.on{outline:2.5px solid #14212B;outline-offset:-2px}
.fk-efek span{display:block;font-size:12px;color:#5B6B76;font-weight:600}.fk-efek b{font-size:13.5px;color:#14212B}
.fk-wacc{border:1px solid #E3E8EB;border-radius:14px;padding:14px 18px}
.fk-wacc>span{display:block;font-size:12.5px;color:#5B6B76}.fk-wacc b{display:block;font-size:28px;font-weight:700;margin:4px 0 8px}
.fk-wacc .ui-badge{display:inline-block;text-transform:none;letter-spacing:0;font-weight:600}.fk-wacc b.ok{color:#1A6B44}.fk-wacc b.bad{color:#A3201A}.fk-wacc small{font-size:12px;color:#5B6B76;margin-left:6px;font-weight:600}
[class*="st-key-pilkartu"] [role="radiogroup"]{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;width:100%}
[class*="st-key-pilkartu"] [data-testid="stRadioOption"]{border:1px solid #D5DEE2;border-radius:12px;padding:10px 16px;margin:0!important;
  background:#fff;min-height:60px;align-items:center}
[class*="st-key-pilkartu"] [data-testid="stRadioOption"]:hover{border-color:#7DBEC9}
[class*="st-key-pilkartu"] [data-testid="stRadioOption"][data-selected="true"]{border:2px solid #0B6E7F;background:#F3FAFB}
[class*="st-key-pilkartu"] [data-testid="stRadioOption"]>div>div:first-child{display:none}
[class*="st-key-pilkartu"] [data-testid="stRadioOption"] p{font-size:12.5px;color:#5B6B76;line-height:1.45}
[class*="st-key-pilkartu"] [data-testid="stRadioOption"] strong{color:#14212B;font-size:13.5px}
.fk-a3 .h{display:flex;gap:8px;align-items:flex-start;flex-wrap:wrap}
.fk-a3 .h b{flex:0 0 22px;height:22px;border-radius:50%;background:#0B2E3A;color:#fff;font-size:11px;display:flex;
  align-items:center;justify-content:center}
.fk-a3 .h .j{flex:1;font-weight:700;font-size:13.5px;color:#14212B;line-height:1.35;padding-top:2px}
.fk-a3 .h .ui-badge{margin-left:auto;text-transform:none;letter-spacing:0;font-weight:600}
.fk-a3 .ds{font-size:12.5px;color:#5B6B76;margin:4px 0 0 30px;line-height:1.45}
.fk-a3 .v{font-size:16px;font-weight:700;color:#14212B;margin:4px 0 0 30px}.fk-a3 .v small{font-weight:400;color:#5B6B76;font-size:12px;margin-left:4px}
.fk-tum .bar{display:flex;height:34px;border-radius:9px;overflow:hidden;gap:0}
.fk-tum .bar i{display:block;height:100%}
.fk-tum .lg{display:flex;flex-wrap:wrap;gap:6px 22px;margin-top:10px;font-size:13px;color:#14212B}
.fk-tum .lg span{display:inline-flex;align-items:center;gap:7px}.fk-tum .lg i{width:10px;height:10px;border-radius:2px;display:inline-block}
.fk-kol{display:flex;align-items:flex-end;gap:4px;padding-top:18px}
.fk-kol>div{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;min-width:0}
.fk-kol .n{font-size:10.5px;font-weight:600;color:#14212B;margin-bottom:3px;white-space:nowrap}
.fk-kol .b{width:100%;border-radius:3px 3px 0 0}
.fk-kol-x{display:flex;gap:4px;border-top:1px solid #DDE5E8;margin-top:0;padding-top:6px}
.fk-kol-x span{flex:1;text-align:center;font-size:10.5px;color:#5B6B76}
.fk-kk{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.fk-kk>div{border:1px solid #E3E8EB;border-radius:12px;padding:12px 14px;background:#fff}
.fk-kk>div.s{background:#EEF7F9;border-color:#D8EEF2}
.fk-kk .l{font-size:12.5px;color:#5B6B76}.fk-kk .v{font-size:22px;font-weight:700;color:#14212B;margin-top:2px}
.fk-kk .k{font-size:12px;color:#5B6B76;margin-top:2px}
.fk-op{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
.fk-op>div{border:1px solid #E3E8EB;border-radius:14px;padding:12px 16px;background:#fff}
.fk-op>div.on{border:2px solid #0B6E7F;background:#F3FAFB}
.fk-op .h{display:flex;gap:8px;align-items:flex-start}.fk-op .h b{flex:0 0 22px;height:22px;border-radius:50%;background:#0B2E3A;
  color:#fff;font-size:11px;display:flex;align-items:center;justify-content:center}
.fk-op .h .j{flex:1;font-weight:700;font-size:13.5px;color:#14212B}.fk-op .h .ui-badge{text-transform:none;letter-spacing:0;font-weight:600}
.fk-op .ds{font-size:12.5px;color:#5B6B76;margin:6px 0 8px;line-height:1.45}
.fk-op dl{display:grid;grid-template-columns:auto 1fr;gap:4px 14px;margin:0;font-size:12.5px}
.fk-op dt{color:#5B6B76}.fk-op dd{margin:0;font-weight:700;color:#14212B}
.fk-dl{display:grid;grid-template-columns:max-content 1fr;gap:6px 22px;margin:6px 0;font-size:13px}
.fk-dl{padding:0!important;margin:6px 0!important}.fk-dl dt{color:#5B6B76;margin:0!important;padding:0!important}.fk-dl dd{margin:0!important;padding:0!important;font-weight:700;color:#14212B}
.fk-dl.r{grid-template-columns:1fr auto}.fk-dl.r dd{text-align:right;white-space:nowrap}
.st-key-dana-buka [data-testid="stPageLink-NavLink"]{border:1px solid #C9D9E0;border-radius:12px;padding:0 16px;min-height:46px;background:#fff;box-shadow:0 1px 2px rgba(15,42,53,.07)}
.st-key-dana-buka [data-testid="stPageLink-NavLink"] p{font-weight:600;color:#14212B!important}
.fk-strip{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;background:#EEF7F9;border:1px solid #D8EEF2;
  border-radius:12px;padding:12px 16px}
.fk-strip .l{font-size:12.5px;color:#5B6B76}.fk-strip .v{font-size:16px;font-weight:700;color:#14212B;margin-top:2px}
.fk-leg{display:grid;grid-template-columns:auto 1fr auto auto;gap:6px 10px;align-items:center;font-size:13px}
.fk-leg i{width:11px;height:11px;border-radius:3px;display:inline-block}.fk-leg .n{text-align:right;white-space:nowrap}
.fk-leg .p{text-align:right;font-weight:700;min-width:52px}
.fk-catatan{background:#E3F3EA;color:#14653D;border-radius:10px;padding:10px 14px;font-size:13px;line-height:1.5}
.fk-catatan.warn{background:#FFF1D6;color:#8A5200}.fk-catatan.netral{background:#EEF2F4;color:#3E4C56}
.fk-kosong{border:1px dashed #CBD5DA;border-radius:10px;padding:16px;text-align:center;color:#5B6B76;font-size:13px;background:#F7FAFB}
.fk-kartu-kecil{border:1px solid #E3E8EB;border-radius:12px;padding:12px 14px}
.fk-kartu-kecil .l{font-size:12.5px;color:#5B6B76}.fk-kartu-kecil .v{font-size:24px;font-weight:700;color:#14212B}
.fk-kartu-kecil .v small{font-size:13px;font-weight:500;color:#3A93A3;margin-left:4px}
.fk-donut{display:flex;gap:22px;align-items:center;flex-wrap:wrap}.fk-donut img{flex:0 0 auto}
.fk-donut .fk-leg{flex:1;min-width:200px}
.fk-sub{border:1px solid #D9E5EA;border-top:3px solid #12A0B4;border-radius:14px;padding:14px 16px;background:#FBFDFD;margin-top:6px}
.fk-sub .hd{display:flex;align-items:center;justify-content:space-between;gap:10px;font-weight:700;color:#14212B;font-size:14.5px}
.fk-sub .ds{font-size:12.5px;color:#5B6B76;margin:4px 0 12px;line-height:1.5}
.fk-alur{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}
@media (max-width:1100px){.fk-alur{grid-template-columns:repeat(2,minmax(0,1fr))}}
.fk-alur>div{background:#fff;border:1px solid #E3EBEE;border-radius:12px;padding:10px 12px}
.fk-alur>div.s{background:#EEF8FA;border-color:#CBE7EC}
.fk-alur .ui-badge,.fk-sub .hd .ui-badge{text-transform:none;letter-spacing:0;font-weight:600}
.fk-alur .j{display:flex;gap:7px;align-items:flex-start;font-size:12px;font-weight:600;color:#14212B;line-height:1.35}
.fk-alur .j b{flex:0 0 19px;height:19px;border-radius:50%;background:#0B3F4C;color:#fff;font-size:10.5px;display:flex;
  align-items:center;justify-content:center}
.fk-alur .v{font-size:19px;font-weight:700;color:#14212B;margin:6px 0 4px;line-height:1.2}
.fk-alur .v small{font-size:11.5px;font-weight:500;color:#5B6B76;margin-left:4px}
.fk-bd{display:grid;grid-template-columns:62px 1fr 70px;gap:5px 10px;align-items:center;font-size:12.5px}
.fk-bd .g{grid-column:1/-1;display:flex;justify-content:space-between;font-weight:700;color:#14212B;margin-top:8px}
.fk-bd .g span{font-weight:500;color:#5B6B76;font-size:12px}
.fk-bd .t{height:9px;border-radius:6px;background:#EDF1F3;overflow:hidden}.fk-bd .t i{display:block;height:100%;border-radius:6px}
.fk-bd .v{text-align:right;font-weight:700}
.fk-hp{display:grid;grid-template-columns:minmax(150px,1fr) 2.2fr;gap:14px 18px;align-items:center;font-size:13px}
.fk-hp .l b{display:block;color:#14212B}.fk-hp .l span{color:#5B6B76;font-size:12px}
.fk-hp .bs{display:flex;flex-direction:column;gap:4px}.fk-hp .r{display:flex;align-items:center;gap:8px}
.fk-hp .r i{display:block;height:9px;border-radius:5px}.fk-hp .r span{font-size:12.5px;color:#5B6B76}.fk-hp .r span.b{font-weight:700;color:#14212B}
"""

WARNA_KELOMPOK = {"0": ("#0B6E7F", "#E6F3F5"), "A": ("#2457A6", "#EAF1FB"), "B": ("#1F7A4D", "#E8F5EE"),
                  "C": ("#B4532A", "#FDF0E8"), "D": ("#6D3FB5", "#F2ECFB")}


def pasang() -> None:
    st.html(f"<style>{CSS}</style>")


def pita(kode: str, judul: str, sub: str = "", kanan: str = "") -> None:
    c, b = WARNA_KELOMPOK.get(kode, ("#0B6E7F", "#E6F3F5"))
    st.html(f'<div class="fk-pita" style="--c:{c};--b:{b}"><span class="j">{esc(judul)}</span><span class="s">{esc(sub)}</span>'
            f'<span class="k">{esc(kanan)}</span></div>')


def batang(baris: list[tuple[str, float, str, str]], maks: float | None = None) -> None:
    """Baris (label, nilai, teks nilai, warna) dengan batang horizontal relatif terhadap `maks`."""
    m = maks or max((abs(v) for _, v, _, _ in baris), default=1) or 1
    isi = "".join(f'<span class="l">{esc(l)}</span><span class="t"><i style="width:{max(0.0, min(1.0, abs(v) / m)) * 100:.1f}%;'
                  f'background:{w}"></i></span><span class="v">{esc(tx)}</span>' for l, v, tx, w in baris)
    st.html(f'<div class="fk-batang">{isi}</div>')


def tabel(kolom: list[str], baris: list[list], angka: set[int] | None = None, total: set[int] | None = None,
          porsi: int | None = None, warna_porsi: list[str] | None = None) -> None:
    """Tabel HTML. `porsi` = indeks kolom berisi pecahan 0–1 yang digambar sebagai batang + persen."""
    angka, total = angka or set(), total or set()
    th = "".join(f'<th class="{"n" if j in angka else ""}">{esc(k)}</th>' for j, k in enumerate(kolom))
    tr = []
    for i, r in enumerate(baris):
        sel = []
        for j, v in enumerate(r):
            if j == porsi and isinstance(v, (int, float)):
                w = (warna_porsi[i] if warna_porsi and i < len(warna_porsi) else "#0B6E7F")
                p = f"{v * 100:.1f}".replace(".", ",")
                sel.append(f'<td><div class="bar"><span class="t"><i style="width:{max(0.0, min(1.0, v)) * 100:.1f}%;background:{w}"></i>'
                           f'</span><span>{p}%</span></div></td>')
            elif isinstance(v, tuple):          # (teks, keterangan kecil)
                sel.append(f'<td>{esc(v[0])}<span class="ket">{esc(v[1])}</span></td>')
            else:
                sel.append(f'<td class="{"n" if j in angka else ""}">{esc(v)}</td>')
        tr.append(f'<tr class="{"tot" if i in total else ""}">{"".join(sel)}</tr>')
    st.html(f'<table class="fk-tab"><thead><tr>{th}</tr></thead><tbody>{"".join(tr)}</tbody></table>')


def subtotal(label: str, nilai: list[str]) -> None:
    """Baris total di bawah tabel editor (gaya baris tebal mock-up): label kiri, nilai rata kanan."""
    st.html(f'<div class="fk-subtot"><span>{esc(label)}</span>' + "".join(f'<span class="n">{esc(v)}</span>' for v in nilai) + "</div>")


def strip(item: list[tuple[str, str]]) -> None:
    st.html('<div class="fk-strip">' + "".join(f'<div><div class="l">{esc(l)}</div><div class="v">{esc(v)}</div></div>'
                                               for l, v in item) + "</div>")


def legenda(item: list[tuple[str, str, str, str]]) -> None:
    """(warna, nama, nilai, persen)."""
    st.html('<div class="fk-leg">' + "".join(f'<i style="background:{w}"></i><span>{esc(nm)}</span><span class="n">{esc(v)}</span>'
                                             f'<span class="p">{esc(p)}</span>' for w, nm, v, p in item) + "</div>")


def catatan(teks: str, status: str = "ok") -> None:
    st.html(f'<div class="fk-catatan {status if status != "ok" else ""}">{esc(teks)}</div>')


def kosong(teks: str) -> None:
    st.html(f'<div class="fk-kosong">{esc(teks)}</div>')


def kartu_kecil(label: str, nilai: str, satuan: str = "", pil: str = "") -> str:
    return (f'<div class="fk-kartu-kecil"><div class="l">{esc(label)}</div><div class="v">{esc(nilai)}<small>{esc(satuan)}</small></div>'
            + (ui.badge(pil, "netral", kecil=True) if pil else "") + "</div>")


PALET = ["#0B6E7F", "#1FA2B5", "#7DBEC9", "#E8892B", "#5B6B76", "#7B5EA7", "#A8B6BD"]


def donut(item: list[tuple[str, float, str]], tengah: str, sub: str = "", nilai=None, ukuran: int = 150,
          tanpa_nilai: bool = False, tanpa_persen: bool = False) -> None:
    """Donut SVG + legenda (nama, nilai, persen) bergaya mock-up. item = (nama, nilai, warna)."""
    total = sum(max(0.0, v) for _, v, _ in item) or 1.0
    r, c = 52, 2 * 3.141592653589793 * 52
    off, busur = 0.0, []
    for _, v, w in item:
        p = max(0.0, v) / total
        busur.append(f'<circle r="{r}" cx="70" cy="70" fill="none" stroke="{w}" stroke-width="22" '
                     f'stroke-dasharray="{p * c:.2f} {c:.2f}" stroke-dashoffset="{-off * c:.2f}" transform="rotate(-90 70 70)"/>')
        off += p
    gambar = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{ukuran}" height="{ukuran}" viewBox="0 0 140 140" '
              f'font-family="Inter,Segoe UI,Arial,sans-serif">'
              f'<circle r="{r}" cx="70" cy="70" fill="none" stroke="#EDF1F3" stroke-width="22"/>{"".join(busur)}'
              f'<text x="70" y="69" text-anchor="middle" font-size="17" font-weight="700" fill="#14212B">{esc(tengah)}</text>'
              f'<text x="70" y="86" text-anchor="middle" font-size="10" fill="#5B6B76">{esc(sub)}</text></svg>')
    # st.html membuang <svg> sebaris, jadi donut dikirim sebagai gambar data-URI
    svg = (f'<img width="{ukuran}" height="{ukuran}" alt="{esc(tengah)} {esc(sub)}" '
           f'src="data:image/svg+xml;base64,{base64.b64encode(gambar.encode()).decode()}">')
    fmt = nilai or (lambda x: f"{x:,.0f}".replace(",", "."))
    leg = "".join(f'<i style="background:{w}"></i><span>{esc(nm)}</span><span class="n">{"" if tanpa_nilai else esc(fmt(v))}</span>'
                  + ("" if tanpa_persen else f'<span class="p">{f"{v / total * 100:.1f}".replace(".", ",")}%</span>') for nm, v, w in item)
    st.html(f'<div class="fk-donut">{svg}<div class="fk-leg{" np" if tanpa_persen else ""}">{leg}</div></div>')


def banding(grup: list[tuple[str, float, float]], fmt, satuan: str = "Rp M", label=("Versi 1", "Versi 2")) -> None:
    """Pasangan batang Versi 1 vs Versi 2 per kelompok, dengan selisih di kanan (gaya mock-up CAPEX)."""
    m = max((max(abs(a), abs(b)) for _, a, b in grup), default=1) or 1
    out = []
    for nama, a, b in grup:
        d = b - a
        rel = f" ({'+' if d >= 0 else '−'}{abs(d / a * 100):.1f}%)".replace(".", ",") if a else ""
        out.append(f'<div class="g">{esc(nama)}<span>{"selisih " if abs(d) >= 0.02 * m else ""}{"+" if d >= 0 else "−"}{esc(fmt(abs(d)))} '
                   f'{esc(satuan)}{rel if abs(d) >= 0.02 * m else ""}</span></div>')
        for lbl, v, w in ((label[0], a, "#A9CDD5"), (label[1], b, "#0B6E7F")):
            out.append(f'<span>{esc(lbl)}</span><span class="t"><i style="width:{abs(v) / m * 100:.1f}%;background:{w}"></i></span>'
                       f'<span class="v">{esc(fmt(v))}</span>')
    st.html(f'<div class="fk-bd">{"".join(out)}</div>')


def alur(judul: str, chip: str, ket: str, langkah: list[tuple[str, str, str, str]], sorot: set[int] | None = None) -> None:
    """Kartu dalam bernomor: (judul, nilai, satuan, chip tujuan). `sorot` = nomor (1-based) berlatar teal muda."""
    sorot = sorot or set()
    nada = {"Investasi": "sim", "Pendanaan": "warn", "Arus kas Th0": "sim", "Dari OPEX": "sim", "NPV · IRR": "ok", "tidak dipakai": "netral"}
    kotak = "".join(f'<div class="{"s" if i in sorot else ""}"><div class="j"><b>{i}</b><span>{esc(j)}</span></div>'
                    f'<div class="v">{esc(v)}<small>{esc(s)}</small></div>{ui.badge(k, nada.get(k, "netral"), kecil=True)}</div>'
                    for i, (j, v, s, k) in enumerate(langkah, start=1))
    st.html(f'<div class="fk-sub"><div class="hd"><span>{esc(judul)}</span>{ui.badge(chip, "netral", kecil=True)}</div>'
            f'<div class="ds">{esc(ket)}</div><div class="fk-alur">{kotak}</div></div>')


def harga_produk(baris: list[tuple[str, str, float, float | None, float]], fmt) -> None:
    """Per produk: (nama, keterangan, lokal, impor|None, dipakai) → tiga batang Lokal / Impor / Dipakai di FS."""
    m = max((max(a, b or 0, c) for _, _, a, b, c in baris), default=1) or 1
    out = []
    for nm, ket, a, b, c in baris:
        bs = "".join(f'<div class="r"><i style="width:{v / m * 70:.1f}%;background:{w}"></i><span class="{k}">{esc(fmt(v))}</span></div>'
                     for v, w, k in ((a, "#0B6E7F", ""), (b, "#A8B6BD", ""), (c, "#E8892B", "b")) if v)
        out.append(f'<div class="l"><b>{esc(nm)}</b><span>{esc(ket)}</span></div><div class="bs">{bs}</div>')
    st.html('<div class="fk-leg" style="display:flex;gap:16px;margin-bottom:10px"><span><i style="background:#0B6E7F"></i> Lokal</span>'
            '<span><i style="background:#A8B6BD"></i> Impor</span><span><i style="background:#E8892B"></i> Dipakai di FS</span></div>'
            f'<div class="fk-hp">{"".join(out)}</div>')


def alur3(langkah: list[dict]) -> None:
    """Grid 3 kolom kartu alur bernomor (mock-up OPEX). Tiap langkah: judul, chip, nada, ket, nilai, satuan, gaya ("b" biru = beda
    antar versi, "k" kuning = dihitung di langkah berikutnya)."""
    isi = "".join(f'<div class="{x.get("gaya", "")}"><div class="h"><b>{i}</b><span class="j">{esc(x["judul"])}</span>'
                  f'{ui.badge(x["chip"], x.get("nada", "netral"), kecil=True) if x.get("chip") else ""}</div>'
                  + (f'<div class="ds">{esc(x["ket"])}</div>' if x.get("ket") else "")
                  + f'<div class="v">{esc(x["nilai"])}<small>{esc(x.get("satuan", ""))}</small></div></div>'
                  for i, x in enumerate(langkah, start=1))
    st.html(f'<div class="fk-a3">{isi}</div>')


def tumpuk(segmen: list[tuple[str, float, str]], total: float) -> None:
    """Satu batang bertumpuk 100 % + legenda (nama, persen) — mock-up "Dari pendapatan ke EBITDA"."""
    total = total or 1.0
    bar = "".join(f'<i title="{esc(nm)}" style="width:{max(0.0, v) / total * 100:.2f}%;background:{w}"></i>' for nm, v, w in segmen)
    lg = "".join(f'<span><i style="background:{w}"></i>{esc(nm)} <b>{f"{v / total * 100:.1f}".replace(".", ",")}%</b></span>'
                 for nm, v, w in segmen)
    st.html(f'<div class="fk-tum"><div class="bar">{bar}</div><div class="lg">{lg}</div></div>')


def kolom(nilai: list[float], label: list[str], sumbu: list[str], warna, tinggi: int = 110) -> None:
    """Grafik kolom HTML dengan label nilai di atas tiap batang (mock-up: gaji per tahun, EBITDA per tahun, ganti membran)."""
    m = max((abs(v) for v in nilai), default=1) or 1
    w = warna if isinstance(warna, list) else [warna] * len(nilai)
    isi = "".join(f'<div><span class="n">{esc(lb)}</span><span class="b" style="height:{max(1.0, abs(v) / m * tinggi):.1f}px;'
                  f'background:{c}"></span></div>' for v, lb, c in zip(nilai, label, w))
    x = "".join(f"<span>{esc(s)}</span>" for s in sumbu)
    st.html(f'<div class="fk-kol">{isi}</div><div class="fk-kol-x">{x}</div>')


def kk_baris(item: list[tuple[str, str, str]], sorot_akhir: bool = False) -> None:
    """Baris kartu KPI kecil (label, nilai, keterangan). `sorot_akhir` = kartu terakhir berlatar teal muda."""
    isi = "".join(f'<div class="{"s" if sorot_akhir and i == len(item) - 1 else ""}"><div class="l">{esc(l)}</div>'
                  f'<div class="v">{esc(v)}</div>' + (f'<div class="k">{esc(k)}</div>' if k else "") + "</div>"
                  for i, (l, v, k) in enumerate(item))
    st.html(f'<div class="fk-kk">{isi}</div>')


def opsi3(opsi: list[dict], aktif: int) -> None:
    """Kartu pilihan bernomor berdampingan; kartu `aktif` (1-based) berbingkai teal. Tiap opsi: judul, chip, nada, ket, isi [(dt, dd)]."""
    isi = "".join(f'<div class="{"on" if i == aktif else ""}"><div class="h"><b>{i}</b><span class="j">{esc(o["judul"])}</span>'
                  f'{ui.badge(o["chip"], o.get("nada", "netral"), kecil=True) if o.get("chip") else ""}</div>'
                  f'<div class="ds">{esc(o.get("ket", ""))}</div><dl>'
                  + "".join(f"<dt>{esc(a)}</dt><dd>{esc(b)}</dd>" for a, b in o.get("isi", [])) + "</dl></div>"
                  for i, o in enumerate(opsi, start=1))
    st.html(f'<div class="fk-op">{isi}</div>')
