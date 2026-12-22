"""Halaman FS langkah 1 Pasar, 2 Produk, 4 CAPEX (mock-up "FS Desalinasi NaCl (9 langkah)")."""
from __future__ import annotations

import zlib

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import fs_desember as fd
from core import fs_hitung as fh
from core import fs_komponen as fk
from core import fs_produk_katalog as kp
from core import fs_sesi as ss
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
    ss.kepala(1, "Pasar", "Posisi harga, segmen pembeli, dan asumsi penjualan. Harga dan volume dibaca dari katalog Produk "
                          "(langkah 2), sehingga angka di halaman ini selalu sinkron.")
    d = ss.data()
    ps = d.setdefault("pasar", {"kebutuhan_nasional": 0.0, "impor": 0.0})
    _tag("INPUT", "Data pasar dan asumsi penjualan", "Nilai 0 = belum tersedia di kertas kerja dan perlu data riset pasar.")
    a, b = st.columns(2)
    with a, ui.kartu("pasar-ukuran"):
        ui.judul_kartu("Ukuran pasar")
        ss.angka("Kebutuhan garam industri nasional", ("pasar", "kebutuhan_nasional"), satuan="t/tahun", minimum=0.0)
        ss.angka("Volume impor garam", ("pasar", "impor"), satuan="t/tahun", minimum=0.0)
        st.caption("Pangsa target = volume rencana ÷ kebutuhan nasional (dihitung bila kebutuhan diisi).")
    with b, ui.kartu("pasar-harga"):
        ui.judul_kartu("Harga dan eskalasi")
        ss.angka("Eskalasi harga garam", ("produksi", "eskalasi_salt"), persen=True, satuan="% per tahun")
        ss.angka("Eskalasi harga air tawar", ("produksi", "eskalasi_air"), persen=True, satuan="% per tahun")
        st.caption("Nilai kertas kerja: 0 % (harga flat).")
    with ui.kartu("pasar-jual"):
        ui.judul_kartu("Penjualan dan piutang")
        c = st.columns(4)
        with c[0]:
            ss.angka("Utilisasi produksi", ("produksi", "utilisasi"), persen=True, satuan="%", minimum=0.0, maksimum=100.0)
        with c[1]:
            ss.angka("Persediaan produk jadi", ("produksi", "hari_persediaan_produk"), satuan="hari", minimum=0.0)
        with c[2]:
            ss.angka("Piutang dagang garam", ("produksi", "hari_piutang_salt"), satuan="hari", minimum=0.0)
        with c[3]:
            ss.angka("Piutang dagang air", ("produksi", "hari_piutang_air"), satuan="hari", minimum=0.0)

    h = ss.hasil()
    vol = h.p2.kapasitas_salt
    _tag("HASIL", "Posisi pasar", "Dihitung dari katalog Produk dan mesin FS (Versi 2 · WaterTAP BOM).")
    harga_kg = d["produksi"]["harga_salt"] * 1000
    impor = [x for x in katalog() if x["cek"] and kp.jenis(x) == "garam" and x["impor"]]
    selisih = (sum(x["dipakai"] * x["volume"] for x in impor) / sum(x["impor"] * x["volume"] for x in impor) - 1
               if impor and sum(x["impor"] * x["volume"] for x in impor) else None)
    keb = ps.get("kebutuhan_nasional") or 0
    ui.baris_kpi([
        ui.kpi("Volume garam rencana", n(vol), "t/tahun", "kapasitas pil 2"),
        ui.kpi("Harga garam basis", n(harga_kg, 1), "Rp/kg", "rata-rata tertimbang"),
        ui.kpi("Harga air basis", n(d["produksi"]["harga_air"] * 1e6), "Rp/m³", "kertas kerja"),
        ui.kpi("Harga dipakai vs impor", "–" if selisih is None else ("+" if selisih >= 0 else "") + n(selisih * 100, 1), "%",
               "produk bertarif impor" if selisih is not None else "tidak ada harga impor", "ok" if selisih else "netral"),
        ui.kpi("Pangsa target pasar", n(vol / keb * 100, 1) if keb else "[isi]", "%" if keb else "",
               "dari kebutuhan nasional" if keb else "butuh kebutuhan nasional", "ok" if keb else "warn"),
    ])
    a, b = st.columns([1.4, 1])
    with a, ui.kartu("pasar-hrg"):
        ui.judul_kartu("Harga lokal, impor, dan dipakai per produk", ket="Rp/kg · produk garam yang dicentang")
        rows = [x for x in katalog() if x["cek"] and kp.jenis(x) == "garam"]
        fig = go.Figure()
        for kol, nama, w in (("lokal", "Lokal", WARNA[0]), ("impor", "Impor", "#A7B3BA"), ("dipakai", "Dipakai di FS", "#E8892B")):
            fig.add_bar(y=[x["nama"] for x in rows], x=[x[kol] or 0 for x in rows], name=nama, orientation="h", marker_color=w)
        fig.update_layout(barmode="group", yaxis={"autorange": "reversed"})
        st.plotly_chart(ui.grafik(fig, 120 + 70 * len(rows)), width="stretch")
    with b, ui.kartu("pasar-seg"):
        ui.judul_kartu("Komposisi volume per segmen")
        seg = {}
        for x in katalog():
            if x["cek"] and kp.jenis(x) == "garam" and x["volume"]:
                seg[x["segmen"]] = seg.get(x["segmen"], 0) + x["volume"]
        fig = go.Figure(go.Pie(labels=list(seg), values=list(seg.values()), hole=0.6, sort=False))
        fig.update_layout(annotations=[{"text": f"{n(sum(seg.values()))}<br>t/tahun", "showarrow": False}])
        st.plotly_chart(ui.grafik(fig, 340), width="stretch")
    with ui.kartu("pasar-proyeksi"):
        esk = st.segmented_control("Pratinjau eskalasi harga", [None, 0.02, 0.04], default=None, key="fs-pasar-esk",
                                   format_func=lambda x: "nilai FS" if x is None else f"{x:.0%} per tahun")
        pend = h.v2.baris["pendapatan"]
        if esk is not None:
            pend = [p * (1 + esk) ** max(0, t - 1) for t, p in enumerate(pend)]
        ui.judul_kartu("Proyeksi pendapatan operasi", kanan=f"Th {d['umum']['umur']}: Rp {n(pend[d['umum']['umur']] / 1e6, 2)} T",
                       ket="Garam + air tawar · Versi 2 · Rp miliar per tahun")
        fig = go.Figure(go.Bar(x=[f"Th {t}" for t in range(1, d["umum"]["umur"] + 1)],
                               y=[p / 1e3 for p in pend[1:d["umum"]["umur"] + 1]], marker_color=WARNA[0]))
        st.plotly_chart(ui.grafik(fig, 320), width="stretch")
    with ui.kartu("pasar-offtaker"):
        ui.judul_kartu("Pembeli dan offtaker", ket="Satu baris per segmen; diisi tim bisnis (ikut tersimpan di skenario .json).")
        awal = ps.get("offtaker") or [
            {"Segmen": "Konsumsi", "Offtaker": "[nama distributor]", "Volume (t/th)": 75000, "Harga (Rp/kg)": "6.500 / 4.800", "Status": "Belum diisi"},
            {"Segmen": "Industri pangan", "Offtaker": "[nama pabrik pangan]", "Volume (t/th)": 140000, "Harga (Rp/kg)": "2.200 – 2.800", "Status": "Belum diisi"},
            {"Segmen": "CAP (chlor-alkali)", "Offtaker": "[nama pabrik CAP]", "Volume (t/th)": 45000, "Harga (Rp/kg)": "1.350", "Status": "Belum diisi"},
            {"Segmen": "Farmasi", "Offtaker": "[nama produsen infus]", "Volume (t/th)": 10000, "Harga (Rp/kg)": "4.500", "Status": "Belum diisi"},
            {"Segmen": "Offtaker acuan", "Offtaker": "Offtaker Acuan", "Volume (t/th)": 30000, "Harga (Rp/kg)": "1.600", "Status": "Tabel custom"}]
        baru = st.data_editor(pd.DataFrame(awal), num_rows="dynamic", hide_index=True, width="stretch", key="fs-offtaker")
        ps["offtaker"] = baru.to_dict("records")


