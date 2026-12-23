"""Halaman FS langkah 1 Pasar, 2 Produk, 4 CAPEX (mock-up "FS Desalinasi NaCl (9 langkah)")."""
from __future__ import annotations

import copy
import json
import zlib

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import bom as bom_wt
from core import fs_desember as fd
from core import fs_hitung as fh
from core import fs_komponen as fk
from core import fs_produk_katalog as kp
from core import fs_sesi as ss
from core import rantai as rn
from core import ui
from core.bom_desember import FAKTOR_INSTALASI

n, pct = ss.n, ss.pct
WARNA = ui.SERI


def _tag(teks: str, judul: str, ket: str = "") -> None:
    st.html(f'<div class="ui-spanduk">{ui.badge(teks, "sim" if teks == "INPUT" else "ok")}<div><div class="jd">{ui.esc(judul)}</div>'
            + (f'<div class="isi">{ui.esc(ket)}</div>' if ket else "") + "</div></div>")


def _alur(langkah: list[tuple[str, str, str, str]]) -> None:
    """Daftar bernomor alur perhitungan: (judul, nilai, satuan, ke mana)."""
    isi = "".join(f'<div class="ui-kpi"><div class="lbl">{i}. {ui.esc(j)}</div><div class="nilai">{ui.esc(v)}'
                  f'<span class="sat">{ui.esc(s)}</span></div><div class="ui-ket">→ {ui.esc(k)}</div></div>'
                  for i, (j, v, s, k) in enumerate(langkah, start=1))
    st.html(f'<div class="ui-kpi-grid">{isi}</div>')


def _bersih(v):
    """Nilai sel tabel → tipe Python biasa (NaN/NA → None, numpy → float/bool)."""
    if v is None:
        return None
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    if hasattr(v, "item"):
        v = v.item()
    return float(v) if isinstance(v, int) and not isinstance(v, bool) else v


def _katalog_excel() -> tuple[list[dict], float, float]:
    d0 = fd.muat_data()
    ds = fd.dasar(d0)
    return kp.katalog_awal(d0, ds.kapasitas_salt, ds.kapasitas_air), ds.kapasitas_salt, ds.kapasitas_air


def katalog() -> list[dict]:
    d = ss.data()
    if "produk" not in d:
        d["produk"] = _katalog_excel()[0]
    return d["produk"]


# ================================================================ 1. PASAR
def pasar() -> None:
    ss.kepala(1, "Pasar", "Posisi harga, segmen pembeli, dan asumsi penjualan. Harga dan volume dibaca dari katalog Produk, sehingga "
                          "angka di halaman ini selalu sinkron dengan langkah 2.", tombol_reset=False, skenario=True)
    d = ss.data()
    ps = d.setdefault("pasar", {"kebutuhan_nasional": 0.0, "impor": 0.0})
    _tag("INPUT", "Data pasar dan asumsi penjualan", "Isian yang dapat diubah. Nilai 0 = belum tersedia di kertas kerja dan perlu "
                                                     "data riset pasar.")
    h = ss.hasil()
    vol = h.p2.kapasitas_salt
    a, b, c = st.columns(3)
    with a, ui.kartu("pasar-ukuran"):
        ui.judul_kartu("Ukuran pasar")
        ss.angka("Kebutuhan garam industri nasional", ("pasar", "kebutuhan_nasional"), satuan="t/tahun", minimum=0.0)
        ss.angka("Volume impor garam", ("pasar", "impor"), satuan="t/tahun", minimum=0.0)
        st.caption(f"Pangsa target = volume rencana {n(vol)} t/th ÷ kebutuhan nasional. Dihitung otomatis setelah kebutuhan diisi.")
    with b, ui.kartu("pasar-harga"):
        ui.judul_kartu("Harga dan eskalasi")
        ss.angka("Eskalasi harga garam", ("produksi", "eskalasi_salt"), persen=True, satuan="% per tahun")
        ss.angka("Eskalasi harga air tawar", ("produksi", "eskalasi_air"), persen=True, satuan="% per tahun")
        st.caption("Nilai dasar kertas kerja: 0% (harga flat). Coba 2% atau 4% pada grafik proyeksi di bawah.")
    with c, ui.kartu("pasar-jual"):
        ui.judul_kartu("Penjualan dan piutang")
        ss.angka("Utilisasi produksi", ("produksi", "utilisasi"), persen=True, satuan="%", minimum=0.0, maksimum=100.0)
        ss.angka("Persediaan produk jadi", ("produksi", "hari_persediaan_produk"), satuan="hari", minimum=0.0)
        ss.angka("Piutang dagang garam", ("produksi", "hari_piutang_salt"), satuan="hari", minimum=0.0)
        ss.angka("Piutang dagang air", ("produksi", "hari_piutang_air"), satuan="hari", minimum=0.0)

    kat = katalog()
    garam = [x for x in kat if x["cek"] and kp.jenis(x) == "garam"]
    _tag("HASIL", "Posisi pasar produk terpilih",
         f"Dihitung otomatis dari katalog Produk ({sum(1 for x in kat if x['cek'])} dari {len(kat)} produk dicentang).")
    harga_kg = d["produksi"]["harga_salt"] * 1000
    impor = [x for x in garam if x["impor"]]
    selisih = (sum(x["dipakai"] * x["volume"] for x in impor) / sum(x["impor"] * x["volume"] for x in impor) - 1
               if impor and sum(x["impor"] * x["volume"] for x in impor) else None)
    keb = ps.get("kebutuhan_nasional") or 0
    ui.baris_kpi([
        ui.kpi("Volume garam rencana", n(vol), "t/tahun", "dari katalog Produk", "sim"),
        ui.kpi("Harga garam basis", n(harga_kg, 1), "Rp/kg", "rata-rata tertimbang", "abu"),
        ui.kpi("Harga dipakai vs impor", "–" if selisih is None else ("+" if selisih >= 0 else "") + n(selisih * 100, 1), "%",
               ("ruang harga di atas impor" if selisih >= 0 else "di bawah harga impor") if selisih is not None else "tidak ada harga impor",
               "ok" if selisih is not None and selisih >= 0 else "abu"),
        ui.kpi("Pangsa target pasar", n(vol / keb * 100, 1) if keb else "[isi]", "%" if keb else "",
               "dari kebutuhan nasional" if keb else "butuh kebutuhan nasional", "ok" if keb else "warn"),
    ])
    a, b = st.columns([1.55, 1])
    with a, ui.kartu("pasar-hrg"):
        ui.judul_kartu("Harga lokal, impor, dan harga dipakai per produk", kanan="Rp/kg · produk garam yang dicentang")
        if garam:
            fk.harga_produk([(x["nama"], f"{x['segmen']} · {n(x['volume'])} t/th", x["lokal"] or 0, x["impor"], x["dipakai"] or 0)
                             for x in garam], n)
        else:
            fk.kosong("Belum ada produk garam yang dicentang di langkah 2.")
        if selisih is not None:
            st.caption(f"Harga lokal rata-rata tertimbang {n(abs(selisih) * 100, 0)}% {'di atas' if selisih >= 0 else 'di bawah'} harga impor. "
                       "Selisih ini adalah ruang harga sekaligus risiko bila pembeli beralih ke impor.")
    with b, ui.kartu("pasar-seg"):
        ui.judul_kartu("Komposisi volume per segmen")
        seg, rp = {}, {}
        for x in garam:
            if x["volume"]:
                seg[x["segmen"]] = seg.get(x["segmen"], 0) + x["volume"]
                rp[x["segmen"]] = rp.get(x["segmen"], 0) + kp.rupiah(x) / 1e9
        warna = {k: fk.PALET[i % len(fk.PALET)] for i, k in enumerate(seg)}
        if seg:
            fk.donut([(k, v, warna[k]) for k, v in seg.items()], n(sum(seg.values())), "t/tahun", nilai=lambda x: n(x))
            st.html('<div class="ui-label" style="margin:14px 0 6px">Pendapatan per segmen · Rp miliar per tahun</div>')
            fk.batang([(k, v, n(v, 1), warna[k]) for k, v in rp.items()])
        else:
            fk.kosong("Belum ada volume garam.")
    with ui.kartu("pasar-proyeksi"):
        umur = d["umum"]["umur"]
        e_fs = d["produksi"]["eskalasi_salt"]
        k1, k2 = st.columns([3, 2], vertical_alignment="center")
        with k2:
            esk = st.segmented_control("Pratinjau eskalasi harga", [None, 0.02, 0.04], default=None, key="fs-pasar-esk",
                                       label_visibility="collapsed", width="stretch",
                                       format_func=lambda x: f"{n(e_fs * 100, 0)}% per tahun" if x is None else f"{x:.0%} per tahun")
        pend = h.v2.baris["pendapatan"]
        if esk is not None:
            pend = [p * (1 + esk) ** max(0, t - 1) for t, p in enumerate(pend)]
        with k1:
            ui.judul_kartu(f"Proyeksi pendapatan {umur} tahun operasi",
                           ket="Garam + air tawar pada volume Produk, dengan eskalasi harga yang dipilih · Rp miliar per tahun")
        fig = go.Figure(go.Bar(x=list(range(1, umur + 1)), y=[p / 1e3 for p in pend[1:umur + 1]], marker_color=WARNA[0]))
        fig.update_xaxes(tickvals=[1, 10, 20, umur], ticktext=["Th 1", "Th 10", "Th 20", f"Th {umur}"])
        st.plotly_chart(ui.grafik(fig, 300), width="stretch")
        st.html(f'<div style="text-align:right;font-weight:700;font-size:16px;color:#14212B">Th {umur}: Rp {n(pend[umur] / 1e6, 2)} T</div>')
    with ui.kartu("pasar-offtaker"):
        ui.judul_kartu("Pembeli dan offtaker", ket="Satu baris per segmen. Hanya offtaker acuan yang sudah ada di katalog Produk; sisanya "
                                                   "diisi tim bisnis (tambah baris di bawah tabel).")
        awal = ps.get("offtaker") or [
            {"Segmen": "Konsumsi", "Offtaker": "[nama distributor]", "Volume (t/th)": 75000, "Harga (Rp/kg)": "6.500 / 4.800", "Status": "Belum diisi"},
            {"Segmen": "Industri pangan", "Offtaker": "[nama pabrik pangan]", "Volume (t/th)": 140000, "Harga (Rp/kg)": "2.200 – 2.800", "Status": "Belum diisi"},
            {"Segmen": "CAP (chlor-alkali)", "Offtaker": "[nama pabrik CAP]", "Volume (t/th)": 45000, "Harga (Rp/kg)": "1.350", "Status": "Belum diisi"},
            {"Segmen": "Farmasi", "Offtaker": "[nama produsen infus]", "Volume (t/th)": 10000, "Harga (Rp/kg)": "4.500", "Status": "Belum diisi"},
            {"Segmen": "Offtaker acuan", "Offtaker": "Offtaker Acuan", "Volume (t/th)": 30000, "Harga (Rp/kg)": "1.600", "Status": "Tabel custom"}]
        baru = st.data_editor(pd.DataFrame(awal), num_rows="dynamic", hide_index=True, width="stretch", key="fs-offtaker",
                              column_config={"Volume (t/th)": st.column_config.NumberColumn(format="localized"),
                                             "Status": st.column_config.SelectboxColumn(options=["Belum diisi", "Negosiasi", "MoU",
                                                                                                 "Kontrak", "Tabel custom"])})
        ps["offtaker"] = baru.to_dict("records")


