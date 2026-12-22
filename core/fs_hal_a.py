"""Halaman FS langkah 1 Pasar, 2 Produk, 4 CAPEX (mock-up "FS Desalinasi NaCl (9 langkah)")."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import fs_desember as fd
from core import fs_hitung as fh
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
    r = kp.ringkas(katalog())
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
def produk() -> None:
    ss.kepala(2, "Produk", "Katalog produk yang dijual, harga lokal/impor, harga dipakai, volume, dan spesifikasi garam. "
                           "Baris kertas kerja = nilai Excel; produk lain ilustrasi (ganti dengan data riset pasar).")
    d = ss.data()
    awal, kap_excel, kap_air = _katalog_excel()
    kat = katalog()
    r = kp.ringkas(kat)
    total = r["garam"]["pendapatan"] + r["air"]["pendapatan"] + r["mineral"]["pendapatan"]
    ui.baris_kpi([
        ui.kpi("Produk dicentang", f"{sum(x['cek'] for x in kat)} dari {len(kat)}", "", "garam, air, mineral"),
        ui.kpi("Volume garam", n(r["garam"]["volume"]), "t/th", f"{r['garam']['n']} produk garam"),
        ui.kpi("Volume air", n(r["air"]["volume"]), "m³/th", f"{r['air']['n']} produk air"),
        ui.kpi("Pendapatan total", n(total / 1e9, 0), "Rp M/th", "tahun 1, sebelum utilisasi"),
        ui.kpi("Harga garam basis", n(r["garam"]["harga"], 1), "Rp/kg", "rata-rata tertimbang"),
        ui.kpi("Harga air basis", n(r["air"]["harga"]), "Rp/m³", "rata-rata tertimbang"),
    ])
    _tag("INPUT", "Kapasitas pabrik & operasi", "Berlaku untuk Versi 1 dan Versi 2.")
    with ui.kartu("produk-kap"):
        c = st.columns(3)
        with c[0]:
            ss.angka("Hari operasi", ("produksi", "hari_operasi"), satuan="hari/tahun", minimum=1.0)
        with c[1]:
            ss.angka("Laju produksi garam", ("produksi", "laju_salt"), satuan="t/jam", minimum=0.0)
        with c[2]:
            ss.angka("Laju air tawar", ("produksi", "laju_air"), satuan="m³/jam", minimum=0.0)
        ds = fd.dasar(d)
        st.caption(f"Jam efektif operasi {n(ds.jam_operasi)} jam/tahun · kapasitas desain kertas kerja {n(ds.kapasitas_salt)} t/tahun "
                   f"garam dan {n(ds.kapasitas_air)} m³/tahun air. Volume garam dicentang menjadi kapasitas Versi 2 (BOM dihitung "
                   "pada volume ini); Versi 1 tetap pabrik referensi.")
    _tag("INPUT", "Katalog produk & harga jual", "Centang untuk memasukkan ke pendapatan. Harga Rp/kg (air: Rp/m³; volume m³/th).")
    with ui.kartu("produk-katalog"):
        df = pd.DataFrame(kat)
        cfg = {"cek": st.column_config.CheckboxColumn("✓", width="small"), "kelompok": st.column_config.TextColumn("Kelompok"),
               "nama": st.column_config.TextColumn("Produk", width="large"), "segmen": "Segmen", "spek": "Spesifikasi",
               "nacl": st.column_config.NumberColumn("NaCl min %", format="%.1f"),
               "lokal": st.column_config.NumberColumn("Lokal", format="%.1f"), "impor": st.column_config.NumberColumn("Impor", format="%.1f"),
               "dipakai": st.column_config.NumberColumn("Dipakai", format="%.1f"),
               "volume": st.column_config.NumberColumn("Volume", format="%.0f"), "satuan": "Sat."}
        baru = st.data_editor(df[list(cfg)], column_config=cfg, hide_index=True, width="stretch", num_rows="dynamic",
                              disabled=["kelompok"], key="fs-katalog", height=520)
        rows = [{k: _bersih(v) for k, v in r.items()} for r in baru.to_dict("records")]
        for x in rows:
            x["cek"] = bool(x.get("cek"))
            x["kelompok"] = x.get("kelompok") or "D · Tabel custom"
            x["satuan"] = x.get("satuan") or "ton"
            x["segmen"] = x.get("segmen") or "Offtaker"
            for k in ("volume", "dipakai"):
                x[k] = float(x.get(k) or 0)
        if rows != [{k: _bersih(v) for k, v in r.items()} for r in kat]:
            d["produk"] = rows
            kp.terapkan(d, rows, awal, kap_excel)
            st.rerun()
        st.caption("Produk mineral belum ada di model kertas kerja (pendapatan informasi saja). Produk dicentang dengan volume 0 "
                   "tidak menambah pendapatan.")
    r = kp.ringkas(d["produk"])
    _tag("HASIL", "Ringkasan per kategori", "Tahun 1 · otomatis")
    with ui.kartu("produk-ringkas"):
        tot = sum(r[j]["pendapatan"] for j in r) or 1
        st.dataframe(pd.DataFrame([{"Kategori": j.title(), "Produk": r[j]["n"], "Volume": n(r[j]["volume"]),
                                    "Pendapatan (Rp M/th)": n(r[j]["pendapatan"] / 1e9, 1), "Porsi": pct(r[j]["pendapatan"] / tot)}
                                   for j in ("garam", "air", "mineral")]), hide_index=True, width="stretch")
        kap = ss.hasil().p2.kapasitas_salt
        ok = r["garam"]["volume"] <= kap + 1e-6
        st.html(ui.badge("Cek kapasitas garam: OK" if ok else "Cek kapasitas garam: melebihi kapasitas", "ok" if ok else "bad")
                + f' <span class="ui-ket">Total garam dicentang {n(r["garam"]["volume"])} t · kapasitas Versi 2 {n(kap)} t/tahun.</span>')
    with ui.kartu("produk-spek"):
        ui.judul_kartu("Spesifikasi garam", kanan=f"acuan offtaker NaCl ≥ {n(kp.OFFTAKER_ACUAN_NACL, 1)} %")
        rows = [x for x in d["produk"] if x["cek"] and kp.jenis(x) == "garam" and x.get("nacl")]
        st.dataframe(pd.DataFrame([{"Produk": x["nama"], "NaCl min": f"{n(x['nacl'], 1)} %",
                                    "Selisih": f"{'+' if x['nacl'] >= kp.OFFTAKER_ACUAN_NACL else ''}{n(x['nacl'] - kp.OFFTAKER_ACUAN_NACL, 1)} pp",
                                    "Status": "Memenuhi" if x["nacl"] >= kp.OFFTAKER_ACUAN_NACL else "Di bawah acuan"} for x in rows]),
                     hide_index=True, width="stretch")
    with ui.kartu("produk-tahunan"):
        h = ss.hasil()
        umur = d["umum"]["umur"]
        ui.judul_kartu("Perhitungan per tahun", ket="Versi 2 · dibaca oleh perhitungan FS (setelah utilisasi & sensitivitas)")
        b = h.v2.baris
        tab = {"Uraian": ["Produksi garam (t)", "Pendapatan garam (Rp juta)", "Harga garam (Rp juta/t)", "Produksi air (m³)",
                          "Pendapatan air (Rp juta)"]}
        for t in range(1, umur + 1):
            tab[f"Th {t}"] = [n(b["produksi_salt"][t]), n(b["pendapatan_salt"][t]), n(b["harga_salt"][t], 4),
                              n(b["produksi_air"][t]), n(b["pendapatan_air"][t])]
        st.dataframe(pd.DataFrame(tab), hide_index=True, width="stretch")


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
            ui.judul_kartu("Tabel EPC referensi (RMB)", kanan="informasi · tidak masuk hitungan",
                           ket=f"Rincian EPC pabrik referensi (kurs Rp {n(d['investasi']['kurs_rmb'], 1)}/RMB). Kolom masuk = 0 di Excel.")
            st.dataframe(pd.DataFrame([{"Item": e["nama"], "Kelompok": e["kelompok"],
                                        "Total (juta RMB)": n((e["konstruksi"] + e["peralatan"] + e["instalasi"]) / 1e6, 1),
                                        "Masuk": e["masuk"]} for e in d["investasi"]["epc"]]), hide_index=True, width="stretch")
    _tag("INPUT", "Biaya start-up / pra-proyek", f"Total {n(inp.pra_proyek)} Rp juta = konsultan & perizinan + bahan start-up + tim OCC.")
    with ui.kartu("capex-pra"):
        kons = d["investasi"]["konsultan"] if versi == 1 else d["pil2"]["konsultan"]
        df = pd.DataFrame([{"Komponen": k["nama"], "Rp juta": k["nilai"]} for k in kons])
        baru = st.data_editor(df, hide_index=True, width="stretch", disabled=["Komponen"], key=f"fs-kons-{versi}",
                              column_config={"Rp juta": st.column_config.NumberColumn(format="%.0f")})
        nilai = [float(x or 0) for x in baru["Rp juta"]]
        if nilai != [k["nilai"] for k in kons]:
            for k, v in zip(kons, nilai):
                k["nilai"] = v
            st.rerun()
        ss.angka("Lama start-up", ("investasi", "hari_startup"), satuan="hari", minimum=0.0, kunci="startup")
        hari_op = d["produksi"]["hari_operasi"]
        prod = [fd.dasar(d).kapasitas_salt] * len(inp.bahan)
        if versi == 2:
            prod[-1] = h.p2.kapasitas_salt
        st.dataframe(pd.DataFrame([{"Bahan / utilitas": b_.nama, "Satuan": b_.satuan, "Konsumsi per ton": n(b_.konsumsi, 4),
                                    "Harga (Rp juta/satuan)": n(b_.harga, 6),
                                    "Biaya start-up (Rp juta)": n(b_.konsumsi * b_.harga * q * d["investasi"]["hari_startup"] / hari_op, 2)}
                                   for b_, q in zip(inp.bahan, prod)]), hide_index=True, width="stretch")
        st.caption("Biaya start-up = konsumsi per ton × harga × produksi × lama start-up ÷ hari operasi (Panduan baris 108–118).")