# ================================================================ 2. PRODUK
def _jk(tag: str, judul: str, kanan: str = "", ket: str = "") -> None:
    """Judul kartu dengan chip INPUT/HASIL di depan (gaya mock-up)."""
    chip = (ui.badge(tag, "sim" if tag == "INPUT" else "ok", kecil=True) + " ") if tag else ""
    st.html(f'<div class="ui-kartu-judul"><span class="h">{chip}{ui.esc(judul)}</span>'
            + (f'<span class="k">{ui.esc(kanan)}</span>' if kanan else "") + "</div>"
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
                           "katalog lain = ilustrasi (ganti dengan data riset pasar).")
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
        f1, f2 = st.columns([2.2, 1])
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
def _pilihan_instalasi() -> None:
    d = ss.data()
    with ui.kartu("capex-inst"):
        ui.judul_kartu("Pilihan faktor instalasi equipment · Versi 2", kanan="pil 2 · Panduan U64:Z86",
                       ket="Faktor = biaya terpasang ÷ harga alat. Berlaku untuk pompa, ERD, MVC dan pressure vessel pada kedua alur.")
        landasan = {1: "Kode WaterTAP 1.8.0 watertap_costing_package.py: TIC = 2,0.",
                    2: "Peters, Timmerhaus & West ed. 5, Tabel 6-9 (pabrik fluida): 162 % harga alat.",
                    3: "ASUMSI: nilai tengah WaterTAP 2,0 dan Bartholomew 1,6.",
                    4: "WaterTAP 1.8.0 seawater_RO_desalination_global_costing.yaml: TIC = 1,65.",
                    5: "Bartholomew, Siefert & Mauter (2018) Environ. Sci. Technol. 52(20), Tabel 1: faktor 1,6.",
                    6: "Penawaran EPC atau vendor (total terpasang ÷ harga alat)."}
        manual = d["pil2"]["faktor_instalasi_manual"]
        st.dataframe(pd.DataFrame([{"Opsi": i, "Nama": nm, "Faktor": n(f if f else manual, 2),
                                    "Instalasi": pct((f if f else manual) - 1, 0), "Landasan": landasan[i]}
                                   for i, (nm, f) in FAKTOR_INSTALASI.items()]), hide_index=True, width="stretch")
        a, b = st.columns(2)
        with a:
            ss.pilih("Opsi dipakai", ("pil2", "pilihan_instalasi"), {i: f"{i} · {nm}" for i, (nm, _) in FAKTOR_INSTALASI.items()},
                     horizontal=False)
        with b:
            ss.angka("Faktor manual (opsi 6)", ("pil2", "faktor_instalasi_manual"), satuan="×", minimum=1.0, maksimum=3.5,
                     langkah=0.05)