# ================================================================ 2. PRODUK
def _jk(tag: str, judul: str, kanan: str = "", ket: str = "", chip: tuple[str, str] | None = None) -> None:
    """Judul kartu dengan chip INPUT/HASIL di depan (gaya mock-up). `chip` = (teks, status) chip kecil di kanan."""
    depan = (ui.badge(tag, "sim" if tag == "INPUT" else "ok", kecil=True) + " ") if tag else ""
    k = (f'<span class="k">{ui.esc(kanan)}</span>' if kanan else "") + (
        f'<span class="k fk-chipk">{ui.badge(chip[0], chip[1], kecil=True)}</span>' if chip else "")
    st.html(f'<div class="ui-kartu-judul"><span class="h">{depan}<span class="t">{ui.esc(judul)}</span></span>{k}</div>'
            + (f'<div class="ui-ket" style="margin-top:2px">{ui.esc(ket)}</div>' if ket else ""))


KOLOM_KATALOG = ["cek", "nama", "segmen", "spek", "lokal", "impor", "dipakai", "basis", "volume", "satuan"]


def _editor_grup(kode: str, rows: list[tuple[int, dict]], maks_rp: float, saring: str = "") -> dict[int, dict] | None:
    """Satu data_editor per kelompok katalog. Kembalikan {indeks: baris baru} bila ada perubahan."""
    df = pd.DataFrame([{**{k: x.get(k) for k in KOLOM_KATALOG}, "rp": kp.rupiah(x) / 1e9} for _, x in rows])
    cfg = {"cek": st.column_config.CheckboxColumn("✓", width="small"),
           "nama": st.column_config.TextColumn("Produk", width="large"), "segmen": st.column_config.TextColumn("Segmen"),
           "spek": st.column_config.TextColumn("Spesifikasi"),
           "lokal": st.column_config.NumberColumn("Lokal", format="localized"),
           "impor": st.column_config.NumberColumn("Impor", format="localized"),
           "dipakai": st.column_config.NumberColumn("Dipakai", format="localized"),
           "basis": st.column_config.SelectboxColumn("Basis", options=["Lokal", "Impor", "Custom", "Excel"], width="small"),
           "volume": st.column_config.NumberColumn("Volume", format="localized", min_value=0.0),
           "satuan": st.column_config.TextColumn("Sat.", width="small"),
           "rp": st.column_config.ProgressColumn("Rp M/th", format="%.1f", min_value=0.0, max_value=max(maks_rp, 1e-9))}
    kunci = ["nama", "segmen", "spek"] if kode != "D" else []
    baru = st.data_editor(df, column_config=cfg, hide_index=True, width="stretch", key=f"fs-katalog-{kode}-{zlib.crc32(saring.encode())}",
                          disabled=kunci + ["satuan", "rp"] + (["lokal", "impor", "basis"] if kode == "0" else []))
    ubah = {}
    for (i, lama), (_, r) in zip(rows, baru.iterrows()):
        x = dict(lama)
        for k in KOLOM_KATALOG:
            v = _bersih(r[k])
            x[k] = bool(v) if k == "cek" else (float(v) if k in ("volume", "dipakai") and v is not None else v)
        x["volume"] = x["volume"] or 0.0
        x = kp.basis_baru(lama, x)
        if {k: _bersih(x.get(k)) for k in KOLOM_KATALOG} != {k: _bersih(lama.get(k)) for k in KOLOM_KATALOG}:
            ubah[i] = x
    return ubah or None


def _simpan_katalog(d: dict, rows: list[dict]) -> None:
    awal, kap_excel, _ = _katalog_excel()
    d["produk"] = rows
    kp.terapkan(d, rows, awal, kap_excel)
    st.rerun()


