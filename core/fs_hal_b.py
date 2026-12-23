"""Halaman FS langkah 5 OPEX, 6 Modal kerja & Pendanaan, 7 FS & Sensitivitas."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import fs_hitung as fh
from core import fs_komponen as fk
from core import fs_sesi as ss
from core import ui
from core.fs_hal_a import _custom_editor, _jk, _rincian_kimia

n, pct, thn = ss.n, ss.pct, ss.thn
WARNA = ui.SERI
RM_OPSI = {1: "1 · Manual % CAPEX + ganti membran & cartridge BOM", 2: "2 · BOM tanpa membran; membran & cartridge di bahan kimia (P190)",
           3: "3 · BOM dengan membran & cartridge"}


def _deret(h, kunci, umur):
    return [h.baris[kunci][t] for t in range(1, umur + 1)]


# ================================================================ 5. OPEX
NAMA_BAHAN = {1: ("Uap (steam)", "Uap (steam) beli kawasan"), 2: ("CNG", "CNG (bila boiler sendiri)"), 4: ("Make-up water", "Make-up water"),
              7: ("NaOH 32%", "NaOH 32% (dari NaOH 100% BOM)"), 8: ("HCl 30%", "HCl 30% (dari HCl 32% BOM)"),
              9: ("Bahan kimia lain & consumable membran", "Bahan kimia lain & consumable membran")}
SATUAN = {"m3": "m³", "mmbtu": "MMBtu"}
KET_TK = {"Direksi": "Biaya masuk total gaji, orang tidak dihitung (model)", "Staff": "Shift leader, produksi, QC, gudang",
          "Helper": "Helper produksi, bagging, maintenance, gudang, OB"}
RM_ITEM = {"pompa": ("Pompa umpan, tekanan tinggi & booster", "Mekanis berputar"), "px": ("Pressure exchanger / ERD", "Mekanis berputar"),
           "kompresor": ("Kompresor uap MVC", "Mekanis berputar"), "evap": ("Evaporator, HX pelat & mixer MVC", "Mekanis statis"),
           "kristal": ("Kristalisator & penanganan garam", "Mekanis berputar"), "pretreatment": ("Unit pretreatment", "Mekanis statis"),
           "vessel": ("Pressure vessel membran", "Mekanis statis"), "intake_outfall": ("Intake & outfall laut", "Fasilitas laut"),
           "tangki": ("Tangki air produk", "Mekanis statis"), "bagging": ("Lini pengantongan", "Mekanis berputar"),
           "instrumen": ("Instrumentasi & kontrol", "Instrumen"), "listrik": ("Sistem listrik", "Listrik"),
           "perpipaan": ("Perpipaan, valve & proteksi korosi", "Perpipaan"), "sipil": ("Sipil, bangunan, jalan & drainase", "Sipil")}
GRUP_MEM = [("NF", "Membran NF (nanofiltrasi)"), ("SWRO", "Membran SWRO"), ("LSRRO/OARO", "Membran LSRRO / OARO")]


def _g(x: float, d: int = 3) -> str:
    """Angka ringkas: sampai `d` desimal tanpa nol di belakang (format Indonesia)."""
    s = n(x, d)
    return s.rstrip("0").rstrip(",") if "," in s else s


def _pc(x: float, d: int = 1) -> str:
    """Persen ringkas tanpa spasi: 0,027 → '2,7%'."""
    return n(x * 100, d) + "%"


def _esk(x, umur: int) -> str:
    if not x.eskalasi:
        return "–"
    return f"{_g(x.eskalasi * 100, 2)}%/th" if x.eskalasi_sd >= umur else f"{_g(x.eskalasi * 100, 2)}% s/d Th{x.eskalasi_sd}"


def _nama_bahan(i: int, x, versi: int) -> str:
    return NAMA_BAHAN.get(i, (x.nama, x.nama))[versi - 1] if i in NAMA_BAHAN else x.nama


def _membran_th(h, d: dict, t: int) -> float:
    """Bagian biaya ganti membran (Rp juta) di dalam baris R&M Versi 2 tahun t."""
    p2, prm = d["pil2"], h.bom.param
    if p2["pola_membran"] == 1:
        return prm.rm_mem_rp / 1e6 if p2["pilihan_rm"] in (1, 3) else 0.0
    return h.v2_input.rm_tambahan[t] if t < len(h.v2_input.rm_tambahan) else 0.0


def _dasar_hasil(d: dict):
    """Hasil FS dari data kertas kerja (nilai model) untuk pembanding 'selisih dari model'; disimpan per sumber simulasi."""
    sim, label = ss.sumber_sim(d)
    c = st.session_state.get("fs_dasar_hasil")
    if not c or c[0] != label:
        from core import fs_desember as fd
        c = (label, fh.hitung(fd.muat_data(), sim))
        st.session_state["fs_dasar_hasil"] = c
    return c[1]


def _alur_opex(versi: int, d: dict, h, L, inp) -> None:
    b, t = L.baris, 2
    bom = h.bom
    total = b["hpp"][t] + b["pemasaran"][t] + b["admin"][t]
    pend = b["pendapatan"][t]
    bl = d["biaya_lain"]
    v2 = versi == 2
    mem = _membran_th(h, d, t) if v2 else 0.0
    p2 = d["pil2"]
    kap = inp.kapasitas_salt
    langkah = [dict(judul="Produksi dan pendapatan", chip="sama di kedua versi",
                    ket=f"garam {_g(b['harga_salt'][t], 6)} × {n(b['produksi_salt'][t])} t = {n(b['pendapatan_salt'][t])}; air "
                        f"{_g(b['harga_air'][t], 6)} × {_g(b['produksi_air'][t] / 1e6, 1)} juta m³ = {n(b['pendapatan_air'][t])}",
                    nilai=n(pend), satuan="Rp juta")]
    if v2:
        o = bom.opex
        langkah.append(dict(judul="Kebutuhan bahan per tahun", chip="hasil simulasi", nada="sim", gaya="b",
                            ket="dari simulasi WaterTAP: listrik = Σ daya per tahap × faktor × jam operasi; uap = panas kristalisator ÷ "
                                "entalpi; kimia = dosis mg/L × debit",
                            nilai=f"{n(o['u_lis'] / 1e6)} juta kWh · {_g(o['u_uap'] / 1e6, 2)} juta t uap · "
                                  f"{n(sum(k['t_thn'] for k in bom.kimia))} t kimia"))
    else:
        langkah.append(dict(judul="Kebutuhan bahan per tahun", chip="angka referensi", nada="warn", gaya="b",
                            ket=f"konsumsi per ton pabrik referensi × {n(kap)} t ({len(inp.bahan)} baris)", nilai=f"{len(inp.bahan)} bahan"))
    langkah += [dict(judul="Harga dan eskalasi", chip="tabel harga", nada="warn", gaya="b",
                     ket="harga dasar atau custom × (1 + eskalasi), berlaku sampai tahun tertentu per bahan",
                     nilai=f"Th1 {n(b['bahan_baku'][1])}", satuan="Rp juta"),
                dict(judul="Biaya bahan baku & utilitas", chip="Th2", nada="warn", gaya="b",
                     ket=(f"jumlah {len(inp.bahan)} baris, termasuk bahan kimia & consumable" if v2 else
                          f"jumlah {len(inp.bahan)} baris: listrik, bag, Na2SO4, dst."), nilai=n(b["bahan_baku"][t]), satuan="Rp juta"),
                dict(judul="Handling", chip="sama", ket="biaya per ton × tonase (rumus audit #25 tidak konsisten)",
                     nilai=n(b["handling"][t]), satuan="Rp juta"),
                dict(judul="Gaji dan overhead", chip="sama",
                     ket=f"gaji {n(b['gaji'][t])} ({n(inp.jumlah_tk)} karyawan); overhead {_pc(bl['overhead_tk'], 0)} × gaji = "
                         f"{n(b['overhead'][t])}", nilai=n(b["gaji"][t] + b["overhead"][t]), satuan="Rp juta")]
    if v2:
        ket_rm = {1: f"pilihan 1: manual {_pc(p2['rm_manual'])} × CAPEX {n(inp.capex)} + cartridge (membran dipisah)",
                  2: "pilihan 2: rincian BOM tanpa membran (membran & cartridge di bahan kimia)",
                  3: "pilihan 3: rincian BOM dengan cartridge (membran dipisah)"}[p2["pilihan_rm"]]
        langkah += [dict(judul="Repair & maintenance", chip="pilihan 1 / 2 / 3", nada="warn", gaya="b", ket=ket_rm,
                         nilai=n(b["rm"][t] - mem), satuan="Rp juta"),
                    dict(judul="Penggantian membran", chip=f"opsi {p2['pola_membran']}", nada="warn", gaya="b",
                         ket=("opsi 1: rata-rata per tahun, Σ biaya set × fraksi ganti" if p2["pola_membran"] == 1 else
                              "opsi 2: ganti serentak per umur membran (NF {}, SWRO {}, LSRRO {} th)".format(*p2["umur_membran"])),
                         nilai=n(mem), satuan="Rp juta")]
    else:
        langkah.append(dict(judul="Repair & maintenance", chip="persen tunggal", nada="warn", gaya="b",
                            ket=f"{_pc(inp.rm_pct, 0)} × CAPEX referensi {n(inp.capex)} (persen bisa diubah)", nilai=n(b["rm"][t]),
                            satuan="Rp juta"))
    no_ap = len(langkah) + 1
    langkah.append(dict(judul="Asuransi", chip=f"basis CAPEX V{versi}", nada="warn", gaya="b",
                        ket=f"{_pc(bl['asuransi_pct'])} × CAPEX {'BOM' if v2 else 'referensi'} {n(inp.capex)}",
                        nilai=n(b["asuransi"][t]), satuan="Rp juta"))
    dp = b["hpp"][t] - b["biaya_produksi"][t]
    langkah += [dict(judul="Biaya produksi", chip="jumlah", nada="sim", ket=" + ".join(str(i) for i in range(4, no_ap + 1)),
                     nilai=n(b["biaya_produksi"][t]), satuan="Rp juta"),
                dict(judul="HPP", chip="dipakai", nada="sim",
                     ket=f"biaya produksi dikoreksi selisih persediaan ({'+' if dp >= 0 else '−'}{n(abs(dp))})",
                     nilai=n(b["hpp"][t]), satuan="Rp juta"),
                dict(judul="Pemasaran dan administrasi", chip="sama",
                     ket=f"pemasaran {_pc(bl['pemasaran_pct'], 0)} × penjualan garam {n(b['pendapatan_salt'][t])} = {n(b['pemasaran'][t])}; "
                         f"administrasi {n(b['admin'][t])}", nilai=n(b["pemasaran"][t] + b["admin"][t]), satuan="Rp juta")]
    no_pa = len(langkah)
    pw = d["pajak_wacc"]
    langkah += [dict(judul="Total biaya operasi dan EBITDA", chip="ke Pendanaan", nada="ok",
                     ket=f"total = HPP + {no_pa} = {n(total)}; EBITDA = {n(pend)} − total", nilai=n(b["ebitda"][t]),
                     satuan=f"Rp juta · margin {_pc(b['ebitda'][t] / pend if pend else 0)}"),
                dict(judul="Depresiasi & amortisasi", chip="dari CAPEX", nada="warn", gaya="k",
                     ket=f"nilai aset ÷ umur ({pw['umur_depresiasi']} th) + pra-proyek ÷ umur ({pw['umur_amortisasi']} th), dari halaman CAPEX",
                     nilai=n(b["depresiasi"][t] + b["amortisasi"][t]), satuan="Rp juta/th"),
                dict(judul="EBIT", chip="langkah 6", nada="warn", gaya="k", ket="EBITDA − depresiasi & amortisasi",
                     nilai=n(b["ebit"][t]), satuan="Rp juta"),
                dict(judul=f"EBT, pajak {_pc(pw['pajak'], 0)}, dan EAT", chip="langkah 6", nada="warn", gaya="k",
                     ket=f"EBT = EBIT − bunga ({n(b['bunga'][t])}); pajak = {_pc(pw['pajak'], 0)} × EBT = {n(b['pajak'][t])}; EAT = EBT − pajak",
                     nilai=f"{n(b['ebt'][t])} → {n(b['eat'][t])}", satuan="Rp juta (EBT → EAT)"),
                dict(judul="Arus kas bersih (FCF)", chip="NPV · IRR", nada="ok", gaya="k",
                     ket=f"EBIT − pajak + D&A − kenaikan modal kerja ({n(b['kenaikan_modal_kerja'][t])})", nilai=n(b["arus_kas"][t]),
                     satuan="Rp juta")]
    with ui.kartu("opex-alur"):
        _jk("HASIL", "Alur perhitungan: dari produksi ke EBITDA dan arus kas", chip=(f"{ss.VERSI[versi]} · Th2 · Rp juta", "sim"),
            ket=("Versi 2 menurunkan kebutuhan bahan dari simulasi WaterTAP, memakai tiga pilihan R&M, dan memakai CAPEX BOM sebagai basis "
                 "R&M dan asuransi." if v2 else
                 "Versi 1 memakai konsumsi per ton dari pabrik referensi, R&M sebagai persen tunggal dari CAPEX referensi, dan asuransi dari "
                 "CAPEX yang sama.") + " Angka di bawah ikut berubah bila Anda mengisi harga custom atau mengubah R&M.")
        fk.alur3(langkah)
        st.caption("Kartu berwarna biru muda adalah langkah yang berbeda antara Versi 1 dan Versi 2. Kartu kuning adalah tahap berikutnya yang "
                   "dihitung di halaman Modal kerja & Pendanaan (umur depresiasi, pajak, dan bunga dapat diubah di sana); angkanya di sini "
                   "memakai nilai model.")
        ui.label_bagian("Perbedaan inti Versi 1 dan Versi 2")
        i1, i2 = h.masukan(1), h.masukan(2)
        u = p2["umur_membran"]
        uap2 = "boiler sendiri" if i2.bahan[2].konsumsi > 0 else "beli kawasan"
        fk.tabel(["Langkah", ss.VERSI[1], ss.VERSI[2]], [
            ["Sumber kebutuhan bahan", "Konsumsi per ton pabrik referensi", "Neraca daya, panas, dan dosis hasil simulasi WaterTAP"],
            ["Jumlah baris bahan", f"{len(i1.bahan)} baris (tanpa kimia pre-treatment dan membran)",
             f"{len(i2.bahan)} baris, termasuk {len(bom.kimia)} titik dosis kimia dan consumable"],
            ["Listrik", f"{_g(i1.bahan[3].konsumsi)} kWh/t · Rp {n(i1.bahan[3].harga * 1e6)}/kWh",
             f"{_g(i2.bahan[3].konsumsi, 0)} kWh/t · Rp {n(i2.bahan[3].harga * 1e6)}/kWh"],
            ["Uap", f"{_g(i1.bahan[1].konsumsi, 2)} t/t · Rp {n(i1.bahan[1].harga * 1e6)}/t",
             f"{_g(i2.bahan[1].konsumsi, 2)} t/t · Rp {n(i2.bahan[1].harga * 1e6)}/t ({uap2})"],
            ["Repair & maintenance", f"Satu persen: {_pc(i1.rm_pct, 0)} × CAPEX",
             f"Tiga pilihan; model memakai pilihan {p2['pilihan_rm']} ({_pc(i2.rm_pct, 2)})"],
            ["Penggantian membran", f"Tidak dirinci; masuk persen R&M {_pc(i1.rm_pct, 0)}",
             f"Pola 1 rata-rata per tahun atau pola 2 ganti per umur membran (NF {u[0]}, SWRO {u[1]}, LSRRO {u[2]} th)"],
            ["Asuransi", f"{_pc(bl['asuransi_pct'])} × {n(i1.capex)}", f"{_pc(bl['asuransi_pct'])} × {n(i2.capex)}"],
        ])


def _struktur_opex(versi: int, h, L, inp, d: dict) -> None:
    """Rekap komponen pembentuk total biaya operasi (Th2) + komposisi biaya produksi dan biaya per ton."""
    b = L.baris
    t = 2
    total = b["hpp"][t] + b["pemasaran"][t] + b["admin"][t]
    pend = b["pendapatan"][t]
    mem = _membran_th(h, d, t) if versi == 2 else 0.0
    komp = [("Bahan baku & utilitas", b["bahan_baku"][t], WARNA[0]), ("Handling", b["handling"][t], "#5B6B76"),
            ("Gaji", b["gaji"][t], "#1FA2B5"), ("Overhead", b["overhead"][t], "#7DBAC6"), ("R&M", b["rm"][t] - mem, "#E8892B")]
    if versi == 2:
        komp.append(("Penggantian membran", mem, "#5B7A86"))
    komp.append(("Asuransi", b["asuransi"][t], "#8A5200"))
    with ui.kartu("opex-tumpuk"):
        _jk("", "Dari pendapatan ke EBITDA", kanan=f"pendapatan Th2 = {n(pend)} Rp juta")
        seg = [("Bahan baku & utilitas", b["bahan_baku"][t], WARNA[0]),
               ("Gaji + overhead", b["gaji"][t] + b["overhead"][t] + b["handling"][t], "#1FA2B5"),
               ("R&M + membran + asuransi", b["rm"][t] + b["asuransi"][t], "#E8892B"),
               ("Pemasaran + adm.", b["pemasaran"][t] + b["admin"][t], "#A7B3BA"), ("EBITDA", b["ebitda"][t], "#13917A")]
        fk.tumpuk(seg, sum(v for _, v, _ in seg))
    dpers = b["hpp"][t] - b["biaya_produksi"][t]
    a, c = st.columns([1.25, 1])
    with a, ui.kartu("opex-struktur"):
        _jk("HASIL", "Struktur biaya operasi", chip=(ss.VERSI[versi], "sim"))
        baris = [[k, n(v), v / total if total else 0] for k, v, _ in komp]
        warna = [w for _, _, w in komp]
        baris.append(["Biaya produksi", n(b["biaya_produksi"][t]), b["biaya_produksi"][t] / total if total else 0])
        warna.append("#14212B")
        idx_prod = len(baris) - 1
        if abs(dpers) > 1e-9:
            baris.append([("Koreksi persediaan produk", "HPP − biaya produksi"), n(dpers), dpers / total if total else 0])
            warna.append("#A7B3BA")
        baris += [[("Pemasaran", f"{_pc(d['biaya_lain']['pemasaran_pct'], 0)} dari pendapatan"), n(b["pemasaran"][t]),
                   b["pemasaran"][t] / total if total else 0],
                  ["Administrasi", n(b["admin"][t]), b["admin"][t] / total if total else 0],
                  [("Total biaya operasi", "(memakai HPP)"), n(total), 1.0]]
        warna += ["#7DBAC6", "#B6DAE1", "#14212B"]
        fk.tabel(["Komponen", "Rp juta/th", "Porsi biaya operasi"], baris, angka={1}, total={idx_prod, len(baris) - 1}, porsi=2,
                 warna_porsi=warna)
    with c, ui.kartu("opex-produksi"):
        bp = b["biaya_produksi"][t]
        prod = b["produksi_salt"][t] or 1
        _jk("", "Biaya produksi", kanan=f"{n(bp)} Rp juta/th")
        isi = [(k, v, w) for k, v, w in komp if v > 0.0005 * bp]
        fk.donut(isi, n(bp / prod, 2), "jt/ton", tanpa_nilai=True, ukuran=140)
        harga = b["harga_salt"][t]
        st.caption(f"Biaya operasi per ton garam (turunan: total biaya operasi ÷ {n(prod)} t) dibanding harga garam Rp {n(harga, 2)} juta/t.")
        fk.batang([("Biaya/ton", total / prod, n(total / prod, 2), "#E8892B"), ("Harga garam", harga, n(harga, 2), WARNA[0])])


def _bahan_opex(versi: int, d: dict, h, L, inp) -> None:
    """Tabel bahan baku & utilitas per tahun (mock-up): harga dasar model, harga custom (isian), eskalasi, biaya Th1–Th2."""
    from core import fs_desember as fd
    b = L.baris
    umur = d["umum"]["umur"]
    kap = inp.kapasitas_salt
    c = d.setdefault("custom", {})
    if versi == 1:
        model = [x.harga * 1e6 for x in fd.input_pil1(fd.muat_data()).bahan]
        cust = [None if abs(x.harga * 1e6 - m) <= 1e-9 * max(1.0, m) else x.harga * 1e6 for x, m in zip(inp.bahan, model)]
    else:
        model = [x.harga * 1e6 for x in h.p2.input.bahan]
        g = c.get("harga_v2") or {}
        cust = [g.get(str(i)) for i in range(len(model))]
    with ui.kartu("opex-bahan"):
        _jk("HASIL", "Bahan baku & utilitas per tahun", chip=(f"{ss.VERSI[versi]} · {n(kap)} t/th", "sim"),
            ket="Konsumsi per ton × produksi garam = kebutuhan tahunan; kebutuhan × harga dasar × eskalasi = biaya. Biaya Th1 memakai harga "
                "dasar; Th2 sudah termasuk eskalasi. Isi harga custom untuk mengganti harga dasar; kosongkan untuk kembali ke nilai model. "
                "Perubahan langsung masuk ke struktur biaya dan EBITDA di atas. Nilai dalam Rp juta kecuali dinyatakan lain.")
        df = pd.DataFrame([{"Bahan / utilitas": _nama_bahan(i, x, versi), "Satuan": SATUAN.get(x.satuan, x.satuan),
                            "Konsumsi /ton": _g(x.konsumsi), "Kebutuhan /tahun": n(x.konsumsi * kap),
                            "Harga dasar (Rp/satuan)": _g(m), "Harga custom (Rp/satuan)": cu, "Eskalasi": _esk(x, umur),
                            "Biaya Th1": n(b[f"biaya_bahan_{i}"][1], 2), "Biaya Th2": n(b[f"biaya_bahan_{i}"][2], 2)}
                           for i, (x, m, cu) in enumerate(zip(inp.bahan, model, cust))])
        kanan = st.column_config.TextColumn(alignment="right")
        vals = _custom_editor(df, "Harga custom (Rp/satuan)", model, f"fs-bahan-v{versi}",
                              disabled=[k for k in df.columns if k != "Harga custom (Rp/satuan)"],
                              column_config={**{k: kanan for k in ("Konsumsi /ton", "Kebutuhan /tahun", "Harga dasar (Rp/satuan)",
                                                                    "Eskalasi", "Biaya Th1", "Biaya Th2")},
                                             "Harga custom (Rp/satuan)": st.column_config.NumberColumn(format="localized", min_value=0.0)})
        if versi == 1:
            ubah = False
            for x, m, v in zip(d["bahan"], model, vals):
                if x.get("rumus_harga"):
                    continue
                baru = (v if v is not None else m) / 1e6
                if abs(baru - x["harga"]) > 1e-15:
                    x["harga"], ubah = baru, True
            if ubah:
                st.rerun()
        else:
            g2 = {str(i): v for i, v in enumerate(vals) if v is not None}
            if g2 != {k: v for k, v in (c.get("harga_v2") or {}).items() if v is not None}:
                c["harga_v2"] = g2
                st.rerun()
        fk.subtotal("Total bahan baku & utilitas", [n(b["bahan_baku"][1], 2), n(b["bahan_baku"][2], 2)])
        biaya = sorted(((b[f"biaya_bahan_{i}"][1], i) for i in range(len(inp.bahan))), reverse=True)
        if versi == 1:
            a1, a2 = (_nama_bahan(i, inp.bahan[i], 1) for _, i in biaya[:2])
            st.caption(f"{a1} (Rp {n(inp.bahan[biaya[0][1]].harga * 1e6)}/{SATUAN.get(inp.bahan[biaya[0][1]].satuan, inp.bahan[biaya[0][1]].satuan)}) "
                       f"dan {a2} adalah pos terbesar. Versi 1 tidak memerinci zat kimia pre-treatment dan membran; hanya Na2SO4, NaOH, dan HCl. "
                       "Harga CNG di Excel adalah rumus dari energi, sehingga tidak diubah di sini.")
        else:
            lain = [k for k in h.bom.kimia if k["grup"] == "Lain"]
            st.caption(f"Listrik menyumbang sekitar {_pc(b['biaya_bahan_3'][1] / b['bahan_baku'][1] if b['bahan_baku'][1] else 0, 0)} dari total. "
                       f"Baris terakhir memuat {len({k['zat'] for k in lain})} zat kimia pada {len({k['titik'] for k in lain})} titik dosis, "
                       "consumable membran, dan uji laboratorium; rinciannya ada di tabel berikut dan di halaman CAPEX (biaya start-up).")


def _rm_opex(versi: int, d: dict, h, L, inp) -> None:
    b = L.baris
    prm = h.bom.param
    i2 = h.masukan(2)
    from core import fs_desember as fd
    dasar = fd.muat_data()
    with ui.kartu("opex-rm"):
        if versi == 1:
            _jk("INPUT", "Pilihan repair & maintenance (R&M)", chip=(ss.VERSI[1], "sim"),
                ket=f"Versi 1 menghitung R&M sebagai persen tunggal dari CAPEX referensi {n(inp.capex)} Rp juta; membran dan cartridge "
                    "tidak dirinci terpisah.")
            k1, k2, k3 = st.columns([1.1, 1, 1.6], vertical_alignment="bottom")
            with k1:
                ss.angka("R&M per tahun", ("biaya_lain", "rm_pct"), persen=True, satuan="% CAPEX", minimum=0.0)
            with k2:
                st.html(f'<div class="ui-ket">R&M tahun operasi</div><div style="font-size:24px;font-weight:700;color:#14212B">'
                        f'{n(b["rm"][2])} <small style="font-size:12px;font-weight:400;color:#5B6B76">Rp juta</small></div>')
            with k3:
                rm3 = prm.rm_pct_bom_mem * i2.capex
                st.html(f'<div class="ui-ket">Dibanding Versi 2 (opsi 3)</div><div style="font-size:16px;font-weight:700;color:#14212B;'
                        f'padding:6px 0">{n(rm3)} Rp juta · {_pc(prm.rm_pct_bom_mem, 2)}</div>')
            rm0 = dasar["biaya_lain"]["rm_pct"]
            st.caption(f"Nilai model: {_pc(rm0)} ({n(rm0 * inp.capex)}). Menurunkan satu poin persen menaikkan EBITDA sekitar "
                       f"Rp {n(inp.capex * 0.01 / 1e3)} miliar per tahun.")
            return
        p2 = d["pil2"]
        _jk("INPUT", "Pilihan repair & maintenance (R&M)", chip=(ss.VERSI[2], "sim"),
            ket=f"Versi 2 punya tiga cara menghitung R&M (pilihan 1/2/3 di model). Basisnya persen dari CAPEX {n(inp.capex)} Rp juta. "
                "Pilihan menentukan juga di mana biaya penggantian membran dan cartridge dicatat, dan hanya boleh dihitung satu kali.")
        with st.container(key="segmen-opex-rm"):
            ss.pilih("Pilihan R&M (Panduan P241)", ("pil2", "pilihan_rm"), RM_OPSI, horizontal=True, kunci="rm")
        pola1 = p2["pola_membran"] == 1
        mem, cart = prm.rm_mem_rp / 1e6, prm.rm_cart_rp / 1e6
        t1 = p2["rm_manual"] + ((mem if pola1 else 0.0) + cart) / inp.capex if inp.capex else 0.0
        tot1, tot2, tot3 = t1 * inp.capex, prm.rm_pct_bom * inp.capex + mem + cart, prm.rm_pct_bom_mem * inp.capex
        model_p = dasar["pil2"]["pilihan_rm"]
        memtxt = "termasuk membran rata-rata" if pola1 else "membran per umur (opsi 2)"
        fk.opsi3([
            dict(judul="Manual + ganti membran", chip="dipakai model" if model_p == 1 else "", nada="ok",
                 ket=f"Persen R&M diketik sendiri ({_pc(p2['rm_manual'])} CAPEX), ditambah cartridge. Membran diatur di pola penggantian di bawah.",
                 isi=[("Tarif R&M", f"{_pc(t1, 2)} CAPEX"), ("R&M tahun 1", n(tot1)), ("Membran & cartridge", memtxt),
                      ("Total pemeliharaan", n(tot1))]),
            dict(judul="BOM tanpa membran", chip="dipakai model" if model_p == 2 else "total = pilihan 3", nada="ok" if model_p == 2 else "netral",
                 ket="Rincian BOM bagian A–C. Cartridge dicatat di consumable; membran mengikuti pola penggantian.",
                 isi=[("Tarif R&M", f"{_pc(prm.rm_pct_bom, 2)} CAPEX"), ("R&M tahun 1", n(prm.rm_pct_bom * inp.capex)),
                      ("Membran & cartridge", f"{n(mem + cart)} di consumable"), ("Total pemeliharaan", n(tot2))]),
            dict(judul="BOM dengan membran & cartridge", chip="dipakai model" if model_p == 3 else "terlengkap", nada="ok",
                 ket="Rincian BOM bagian A–E; membran dan cartridge masuk R&M.",
                 isi=[("Tarif R&M", f"{_pc(prm.rm_pct_bom_mem, 2)} CAPEX"), ("R&M tahun 1", n(tot3)), ("Membran & cartridge", memtxt),
                      ("Total pemeliharaan", n(tot3))])], p2["pilihan_rm"])
        k1, _ = st.columns([1, 2.4])
        with k1:
            ss.angka("R&M manual (pilihan 1)", ("pil2", "rm_manual"), persen=True, satuan="% CAPEX", minimum=0.0, kunci="rm-manual")
        if p2["pilihan_rm"] == 1:
            fk.catatan(f"Pilihan 1 dipakai{' model Excel saat ini' if model_p == 1 else ''}. Tarif manual {_pc(p2['rm_manual'])} CAPEX "
                       f"{'lebih rendah' if tot1 < tot3 else 'lebih tinggi'} daripada rincian BOM (pilihan 3) sekitar {n(abs(tot3 - tot1))} "
                       "Rp juta per tahun; pastikan angka itu didukung kontrak pemeliharaan.", "netral")
        ui.label_bagian("Rincian R&M BOM (pilihan 2 dan 3) · Rp juta/tahun")
        rm = h.bom.rm
        from core import bom_desember as bd
        sub_a = rm["sub_a"] or 1.0
        rows = [[RM_ITEM[k][0], RM_ITEM[k][1], n(rm[k] / bd.PERSEN_RM[k] / 1e6), f"{_g(bd.PERSEN_RM[k] * 100, 2)}%", n(rm[k] / 1e6, 1),
                 rm[k] / sub_a] for k in RM_ITEM if k in rm]
        pel, jasa = rm["sub_a"] * bd.RM_PELUMAS, rm["sub_a"] * bd.RM_JASA
        rows += [["A. Subtotal suku cadang & material perbaikan", "", "", "", n(rm["sub_a"] / 1e6, 1), ""],
                 ["B. Pelumas, consumable bengkel & alat kerja", "Consumable", n(rm["sub_a"] / 1e6), f"{_g(bd.RM_PELUMAS * 100)}% × A",
                  n(pel / 1e6, 1), pel / sub_a],
                 ["C. Jasa vendor / kontraktor pemeliharaan", "Jasa", n(rm["sub_a"] / 1e6), f"{_g(bd.RM_JASA * 100)}% × A", n(jasa / 1e6, 1),
                  jasa / sub_a],
                 ["R&M BOM tanpa membran (A + B + C) · pilihan 2", "", "", "", n(rm["rm_tanpa"] / 1e6, 1), ""],
                 ["D. Penggantian membran NF, SWRO & LSRRO", "Membran", "", "fraksi ganti", n(prm.rm_mem_rp / 1e6, 1), prm.rm_mem_rp / sub_a],
                 ["E. Penggantian cartridge filter", "Consumable", "", "per tahun", n(prm.rm_cart_rp / 1e6, 1), prm.rm_cart_rp / sub_a],
                 ["R&M BOM dengan membran & cartridge (A–E) · pilihan 3", "", "", "", n((rm["rm_tanpa"] + prm.rm_mem_rp + prm.rm_cart_rp) / 1e6, 1),
                  ""]]
        na = len(RM_ITEM)
        fk.tabel(["Item pemeliharaan", "Kelompok", "Basis (Rp juta)", "% /th", "Biaya", "Porsi"], rows, angka={2, 3, 4},
                 total={na, na + 3, na + 6}, porsi=5,
                 warna_porsi=[WARNA[0]] * na + ["", "#7DBAC6", "#E8892B", "", "#1FA2B5", "#7DBAC6", ""])
        st.caption("Basis = harga beli material dari rincian BOM CAPEX. Tidak termasuk bahan kimia CIP dan teknisi harian. "
                   "Pembanding WaterTAP: pemeliharaan sekitar 1,6% CAPEX per tahun.")


def _pola_membran(d: dict, h, umur: int, tautan: bool = False) -> None:
    """`tautan`: di halaman Pendanaan pola dipilih lewat halaman (membran rata-rata / per N tahun), bukan radio."""
    from core import fs_desember as fd
    p2 = d["pil2"]
    prm = h.bom.param
    model_u = fd.muat_data()["pil2"]["umur_membran"]
    grup = {k: [0.0, 0.0, ""] for k, _ in GRUP_MEM}           # Σ n·h, Σ n·h·frep, tahap
    for x in h.bom.membran:
        if x["uf"]:
            continue
        nama = x["nama"]
        k = "NF" if nama.endswith(" NF") else ("SWRO" if nama.endswith(" SWRO") else "LSRRO/OARO")
        grup[k][0] += x["n_el"] * x["h_el"]
        grup[k][1] += x["n_el"] * x["h_el"] * x["frep"]
        grup[k][2] = grup[k][2] or x["tahap"].split(" ")[0]
    pola = p2["pola_membran"]
    label_pola = {1: "Opsi 1 · Rata-rata per tahun", 2: "Opsi 2 · Ganti per beberapa tahun sekali"}
    with ui.kartu("dana-pola" if tautan else "opex-pola"):
        _jk("INPUT", "Pola penggantian membran · Versi 2", chip=("mengubah R&M, EBITDA, EAT, dan arus kas", "warn"))
        if tautan:
            with st.container(horizontal=True, gap=None, key="versi-pola", width="content"):
                for i, (hal, _) in enumerate(ss.HAL_VERSI[6][1:], start=1):
                    with st.container(key=f"va-pola-{i}" if i == pola else f"vn-pola-{i}", width="content"):
                        st.page_link(hal, label=label_pola[i])
        else:
            with st.container(key="segmen-opex-pola"):
                ss.pilih("Pola (Panduan U246)", ("pil2", "pola_membran"), label_pola, horizontal=True, kunci="pola")
        rata_tot = prm.rm_mem_rp / 1e6
        st.caption(f"Opsi 1: biaya membran dibagi rata ke setiap tahun ({n(rata_tot)} Rp juta/th). Ini cara WaterTAP dan sama dengan nilai model."
                   if pola == 1 else "Opsi 2: satu set membran diganti serentak setiap N tahun sesuai umur dipakai; biayanya jatuh di tahun itu.")
        rows, rata_g = [], []
        for i, (k, nm) in enumerate(GRUP_MEM):
            s = prm.set_membran[i]
            rata = s * (grup[k][1] / grup[k][0]) if grup[k][0] else 0.0
            rata_g.append(rata)
            u = p2["umur_membran"][i]
            th = [t for t in range(1, umur) if t % u == 0]
            rows.append(dict(nm=nm, tahap=grup[k][2], s=s, um=model_u[i], u=u, rata=rata, th=th, tot=(rata * umur if pola == 1 else s * len(th))))
        df = pd.DataFrame([{"Kelompok membran": f"{r['nm']} · Tahap {r['tahap']}" if r["tahap"] else r["nm"],
                            "Biaya 1 set (Rp juta)": n(r["s"]), "Umur model (th)": str(r["um"]), "Custom umur (th)": None,
                            "Opsi 1 · rata-rata /th": n(r["rata"]), "Opsi 2 · tahun penggantian": ", ".join(map(str, r["th"])) or "–",
                            "Total 25 th (opsi aktif)": n(r["tot"])} for r in rows])
        df["Custom umur (th)"] = [None if r["u"] == r["um"] else float(r["u"]) for r in rows]
        vals = _custom_editor(df, "Custom umur (th)", [float(r["um"]) for r in rows], "fs-umur-mem",
                              disabled=[k for k in df.columns if k != "Custom umur (th)"],
                              column_config={
                                  "Kelompok membran": st.column_config.TextColumn(width=255),
                                  "Biaya 1 set (Rp juta)": st.column_config.TextColumn(alignment="right", width=125),
                                  "Umur model (th)": st.column_config.TextColumn(alignment="right", width=110),
                                  "Custom umur (th)": st.column_config.NumberColumn(min_value=1, max_value=30, step=1, format="%d", width=120),
                                  "Opsi 1 · rata-rata /th": st.column_config.TextColumn(alignment="right", width=130),
                                  "Opsi 2 · tahun penggantian": st.column_config.TextColumn(width=165),
                                  "Total 25 th (opsi aktif)": st.column_config.TextColumn(alignment="right", width=150)})
        baru = [int(round(v)) if v is not None else int(r["um"]) for v, r in zip(vals, rows)]
        if baru != list(p2["umur_membran"]):
            p2["umur_membran"] = baru
            st.rerun()
        fk.subtotal("Total", [n(sum(prm.set_membran)), n(sum(rata_g)), n(sum(r["tot"] for r in rows))])
        tot1 = sum(rata_g) * umur
        tot2 = sum(r["s"] * len(r["th"]) for r in rows)
        st.html(f'<dl class="fk-dl"><dt>Opsi 1: total {umur} tahun</dt><dd>{n(tot1)} Rp juta</dd>'
                f'<dt>Opsi 2: total {umur} tahun</dt><dd>{n(tot2)} Rp juta</dd><dt>Selisih (opsi 2 − opsi 1)</dt>'
                f'<dd>{"−" if tot2 < tot1 else "+"}{n(abs(tot2 - tot1))} Rp juta</dd></dl>')
        ui.label_bagian("Biaya penggantian membran per tahun · Rp miliar")
        per = [(sum(rata_g) if pola == 1 else sum(r["s"] for r in rows if t in r["th"])) for t in range(1, umur + 1)]
        fk.kolom([v / 1e3 for v in per], [n(v / 1e3) if v else "" for v in per], [str(t) for t in range(1, umur + 1)],
                 ["#A3B4BB" if pola == 1 else "#D9534F" for _ in per], tinggi=90)
        st.caption("Umur model: NF {} th, SWRO {} th, LSRRO/OARO {} th. Umur dipakai menentukan tahun penggantian pada opsi 2; opsi 1 memakai "
                   "fraksi ganti tahunan dari rincian BOM. Harga membran tanpa eskalasi.".format(*model_u))


def _ebitda_v2(d: dict, h, L, umur: int) -> None:
    e = _deret(L, "ebitda", umur)
    ganti = [t for t in range(1, umur + 1) if d["pil2"]["pola_membran"] == 2 and _membran_th(h, d, t) > 0]
    with ui.kartu("opex-ebitda"):
        _jk("HASIL", f"EBITDA per tahun, Th1–{umur} · Versi 2", chip=(f"Σ {umur} th: {n(sum(e))} Rp juta · Rp miliar per tahun", "sim"))
        fk.kolom([x / 1e3 for x in e], [n(x / 1e3) for x in e], [str(t) for t in range(1, umur + 1)],
                 ["#D9534F" if t in ganti else "#13917A" for t in range(1, umur + 1)], tinggi=110)
        st.caption("Batang merah menandai tahun penggantian membran pada opsi 2. Tren turun pelan mengikuti eskalasi biaya. Dampak ke laba "
                   "bersih, arus kas, dan DSCR ada di halaman Modal kerja & Pendanaan Versi 2.")


def _bom_tarif(d: dict, h, L, inp) -> None:
    b = L.baris
    o = h.bom.opex
    kap = inp.kapasitas_salt or 1
    a, c = st.columns([1.15, 1])
    with a, ui.kartu("opex-bomopex"):
        tot = b["bahan_baku"][1]
        _jk("", "BOM OPEX dari simulasi", kanan=f"total {n(tot)} · Rp {n(tot * 1e6 / kap)}/t")
        nama = {3: f"Listrik ({n(inp.bahan[3].harga * 1e6)} Rp/kWh)", 9: "Bahan kimia & konsumabel membran", 5: "Kantong kemasan",
                0: "Air laut", 1: "Uap", 7: "NaOH", 8: "HCl", 2: "CNG", 4: "Air make-up", 6: "Na2SO4"}
        item = sorted(((b[f"biaya_bahan_{i}"][1], i) for i in range(len(inp.bahan))), reverse=True)
        warna = [WARNA[0], "#1FA2B5", "#E8892B", "#7DBEC9", "#A7B3BA", "#A7B3BA", "#A7B3BA", "#A7B3BA", "#A7B3BA", "#A7B3BA"]
        fk.batang([(nama.get(i, inp.bahan[i].nama), v, f"{n(v)} ({_pc(v / tot if tot else 0)})", warna[j])
                   for j, (v, i) in enumerate(item) if v >= 0.0005 * tot])
        st.caption(f"Listrik {n(h.bom.param.daya_kw)} kW ({_g(inp.bahan[3].konsumsi, 0)} kWh/t) mendominasi, sekitar "
                   f"{_pc(b['biaya_bahan_3'][1] / tot if tot else 0, 0)} BOM OPEX. Uap {n(o['u_uap'])} t/th.")
    with c, ui.kartu("opex-tarif"):
        _jk("", "Uji tarif listrik", chip=("estimasi", "warn"))
        st.caption("Pilih tarif (Rp/kWh) untuk melihat dampak ke biaya listrik dan EBITDA Versi 2. Pratinjau saja; tidak mengubah data.")
        dasar = inp.bahan[3].harga * 1e6
        pilihan = sorted({1200, 1350, 1500, 1650, 1800, int(round(dasar))})
        with st.container(key="segmen-opex-tarif"):
            tarif = st.radio("Tarif (Rp/kWh)", pilihan, index=pilihan.index(int(round(dasar))), horizontal=True, key="fs-uji-tarif",
                             format_func=lambda x: n(x), label_visibility="collapsed")
        lis = b["biaya_bahan_3"][2]
        baru = lis * tarif / dasar if dasar else 0.0
        eb = b["ebitda"][2] - (baru - lis)
        pend = b["pendapatan"][2]
        st.html(f'<dl class="fk-dl"><dt>Biaya listrik</dt><dd>{n(baru)} Rp juta</dd>'
                f'<dt>Selisih dari dasar</dt><dd>{"tarif dasar" if abs(baru - lis) < 0.5 else ("+" if baru > lis else "−") + n(abs(baru - lis)) + " Rp juta"}</dd>'
                f'<dt>EBITDA</dt><dd>{n(eb)} Rp juta</dd><dt>Margin EBITDA</dt><dd>{_pc(eb / pend if pend else 0)}</dd></dl>')


def _tenaga_kerja(versi: int, d: dict, h, L, inp, umur: int) -> None:
    b = L.baris
    org = d["biaya_lain"]["organisasi"]
    with ui.kartu("opex-tk"):
        _jk("INPUT", "Tenaga kerja & gaji", chip=(f"Panduan B207:I217 · {ss.VERSI[versi]}", "sim"),
            ket="Biaya per tahun = jumlah orang × gaji per bulan × kali gaji per tahun (12 bulan + THR/bonus). Jumlah orang, gaji, dan kali "
                "gaji bisa diketik sendiri; kolom terakhir menentukan apakah jabatan dihitung dalam jumlah tenaga kerja. Perubahan langsung "
                "mengubah gaji, overhead, biaya operasi, EBITDA, dan grafik di bawah.")
        st.caption("Cara mengubah: klik dua kali sel di kolom bertanda ✎ (Jumlah, Gaji/bulan, Kali gaji/tahun), ketik angka baru, lalu "
                   "tekan Enter. Centang atau kosongkan kolom terakhir dengan sekali klik.")
        # angka dikirim sebagai float agar tipe kolom tidak berubah setelah edit pertama (tabel tidak dimuat ulang)
        df = pd.DataFrame([{"Jabatan": o["jabatan"], "Status": o["status"], "Keterangan": KET_TK.get(o["jabatan"], ""),
                            "Jumlah (orang)": float(o["orang"]), "Gaji/bulan (Rp)": float(o["gaji"]), "Kali gaji/tahun": float(o["kali"]),
                            "Biaya/tahun (Rp juta)": n(o["orang"] * o["gaji"] * o["kali"] / 1e6), "Dihitung jumlah": bool(o["dihitung"])}
                           for o in org])
        baru = st.data_editor(df, hide_index=True, width="stretch", key="fs-org", height=35 * (len(df) + 1) + 3,
                              disabled=["Jabatan", "Status", "Keterangan", "Biaya/tahun (Rp juta)"],
                              column_config={"Jumlah (orang)": st.column_config.NumberColumn(format="localized", min_value=0.0),
                                             "Gaji/bulan (Rp)": st.column_config.NumberColumn(format="localized", min_value=0.0),
                                             "Kali gaji/tahun": st.column_config.NumberColumn(format="localized", min_value=0.0),
                                             "Biaya/tahun (Rp juta)": st.column_config.TextColumn(alignment="right"),
                                             "Dihitung jumlah": st.column_config.CheckboxColumn()})
        ubah = False
        for o, (_, r) in zip(org, baru.iterrows()):
            for k, kol in (("orang", "Jumlah (orang)"), ("gaji", "Gaji/bulan (Rp)"), ("kali", "Kali gaji/tahun"), ("dihitung", "Dihitung jumlah")):
                v = int(bool(r[kol])) if k == "dihitung" else (0.0 if pd.isna(r[kol]) else float(r[kol]))
                if v != o[k]:
                    o[k], ubah = v, True
        if ubah:
            st.rerun()
        gaji1 = sum(o["orang"] * o["gaji"] * o["kali"] for o in org) / 1e6
        fk.subtotal("Total tenaga kerja & biaya gaji (Th1) · kali gaji: 12 bulan + THR/bonus",
                    [f"{n(sum(o['orang'] for o in org))} orang", n(gaji1)])
        k1, k2, k3 = st.columns([1, 1, 2.4], vertical_alignment="bottom")
        with k1:
            ss.angka("Eskalasi gaji per tahun", ("biaya_lain", "eskalasi_gaji"), persen=True, satuan="%")
        with k2:
            ss.angka("Overhead tenaga kerja", ("biaya_lain", "overhead_tk"), persen=True, satuan="% gaji")
        with k3:
            st.caption("Gaji tahun ke-t = total Th1 × (1 + eskalasi)^(t − 1). Overhead = persen × gaji. Nilai dasar Excel: eskalasi 5%, overhead 20%.")
        dasar = _dasar_hasil(d).versi(versi).baris
        go2 = b["gaji"][2] + b["overhead"][2]
        sel = go2 - (dasar["gaji"][2] + dasar["overhead"][2])
        tk = inp.jumlah_tk or 1
        fk.kk_baris([("Tenaga kerja dihitung", n(inp.jumlah_tk), f"dari {n(sum(o['orang'] for o in org))} orang"),
                     ("Gaji Th1 (Rp juta)", n(b["gaji"][1]), f"{n(b['gaji'][1] / tk, 1)} per orang"),
                     ("Gaji Th2 (Rp juta)", n(b["gaji"][2]), ""), ("Overhead Th2 (Rp juta)", n(b["overhead"][2]), ""),
                     ("Gaji + overhead Th2", n(go2), f"selisih dari model {'+' if sel >= 0 else '−'}{n(abs(sel))}")], sorot_akhir=True)
        ui.label_bagian(f"Gaji + overhead per tahun Th1–{umur} (Rp miliar)")
        g = [b["gaji"][t] + b["overhead"][t] for t in range(1, umur + 1)]
        fk.kolom([x / 1e3 for x in g], [n(x / 1e3) for x in g], [str(t) for t in range(1, umur + 1)], "#1FA2B5", tinggi=90)
        st.caption(f"Total {umur} tahun {n(sum(g))} Rp juta."
                   + (f" Skala tenaga kerja pil 2 mengikuti eksponen {_g(d['pil2']['eksponen_tk'], 2)} terhadap kapasitas (Panduan L49); "
                      "tabel di atas adalah dasar kapasitas model." if versi == 2 else ""))


def opex(versi: int) -> None:
    ss.kepala(5, "OPEX", "Biaya operasi tahunan (tahun operasi 2, kapasitas penuh). Versi 1 memakai angka referensi; Versi 2 memakai BOM "
                         "utilitas dan bahan kimia hasil simulasi WaterTAP. Nilai dalam Rp juta per tahun.", versi)
    d = ss.data()
    h = ss.hasil()
    L, inp = h.versi(versi), h.masukan(versi)
    b = L.baris
    umur = d["umum"]["umur"]
    prod2 = b["produksi_salt"][2] or 1
    total = b["hpp"][2] + b["pemasaran"][2] + b["admin"][2]
    pend = b["pendapatan"][2] or 1
    lain = h.versi(3 - versi).baris
    ui.baris_kpi([
        ui.kpi("Total biaya operasi", n(total), "Rp juta/th", "Th2, kapasitas penuh"),
        ui.kpi("Biaya produksi", n(b["biaya_produksi"][2]), "Rp juta/th", "sebelum pemasaran & adm."),
        ui.kpi("EBITDA", n(b["ebitda"][2]), "Rp juta/th", f"pendapatan {n(b['pendapatan'][2])}"),
        ui.kpi("Margin EBITDA", n(b["ebitda"][2] / pend * 100, 1), "%",
               f"Versi {3 - versi}: {_pc(lain['ebitda'][2] / lain['pendapatan'][2] if lain['pendapatan'][2] else 0)}"),
        ui.kpi("Biaya per ton", n(total / prod2, 2), "Rp juta/t", f"turunan, {n(prod2)} t/th"),
    ])
    _alur_opex(versi, d, h, L, inp)
    _struktur_opex(versi, h, L, inp, d)
    _bahan_opex(versi, d, h, L, inp)
    with ui.kartu("opex-kimia"):
        _jk("INPUT", "Rincian “Bahan kimia lain & consumable membran”", chip=(ss.VERSI[versi], "sim"),
            ket=("Setiap baris adalah satu zat pada satu titik dosis. Antiscalant muncul beberapa kali karena dosisnya berbeda di tiap tahap. "
                 "Total baris ini masuk ke baris \"Bahan kimia lain\" di tabel bahan baku, struktur biaya, dan EBITDA." if versi == 2 else
                 "Versi 1 tidak memerinci zat kimia pre-treatment dan membran; hanya Na2SO4, NaOH, dan HCl yang tercatat di tabel bahan baku "
                 "di atas. Rincian titik dosis tersedia di Versi 2."))
        if versi == 2:
            _rincian_kimia(h, label=False)
    _rm_opex(versi, d, h, L, inp)
    if versi == 2:
        _pola_membran(d, h, umur)
        _ebitda_v2(d, h, L, umur)
        _bom_tarif(d, h, L, inp)
    else:
        with ui.kartu("opex-catatan"):
            _jk("", "Catatan Versi 1")
            st.caption(f"Bahan baku dan utilitas Versi 1 adalah angka agregat dari pabrik referensi ({n(b['bahan_baku'][2])} Rp juta/th). "
                       "Rincian listrik, uap, dan bahan kimia baru tersedia pada Versi 2 melalui simulasi.")
    _tenaga_kerja(versi, d, h, L, inp, umur)


# ================================================================ 6. MODAL KERJA & PENDANAAN
def _kurung(x: float) -> str:
    """Angka akuntansi: negatif dalam kurung."""
    return f"({n(abs(x))})" if x < -0.5 else ("0" if abs(x) < 0.5 else n(x))


def _depresiasi(versi: int, h, L, inp) -> None:
    """Rincian depresiasi aset fisik (CAPEX) dan amortisasi aset non-fisik (pra-proyek & IDC), garis lurus tanpa nilai sisa."""
    d = ss.data()
    b = L.baris
    umur = d["umum"]["umur"]
    ud, ua = d["pajak_wacc"]["umur_depresiasi"], d["pajak_wacc"]["umur_amortisasi"]
    r = fh.rincian_pra(d, versi, h.p2.input.bahan if versi == 2 else inp.bahan, h.p2.kapasitas_salt)
    with ui.kartu("dana-depr"):
        _jk("HASIL", "Depresiasi & amortisasi", chip=(f"{ss.VERSI[versi]} · Panduan E246–E247", "sim"),
            ket="Kertas kerja memakai satu umur untuk semua aset fisik dan satu umur untuk aset non-fisik (garis lurus, tanpa nilai sisa). "
                "Depresiasi = nilai aset fisik ÷ umur; amortisasi = nilai non-fisik ÷ umur. Umur diatur di kartu Penyusutan di atas.")
        a, c = st.columns(2)
        with a:
            ui.label_bagian("Depresiasi aset fisik (CAPEX)")
            fk.tabel(["Kelompok aset", "Nilai (Rp juta)", "Masa manfaat (th)", "Depresiasi/th"],
                     [[f"CAPEX pabrik · {'referensi' if versi == 1 else 'BOM WaterTAP'}", n(inp.capex), str(ud), n(b["depresiasi"][1])],
                      ["Total depresiasi", n(inp.capex), "", n(b["depresiasi"][1])]], angka={1, 2, 3}, total={1})
        with c:
            ui.label_bagian("Amortisasi aset non-fisik (pra-proyek & IDC)")
            nf = [("Jasa konsultan & perizinan", r["total_konsultan"]), ("Bahan baku start-up", r["total_startup"]),
                  ("Tim OCC + dinas", r["occ"]), ("IDC (bunga masa konstruksi)", d["investasi"]["idc"])]
            fk.tabel(["Komponen", "Nilai (Rp juta)", "Masa manfaat (th)", "Amortisasi/th"],
                     [[k_, n(v), str(ua), n(v / ua if ua else 0)] for k_, v in nf]
                     + [["Total amortisasi", n(sum(v for _, v in nf)), "", n(b["amortisasi"][1])]], angka={1, 2, 3}, total={len(nf)})
        ui.label_bagian("Beban depresiasi + amortisasi per tahun operasi · Rp miliar")
        fig = go.Figure()
        th = [f"Th{t}" for t in range(1, umur + 1)]
        fig.add_bar(x=th, y=[b["depresiasi"][t] / 1e3 for t in range(1, umur + 1)], name="Depresiasi", marker_color=WARNA[0])
        fig.add_bar(x=th, y=[b["amortisasi"][t] / 1e3 for t in range(1, umur + 1)], name="Amortisasi", marker_color="#E8892B")
        fig.update_layout(barmode="stack", bargap=0.08)
        st.plotly_chart(ui.grafik(fig, 240), width="stretch")


def _alur_dana(versi: int, d: dict, L, inp) -> None:
    b, t = L.baris, 2
    iv, pw = d["investasi"], d["pajak_wacc"]
    eq = L.investasi - L.kredit_ki
    kew = b["angsuran_ki"][t] + b["angsuran_kmk"][t] + b["bunga"][t]
    dscr = b["arus_kas"][t] / kew if kew > 0 else None
    g = dict(chip="dihitung di sini", nada="ok", gaya="g")
    langkah = [
        dict(judul="Total investasi Th0", chip="dari CAPEX", nada="sim", gaya="b",
             ket=f"CAPEX pabrik {n(inp.capex)} + pra-proyek {n(inp.pra_proyek)}", nilai=n(L.investasi), satuan="Rp juta"),
        dict(judul="Sumber dana", ket=f"KI = {_pc(inp.porsi_ki, 0)} × investasi; ekuitas = sisanya ({_pc(1 - inp.porsi_ki, 0)})",
             nilai=f"{n(L.kredit_ki)} / {n(eq)}", satuan="Rp juta (KI / ekuitas)", **g),
        dict(judul="EBITDA", chip="dari OPEX", nada="warn", gaya="k",
             ket=f"pendapatan {n(b['pendapatan'][t])} − biaya operasi (HPP, pemasaran, administrasi)", nilai=n(b["ebitda"][t]),
             satuan="Rp juta"),
        dict(judul="Depresiasi per tahun", ket=f"CAPEX pabrik ÷ umur depresiasi ({pw['umur_depresiasi']} th)", nilai=n(b["depresiasi"][t]),
             satuan="Rp juta/th", **g),
        dict(judul="Amortisasi per tahun", ket=f"pra-proyek ÷ umur amortisasi ({pw['umur_amortisasi']} th)", nilai=n(b["amortisasi"][t]),
             satuan="Rp juta/th", **g),
        dict(judul="EBIT", ket="EBITDA − depresiasi − amortisasi", nilai=n(b["ebit"][t]), satuan="Rp juta", **g),
        dict(judul="Beban bunga KI + KMK", ket=f"saldo awal × bunga (KI {_g(iv['bunga_ki'] * 100, 2)}%, KMK {_g(iv['bunga_kmk'] * 100, 2)}%)",
             nilai=n(b["bunga"][t]), satuan="Rp juta", **g),
        dict(judul="Laba sebelum pajak (EBT)", ket="EBIT − beban bunga", nilai=n(b["ebt"][t]), satuan="Rp juta", **g),
        dict(judul="Pajak penghasilan", ket=f"{_pc(pw['pajak'], 0)} × EBT", nilai=n(b["pajak"][t]), satuan="Rp juta", **g),
        dict(judul="Laba bersih (EAT)", ket="EBT − pajak", nilai=n(b["eat"][t]), satuan="Rp juta", **g),
        dict(judul="Arus kas bersih (FCF)", ket=f"EBIT − pajak + D&A − kenaikan modal kerja ({n(b['kenaikan_modal_kerja'][t])})",
             nilai=n(b["arus_kas"][t]), satuan="Rp juta", **g),
        dict(judul="Kewajiban utang dan DSCR", ket=f"angsuran pokok + bunga = {n(kew)}; DSCR = FCF ÷ kewajiban",
             nilai=n(dscr, 2) if dscr is not None else "–", satuan="DSCR Th2", **g),
        dict(judul="NPV dan IRR", ket=f"FCF {d['umum']['umur']} tahun didiskontokan pada WACC aktif {_pc(inp.wacc, 2)}",
             nilai=f"{n(L.npv)} · {pct(L.irr, 2).replace(' ', '')}", satuan="Rp juta · IRR", **g),
    ]
    with ui.kartu("dana-alur"):
        _jk("HASIL", "Alur perhitungan: dari CAPEX dan OPEX ke arus kas", chip=(f"{ss.VERSI[versi]} · Th2 · Rp juta", "sim"))
        k1, k2 = st.columns([2, 1], vertical_alignment="center")
        with k1:
            st.html('<div class="fk-chips">' + ui.badge("dari CAPEX", "sim", kecil=True) + ui.badge("dari OPEX", "warn", kecil=True)
                    + ui.badge("dihitung di halaman ini", "ok", kecil=True) + "</div>")
        with k2, st.container(horizontal=True, horizontal_alignment="right", key="dana-buka"):
            st.page_link(ss.HAL_VERSI[4][versi - 1][0], label=f"Buka CAPEX Versi {versi}")
            st.page_link(ss.HAL_VERSI[5][versi - 1][0], label=f"Buka OPEX Versi {versi}")
        fk.alur3(langkah)
        st.caption("Angka mengikuti isian di bawah dan isian Custom di halaman CAPEX/OPEX (satu sumber data).")


def _skenario_rm(d: dict, h, inp) -> None:
    prm = h.bom.param
    p2 = d["pil2"]
    with ui.kartu("dana-rm"):
        _jk("INPUT", "Skenario OPEX Versi 2: pemeliharaan", chip=("sama dengan halaman OPEX Versi 2", "warn"),
            ket="Pilihan R&M dan pola penggantian membran memengaruhi EBITDA, EBIT, EAT, FCF, dan DSCR di bawah. Pengaturan ini dipakai "
                "bersama dengan halaman OPEX Versi 2.")
        with st.container(key="pilkartu-dana-rm"):
            ss.pilih("Pilihan R&M", ("pil2", "pilihan_rm"),
                     {1: f"**Pilihan 1 · manual + membran**  \n{_pc(p2['rm_manual'], 2)} CAPEX (manual)",
                      2: f"**Pilihan 2 · BOM tanpa membran**  \n{_pc(prm.rm_pct_bom, 2)} CAPEX",
                      3: f"**Pilihan 3 · BOM dengan membran**  \n{_pc(prm.rm_pct_bom_mem, 2)} CAPEX"}, horizontal=True, kunci="rm",
                     label_visibility="collapsed")
        k1, _ = st.columns([1, 2.4])
        with k1:
            ss.angka("Persen R&M manual (opsi 1, custom)", ("pil2", "rm_manual"), persen=True, satuan="% CAPEX", minimum=0.0, kunci="rm-manual")
        st.caption(f"Model Excel memakai pilihan 1 (default 1,6% CAPEX). Mengubah persen manual menggeser R&M sebesar selisih × CAPEX "
                   f"{n(inp.capex)} Rp juta.")


def _penyusutan_pinjaman(d: dict, L, inp) -> None:
    b = L.baris
    a, c = st.columns(2)
    with a, ui.kartu("dana-susut"):
        _jk("INPUT", "Penyusutan, amortisasi & pajak")
        k = st.columns(3)
        with k[0]:
            ss.angka("Umur depresiasi", ("pajak_wacc", "umur_depresiasi"), bulat=True, satuan="tahun", minimum=1, maksimum=50)
        with k[1]:
            ss.angka("Umur amortisasi", ("pajak_wacc", "umur_amortisasi"), bulat=True, satuan="tahun", minimum=1, maksimum=50)
        with k[2]:
            ss.angka("Tarif pajak", ("pajak_wacc", "pajak"), persen=True, satuan="%", minimum=0.0, maksimum=100.0)
        st.html(f'<dl class="fk-dl r"><dt>Nilai aset yang disusutkan (CAPEX pabrik)</dt><dd>{n(inp.capex)}</dd>'
                f'<dt>Depresiasi per tahun</dt><dd>{n(b["depresiasi"][1])}</dd><dt>Nilai pra-proyek yang diamortisasi</dt>'
                f'<dd>{n(inp.pra_proyek)}</dd><dt>Amortisasi per tahun</dt><dd>{n(b["amortisasi"][1])}</dd></dl>')
        pw = d["pajak_wacc"]
        st.caption(f"Model memakai {pw['umur_depresiasi']} tahun untuk depresiasi, {pw['umur_amortisasi']} tahun untuk amortisasi, dan pajak "
                   f"{_pc(pw['pajak'], 0)} atas laba sebelum pajak (setelah bunga). Rincian per komponen ada di kartu Depresiasi & amortisasi.")
    with c, ui.kartu("dana-pinjam"):
        _jk("INPUT", "Pinjaman")
        k = st.columns(3)
        with k[0]:
            ss.angka("Porsi KI", ("investasi", "porsi_ki"), persen=True, satuan="%", minimum=0.0, maksimum=100.0)
            ss.angka("Porsi KMK", ("investasi", "porsi_kmk"), persen=True, satuan="%", minimum=0.0, maksimum=100.0)
            st.text_input("Ekuitas (%)", value=n((1 - inp.porsi_ki) * 100, 0), disabled=True)
        with k[1]:
            ss.angka("Bunga KI", ("investasi", "bunga_ki"), persen=True, satuan="%", minimum=0.0)
            ss.angka("Bunga KMK", ("investasi", "bunga_kmk"), persen=True, satuan="%", minimum=0.0)
        with k[2]:
            ss.angka("Tenor KI", ("investasi", "tenor_ki"), bulat=True, satuan="tahun", minimum=1, maksimum=25)
            ss.angka("Tenor KMK", ("investasi", "tenor_kmk"), bulat=True, satuan="tahun", minimum=1, maksimum=25)
        st.caption("Bunga dihitung dari jadwal angsuran pokok sama besar (saldo awal × bunga). Ekuitas = 100% − porsi KI. "
                   "KMK membiayai porsi kenaikan modal kerja Th1.")


def _wacc(d: dict, L, inp) -> None:
    pw = d["pajak_wacc"]
    ke = pw["rf"] + pw["beta"] * pw["mrp"]
    rumus = (1 - pw["porsi_utang"]) * ke + pw["porsi_utang"] * pw["kd"] * (1 - pw["pajak"])
    layak = (L.irr or 0) > inp.wacc
    with ui.kartu("dana-wacc"):
        _jk("INPUT", "Biaya modal (WACC)", chip=("IRR di atas WACC · layak" if layak else "IRR di bawah WACC · belum layak", "ok" if layak else "bad"))
        a, c = st.columns([1, 1.1])
        with a:
            with st.container(key="segmen-dana-wacc"):
                m = ss.pilih("Metode WACC", ("umum", "metode_wacc"), {1: "Tulis langsung", 2: "Hitung dengan rumus"},
                             label_visibility="collapsed")
            if m == 1:
                from core import fs_desember as fd
                st.caption(f"WACC ditulis langsung sebagai angka. Model Excel memakai {_pc(fd.muat_data()['pajak_wacc']['wacc_ketik'], 2)} "
                           "yang diketik.")
                k1, _ = st.columns([1, 1])
                with k1:
                    ss.angka("WACC =", ("pajak_wacc", "wacc_ketik"), persen=True, satuan="%", minimum=0.0)
            else:
                st.caption("WACC = E/V × Ke + D/V × Kd × (1 − pajak); Ke = rf + β × MRP (CAPM).")
                k = st.columns(3)
                with k[0]:
                    ss.angka("Risk-free (rf)", ("pajak_wacc", "rf"), persen=True, satuan="%")
                    ss.angka("Beta", ("pajak_wacc", "beta"), satuan="×")
                with k[1]:
                    ss.angka("Market risk premium", ("pajak_wacc", "mrp"), persen=True, satuan="%")
                    ss.angka("Biaya utang (Kd)", ("pajak_wacc", "kd"), persen=True, satuan="%")
                with k[2]:
                    ss.angka("Porsi utang (D/V)", ("pajak_wacc", "porsi_utang"), persen=True, satuan="%")
        with c:
            ui.label_bagian("Perbandingan")
            fk.batang([("Biaya ekuitas (Ke)", ke, _pc(ke, 2), "#E8892B"), ("WACC hasil rumus", rumus, _pc(rumus, 2), "#7DBEC9"),
                       ("WACC ditulis langsung", pw["wacc_ketik"], _pc(pw["wacc_ketik"], 2), "#A7B3BA"),
                       ("WACC aktif (dipakai)", inp.wacc, _pc(inp.wacc, 2), WARNA[0])], maks=max(ke, rumus, pw["wacc_ketik"], inp.wacc) * 1.25)
            st.html(f'<dl class="fk-dl r"><dt>NPV pada WACC aktif</dt><dd>{n(L.npv)} Rp juta</dd><dt>IRR proyek</dt>'
                    f'<dd>{pct(L.irr, 2).replace(" ", "")}</dd></dl>')
            st.caption(f"NPV dan IRR dihitung dari arus kas {d['umum']['umur']} tahun mesin kertas kerja; ringkasan kelayakan ada di langkah 7.")


def _sumber_ki(versi: int, L, inp) -> None:
    b = L.baris
    eq = L.investasi - L.kredit_ki
    a, c = st.columns([1, 1.15])
    with a, ui.kartu("dana-sumber"):
        _jk("HASIL", "Sumber dana Th0", chip=(ss.VERSI[versi], "sim"))
        fk.tumpuk([("Kredit investasi (KI)", L.kredit_ki, WARNA[0]), ("Ekuitas", eq, "#E8892B")], L.investasi)
        fk.tabel(["Sumber", "Rp juta", "Porsi"],
                 [["Kredit investasi (KI)", n(L.kredit_ki), _pc(L.kredit_ki / L.investasi if L.investasi else 0)],
                  ["Ekuitas", n(eq), _pc(eq / L.investasi if L.investasi else 0)], ["Total investasi Th0", n(L.investasi), "100%"]],
                 angka={1, 2}, total={2})
        st.caption(f"KMK {n(b['pencairan_kmk'][1])} Rp juta (angsuran {n(b['angsuran_kmk'][2])}/th selama {inp.tenor_kmk} tahun) dicairkan "
                   "terpisah dari investasi Th0.")
    with c, ui.kartu("dana-ki"):
        _jk("", "Saldo KI & bunga", kanan="Rp miliar")
        ui.label_bagian("Saldo KI akhir tahun")
        th = list(range(0, inp.tenor_ki + 1))
        fk.kolom([b["saldo_akhir_ki"][t] / 1e3 for t in th], [n(b["saldo_akhir_ki"][t] / 1e3, 2) for t in th], [f"Th{t}" for t in th],
                 WARNA[0], tinggi=90)
        ui.label_bagian("Beban bunga total (KI + KMK)")
        tb = list(range(1, max(inp.tenor_ki, inp.tenor_kmk) + 2))
        fk.kolom([b["bunga"][t] / 1e3 for t in tb], [n(b["bunga"][t] / 1e3, 2) for t in tb], [f"Th{t}" for t in tb], "#E8892B", tinggi=90)
        umur = len(b["bunga"]) - 1
        st.html(f'<dl class="fk-dl r"><dt>Total bunga selama proyek (KI + KMK)</dt><dd>{n(sum(b["bunga"][1:umur + 1]))} Rp juta</dd>'
                f'<dt>Angsuran pokok KI per tahun</dt><dd>{n(b["angsuran_ki"][1])} Rp juta</dd></dl>')


def _tabel_lr(versi: int, d: dict, L, inp) -> None:
    b = L.baris
    umur = d["umum"]["umur"]
    T = range(1, umur + 1)
    da = [b["depresiasi"][t] + b["amortisasi"][t] for t in range(umur + 1)]
    angs = [b["angsuran_ki"][t] + b["angsuran_kmk"][t] for t in range(umur + 1)]
    kew = [angs[t] + b["bunga"][t] for t in range(umur + 1)]
    with ui.kartu("dana-tabel"):
        _jk("HASIL", f"EBITDA, EBIT, EAT & arus kas (umur proyek {umur} tahun)", chip=(f"{ss.VERSI[versi]} · Th1–{umur} · Rp juta", "sim"),
            ket="Pemberi pinjaman menilai kemampuan bayar dari EBITDA (kas operasi sebelum bunga dan pajak), EBIT (setelah penyusutan), EAT "
                "(laba bersih), dan arus kas bersih terhadap kewajiban utang (angsuran pokok + bunga).")
        fig = go.Figure()
        x = [str(t) for t in T]
        for nama, nilai, w in (("EBITDA", [b["ebitda"][t] for t in T], "#A7B3BA"), ("EBIT", [b["ebit"][t] for t in T], WARNA[0]),
                               ("EAT", [b["eat"][t] for t in T], "#E8892B"), ("Arus kas bersih (FCF)", [b["arus_kas"][t] for t in T], "#13917A"),
                               ("Kewajiban utang", [kew[t] for t in T], "#E0564A")):
            fig.add_bar(x=x, y=[v / 1e3 for v in nilai], name=nama, marker_color=w)
        fig.update_layout(barmode="group", bargap=0.18, bargroupgap=0.05)
        fig.update_xaxes(type="category")
        st.plotly_chart(ui.grafik(fig, 260), width="stretch")
        baris = [("EBITDA", [b["ebitda"][t] for t in T], "tot"), ("(−) Depresiasi & amortisasi", [-da[t] for t in T], ""),
                 ("EBIT", [b["ebit"][t] for t in T], "tot"), ("(−) Beban bunga", [-b["bunga"][t] for t in T], ""),
                 ("Laba sebelum pajak (EBT)", [b["ebt"][t] for t in T], ""),
                 (f"(−) Pajak penghasilan {_pc(d['pajak_wacc']['pajak'], 0)}", [-b["pajak"][t] for t in T], ""),
                 ("Laba bersih (EAT)", [b["eat"][t] for t in T], "tot"), ("(+) Depresiasi & amortisasi", [da[t] for t in T], ""),
                 ("(−) Kenaikan modal kerja", [-b["kenaikan_modal_kerja"][t] for t in T], ""),
                 ("Arus kas bersih (FCF)", [b["arus_kas"][t] for t in T], "tot"), ("Angsuran pokok KI + KMK", [angs[t] for t in T], ""),
                 ("Kewajiban utang (angsuran + bunga)", [kew[t] for t in T], "kew")]
        tenor = max(inp.tenor_ki, inp.tenor_kmk)
        ds = [b["arus_kas"][t] / kew[t] if kew[t] > 0.5 and t <= tenor else None for t in T]
        th = "".join(f'<th class="n">Th {t}</th>' for t in T)
        tr = "".join(f'<tr class="{k}"><td>{ui.esc(nm)}</td>' + "".join(f'<td class="n">{_kurung(v)}</td>' for v in nilai) + "</tr>"
                     for nm, nilai, k in baris)
        tr += ('<tr class="dscr"><td>DSCR (FCF ÷ kewajiban) · turunan</td>'
               + "".join(f'<td class="n">{n(x, 2) if x is not None else "–"}</td>' for x in ds) + "</tr>")
        st.html(f'<div class="fk-scroll"><table class="fk-tab"><thead><tr><th>Uraian</th>{th}</tr></thead><tbody>{tr}</tbody></table></div>')
        st.caption("FCF = EBIT − pajak + depresiasi & amortisasi − kenaikan modal kerja. Pajak memakai laba setelah bunga (temuan audit #7 "
                   "mengusulkan dasar EBIT). Baris DSCR adalah indikator turunan.")


def _dscr(L, inp) -> None:
    ds = fh.dscr(L, max(inp.tenor_ki, inp.tenor_kmk))
    with ui.kartu("dana-dscr"):
        _jk("", "DSCR selama tenor", chip=("indikator turunan / usulan", "warn"),
            ket="Arus kas bebas ÷ (angsuran KI + angsuran KMK + bunga). Nilai di bawah 1,0 berarti arus kas operasi belum menutup kewajiban "
                "utang pada tahun itu.")
        x = [f"Th{t}" for t in range(1, len(ds) + 1)]
        y = [v or 0 for v in ds]
        fig = go.Figure(go.Bar(x=x, y=y, marker_color=["#E0564A" if v < 1 else "#13917A" for v in y], text=[n(v, 2) for v in y],
                               textposition="outside", width=0.36))
        fig.add_hline(y=1.0, line_dash="dash", line_color="#B03A2E", annotation_text="DSCR 1,0", annotation_position="top right")
        fig.update_yaxes(range=[0, max(y + [1.0]) * 1.25])
        st.plotly_chart(ui.grafik(fig, 240, legenda_atas=False), width="stretch")
        terisi = [v for v in ds if v is not None]
        if terisi and min(terisi) < 1:
            fk.catatan(f"DSCR di bawah 1,0 pada sebagian tahun tenor (minimum {n(min(terisi), 2)}). Struktur utang {_pc(inp.porsi_ki, 0)} "
                       f"dengan tenor KI {inp.tenor_ki} tahun perlu ditinjau: tenor lebih panjang, masa tenggang, atau porsi ekuitas lebih besar.",
                       "warn")
        elif terisi:
            fk.catatan(f"DSCR di atas 1,0 sepanjang tenor (minimum {n(min(terisi), 2)}).", "ok")


def _modal_kerja(L) -> None:
    b = L.baris
    with ui.kartu("dana-mk"):
        _jk("INPUT", "Modal kerja")
        k = st.columns(4)
        with k[0]:
            ss.angka("Kas minimum", ("produksi", "hari_kas_minimum"), satuan="hari", minimum=0.0)
        with k[1]:
            ss.angka("Persediaan produk", ("produksi", "hari_persediaan_produk"), satuan="hari", minimum=0.0, kunci="pers-produk-6")
        with k[2]:
            ss.angka("Piutang garam", ("produksi", "hari_piutang_salt"), satuan="hari", minimum=0.0, kunci="piutang-6")
        with k[3]:
            ss.angka("Piutang air", ("produksi", "hari_piutang_air"), satuan="hari", minimum=0.0, kunci="piutang-air-6")
        ui.label_bagian("Kebutuhan modal kerja tahun 1 · Rp juta")
        pu = b["piutang"][1] + b["uang_muka"][1] - b["utang"][1]
        fk.batang([("Kas minimum (saldo)", b["kas_minimum"][1], n(b["kas_minimum"][1]), WARNA[0]),
                   ("Persediaan produk", b["persediaan_produk"][1], n(b["persediaan_produk"][1]), "#1FA2B5"),
                   ("Persediaan bahan", b["persediaan_bahan"][1], n(b["persediaan_bahan"][1]), "#7DBEC9"),
                   ("Piutang / hutang usaha", pu, n(pu), "#A7B3BA")])
        st.caption(f"Kenaikan modal kerja Th1 sebesar {n(b['kenaikan_modal_kerja'][1])} (persediaan bahan {n(b['persediaan_bahan'][1])} + "
                   f"produk {n(b['persediaan_produk'][1])}{' + piutang/hutang ' + n(pu) if abs(pu) > 0.5 else ''}); saldo kas minimum "
                   f"{n(b['kas_minimum'][1])}. Hari persediaan, uang muka, dan hutang per bahan mengikuti tabel bahan kertas kerja.")


def pendanaan(versi: int, pola: int | None = None) -> None:
    d = ss.data()
    if pola is not None and d["pil2"]["pola_membran"] != pola:      # halaman "membran rata-rata" / "per N tahun" = pilihan pola
        d["pil2"]["pola_membran"] = pola
        st.session_state.pop(ss.AWAL + "pola", None)
    ss.kepala(6, "Modal kerja & Pendanaan", "Pertemuan hasil CAPEX dan OPEX: struktur pembiayaan (KI, KMK, ekuitas), beban bunga, "
                                            "EBITDA → EBIT → EAT → arus kas, dan biaya modal (WACC). Umur depresiasi, umur amortisasi, tarif "
                                            "pajak, pinjaman, dan WACC dapat diubah di halaman ini. Nilai dalam Rp juta kecuali dinyatakan lain.",
              versi, pola=pola)
    h = ss.hasil()
    L, inp = h.versi(versi), h.masukan(versi)
    b = L.baris
    umur = d["umum"]["umur"]
    iv = d["investasi"]
    metode = "ditulis langsung" if d["umum"]["metode_wacc"] == 1 else "hasil rumus CAPM"
    ui.baris_kpi([
        ui.kpi("Total investasi Th0", n(L.investasi), "Rp juta", f"Versi {versi}"),
        ui.kpi("Kredit investasi (KI)", n(L.kredit_ki), "Rp juta",
               f"{_pc(inp.porsi_ki, 0)}, bunga {_g(iv['bunga_ki'] * 100, 2)}%, tenor {inp.tenor_ki} th"),
        ui.kpi("Total bunga proyek", n(sum(b["bunga"][1:umur + 1])), "Rp juta", "KI + KMK, seluruh tenor"),
        ui.kpi("EAT tahun 2", n(b["eat"][2]), "Rp juta", "laba bersih setelah bunga dan pajak"),
        ui.kpi(f"Total EAT {umur} tahun", n(sum(b["eat"][1:umur + 1])), "Rp juta", f"Th1–{umur}"),
        ui.kpi("WACC aktif", n(inp.wacc * 100, 2), "%", metode),
    ])
    _alur_dana(versi, d, L, inp)
    if versi == 2:
        _skenario_rm(d, h, inp)
        _pola_membran(d, h, umur, tautan=True)
    _penyusutan_pinjaman(d, L, inp)
    _depresiasi(versi, h, L, inp)
    _wacc(d, L, inp)
    _sumber_ki(versi, L, inp)
    _tabel_lr(versi, d, L, inp)
    _dscr(L, inp)
    _modal_kerja(L)


# ================================================================ 7. FS & SENSITIVITAS
LEVEL = (-0.3, -0.2, -0.1, 0.0, 0.1, 0.2, 0.3)
UKURAN = {"irr": "IRR", "npv": "NPV", "payback": "Payback Period", "eat": "EAT", "ebit": "EBIT", "ebitda": "EBITDA"}


def _lv(x: float) -> str:
    return "0%" if abs(x) < 1e-9 else f"{'+' if x > 0 else '−'}{abs(x) * 100:.0f}%"


def _impas(d: dict, versi: int, faktor: str, lo: float, hi: float, sim) -> float | None:
    """Nilai faktor yang membuat NPV = 0 (bisection pada mesin FS; arah naik/turun dideteksi dari ujung rentang)."""
    def npv(f):
        return fh.indikator_versi(fh.ubah_faktor(d, faktor, f), versi, sim).npv
    a, b = npv(lo), npv(hi)
    if a * b > 0:
        return None
    for _ in range(50):
        m = (lo + hi) / 2
        vm = npv(m)
        if (vm < 0) == (a < 0):
            lo, a = m, vm
        else:
            hi = m
    return (lo + hi) / 2


def _metrik(L, k: str) -> float | None:
    return L.baris[k][2] if k in ("eat", "ebit", "ebitda") else getattr(L, k)


def _fmt_metrik(v, k: str) -> str:
    if v is None:
        return "–"
    if k == "irr":
        return _pc(v, 2)
    if k == "payback":
        return f"{n(v, 2)} th"
    return n(v)


def _warna_sel(v, dasar, k: str, wacc: float, skala: float) -> str:
    """Hijau = lebih baik (IRR > WACC, NPV > 0, metrik lain lebih baik dari nilai dasar), merah = lebih buruk."""
    if v is None:
        return "#EEF2F4"
    if k == "irr":
        selisih = v - wacc
    elif k == "npv":
        selisih = v
    elif k == "payback":
        selisih = (dasar or 0) - v
    else:
        selisih = v - (dasar or 0)
    t = min(1.0, abs(selisih) / skala) if skala else 0.0
    a, b = ((227, 238, 231), (111, 163, 131)) if selisih >= 0 else ((246, 230, 230), (212, 145, 140))
    return "#%02X%02X%02X" % tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _vonis(versi: int, L, inp, d: dict, sim) -> str:
    layak = L.npv > 0 and (L.irr or 0) > inp.wacc
    pp = ((L.irr or 0) - inp.wacc) * 100
    if layak and L.npv / inp.capex < 0.10:
        f = _impas(d, versi, "f_harga_salt", 0.0, 3.0, sim)
        imp = f" Titik impas: harga garam {_pc(f / d['umum']['f_harga_salt'] - 1)}." if f else ""
        ket = f"IRR {_g(pp, 2)} pp di atas WACC; NPV positif tipis (+{_pc(L.npv / inp.capex)} dari CAPEX).{imp}"
    elif layak:
        ket = f"NPV positif dan IRR {_g(pp, 2)} pp di atas WACC; indeks profitabilitas {n(L.pi, 2)}."
    else:
        ket = f"IRR {_g(abs(pp), 2)} pp di bawah WACC; NPV negatif ({n(L.npv)} Rp juta)."
    judul = {1: "Versi 1 · Referensi pabrik sejenis", 2: "Versi 2 · Simulasi WaterTAP BOM"}[versi]
    w = "ok" if layak else "bad"
    return (f'<div class="{w}"><div class="hd"><span>{ui.esc(judul)}</span>{ui.badge("LAYAK" if layak else "BELUM LAYAK", w, kecil=True)}</div>'
            f'<div class="st"><div><span>NPV</span><b class="{w}">{n(L.npv)}</b></div><div><span>IRR</span><b class="{w}">{_pc(L.irr or 0, 2)}</b>'
            f'</div><div><span>Payback</span><b>{n(L.payback, 2)} th</b></div></div><div class="ds">{ui.esc(ket)}</div></div>')


def _indikator(h, d: dict) -> None:
    w = h.masukan(1).wacc
    ten = max(d["investasi"]["tenor_ki"], d["investasi"]["tenor_kmk"])
    ds = [min((x for x in fh.dscr(h.versi(v), ten) if x is not None), default=None) for v in (1, 2)]

    def pil(teks, status):
        return f'<span class="fk-pil {status}">{ui.esc(teks)}</span>'

    rows = [("NPV (Rp juta)", "> 0", [pil(n(h.versi(v).npv), "ok" if h.versi(v).npv > 0 else "bad") for v in (1, 2)]),
            ("IRR", f"> WACC {_pc(w, 2)}", [pil(_pc(h.versi(v).irr or 0, 2), "ok" if (h.versi(v).irr or 0) > w else "bad") for v in (1, 2)]),
            ("Payback · POT (th)", "—", [pil(n(h.versi(v).pot, 2), "netral") for v in (1, 2)]),
            ("Payback · FCF (th)", "—", [pil(n(h.versi(v).payback, 2), "netral") for v in (1, 2)]),
            ("Payback terdiskonto (th)", "—", [pil(n(h.versi(v).payback_diskonto, 2), "netral") for v in (1, 2)]),
            ("Profitability index (PI)", "> 1", [pil(n(h.versi(v).pi, 2), "ok" if h.versi(v).pi > 1 else "bad") for v in (1, 2)]),
            ("BCR", "> 1", [pil(n(h.versi(v).bcr, 2), "ok" if h.versi(v).bcr > 1 else "bad") for v in (1, 2)]),
            (f"DSCR minimum Th1–{ten} (turunan)", "≥ 1,0",
             [pil(n(x, 2), "ok" if x >= 1 else "bad") if x is not None else "–" for x in ds])]
    tr = "".join(f'<tr><td><b>{ui.esc(a)}</b></td><td class="kr">{ui.esc(b)}</td><td class="n">{c[0]}</td><td class="n">{c[1]}</td></tr>'
                 for a, b, c in rows)
    with ui.kartu("fs-ind"):
        _jk("HASIL", "Indikator kelayakan")
        st.html(f'<table class="fk-tab fk-ind"><thead><tr><th>Indikator</th><th>Kriteria</th><th class="n">Versi 1</th>'
                f'<th class="n">Versi 2</th></tr></thead><tbody>{tr}</tbody></table>')
        st.caption("Baris DSCR adalah indikator turunan (usulan), bukan keluaran model Excel. Semua angka lain keluaran mesin kertas kerja.")


def _kumulatif(versi: int, L, umur: int) -> None:
    b = L.baris
    th = list(range(0, umur + 1))
    with ui.kartu("fs-kum"):
        _jk("", "Arus kas kumulatif", chip=(ss.VERSI[versi], "sim"))
        fig = go.Figure()
        fig.add_scatter(x=th, y=[b["kumulatif"][t] / 1e3 for t in th], name="FCF kumulatif", mode="lines", line={"color": WARNA[0], "width": 3})
        fig.add_scatter(x=th, y=[b["kumulatif_pv"][t] / 1e3 for t in th], name="Nilai kini kumulatif (PV)", mode="lines",
                        line={"color": "#E8892B", "width": 3})
        for x, w in ((L.payback, WARNA[0]), (L.payback_diskonto, "#E8892B")):
            if x:
                fig.add_scatter(x=[x], y=[0], mode="markers", showlegend=False, hoverinfo="skip",
                                marker={"size": 13, "color": "#fff", "line": {"color": w, "width": 3}})
        fig.add_hline(y=0, line_color="#14212B", line_width=1.5)
        fig.update_xaxes(tickvals=list(range(0, umur + 1, 5)), ticktext=[f"Th{t}" for t in range(0, umur + 1, 5)], range=[-0.4, umur + 0.6])
        fig.update_yaxes(title_text="Rp miliar", tickformat=",.0f")
        fig.update_layout(separators=",.")
        st.plotly_chart(ui.grafik(fig, 380), width="stretch")
        st.html(f'<div class="fk-kumket">Payback FCF: <b>{n(L.payback, 2)} th</b><span>Payback terdiskonto: <b>{n(L.payback_diskonto, 2)} th'
                f'</b></span><span>Akumulasi Th{umur}: <b>{n(b["kumulatif"][umur] / 1e3)} mlr</b></span></div>')


def _tornado_impas(versi: int, d: dict, L, sim) -> None:
    tor = fh.tornado(d, versi, 0.10, sim)
    dasar = L.npv / 1e3
    rows = [(nm, min(lo, hi) / 1e3, max(lo, hi) / 1e3) for nm, lo, hi in tor]
    m = max((max(dasar - a, b - dasar) for _, a, b in rows), default=1) or 1
    isi = "".join(f'<span class="l">{ui.esc(nm)}</span><span class="kiri"><em>{n(a)}</em><i style="width:{(dasar - a) / m * 82:.1f}%"></i></span>'
                  f'<span class="kanan"><i style="width:{(b - dasar) / m * 82:.1f}%"></i><em>{n(b)}</em></span>' for nm, a, b in rows)
    a, c = st.columns([1.55, 1])
    with a, ui.kartu("fs-tornado"):
        _jk("", "Tornado · NPV ±10%", chip=(ss.VERSI[versi], "sim"),
            ket=f"NPV (Rp miliar) bila faktor diubah ±10% terhadap NPV dasar {n(dasar)} mlr. Setiap batang dihitung ulang dengan mesin FS.")
        st.html(f'<div class="fk-tor"><span></span><span class="kiri h">← NPV lebih rendah</span><span class="kanan h">NPV lebih tinggi →</span>'
                f'{isi}</div>')
    with c, ui.kartu("fs-impas"):
        _jk("", "Titik impas (NPV = 0)", chip=("dihitung ulang", "sim"))
        fg = _impas(d, versi, "f_harga_salt", 0.0, 3.0, sim)
        fi = _impas(d, versi, "f_investasi", 0.3, 3.0, sim)
        fu = _impas(d, versi, "f_utilisasi", 0.2, 1.5, sim)
        u0 = d["umum"]
        basis = d["produksi"]["harga_salt"] * 1000 * u0["f_harga_salt"]
        kartu = [("Harga garam impas", f"Rp ≈ {n(fg * d['produksi']['harga_salt'] * 1000)}/kg" if fg else "–",
                  f"{_pc(fg / u0['f_harga_salt'] - 1)} dari harga basis {n(basis, 1)}" if fg else "di luar rentang 0–3×"),
                 ("CAPEX impas", f"{'+' if fi and fi >= u0['f_investasi'] else ''}{_pc(fi / u0['f_investasi'] - 1)}" if fi else "–",
                  "dari CAPEX dasar" if fi else "di luar rentang"),
                 ("Utilisasi impas", _pc(fu * d["produksi"]["utilisasi"]) if fu else "–", "dari kapasitas desain" if fu else "di luar rentang")]
        st.html('<div class="fk-imp">' + "".join(f'<div><span>{ui.esc(a_)}</span><b>{ui.esc(b_)}</b><em>{ui.esc(c_)}</em></div>'
                                                 for a_, b_, c_ in kartu) + "</div>")


def _pilih_sel(i: int, j: int) -> None:
    st.session_state["fs-dua-sel"] = (i, j)


def _dua_arah(versi: int, d: dict, inp, sim) -> None:
    nama = {k: v for k, v in fh.FAKTOR_SENS if k != "f_investasi"}
    with ui.kartu("fs-dua"):
        _jk("INPUT", f"Sensitivitas dua arah · {ss.VERSI[versi].split(' · ')[0]}", chip=("dihitung ulang dengan mesin FS", "sim"),
            ket=f"Pilih parameter horizontal, parameter vertikal, dan tingkat total investasi (parameter utama). Semua variasi ±10%, ±20%, ±30% "
                f"terhadap nilai dasar. Untuk IRR dan NPV, hijau = di atas WACC {_pc(inp.wacc, 2)} / NPV positif. Untuk metrik lain, hijau = "
                "lebih baik dari nilai dasar.")
        k = st.columns(3)
        with k[0]:
            ui.label_bagian("Horizontal (→)")
            with st.container(key="pilih-dua-x"):
                fx = st.radio("Horizontal", list(nama), format_func=nama.get, horizontal=True, key="fs-dua-x", label_visibility="collapsed")
        with k[1]:
            ui.label_bagian("Vertikal (↓)")
            opsi_y = [x for x in nama if x != fx]
            if st.session_state.get("fs-dua-y") not in opsi_y:
                st.session_state["fs-dua-y"] = "f_utilisasi" if "f_utilisasi" in opsi_y else opsi_y[0]
            with st.container(key="pilih-dua-y"):
                fy = st.radio("Vertikal", opsi_y, format_func=nama.get, horizontal=True, key="fs-dua-y", label_visibility="collapsed")
        with k[2]:
            ui.label_bagian("Parameter utama · total investasi")
            with st.container(key="pilih-gelap-dua-inv"):
                inv = st.radio("Total investasi", list(LEVEL), index=3, format_func=_lv, horizontal=True, key="fs-dua-inv",
                               label_visibility="collapsed")
        ui.label_bagian("Tampilkan")
        with st.container(key="segmen-dua-u"):
            uk = st.radio("Tampilkan", list(UKURAN), format_func=UKURAN.get, horizontal=True, key="fs-dua-u", label_visibility="collapsed")
        u = d["umum"]
        d_inv = fh.ubah_faktor(d, "f_investasi", u["f_investasi"] * (1 + inv))
        sel = {}
        for i, dy in enumerate(LEVEL):
            for j, dx in enumerate(LEVEL):
                d2 = fh.ubah_faktor(fh.ubah_faktor(d_inv, fx, u[fx] * (1 + dx)), fy, u[fy] * (1 + dy))
                sel[i, j] = fh.indikator_versi(d2, versi, sim)
        nilai = {ij: _metrik(L_, uk) for ij, L_ in sel.items()}
        dasar = nilai[3, 3]
        acuan = {"irr": inp.wacc, "npv": 0.0}.get(uk, dasar)
        skala = max((abs(v - acuan) for v in nilai.values() if v is not None), default=1.0) or 1.0
        if uk == "payback":
            skala = max((abs((dasar or 0) - v) for v in nilai.values() if v is not None), default=1.0) or 1.0
        i0, j0 = st.session_state.get("fs-dua-sel", (3, 3))
        L0 = sel[i0, j0]
        st.html('<div class="fk-chips">' + ui.badge(f"Investasi {_lv(inv)} · Rp {n(L0.investasi)} juta", "sim", kecil=True)
                + ui.badge(UKURAN[uk] + (" (%)" if uk == "irr" else " (th)" if uk == "payback" else " (Rp juta)"), "ok", kecil=True)
                + f'<span class="ui-ket" style="margin-left:4px">Sumbu atas: {ui.esc(nama[fx])} · sumbu kiri: {ui.esc(nama[fy])}</span></div>')
        gaya = []
        for (i, j), v in nilai.items():
            gaya.append(f'.st-key-dua-sel-{i}-{j} button{{background:{_warna_sel(v, dasar, uk, inp.wacc, skala)}!important;'
                        + ("border:2.5px solid #14212B!important}" if (i, j) == (i0, j0) else "border:0!important}"))
        st.html("<style>" + "".join(gaya) + "</style>")
        with st.container(key="dua-grid"):
            for i in range(-1, len(LEVEL)):
                cols = st.columns(len(LEVEL) + 1, gap="small")
                for j in range(-1, len(LEVEL)):
                    with cols[j + 1]:
                        if i == -1 and j == -1:
                            st.html('<div class="fk-sel-h"></div>')
                        elif i == -1:
                            st.html(f'<div class="fk-sel-h">{_lv(LEVEL[j])}</div>')
                        elif j == -1:
                            st.html(f'<div class="fk-sel-h k">{_lv(LEVEL[i])}</div>')
                        else:
                            st.button(_fmt_metrik(nilai[i, j], uk), key=f"dua-sel-{i}-{j}", width="stretch", on_click=_pilih_sel, args=(i, j))
        b0 = L0.baris
        st.html(f'<div class="fk-info">{ui.esc(nama[fx])} {_lv(LEVEL[j0])}, {ui.esc(nama[fy])} {_lv(LEVEL[i0])}, total investasi {_lv(inv)}: '
                f'IRR {_pc(L0.irr or 0, 2)}, NPV {n(L0.npv)} Rp juta, payback {n(L0.payback, 2)} th; Th2: EBITDA {n(b0["ebitda"][2])}, '
                f'EBIT {n(b0["ebit"][2])}, EAT {n(b0["eat"][2])} Rp juta.</div>')
        ui.label_bagian("Efek total investasi pada sel terpilih")
        efek = []
        for lv in LEVEL:
            d3 = fh.ubah_faktor(d, "f_investasi", u["f_investasi"] * (1 + lv))
            d3 = fh.ubah_faktor(fh.ubah_faktor(d3, fx, u[fx] * (1 + LEVEL[j0])), fy, u[fy] * (1 + LEVEL[i0]))
            efek.append((lv, _metrik(fh.indikator_versi(d3, versi, sim), uk)))
        st.html('<div class="fk-efek">' + "".join(
            f'<div class="{"on" if abs(lv - inv) < 1e-9 else ""}" style="background:{_warna_sel(v, dasar, uk, inp.wacc, skala)}">'
            f'<span>{_lv(lv)}</span><b>{_fmt_metrik(v, uk)}</b></div>' for lv, v in efek) + "</div>")
        st.caption("Setiap sel dihitung ulang dengan mesin FS (bukan estimasi): faktor horizontal dan vertikal dikalikan (1 + variasi), lalu total "
                   "investasi digeser sesuai parameter utama. EAT, EBIT, dan EBITDA memakai tahun operasi 2. Klik sel untuk melihat rinciannya.")


def _sens_wacc(versi: int, L, inp) -> None:
    with ui.kartu("fs-wacc"):
        _jk("", "Sensitivitas WACC", chip=("arus kas tetap", "sim"),
            ket=f"Pilih WACC untuk melihat NPV {ss.VERSI[versi]} (arus kas mesin FS didiskontokan ulang).")
        pilihan = [round(inp.wacc + x / 100, 6) for x in (-2, -1, -0.5, 0, 0.5, 1, 2)]
        with st.container(key="pilih-wacc"):
            w = st.radio("WACC", pilihan, index=3, format_func=lambda x: _pc(x, 2), horizontal=True, key=f"fs-wacc-pil-{versi}",
                         label_visibility="collapsed")
        npv = fh.npv_pada_wacc(L, w)
        ok = npv > 0
        st.html(f'<div class="fk-wacc"><span>NPV pada WACC {_pc(w, 2)}</span><b class="{"ok" if ok else "bad"}">{n(npv)}<small>Rp juta</small></b>'
                + ui.badge("NPV positif · layak" if ok else "NPV negatif · belum layak", "ok" if ok else "bad", kecil=True) + "</div>")
        sel = ((L.irr or 0) - w) * 100
        st.caption(f"IRR {_pc(L.irr or 0, 2)} dibanding WACC pilihan: selisih {'+' if sel >= 0 else '−'}{_g(abs(sel), 2)} pp.")


def fs(versi: int) -> None:
    d = ss.data()
    h = ss.hasil()
    inp = h.masukan(versi)
    ss.kepala(7, "FS & Sensitivitas", f"Kesimpulan kelayakan finansial proyek pada kapasitas {n(inp.kapasitas_salt)} t/th, {d['umum']['umur']} "
                                      f"tahun operasi, WACC {_pc(inp.wacc, 2)}. Dua model dibandingkan: Versi 1 (referensi pabrik sejenis) dan "
                                      "Versi 2 (BOM simulasi WaterTAP). Nilai dalam Rp juta kecuali dinyatakan lain.", versi, tombol_reset=False)
    sim = ss.sumber_sim(d)[0]
    L = h.versi(versi)
    st.html('<div class="fk-vd">' + _vonis(1, h.versi(1), h.masukan(1), d, sim) + _vonis(2, h.versi(2), h.masukan(2), d, sim) + "</div>")
    _indikator(h, d)
    _kumulatif(versi, L, d["umum"]["umur"])
    _tornado_impas(versi, d, L, sim)
    _dua_arah(versi, d, inp, sim)
    _sens_wacc(versi, L, inp)
    with ui.kartu("fs-faktor"):
        _jk("", "Faktor sensitivitas aktif", kanan="dari langkah 9 · Asumsi")
        fk.kk_baris([(nm, n(d["umum"][k], 2), "") for k, nm in fh.FAKTOR_SENS])
        beda = [nm for k, nm in fh.FAKTOR_SENS if abs(d["umum"][k] - 1) > 1e-9]
        st.caption("Semua faktor bernilai 1,00 (kondisi dasar). Ubah di halaman Asumsi untuk menjalankan skenario." if not beda else
                   f"Faktor aktif berbeda dari 1,00: {', '.join(beda)}. Semua angka di halaman ini sudah memakai faktor tersebut.")