def _sumber_versi2() -> None:
    d = ss.data()
    with ui.kartu("capex-alur"):
        ui.judul_kartu("Alur proses & sumber simulasi · Versi 2")
        a, b = st.columns(2)
        with a:
            ss.pilih("Alur komponen pil 2", ("pil2", "alur"), {1: "Alur 1 · " + fh.NAMA_ALUR[1], 2: "Alur 2 · " + fh.NAMA_ALUR[2]},
                     horizontal=False)
        with b:
            ada = ss.sim_langkah3() is not None
            d["pil2"].setdefault("sumber_sim", "acuan")
            ss.pilih("Sumber hasil WaterTAP", ("pil2", "sumber_sim"),
                     {"acuan": "Simulasi acuan kertas kerja (identik Excel)",
                      "langkah3": "Hasil simulasi langkah 3" + ("" if ada else " (belum ada)")}, horizontal=False)
        st.caption("Sumber: " + ss.sumber_sim(d)[1])


def capex(versi: int) -> None:
    ss.kepala(4, "CAPEX", "Investasi awal (Th0): CAPEX pabrik + biaya start-up / pra-proyek. Dari sini diturunkan depresiasi, "
                          "amortisasi, EBIT, pajak, dan arus kas. Kolom Custom dapat diubah; kosongkan untuk kembali ke nilai model.",
              versi)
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
    if versi == 2:
        _sumber_versi2()
    _pilihan_instalasi()
    _tag("HASIL", "Alur perhitungan: dari CAPEX ke arus kas", f"Tahun operasi 2 · {ss.VERSI[versi]}")
    with ui.kartu("capex-alur-hit"):
        if versi == 1:
            asal = (f"CAPEX diambil dari pabrik referensi {n(fd.dasar(d).kapasitas_salt)} t/th "
                    f"(USD {n(d['investasi']['referensi_usd'] / 1e6)} juta × Rp {n(d['investasi']['kurs'])}), bukan dari simulasi.")
        else:
            asal = "CAPEX = pos non-BOM (diskalakan six-tenths) + 6 pos BOM dari simulasi WaterTAP (Detail BOM CAPEX)."
        st.caption(asal)
        _alur([("CAPEX pabrik", n(inp.capex), "Rp juta", "Investasi"), ("Biaya start-up / pra-proyek", n(inp.pra_proyek), "Rp juta", "Investasi"),
               ("Total investasi Th0", n(L.investasi), "Rp juta", "Arus kas Th0"),
               ("Kredit investasi (KI) / ekuitas", f"{n(L.kredit_ki)} / {n(L.investasi - L.kredit_ki)}", "Rp juta", "Pendanaan"),
               ("Depresiasi per tahun", n(b["depresiasi"][1]), "Rp juta/th", "Laba rugi"),
               ("Amortisasi per tahun", n(b["amortisasi"][1]), "Rp juta/th", "Laba rugi"),
               ("EBITDA (Th2)", n(b["ebitda"][2]), "Rp juta", "Dari OPEX"), ("EBIT (Th2)", n(b["ebit"][2]), "Rp juta", "Laba rugi"),
               ("Laba sebelum pajak (EBT)", n(b["ebt"][2]), "Rp juta", "Pendanaan"),
               (f"Pajak {pct(d['pajak_wacc']['pajak'], 0)} / laba bersih", f"{n(b['pajak'][2])} / {n(b['eat'][2])}", "Rp juta", "Laba rugi"),
               ("Arus kas bersih (FCF Th2)", n(b["arus_kas"][2]), "Rp juta", "NPV · IRR")])
    a, c = st.columns(2)
    with a, ui.kartu("capex-komposisi"):
        ui.judul_kartu("Komposisi investasi Th0", kanan=f"{n(L.investasi / 1e6, 2)} Rp triliun")
        fig = go.Figure(go.Pie(labels=["CAPEX pabrik", "Pra-proyek"], values=[inp.capex, inp.pra_proyek], hole=0.6, sort=False))
        st.plotly_chart(ui.grafik(fig, 300), width="stretch")
    with c, ui.kartu("capex-banding"):
        ui.judul_kartu("Versi 1 vs Versi 2", kanan="Rp miliar")
        x = ["CAPEX pabrik", "Pra-proyek", "Total investasi"]
        fig = go.Figure()
        for v in (1, 2):
            iv, lv = h.masukan(v), h.versi(v)
            fig.add_bar(x=x, y=[iv.capex / 1e3, iv.pra_proyek / 1e3, lv.investasi / 1e3], name=ss.VERSI[v])
        st.plotly_chart(ui.grafik(fig, 300), width="stretch")
    _tag("INPUT", "Rincian CAPEX pabrik", "Isi kolom Custom (Rp juta) untuk menggantikan nilai model; kosongkan untuk kembali.")
    with ui.kartu("capex-rincian"):
        c = d.setdefault("custom", {})
        if versi == 1:
            df = pd.DataFrame([{"Komponen": f"CAPEX pabrik referensi (USD {n(d['investasi']['referensi_usd'] / 1e6)} jt × Rp "
                                            f"{n(d['investasi']['kurs'])})", "Kelompok": "Referensi",
                                "Model (Rp juta)": h.capex_v1_model, "Custom (Rp juta)": c.get("capex_v1")}])
            baru = st.data_editor(df, hide_index=True, width="stretch", disabled=["Komponen", "Kelompok", "Model (Rp juta)"],
                                  key="fs-capex-v1", column_config={"Model (Rp juta)": st.column_config.NumberColumn(format="%.0f"),
                                                                    "Custom (Rp juta)": st.column_config.NumberColumn(format="%.0f")})
            v = baru.iloc[0]["Custom (Rp juta)"]
            v = None if pd.isna(v) else float(v)
            if v != c.get("capex_v1"):
                c["capex_v1"] = v
                st.rerun()
        else:
            ganti = c.setdefault("pos_v2", {})
            df = pd.DataFrame([{"Komponen": nm, "Kelompok": kel, "Model (Rp juta)": m / 1e6,
                                "Custom (Rp juta)": None if ganti.get(nm) is None else ganti[nm] / 1e6,
                                "Porsi": pct(p / sum(x[3] for x in h.pos_v2))} for nm, kel, m, p in h.pos_v2])
            baru = st.data_editor(df, hide_index=True, width="stretch", key="fs-capex-v2",
                                  disabled=["Komponen", "Kelompok", "Model (Rp juta)", "Porsi"],
                                  column_config={"Model (Rp juta)": st.column_config.NumberColumn(format="%.0f"),
                                                 "Custom (Rp juta)": st.column_config.NumberColumn(format="%.0f")})
            baru_g = {r["Komponen"]: float(r["Custom (Rp juta)"]) * 1e6 for _, r in baru.iterrows() if not pd.isna(r["Custom (Rp juta)"])}
            if baru_g != {k: v for k, v in ganti.items() if v is not None}:
                c["pos_v2"] = baru_g
                st.rerun()
            st.caption(f"Total M85 {n(sum(x[3] for x in h.pos_v2) / 1e6)} Rp juta × faktor investasi {n(d['umum']['f_investasi'], 2)}.")
    if versi == 2:
        bom = h.bom
        with ui.kartu("capex-bom"):
            kel = {"Peralatan proses": sum(x.total for x in bom.equipment), "Bejana tekan": sum(x.total for x in bom.vessel),
                   "Fasilitas pabrik": sum(x.total for x in bom.fasilitas), "Isi awal membran & cartridge": sum(x.total for x in bom.isi_awal),
                   "Engineering MIEP": bom.rekap["rp_mie"]}
            ui.judul_kartu("BOM CAPEX dari simulasi", kanan=f"total {n(sum(kel.values()) / 1e6)} Rp juta",
                           ket=f"{bom.N} train · faktor plant F = {n(bom.F, 3)} · sumber {ss.sumber_sim(d)[1]}")
            st.dataframe(pd.DataFrame([{"Kelompok": k, "Rp juta": n(v / 1e6), "Porsi": pct(v / sum(kel.values()))} for k, v in kel.items()]),
                         hide_index=True, width="stretch")
            for judul, rows in (("Equipment proses", bom.equipment), ("Pressure vessel", bom.vessel), ("Fasilitas plant", bom.fasilitas),
                                ("Isi awal", bom.isi_awal)):
                with st.expander(f"{judul} · {len(rows)} baris"):
                    st.dataframe(pd.DataFrame([{"Tahap": x.tahap, "Item": x.item, "Kode": x.kode, "Faktor": n(x.faktor, 2),
                                                "Jumlah": n(x.jumlah, 1), "Harga beli (USD)": n(x.harga_beli), "Material (Rp juta)": n(x.material / 1e6),
                                                "Instalasi (Rp juta)": n(x.instalasi / 1e6), "Total (Rp juta)": n(x.total / 1e6),
                                                "Masuk": int(x.masuk)} for x in rows]), hide_index=True, width="stretch")
    else:
        with ui.kartu("capex-epc"):
            tot_rmb = sum(e["konstruksi"] + e["peralatan"] + e["instalasi"] for e in d["investasi"]["epc"]) / 1e6
            _jk("", "Tabel EPC referensi (RMB)", kanan="informasi · tidak masuk hitungan",
                ket=f"Rincian EPC pabrik referensi dalam juta RMB (kurs Rp {n(d['investasi']['kurs_rmb'], 1)}). Di Excel kolom masuk = 0; "
                    f"CAPEX Versi 1 memakai angka USD agregat (USD {n(d['investasi']['referensi_usd'] / 1e6)} juta × Rp {n(d['investasi']['kurs'])}).")
            fk.batang([(e["nama"], (e["konstruksi"] + e["peralatan"] + e["instalasi"]) / 1e6,
                        f"{n((e['konstruksi'] + e['peralatan'] + e['instalasi']) / 1e6)} jt", WARNA[0] if e["masuk"] else "#A7B3BA")
                       for e in d["investasi"]["epc"]])
            st.caption(f"Total EPC {n(tot_rmb)} juta RMB ≈ Rp {n(tot_rmb * d['investasi']['kurs_rmb'] / 1e6, 2)} triliun.")
    _pra_proyek(versi, h)
    with ui.kartu("capex-catatan"):
        _jk("", "Catatan")
        st.caption(f"Kurs USD Rp {n(d['investasi']['kurs'])} dan RMB Rp {n(d['investasi']['kurs_rmb'], 1)}. Umur depresiasi & amortisasi, "
                   "beserta tabel depresiasi per kelompok aset, diatur di halaman Modal kerja & Pendanaan (langkah 6) sesuai blok "
                   "pajak kertas kerja (Panduan E246–E247).")