def produk() -> None:
    ss.kepala(2, "Produk", "Katalog produk yang dijual (kertas kerja, existing, trending, mineral & air laut, custom), harga lokal/impor, "
                           "harga dipakai, volume, dan spesifikasi garam terhadap standar & offtaker. Baris kertas kerja = nilai Excel; "
                           "katalog lain = ilustrasi (ganti dengan data riset pasar).", tombol_reset=False, skenario=True)
    d = ss.data()
    awal, kap_excel, kap_air = _katalog_excel()
    kat = katalog()
    spek = d.setdefault("produk_spek", {"acuan_nacl": kp.OFFTAKER_ACUAN_NACL, "F": [], "G": []})
    r = kp.ringkas(kat)
    total = sum(r[j]["pendapatan"] for j in r)
    with ui.kartu("produk-excel"):
        _jk("", "Kertas kerja Excel FS", kanan="tertanam di aplikasi · tidak perlu unggah",
            ket="Desember 26-kertas kerja ACWA manyar NBO, sheet Panduan NPV-IRR-PP: harga garam "
                f"Rp {n(d['produksi']['harga_salt'] * 1000, 1)}/kg, harga air Rp {n(d['produksi']['harga_air'] * 1e6)}/m³, laju "
                f"{n(d['produksi']['laju_salt'], 1)} t/jam garam & {n(d['produksi']['laju_air'])} m³/jam air. Kertas kerja ini tidak punya "
                "sheet PRODUK, jadi katalog A–D adalah ilustrasi.")
    ui.baris_kpi([
        ui.kpi("Produk dicentang", f"{sum(x['cek'] for x in kat)} dari {len(kat)}", "", "garam, air, mineral"),
        ui.kpi("Volume garam", n(r["garam"]["volume"]), "t/th", f"{r['garam']['n']} produk garam"),
        ui.kpi("Volume air", n(r["air"]["volume"]), "m³/th", f"{r['air']['n']} produk air"),
        ui.kpi("Pendapatan total", n(total / 1e9), "Rp M/th", "tahun 1, sebelum utilisasi"),
        ui.kpi("Harga garam basis", n(r["garam"]["harga"], 1), "Rp/kg", "rata-rata tertimbang"),
        ui.kpi("Harga air basis", n(r["air"]["harga"]), "Rp/m³", "rata-rata tertimbang"),
    ])
    h = ss.hasil()
    ds = fd.dasar(d)
    a, b = st.columns(2)
    with a, ui.kartu("produk-kap"):
        _jk("INPUT", "Kapasitas pabrik & operasi", kanan="berlaku untuk Versi 1 dan Versi 2",
            ket="Kapasitas = laju × jam efektif (rumus kertas kerja). Dipakai untuk cek volume produk dan dasar biaya handling.")
        c = st.columns(3)
        with c[0]:
            ss.angka("Laju produksi garam", ("produksi", "laju_salt"), satuan="t/jam", minimum=0.0)
        with c[1]:
            ss.angka("Laju air tawar", ("produksi", "laju_air"), satuan="m³/jam", minimum=0.0)
        with c[2]:
            ss.angka("Hari operasi", ("produksi", "hari_operasi"), satuan="hari/tahun", minimum=1.0)
        st.caption(f"Jam efektif operasi {n(ds.jam_operasi, 2)} jam/tahun · kapasitas garam {n(ds.kapasitas_salt)} t/tahun · "
                   f"air {n(ds.kapasitas_air)} m³/tahun.")
        ui.label_bagian("Volume garam dibanding skala simulasi · t/tahun")
        fk.batang([("Volume garam FS (dicentang)", r["garam"]["volume"], n(r["garam"]["volume"]), WARNA[0]),
                   ("Kapasitas Versi 2 (BOM)", h.p2.kapasitas_salt, n(h.p2.kapasitas_salt), "#A7B3BA"),
                   ("Kapasitas desain kertas kerja", kap_excel, n(kap_excel), "#E8892B")])
    with b, ui.kartu("produk-ringkas"):
        _jk("HASIL", "Ringkasan per kategori", kanan="tahun 1 · otomatis")
        warna = {"garam": WARNA[0], "air": WARNA[1], "mineral": "#E8892B"}
        k1, k2 = st.columns([1, 1.5], vertical_alignment="center")
        with k1:
            fig = go.Figure(go.Pie(labels=["Garam", "Air", "Mineral"], values=[r[j]["pendapatan"] for j in warna], hole=0.66,
                                   sort=False, marker_colors=list(warna.values()), textinfo="none"))
            fig.update_layout(showlegend=False, margin={"l": 0, "r": 0, "t": 0, "b": 0},
                              annotations=[{"text": f"<b>{n(total / 1e9)}</b><br>Rp M/th", "showarrow": False}])
            st.plotly_chart(ui.grafik(fig, 190, legenda_atas=False), width="stretch")
        with k2:
            fk.legenda([(warna[j], f"{j.title()} · {r[j]['n']} produk", f"{n(r[j]['volume'])} {'m³' if j == 'air' else 't'}",
                         pct(r[j]["pendapatan"] / total if total else 0)) for j in warna])
        kap = h.p2.kapasitas_salt
        ok = r["garam"]["volume"] <= kap + 1e-6
        fk.catatan(f"Cek kapasitas garam: {'OK' if ok else 'MELEBIHI'}. Total garam dicentang {n(r['garam']['volume'])} t "
                   f"{'≤' if ok else '>'} kapasitas pabrik {n(kap)} t/tahun.", "ok" if ok else "warn")
        st.caption(f"Kapasitas desain kertas kerja {n(kap_excel)} t/tahun. BOM Versi 2 dihitung pada volume garam dicentang; "
                   "Versi 1 tetap pabrik referensi. Produk mineral belum ada di model kertas kerja (pendapatan informasi saja).")

    with ui.kartu("produk-katalog"):
        _jk("INPUT", "Katalog produk & harga jual", kanan=f"{sum(x['cek'] for x in kat)} dari {len(kat)} dicentang",
            ket="Centang untuk memasukkan produk ke pendapatan. Basis Lokal/Impor menyalin harga kolomnya; mengetik Harga dipakai "
                "menjadikan basis Custom. Harga Rp/kg (produk air: Rp/m³, volume m³/th).")
        hit = {g[0]: sum(1 for x in kat if kp.grup(x) == g[0]) for g in kp.GRUP}
        f1, f2 = st.columns([3.3, 1])
        with f1:
            pilihan = st.segmented_control("Kelompok", ["Semua"] + [g[0] for g in kp.GRUP], default="Semua", key="fs-katalog-filter",
                                           label_visibility="collapsed",
                                           format_func=lambda g: f"Semua ({len(kat)})" if g == "Semua" else
                                           f"{dict((x[0], x[3]) for x in kp.GRUP)[g]} ({hit[g]})") or "Semua"
        with f2:
            cari = st.text_input("Cari produk", placeholder="Cari produk...", key="fs-katalog-cari", label_visibility="collapsed")
        maks_rp = max((kp.rupiah(x) / 1e9 for x in kat), default=1.0)
        semua_ubah = {}
        for kode, judul, sub, _ in kp.GRUP:
            if pilihan not in ("Semua", kode):
                continue
            rows = [(i, x) for i, x in enumerate(kat) if kp.grup(x) == kode and (not cari or cari.lower() in x["nama"].lower())]
            if not rows:
                continue
            fk.pita(kode, judul, sub, f"{sum(x['cek'] for _, x in rows)} dari {len(rows)} dicentang")
            u = _editor_grup(kode, rows, maks_rp, f"{pilihan}|{cari}|{len(kat)}")
            if u:
                semua_ubah.update(u)
        if semua_ubah:
            _simpan_katalog(d, [semua_ubah.get(i, x) for i, x in enumerate(kat)])
        st.caption("Produk dicentang dengan volume 0 tidak menambah pendapatan. Harga & volume katalog A–D = ilustrasi.")

    a, b = st.columns(2)
    with a, ui.kartu("produk-spek"):
        _jk("", "Spesifikasi garam", kanan="standar, trending & offtaker")
        acuan = ss.angka("NaCl minimum offtaker acuan", ("produk_spek", "acuan_nacl"), satuan="%", minimum=0.0, maksimum=100.0)
        ui.label_bagian(f"NaCl minimum dibanding offtaker acuan ({n(acuan, 1)}%)")
        garam = [x for x in kat if x["cek"] and kp.jenis(x) == "garam" and x.get("nacl")]
        if garam:
            fk.tabel(["Produk garam dicentang", "NaCl min", "Selisih", "Status"],
                     [[x["nama"], f"{n(x['nacl'], 1)}%", f"{'+' if x['nacl'] - acuan >= 0 else ''}{n(x['nacl'] - acuan, 1)} pp",
                       "Memenuhi" if x["nacl"] >= acuan else "Di bawah acuan"] for x in garam], angka={1, 2})
        else:
            fk.kosong("Belum ada produk garam dicentang dengan data NaCl.")
        st.caption("Kertas kerja Desember 26 tidak punya sheet PRODUK (bagian E), jadi kolom standar diambil dari spesifikasi katalog.")
    with b, ui.kartu("produk-tambah"):
        _jk("", "Tambah produk / garam custom", kanan="tabel custom · kelompok D")
        with st.form("fs-produk-baru", clear_on_submit=True, border=False):
            c = st.columns(2)
            nama = c[0].text_input("Nama produk")
            kel = c[1].selectbox("Kelompok", ["D · Tabel custom", "B · Garam trending"])
            offt = c[0].text_input("Offtaker")
            sumber = c[1].selectbox("Spek acuan (salin dari)", ["(tanpa)"] + [x["nama"] for x in kat if kp.jenis(x) == "garam"])
            nacl = c[0].number_input("NaCl min (%)", 0.0, 100.0, 99.0, 0.1)
            camg = c[1].number_input("Ca + Mg maks (%)", 0.0, 10.0, 0.0, 0.01, format="%.3f")
            harga = c[0].number_input("Harga (Rp/kg)", 0.0, None, 0.0, 50.0)
            vol = c[1].number_input("Volume (t/th)", 0.0, None, 0.0, 1000.0)
            if st.form_submit_button("Simpan produk", type="primary", width="stretch") and nama.strip():
                asal = next((x for x in kat if x["nama"] == sumber), None)
                kat2 = [dict(x) for x in kat] + [dict(
                    kelompok=kel, nama=nama.strip(), segmen=offt.strip() or "Offtaker",
                    spek=(asal["spek"] if asal else f"NaCl ≥{n(nacl, 1)}%") + (f" · Ca+Mg ≤{n(camg, 3)}%" if camg else ""),
                    nacl=asal["nacl"] if asal and nacl == 99.0 else nacl, lokal=None, impor=None, dipakai=harga,
                    volume=vol, satuan="ton", cek=True, basis="Custom")]
                _simpan_katalog(d, kat2)

    with ui.kartu("produk-airmin"):
        _jk("", "Spesifikasi air & mineral", kanan="isian mutu",
            ket="Isi parameter mutu, syarat (min/maks), batas standar, dan kualitas rencana; hasil cek tampil di bawah tabel. "
                "Kertas kerja belum memuat tabel ini (tambah baris di bawah tabel).")
        for tab, kode in zip(st.tabs(["F. Air minum / air industri", "G. Mineral (Mg, K, dll.)"]), ("F", "G")):
            with tab:
                df = pd.DataFrame(spek.get(kode) or [], columns=["Parameter", "Satuan", "Syarat", "Batas standar", "Standar / sumber",
                                                             "Kualitas rencana"])
                baru = st.data_editor(df, num_rows="dynamic", hide_index=True, width="stretch", key=f"fs-spek-{kode}",
                                      column_config={"Syarat": st.column_config.SelectboxColumn(options=["maks", "min"]),
                                                     "Batas standar": st.column_config.NumberColumn(format="localized"),
                                                     "Kualitas rencana": st.column_config.NumberColumn(format="localized")})
                rows = [{k: _bersih(v) for k, v in x.items()} for x in baru.to_dict("records")]
                rows = [x for x in rows if any(v not in (None, "") for v in x.values())]
                if rows != (spek.get(kode) or []):
                    spek[kode] = rows
                    st.rerun()
                cek = [x for x in rows if x.get("Batas standar") is not None and x.get("Kualitas rencana") is not None]
                if cek:
                    fk.tabel(["Parameter", "Kualitas rencana", "Syarat", "Status"],
                             [[x["Parameter"] or "-", f"{n(x['Kualitas rencana'], 2)} {x.get('Satuan') or ''}",
                               f"{x.get('Syarat') or 'maks'} {n(x['Batas standar'], 2)}",
                               "Memenuhi" if ((x["Kualitas rencana"] <= x["Batas standar"]) if (x.get("Syarat") or "maks") == "maks"
                                              else (x["Kualitas rencana"] >= x["Batas standar"])) else "Tidak memenuhi"] for x in cek],
                             angka={1})
                elif not rows:
                    fk.kosong("Belum ada parameter. Tambahkan baris pertama, mis. TDS (mg/L), pH, atau konduktivitas.")

    with ui.kartu("produk-tahunan"):
        umur = d["umum"]["umur"]
        _jk("HASIL", "Perhitungan per tahun", kanan=f"tahun operasi 1–{umur} · dibaca oleh perhitungan FS",
            ket="Volume × harga dipakai × eskalasi harga (mesin FS Versi 2, setelah utilisasi & faktor sensitivitas).")
        bv = h.v2.baris
        tab = {"Uraian": ["Volume garam aktif (ton)", "Pendapatan garam (Rp juta)", "Harga rata-rata tertimbang garam (Rp juta/ton)",
                          "Volume air tawar (m³)", "Pendapatan air & mineral / produk sampingan (Rp juta)"]}
        for t in range(1, umur + 1):
            tab[f"Th {t}"] = [n(bv["produksi_salt"][t]), n(bv["pendapatan_salt"][t]), n(bv["harga_salt"][t], 4),
                              n(bv["produksi_air"][t]), n(bv["pendapatan_air"][t])]
        st.dataframe(pd.DataFrame(tab), hide_index=True, width="stretch")
    a, b = st.columns(2)
    with a, ui.kartu("produk-output"):
        _jk("", "Output ke analisis sensitivitas", kanan="langkah 7 · FS & Sensitivitas")
        st.html('<div style="display:grid;grid-template-columns:1fr 1fr;gap:10px">'
                + fk.kartu_kecil("Harga garam basis", f"Rp {n(d['produksi']['harga_salt'] * 1000, 1)}", "/kg", "rata-rata tertimbang")
                + fk.kartu_kecil("Harga air basis", f"Rp {n(d['produksi']['harga_air'] * 1e6)}", "/m³", "air dicentang")
                + fk.kartu_kecil("Volume garam rancangan", n(h.p2.kapasitas_salt), "t/th", "dipakai Versi 2") + "</div>")
    with b, ui.kartu("produk-ref"):
        _jk("", "Referensi spesifikasi garam (sheet PRODUK E)")
        st.caption("Tabel lengkap standar resmi, industri, pelanggan, dan spesifikasi internal.")
        fk.kosong("Kertas kerja Desember 26 tidak memiliki sheet PRODUK, jadi tabel referensi spesifikasi belum tersedia.")


# ================================================================ 4. CAPEX
LANDASAN_INST = {1: ("Konsisten dengan simulasi WaterTAP; nilai bawaan BOM.",
                     "Kode WaterTAP 1.8.0 watertap_costing_package.py: TIC = 2,0 (Total Installed Cost)."),
                 2: ("Pabrik kimia umum, pipa dan instrumen dipasang di lapangan.",
                     "Peters, Timmerhaus & West, ed. 5, Tabel 6-9 (pabrik fluida): 162% harga alat."),
                 3: ("Sebagian equipment berupa paket atau skid vendor.", "ASUMSI: nilai tengah antara WaterTAP 2,0 dan Bartholomew 1,6."),
                 4: ("Paling mirip pabrik ini (intake, pretreatment, SWRO, pasca-olah).",
                     "WaterTAP 1.8.0 seawater_RO_desalination_global_costing.yaml: TIC = 1,65."),
                 5: ("Batas bawah; realistis bila rak RO/NF dan paket MVC dirakit di pabrik vendor. Konfirmasi EPC.",
                     "Bartholomew, Siefert & Mauter (2018) Environ. Sci. Technol. 52(20), Tabel 1: faktor 1,6."),
                 6: ("Ketik faktor manual (sel kuning W71 di Excel), lalu pilih opsi 6.",
                     "Penawaran EPC atau vendor (total terpasang ÷ harga alat).")}
CSS_INST = """
.fk-inst{width:100%;border-collapse:separate;border-spacing:0;font-size:13px;border:1px solid #E3E8EB;border-radius:10px;overflow:hidden}
.fk-inst th{background:#EEF5F7;color:#2F4C59;font-weight:600;text-align:left;padding:9px 12px}
.fk-inst td{padding:9px 12px;border-top:1px solid #EDF1F3;vertical-align:top}.fk-inst td.n{text-align:right;white-space:nowrap}
.fk-inst tr.on td{background:#EEF8FA}.fk-inst tr.on td:first-child{box-shadow:inset 4px 0 0 #12A0B4}
.fk-inst .lp{display:block;color:#5B6B76;font-size:12px;margin-top:2px}
"""


def _pilihan_instalasi(h, versi: int) -> None:
    """Kartu faktor instalasi (mock-up CAPEX Versi 2): tabel 6 opsi, faktor manual, dan dampaknya ke investasi."""
    d = ss.data()
    p2 = d["pil2"]
    manual = p2["faktor_instalasi_manual"]
    dipakai = p2["pilihan_instalasi"]
    with ui.kartu("capex-inst"):
        _jk("INPUT", "Pilihan faktor instalasi equipment · Versi 2", kanan="pil 2 · Panduan U64:Z86",
            ket="Faktor instalasi = biaya terpasang ÷ harga alat. Berlaku untuk pompa, ERD, MVC (evaporator, kompresor, HX, mixer) dan "
                "pressure vessel pada kedua alur. Selisih faktor dibebankan ke baris \"Mechanical & piping install\" di rincian CAPEX, lalu "
                "mengalir ke investasi Th0, depresiasi, bunga KI, dan arus kas. Di OPEX, R&M pilihan 1 dan asuransi mengikuti CAPEX.")
        baris = "".join(
            f'<tr class="{"on" if i == dipakai else ""}"><td class="n">{i}</td><td><b>{ui.esc(nm)}</b></td>'
            f'<td class="n">{n(f or manual, 2)}</td><td class="n">{n(((f or manual) - 1) * 100, 0)}%</td>'
            f'<td>{ui.esc(LANDASAN_INST[i][0])}<span class="lp">{ui.esc(LANDASAN_INST[i][1])}</span></td></tr>'
            for i, (nm, f) in FAKTOR_INSTALASI.items())
        st.html(f"<style>{CSS_INST}</style><table class='fk-inst'><thead><tr><th>No</th><th>Opsi</th><th>Faktor</th><th>Instalasi</th>"
                f"<th>Pertimbangan dan landasan</th></tr></thead><tbody>{baris}</tbody></table>")
        a, b = st.columns([2.2, 1], vertical_alignment="bottom")
        with a:
            ss.pilih("Opsi dipakai", ("pil2", "pilihan_instalasi"), {i: f"{i} · {nm}" for i, (nm, _) in FAKTOR_INSTALASI.items()},
                     horizontal=True)
        with b:
            ss.angka("Faktor manual (opsi 6)", ("pil2", "faktor_instalasi_manual"), satuan="×", minimum=1.0, maksimum=3.5,
                     langkah=0.05)
        f_pakai = FAKTOR_INSTALASI[dipakai][1] or manual
        L = h.v2
        selisih = 0.0
        if abs(f_pakai - 2.0) > 1e-12:
            kunci = json.dumps({k: v for k, v in d.items() if k != "laporan"}, sort_keys=True, default=str)
            c = st.session_state.get("fs_inst_basis")
            if not c or c[0] != kunci:
                d1 = copy.deepcopy(d)
                d1["pil2"]["pilihan_instalasi"] = 1
                c = (kunci, fh.hitung(d1, ss.sumber_sim(d)[0]).v2_input.capex)
                st.session_state["fs_inst_basis"] = c
            selisih = h.v2_input.capex - c[1]
        st.caption("Mengetik faktor manual hanya berlaku bila opsi 6 dipilih. Batas 1,00 sampai 3,50.")
        fk.strip([("Faktor dipakai", n(f_pakai, 2)), ("Selisih CAPEX fisik (Rp juta)", ("+" if selisih >= 0 else "−") + n(abs(selisih))),
                  ("Investasi Th0 (Rp juta)", n(L.investasi)), ("Depresiasi per tahun (Rp juta)", n(L.baris["depresiasi"][1]))])