def _pra_proyek(versi: int, h) -> None:
    """Tabel biaya start-up / pra-proyek mock-up: (1) konsultan & perizinan, (2) bahan start-up, (3) tim OCC → masuk CAPEX Th0."""
    d = ss.data()
    inp = h.masukan(versi)
    c = d.setdefault("custom", {})
    r = fh.rincian_pra(d, versi, inp.bahan, h.p2.kapasitas_salt)
    with ui.kartu("capex-pra"):
        _jk("INPUT", "Biaya start-up / pra-proyek", kanan=f"total {n(inp.pra_proyek)} Rp juta",
            ket="Pra-proyek = (1) jasa konsultan & perizinan + (2) bahan baku dan utilitas saat start-up / komisioning + (3) tim OCC / "
                "pengawas konstruksi. Dicatat di Th0 (masuk total investasi) dan diamortisasi. Kolom Custom menggantikan nilai model; "
                "kosongkan untuk kembali.")
        ui.label_bagian("(1) Jasa konsultan & perizinan")
        gk = c.get(f"konsultan_v{versi}") or {}
        df = pd.DataFrame([{"Komponen": nm, "Rp juta (model)": m, "Custom (Rp juta)": cu} for nm, m, cu in r["konsultan"]])
        baru = st.data_editor(df, hide_index=True, width="stretch", key=f"fs-kons-{versi}", disabled=["Komponen", "Rp juta (model)"],
                              column_config={"Rp juta (model)": st.column_config.NumberColumn(format="localized"),
                                             "Custom (Rp juta)": st.column_config.NumberColumn(format="localized", min_value=0.0)})
        g2 = {str(i): float(v) for i, v in enumerate(baru["Custom (Rp juta)"]) if not pd.isna(v)}
        if g2 != {k: v for k, v in gk.items() if v is not None}:
            c[f"konsultan_v{versi}"] = g2
            st.rerun()
        st.caption(f"Subtotal konsultan & perizinan: model {n(sum(m for _, m, _ in r['konsultan']))} · dipakai "
                   f"{n(r['total_konsultan'])} Rp juta. Di kertas kerja ke-14 item masih 0.")
        k1, k2 = st.columns([3, 1], vertical_alignment="bottom")
        with k1:
            ui.label_bagian("(2) Bahan baku & utilitas start-up / komisioning")
        with k2:
            ss.angka("Lama start-up", ("investasi", "hari_startup"), satuan="hari", minimum=0.0, kunci="startup")
        hari_op = d["produksi"]["hari_operasi"]
        st.caption(f"Biaya = konsumsi per ton × harga × produksi × lama start-up ÷ {n(hari_op)} hari operasi (Panduan baris 108–118). "
                   "Isi Harga custom untuk menggantikan harga dasar khusus start-up.")
        gs = c.get(f"startup_v{versi}") or {}
        df = pd.DataFrame([{"Bahan / utilitas": b.nama, "Satuan": b.satuan, "Konsumsi per ton": b.konsumsi, "Produksi dasar (t)": q,
                            "Harga dasar (Rp/satuan)": b.harga * 1e6, "Harga custom (Rp/satuan)": hc, "Biaya (Rp juta)": biaya}
                           for b, q, hc, biaya, _ in r["bahan"]])
        baru = st.data_editor(df, hide_index=True, width="stretch", key=f"fs-startup-{versi}",
                              disabled=[k for k in df.columns if k != "Harga custom (Rp/satuan)"],
                              column_config={k: st.column_config.NumberColumn(format="localized") for k in df.columns
                                             if k not in ("Bahan / utilitas", "Satuan")})
        g2 = {str(i): float(v) for i, v in enumerate(baru["Harga custom (Rp/satuan)"]) if not pd.isna(v)}
        if g2 != {k: v for k, v in gs.items() if v is not None}:
            c[f"startup_v{versi}"] = g2
            st.rerun()
        st.caption(f"Subtotal bahan baku start-up {n(r['total_startup'], 2)} Rp juta.")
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
        df = pd.DataFrame([{"Posisi": o["nama"], "Orang": o["orang"], "Honor/bulan (Rp)": o["honor"], "Bulan": o["bulan"],
                            "Biaya (Rp juta)": o["orang"] * o["honor"] * o["bulan"] / 1e6} for o in iv["occ"]]
                          + [{"Posisi": "Biaya dinas", "Orang": None, "Honor/bulan (Rp)": iv["biaya_dinas"], "Bulan": None,
                              "Biaya (Rp juta)": iv["biaya_dinas"] / 1e6}])
        baru = st.data_editor(df, hide_index=True, width="stretch", key=f"fs-occ-tab-{versi}", disabled=["Posisi", "Biaya (Rp juta)"],
                              column_config={k: st.column_config.NumberColumn(format="localized") for k in df.columns if k != "Posisi"})
        ubah = False
        for o, (_, x) in zip(iv["occ"], baru.iterrows()):
            for k, kol in (("orang", "Orang"), ("honor", "Honor/bulan (Rp)"), ("bulan", "Bulan")):
                v = 0.0 if pd.isna(x[kol]) else float(x[kol])
                if v != o[k]:
                    o[k], ubah = v, True
        v = baru.iloc[-1]["Honor/bulan (Rp)"]
        v = 0.0 if pd.isna(v) else float(v)
        if v != iv["biaya_dinas"]:
            iv["biaya_dinas"], ubah = v, True
        if ubah:
            st.rerun()
        st.caption(f"Total tim OCC + dinas (nilai penuh) {n(r['occ_penuh'])} Rp juta. Di kertas kerja tim OCC tidak dimasukkan ke "
                   "investasi (tanda 0, temuan audit #28); aktifkan untuk melihat dampaknya.")
        fk.strip([("Konsultan & perizinan", n(r["total_konsultan"])), ("Bahan start-up", n(r["total_startup"])),
                  ("Tim OCC + dinas", n(r["occ"])),
                  ("Lahan · PPN · IDC", f"{n(iv['lahan'])} · {n(iv['ppn'])} · {n(iv['idc'])}"),
                  ("Total pra-proyek", n(inp.pra_proyek))])