def _sumber_versi2() -> None:
    d = ss.data()
    sim3 = ss.sim_langkah3()
    d["pil2"].setdefault("sumber_sim", "acuan")
    minta3 = d["pil2"]["sumber_sim"] == "langkah3"
    with ui.kartu("capex-alur"):
        _jk("INPUT", "Alur proses & sumber simulasi · Versi 2", kanan="pil 2")
        a, b = st.columns(2)
        with a:
            ss.pilih("Alur komponen pil 2 (khusus simulasi acuan)", ("pil2", "alur"),
                     {1: "Alur 1 · " + fh.NAMA_ALUR[1], 2: "Alur 2 · " + fh.NAMA_ALUR[2]}, horizontal=False,
                     disabled=minta3 and sim3 is not None)
        with b:
            ss.pilih("Sumber hasil WaterTAP", ("pil2", "sumber_sim"),
                     {"acuan": "Simulasi acuan kertas kerja (identik Excel)",
                      "langkah3": "Hasil simulasi langkah 3" + ("" if sim3 is not None else " (belum ada)")}, horizontal=False)
        # tahap yang benar-benar masuk BOM (urutan rantai), agar terlihat apakah UF dsb. ikut dihitung
        sim = ss.sumber_sim(d)[0] or fh.simulasi_acuan(d["pil2"]["alur"])
        st.html('<div class="fk-chips" style="margin:2px 0 4px">'
                + "".join(ui.badge(rn.label_tahap(t), "sim" if minta3 and sim3 is not None else "netral", kecil=True)
                          for t in bom_wt._aktif(sim)) + "</div>")
        if minta3 and sim3 is None:
            st.caption("Belum ada hasil simulasi langkah 3 yang menghasilkan NaCl di sesi ini, jadi BOM sementara memakai simulasi acuan. "
                       "Jalankan simulasi di langkah 3 (Simulasi proses) dulu, lalu kembali ke halaman ini.")
        elif minta3:
            st.caption("BOM dibangun dari rantai yang Anda jalankan di langkah 3: setiap tahap di atas (termasuk UF bila dipasang) "
                       "masuk ke rincian BOM per baris. Pilihan alur di kiri tidak dipakai. Hasil langkah 3 hanya tersimpan selama sesi ini.")
        else:
            st.caption("Sumber: " + ss.sumber_sim(d)[1] + ". Simulasi acuan sama dengan kertas kerja Excel dan tidak memuat UF. "
                       "Untuk memakai rantai Anda sendiri (misalnya dengan UF), pilih **Hasil simulasi langkah 3**.")


def _custom_editor(df: pd.DataFrame, kol_custom: str, model: list[float], kunci: str, bulat: int | None = None, **kw) -> list:
    """data_editor dengan kolom Custom yang menampilkan nilai model sebagai isian awal (gaya placeholder mock-up).
    `model` = nilai model per baris (angka); `bulat` = desimal tampilan isian awal (nilai dalam setengah satuan terakhir
    dianggap sama dengan model). Kembalikan daftar nilai custom (None = sama dengan model / dikosongkan)."""
    tampil = df.copy()
    tampil[kol_custom] = [(m if bulat is None else round(m, bulat)) if c is None or pd.isna(c) else c
                          for m, c in zip(model, df[kol_custom])]
    kw.setdefault("height", 35 * (len(df) + 1) + 3)
    baru = st.data_editor(tampil, hide_index=True, width="stretch", key=kunci, **kw)
    hasil = []
    for m, v in zip(model, baru[kol_custom]):
        v = None if v is None or pd.isna(v) else float(v)
        tol = 1e-9 * max(1.0, abs(m or 0)) + (0.5 * 10 ** -bulat if bulat is not None else 0.0)
        hasil.append(None if v is None or (m is not None and abs(v - m) <= tol) else v)
    return hasil


# Nama & kelompok tampilan rincian CAPEX Versi 2 (mock-up); kunci = nama baris kertas kerja (M71:M84).
POS_V2_TAMPIL = {
    "Project Management Team": ("Project Management Team", "Engineering"),
    "Civil, Structure, Architectural (Building)": ("Engineering civil", "Engineering"),
    "Mechanical, Instrument, Electrical, Piping (engineering)": ("Engineering MIEP", "Engineering"),
    "Mechanical Material": ("Mechanical material", "Material"),
    "Electrical Material": ("Electrical material", "Material"),
    "Instrument Material": ("Instrument material", "Material"),
    "Site Preparation": ("Site preparation", "Sipil & lokasi"),
    "Civil Pond & Foundation Work": ("Civil pond & foundation", "Sipil & lokasi"),
    "Structure & Architectural Work (Building)": ("Structure & architectural", "Sipil & lokasi"),
    "Fencing Work": ("Fencing", "Sipil & lokasi"),
    "Road & Pavement Work": ("Road & pavement", "Sipil & lokasi"),
    "Drainage Work": ("Drainage", "Sipil & lokasi"),
    "Mechanical & Piping Installation": ("Mechanical & piping install", "Instalasi"),
    "Electrical & Instrument Installation": ("E&I install", "Instalasi"),
}
KELOMPOK_V2 = ["Engineering", "Material", "Sipil & lokasi", "Instalasi"]
EPC_SINGKAT = {"Machinery & Equipment": "M&E", "Electrical & Instrumentation": "E&I", "Utilities & Support Systems": "Utilities",
               "Heavy Equipment Required": "Heavy equipment", "Pre-Construction Costs": "Pre-construction",
               "Construction: Civil Works Component": "Civil", "Construction: Engineering Component": "Engineering",
               "Contingency sum / engineering component": "Contingency", "Spare part 2 tahun": "Spare part",
               "Penggantian membran (per 3 tahun)": "Membrane replacement"}


def _pos_v2_urut(h) -> list[tuple[str, str, str, float, float]]:
    """(nama kertas kerja, nama tampil, kelompok, model Rp, dipakai Rp) berurutan seperti mock-up."""
    urut = {k: i for i, k in enumerate(POS_V2_TAMPIL)}
    out = []
    for nm, kel, m, p in sorted(h.pos_v2, key=lambda x: urut.get(x[0], 99)):
        tampil, kel2 = POS_V2_TAMPIL.get(nm, (nm, kel))
        out.append((nm, tampil, kel2, m, p))
    return out


def capex(versi: int) -> None:
    ss.kepala(4, "CAPEX", "Investasi awal (Th0): CAPEX pabrik + biaya start-up / pra-proyek. Dari sini diturunkan depresiasi, "
                          "amortisasi, EBIT, pajak, dan arus kas. Kolom **Custom** dapat diubah; semua angka di halaman ini ikut berubah. "
                          "Nilai dalam Rp juta kecuali dinyatakan lain.", versi)
    d = ss.data()
    h = ss.hasil()
    inp, L = h.masukan(versi), h.versi(versi)
    b = L.baris
    ui.baris_kpi([
        ui.kpi("Total investasi Th0", n(L.investasi), "Rp juta", "CAPEX + pra-proyek"),
        ui.kpi("CAPEX pabrik", n(inp.capex), "Rp juta", f"{n(inp.capex / inp.kapasitas_salt, 2)} juta per t/th"),
        ui.kpi("Pra-proyek", n(inp.pra_proyek), "Rp juta", pct(inp.pra_proyek / L.investasi) + " dari total"),
        ui.kpi("Depresiasi + amortisasi", n(b["depresiasi"][1] + b["amortisasi"][1]), "Rp juta/th", "dasar perisai pajak"),
        ui.kpi("EBIT Th2", n(b["ebit"][2]), "Rp juta", f"EBITDA {n(b['ebitda'][2])}"),
    ])
    ss.catatan_status("Ubah kolom Custom atau lama start-up untuk melihat dampaknya pada investasi, depresiasi, EBIT, dan arus kas.")
    if versi == 2:
        _pilihan_instalasi(h, versi)
    pajak = pct(d["pajak_wacc"]["pajak"], 0)
    sisa = [("Biaya start-up / pra-proyek", n(inp.pra_proyek), "Rp juta", "Investasi"),
            ("Total investasi Th0", n(L.investasi), "Rp juta", "Arus kas Th0"),
            ("Kredit investasi (KI) & ekuitas", f"{n(L.kredit_ki)} / {n(L.investasi - L.kredit_ki)}", "Rp juta", "Pendanaan"),
            ("Depresiasi per tahun", n(b["depresiasi"][1]), "Rp juta/th", "Laba rugi"),
            ("Amortisasi per tahun", n(b["amortisasi"][1]), "Rp juta/th", "Laba rugi"),
            ("EBITDA (Th2)", n(b["ebitda"][2]), "Rp juta", "Dari OPEX"), ("EBIT (Th2)", n(b["ebit"][2]), "Rp juta", "Laba rugi"),
            ("Laba sebelum pajak (EBT)", n(b["ebt"][2]), "Rp juta", "Pendanaan"),
            (f"Pajak {pajak} dan laba bersih", f"{n(b['pajak'][2])} / {n(b['eat'][2])}", "Rp juta", "Laba rugi"),
            ("Arus kas bersih (FCF Th2)", n(b["arus_kas"][2]), "Rp juta", "NPV · IRR")]
    with ui.kartu("capex-alur-hit"):
        if versi == 1:
            _jk("HASIL", "Alur perhitungan: dari CAPEX ke arus kas", kanan=f"tahun operasi 2 · {ss.VERSI[versi]}",
                ket="Versi 1 mengambil CAPEX dari pabrik referensi, lalu menurunkan pra-proyek, penyusutan, amortisasi, dan arus kas. "
                    "Angka mengikuti isian Custom dan lama start-up di bawah. Alur Versi 2 ada di halaman CAPEX Versi 2.")
            fk.alur("Versi 1 · Referensi pabrik sejenis", "angka benchmark",
                    f"CAPEX diambil dari pabrik referensi {n(fd.dasar(d).kapasitas_salt)} t/th (USD {n(d['investasi']['referensi_usd'] / 1e6)} "
                    "juta), bukan dari simulasi. Bahan start-up memakai konsumsi per ton dari tabel bahan baku referensi.",
                    [("CAPEX pabrik referensi", n(inp.capex), "Rp juta", "Investasi"),
                     ("Tabel EPC RMB (informasi)", "0", "Rp juta", "tidak dipakai")] + sisa, sorot={4, 8, 12})
        else:
            bom = h.bom
            bom_total = (sum(x.total for x in bom.equipment) + sum(x.total for x in bom.vessel) + sum(x.total for x in bom.fasilitas)
                         + sum(x.total for x in bom.isi_awal) + bom.rekap["rp_mie"]) / 1e6
            _jk("HASIL", "Alur perhitungan: dari CAPEX ke arus kas", kanan=f"tahun operasi 2 · {ss.VERSI[versi]}",
                ket="Versi 2 membangun CAPEX dari simulasi WaterTAP (BOM), lalu menurunkan pra-proyek, penyusutan, amortisasi, dan arus kas. "
                    "Angka mengikuti isian Custom dan lama start-up di bawah. Alur Versi 1 ada di halaman CAPEX Versi 1.")
            fk.alur("Versi 2 · Simulasi WaterTAP BOM", "hasil simulasi",
                    f"CAPEX dibangun dari simulasi ({bom.N} train, BOM), lalu ditambah engineering, material, sipil, dan instalasi. "
                    "Bahan start-up memakai konsumsi hasil simulasi.",
                    [("BOM CAPEX hasil simulasi", n(bom_total), "Rp juta", "Investasi"),
                     (f"Rincian {len(h.pos_v2)} komponen CAPEX", n(inp.capex), "Rp juta", "Investasi")] + sisa, sorot={4, 8, 12})
    a, c = st.columns([1, 1.15])
    with a, ui.kartu("capex-komposisi"):
        _jk("", "Komposisi investasi Th0")
        if versi == 1:
            item = [("CAPEX pabrik referensi", inp.capex / 1e3, fk.PALET[0]), ("Pra-proyek", inp.pra_proyek / 1e3, "#A8B6BD")]
        else:
            pos = _pos_v2_urut(h)
            tot_p = sum(x[4] for x in pos) or 1.0
            grup = {k: 0.0 for k in KELOMPOK_V2}
            for _, _, kel, _, p in pos:
                grup[kel] = grup.get(kel, 0.0) + p / tot_p * inp.capex / 1e3
            item = [(k, v, fk.PALET[i % len(fk.PALET)]) for i, (k, v) in enumerate(grup.items()) if v]
            item.append(("Pra-proyek", inp.pra_proyek / 1e3, "#A8B6BD"))
        fk.donut(item, n(L.investasi / 1e6, 2), "Rp triliun", nilai=lambda x: n(x))
        st.caption("Nilai dalam Rp miliar.")
    with c, ui.kartu("capex-banding"):
        _jk("", "Versi 1 vs Versi 2 (nilai model)", kanan="Rp miliar")
        i1, i2, l1, l2 = h.masukan(1), h.masukan(2), h.versi(1), h.versi(2)
        fk.banding([("CAPEX pabrik", i1.capex / 1e3, i2.capex / 1e3), ("Pra-proyek", i1.pra_proyek / 1e3, i2.pra_proyek / 1e3),
                    ("Total investasi Th0", l1.investasi / 1e3, l2.investasi / 1e3)], fmt=lambda x: n(x), satuan="Rp M")
    with ui.kartu("capex-rincian"):
        _jk("INPUT", "Rincian CAPEX pabrik", kanan="kosongkan kolom Custom untuk memakai nilai model")
        c = d.setdefault("custom", {})
        cfg = {"Rp juta (model)": st.column_config.TextColumn(alignment="right"),
               "Custom (Rp juta)": st.column_config.NumberColumn(format="localized", min_value=0.0),
               "Porsi": st.column_config.ProgressColumn(format="percent", min_value=0.0, max_value=1.0)}
        if versi == 1:
            df = pd.DataFrame([{"Komponen": f"CAPEX pabrik referensi (USD {n(d['investasi']['referensi_usd'] / 1e6)} jt × Rp "
                                            f"{n(d['investasi']['kurs'])})", "Kelompok": "Referensi",
                                "Rp juta (model)": n(h.capex_v1_model), "Custom (Rp juta)": c.get("capex_v1"), "Porsi": 1.0}])
            v = _custom_editor(df, "Custom (Rp juta)", [h.capex_v1_model], "fs-capex-v1", bulat=0, column_config=cfg,
                               disabled=["Komponen", "Kelompok", "Rp juta (model)", "Porsi"])[0]
            if v != c.get("capex_v1"):
                c["capex_v1"] = v
                st.rerun()
            fk.subtotal("Total CAPEX", [n(h.capex_v1_model), n(inp.capex), "100%"])
        else:
            ganti = c.setdefault("pos_v2", {})
            pos = _pos_v2_urut(h)
            tot = sum(x[4] for x in pos) or 1.0
            df = pd.DataFrame([{"Komponen": tampil, "Kelompok": kel, "Rp juta (model)": n(m / 1e6),
                                "Custom (Rp juta)": None if ganti.get(nm) is None else ganti[nm] / 1e6, "Porsi": p / tot}
                               for nm, tampil, kel, m, p in pos])
            vals = _custom_editor(df, "Custom (Rp juta)", [m / 1e6 for _, _, _, m, _ in pos], "fs-capex-v2", bulat=0, column_config=cfg,
                                  disabled=["Komponen", "Kelompok", "Rp juta (model)", "Porsi"])
            baru_g = {nm: v * 1e6 for (nm, _, _, _, _), v in zip(pos, vals) if v is not None}
            if baru_g != {k: v for k, v in ganti.items() if v is not None}:
                c["pos_v2"] = baru_g
                st.rerun()
            fk.subtotal("Total CAPEX", [n(sum(x[3] for x in pos) / 1e6), n(tot / 1e6), "100%"])
            st.caption(f"Total M85 {n(tot / 1e6)} Rp juta × faktor investasi {n(d['umum']['f_investasi'], 2)} = CAPEX {n(inp.capex)} Rp juta.")
    if versi == 2:
        bom = h.bom
        with ui.kartu("capex-bom"):
            kel = {"Peralatan": sum(x.total for x in bom.equipment), "Fasilitas pabrik": sum(x.total for x in bom.fasilitas),
                   "Engineering MIEP": bom.rekap["rp_mie"], "Isi awal membran": sum(x.total for x in bom.isi_awal),
                   "Bejana tekan": sum(x.total for x in bom.vessel)}
            _jk("", "BOM CAPEX dari simulasi", kanan=f"total {n(sum(kel.values()) / 1e6)}",
                ket=f"{bom.N} train · faktor plant F = {n(bom.F, 3)} · sumber {ss.sumber_sim(d)[1]}")
            urut = sorted(kel.items(), key=lambda x: -x[1])
            fk.batang([(k, v / 1e6, n(v / 1e6), fk.PALET[i % len(fk.PALET)]) for i, (k, v) in enumerate(urut)])
            st.caption("Peralatan, bejana tekan, fasilitas pabrik, dan isi awal membran dari simulasi ditambah Engineering MIEP.")
            _sumber_versi2()
            with st.expander("Rincian BOM per baris (equipment, pressure vessel, fasilitas, isi awal)"):
                for judul, rows in (("Equipment proses", bom.equipment), ("Pressure vessel", bom.vessel),
                                    ("Fasilitas plant", bom.fasilitas), ("Isi awal", bom.isi_awal)):
                    ui.label_bagian(f"{judul} · {len(rows)} baris")
                    st.dataframe(pd.DataFrame([{"Tahap": x.tahap, "Item": x.item, "Kode": x.kode, "Faktor": n(x.faktor, 2),
                                                "Jumlah": n(x.jumlah, 1), "Harga beli (USD)": n(x.harga_beli),
                                                "Material (Rp juta)": n(x.material / 1e6), "Instalasi (Rp juta)": n(x.instalasi / 1e6),
                                                "Total (Rp juta)": n(x.total / 1e6), "Masuk": int(x.masuk)} for x in rows]),
                                 hide_index=True, width="stretch")
    else:
        with ui.kartu("capex-epc"):
            epc = [(EPC_SINGKAT.get(e["nama"], e["nama"]), (e["konstruksi"] + e["peralatan"] + e["instalasi"]) / 1e6,
                    e["kelompok"] == "Tambahan") for e in d["investasi"]["epc"]]
            inti = sorted([x for x in epc if not x[2]], key=lambda x: -x[1])
            tambahan = [x for x in epc if x[2]]
            tot_rmb = sum(v for _, v, _ in inti)
            _jk("", "Tabel EPC referensi (RMB)", chip=("informasi · tidak masuk hitungan", "netral"),
                ket=f"Rincian EPC pabrik referensi dalam juta RMB (kurs Rp {n(d['investasi']['kurs_rmb'], 1)}). Di Excel nilai ini dikalikan 0; "
                    f"CAPEX Versi 1 memakai angka USD agregat (USD {n(d['investasi']['referensi_usd'] / 1e6)} juta × Rp {n(d['investasi']['kurs'])}).")
            fk.batang([(nm, v, f"{n(v)} jt", WARNA[0]) for nm, v, _ in inti] + [(nm, v, f"{n(v)} jt", "#A7B3BA") for nm, v, _ in tambahan],
                      maks=max(v for _, v, _ in epc))
            ket_tambahan = " dan ".join(f"{nm.lower().replace('spare part', 'suku cadang')} ({n(v)})" for nm, v, _ in tambahan)
            st.caption(f"Total EPC {n(tot_rmb)} juta RMB = Rp {n(tot_rmb * d['investasi']['kurs_rmb'] / 1e6, 2)} T."
                       + (f" {ket_tambahan[0].upper() + ket_tambahan[1:]} di luar total." if tambahan else ""))
    _pra_proyek(versi, h)
    with ui.kartu("capex-catatan"):
        _jk("", "Catatan")
        st.caption(f"Kurs USD Rp {n(d['investasi']['kurs'])} dan RMB Rp {n(d['investasi']['kurs_rmb'], 1)}. Umur depresiasi & amortisasi, "
                   "beserta tabel depresiasi per kelompok aset, diatur di halaman Modal kerja & Pendanaan (langkah 6) sesuai blok "
                   "pajak kertas kerja (Panduan E246–E247).")


SATUAN_TAMPIL = {"m3": "m³", "mmbtu": "MMBtu", "pcs": "buah"}
NAMA_TAMPIL = {"32% NaOH": "NaOH 32%", "30% HCl": "HCl 30%"}


def _g(x: float) -> str:
    """Angka konsumsi ringkas: sampai 3 desimal tanpa nol di belakang (format Indonesia)."""
    s = n(x, 3)
    return s.rstrip("0").rstrip(",") if "," in s else s


def _pra_proyek(versi: int, h) -> None:
    """Tabel biaya start-up / pra-proyek mock-up: (1) konsultan & perizinan, (2) bahan start-up, (3) tim OCC → masuk CAPEX Th0."""
    d = ss.data()
    inp = h.masukan(versi)
    c = d.setdefault("custom", {})
    r = fh.rincian_pra(d, versi, h.p2.input.bahan if versi == 2 else inp.bahan, h.p2.kapasitas_salt)   # start-up V2: harga BOM
    with ui.kartu("capex-pra"):
        _jk("INPUT", "Biaya start-up / pra-proyek", chip=(f"total {n(inp.pra_proyek)} Rp juta", "sim"),
            ket="Pra-proyek = (1) jasa konsultan & perizinan + (2) bahan baku dan utilitas saat start-up / komisioning + (3) tim OCC / "
                "pengawas konstruksi. Dicatat di Th0 dan diamortisasi. Lahan, PPN investasi, dan IDC bernilai 0 di model.")
        # ---- (1) konsultan: lump sum di tabel, 13 item perizinan diringkas (rinciannya di expander)
        ui.label_bagian("(1) Jasa konsultan & perizinan")
        gk = {k: v for k, v in (c.get(f"konsultan_v{versi}") or {}).items() if v is not None}
        kons = r["konsultan"]
        i_lump = next((i for i, (nm, _, _) in enumerate(kons) if "lump" in nm.lower()), len(kons) - 1)
        izin = [(i, nm, m) for i, (nm, m, _) in enumerate(kons) if i != i_lump]
        cfg_k = {"Rp juta (model)": st.column_config.TextColumn(alignment="right"),
                 "Custom (Rp juta)": st.column_config.NumberColumn(format="localized", min_value=0.0)}
        nm_l, m_l, _ = kons[i_lump]
        df = pd.DataFrame([{"Komponen": f"{nm_l} · nilai borongan di model", "Rp juta (model)": n(m_l),
                            "Custom (Rp juta)": gk.get(str(i_lump))}])
        v_l = _custom_editor(df, "Custom (Rp juta)", [m_l], f"fs-kons-{versi}", column_config=cfg_k,
                             disabled=["Komponen", "Rp juta (model)"])[0]
        g2 = {k: v for k, v in gk.items() if k != str(i_lump)}
        if v_l is not None:
            g2[str(i_lump)] = v_l
        diisi = sum(1 for i, _, _ in izin if str(i) in gk)
        nama_izin = ", ".join(nm for _, nm, _ in izin)
        with st.expander(f"{len(izin)} item perizinan dan sertifikasi · "
                         + (f"{diisi} diisi" if diisi else f"belum diisi di model ({n(sum(m for _, _, m in izin))})")):
            st.caption(nama_izin + ". Isi kolom Custom bila sudah ada penawaran.")
            df = pd.DataFrame([{"Komponen": nm, "Rp juta (model)": n(m), "Custom (Rp juta)": gk.get(str(i))} for i, nm, m in izin])
            vals = _custom_editor(df, "Custom (Rp juta)", [m for _, _, m in izin], f"fs-izin-{versi}", column_config=cfg_k,
                                  disabled=["Komponen", "Rp juta (model)"])
            for (i, _, _), v in zip(izin, vals):
                g2.pop(str(i), None)
                if v is not None:
                    g2[str(i)] = v
        if g2 != gk:
            c[f"konsultan_v{versi}"] = g2
            st.rerun()
        fk.subtotal("Subtotal konsultan & perizinan", [n(sum(m for _, m, _ in kons)), n(r["total_konsultan"])])
        # ---- (2) bahan baku & utilitas start-up
        k1, k2 = st.columns([3, 1.6], vertical_alignment="center")
        with k1:
            ui.label_bagian("(2) Bahan baku & utilitas start-up / komisioning")
        with k2, st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="right", gap="small"):
            st.html('<div class="ui-ket" style="font-weight:600;color:#14212B">Lama start-up</div>')
            ss.angka("Lama start-up", ("investasi", "hari_startup"), satuan="hari", minimum=0.0, kunci="startup",
                     label_visibility="collapsed", width=90)
            st.html(f'<div class="ui-ket">hari (model {n(fd.muat_data()["investasi"]["hari_startup"])})</div>')
        hari_op = d["produksi"]["hari_operasi"]
        kap = h.p2.kapasitas_salt if versi == 2 else fd.dasar(d).kapasitas_salt
        st.caption(f"Biaya = konsumsi per ton × harga × produksi {n(kap)} t/th × lama start-up ÷ {n(hari_op)} hari operasi. "
                   "Isi harga custom untuk menggantikan harga dasar; kosongkan untuk kembali ke model.")
        gs = {k: v for k, v in (c.get(f"startup_v{versi}") or {}).items() if v is not None}
        bahan = r["bahan"]
        df = pd.DataFrame([{"Bahan / utilitas": NAMA_TAMPIL.get(b.nama, b.nama), "Satuan": SATUAN_TAMPIL.get(b.satuan, b.satuan),
                            "Konsumsi per ton": _g(b.konsumsi), "Harga dasar (Rp/satuan)": _g(b.harga * 1e6),
                            "Harga custom (Rp/satuan)": hc, "Biaya (Rp juta)": n(biaya, 2)}
                           for b, q, hc, biaya, _ in bahan])
        kanan = st.column_config.TextColumn(alignment="right")
        vals = _custom_editor(df, "Harga custom (Rp/satuan)", [b.harga * 1e6 for b, *_ in bahan], f"fs-startup-{versi}",
                              disabled=[k for k in df.columns if k != "Harga custom (Rp/satuan)"],
                              column_config={"Konsumsi per ton": kanan, "Harga dasar (Rp/satuan)": kanan, "Biaya (Rp juta)": kanan,
                                             "Harga custom (Rp/satuan)": st.column_config.NumberColumn(format="localized", min_value=0.0)})
        g2 = {str(i): v for i, v in enumerate(vals) if v is not None}
        if g2 != gs:
            c[f"startup_v{versi}"] = g2
            st.rerun()
        fk.subtotal("Subtotal bahan baku start-up", [n(r["total_startup"], 2)])
        if versi == 2:
            _rincian_kimia(h)
        # ---- (3) tim OCC
        k1, k2 = st.columns([3, 1.3], vertical_alignment="bottom")
        with k1:
            ui.label_bagian("(3) Tim OCC / pengawas konstruksi")
        iv = d["investasi"]
        aktif = all(o["masuk"] for o in iv["occ"]) and iv["biaya_dinas_masuk"]
        with k2:
            pakai = st.toggle("Tim OCC dimasukkan ke investasi", value=bool(aktif), key=f"fs-occ-{versi}")
        if pakai != bool(aktif):
            for o in iv["occ"]:
                o["masuk"] = int(pakai)
            iv["biaya_dinas_masuk"] = int(pakai)
            st.rerun()
        st.caption("Kolom bertanda ✎ (Orang, Honor/bulan, Bulan) bisa diubah: klik dua kali selnya, ketik angka baru, lalu tekan Enter. "
                   "Biaya per baris dan subtotal langsung ikut berubah."
                   + ("" if aktif else " Selama sakelar di kanan atas mati, perubahan hanya mengubah nilai penuh; nyalakan sakelar "
                                       "agar ikut masuk investasi Th0."))
        # angka dikirim sebagai float agar tipe kolom tidak berubah setelah edit pertama (tabel tidak dimuat ulang)
        df = pd.DataFrame([{"Posisi": o["nama"], "Orang": float(o["orang"]), "Honor/bulan (Rp)": float(o["honor"]),
                            "Bulan": float(o["bulan"]), "Biaya (Rp juta)": n(o["orang"] * o["honor"] * o["bulan"] / 1e6)}
                           for o in iv["occ"]])
        baru = st.data_editor(df, hide_index=True, width="stretch", key=f"fs-occ-tab-{versi}", disabled=["Posisi", "Biaya (Rp juta)"],
                              height=35 * (len(df) + 1) + 3,
                              column_config={**{k: st.column_config.NumberColumn(format="localized", min_value=0.0)
                                                for k in ("Orang", "Honor/bulan (Rp)", "Bulan")},
                                             "Biaya (Rp juta)": st.column_config.TextColumn(alignment="right")})
        ubah = False
        for o, (_, x) in zip(iv["occ"], baru.iterrows()):
            for k, kol in (("orang", "Orang"), ("honor", "Honor/bulan (Rp)"), ("bulan", "Bulan")):
                v = 0.0 if pd.isna(x[kol]) else float(x[kol])
                if v != o[k]:
                    o[k], ubah = v, True
        if ubah:
            st.rerun()
        k1, k2 = st.columns([3, 1], vertical_alignment="bottom")
        with k1:
            st.html(f'<div class="ui-ket">Biaya dinas (lump sum, tanpa orang & bulan): {n(iv["biaya_dinas"] / 1e6)} Rp juta.</div>')
        with k2:
            ss.angka("Biaya dinas", ("investasi", "biaya_dinas"), satuan="Rp", minimum=0.0, kunci="dinas")
        fk.subtotal("Total tim OCC + dinas (nilai penuh)", [n(r["occ_penuh"])])
        st.caption("Di model Excel tim OCC tidak dimasukkan ke investasi (tanda 0), sehingga biayanya 0 (temuan audit #28). "
                   "Aktifkan untuk melihat dampaknya.")
        fk.strip([("Konsultan & perizinan", n(r["total_konsultan"])), ("Bahan start-up", n(r["total_startup"])),
                  ("Tim OCC + dinas", n(r["occ"])),
                  ("Lahan · PPN · IDC", f"{n(iv['lahan'])} · {n(iv['ppn'])} · {n(iv['idc'])}"),
                  ("Total pra-proyek", n(inp.pra_proyek))])


def _rincian_kimia(h, label: bool = True) -> None:
    """Rincian baris "Bahan kimia lain & consumable membran" Versi 2 (BOM): zat per titik dosis + consumable + uji lab."""
    bom = h.bom
    kap = h.p2.kapasitas_salt or 1.0
    if label:
        ui.label_bagian('Rincian "Bahan kimia lain & consumable membran" · Versi 2')
    baris = []
    for k in bom.kimia:
        if k["grup"] == "Lain":
            biaya = n(k["biaya"] / 1e6, 1)
        else:
            biaya = f"di baris {'NaOH 32%' if k['grup'] == 'NaOH' else 'HCl 30%'}"
        baris.append([k["titik"], k["zat"], k["fungsi"], n(k["kg_jam"], 1), n(k["t_thn"], 1), n(k["harga_kg"]), biaya])
    o = bom.opex
    lain = o.get("kimia_Lain", 0.0)
    cons = o["cons_tot"] - o["lab"]
    baris += [["", "Subtotal zat kimia \"lain\"", "", "", "", "", n(lain / 1e6, 1)],
              ["", "Consumable membran & cartridge", "masuk bila R&M pilihan 2", "", "", "", n(cons / 1e6, 1)],
              ["", "Uji laboratorium & lain-lain", "0,1 % × CAPEX fisik BOM per tahun", "", "", "", n(o["lab"] / 1e6, 1)],
              ["", "Total baris \"Bahan kimia lain & consumable\"", f"= {n((lain + o['cons_tot']) / kap)} Rp per t garam", "", "", "",
               n((lain + o["cons_tot"]) / 1e6, 1)]]
    fk.tabel(["Titik dosis / tahapan", "Zat", "Peran / fungsi", "kg/jam", "t/tahun", "Harga (Rp/kg)", "Biaya (Rp juta/th)"],
             baris, angka={3, 4, 5, 6}, total={len(baris) - 1, len(baris) - 4})
    st.caption("NaOH dan HCl tercatat di baris NaOH 32% dan HCl 30% di atas. Harga per zat mengikuti katalog BOM (langkah 3 · BOM).")
