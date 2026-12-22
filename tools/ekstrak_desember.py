"""Ekstrak input & nilai acuan dari kertas kerja Excel "Desember 26" (sheet Panduan NPV-IRR-PP).

    python tools/ekstrak_desember.py "<path>/Desember 26-kertas kerja ACWA manyar NBO.xlsx"

Keluaran:
* data/fs/desember26.json        — input mentah pil 1 & pil 2 (dipakai mesin FS website)
* tests/data/acuan_desember26.json — nilai hasil hitungan Excel (cache) untuk uji kecocokan

File Excel harus sudah dihitung & disimpan oleh Excel (nilai cache terisi).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from openpyxl import load_workbook

REPO = Path(__file__).resolve().parents[1]
SH = "Panduan NPV-IRR-PP"
BAHAN_P1 = range(181, 190)        # 9 baris pil 1
BAHAN_P2 = range(181, 191)        # 10 baris pil 2 (+ bahan kimia lain & consumable membran BOM)


def kolom(c0: str, n: int = 26) -> list[str]:
    from openpyxl.utils import column_index_from_string, get_column_letter
    i = column_index_from_string(c0)
    return [get_column_letter(i + k) for k in range(n)]


def bom_oaro(path: str) -> dict:
    """Nilai cache sheet Detail BOM CAPEX/OPEX OARO (alur 2). Persen R&M tidak diambil: penyebutnya M85 alur aktif."""
    wb = load_workbook(path, data_only=True)
    c, o = wb["Detail BOM CAPEX OARO"], wb["Detail BOM OPEX OARO"]
    num = lambda ws, a: float(ws[a].value or 0)     # noqa: E731
    assert str(c["B228"].value).startswith("Mechanical, Instrument") and str(o["B138"].value).startswith("181")
    assert str(o["B184"].value).startswith("TOTAL R&M BOM TANPA") and str(o["B187"].value).startswith("TOTAL R&M BOM DENGAN")
    grup = {"NF": 0.0, "SWRO": 0.0, "LSRRO/OARO": 0.0}
    r = 120
    while str(o[f"B{r}"].value or "").startswith("Penggantian membran"):
        grup[o[f"K{r}"].value] += num(o, f"J{r}") / 1e6
        r += 1
    return dict(rp_mie=num(c, "E228"), rp_mech=num(c, "E229"), rp_elec=num(c, "E230"), rp_inst=num(c, "E231"),
                rp_mech_inst=num(c, "E232"), rp_ei_inst=num(c, "E233"),
                konsumsi=[num(o, f"D{r}") for r in range(138, 148)], harga=[num(o, f"E{r}") for r in range(138, 148)],
                gas_m3_jam=num(o, "D152"), daya_kw=num(o, "D153"), steam_t_thn=num(o, "D154"), harga_gas_usd=num(o, "D155"),
                rm_mem_rp=num(o, "G185"), rm_cart_rp=num(o, "G186"), rm_tanpa=num(o, "G184"), rm_dengan=num(o, "G187"),
                set_membran=[grup["NF"], grup["SWRO"], grup["LSRRO/OARO"]])


def koreksi_model(path: str) -> list[dict]:
    """Sheet "Koreksi Model": daftar temuan audit rumus (dipakai langkah 9 · Asumsi)."""
    ws = load_workbook(path, data_only=True)["Koreksi Model"]
    kolom = ["no", "kategori", "sel", "sebelum", "masalah", "koreksi", "status", "lokasi", "npv_setelah", "irr_setelah",
             "delta_npv", "delta_irr"]
    hasil = []
    for r in range(5, 60):
        no = ws.cell(r, 1).value
        if not isinstance(no, (int, float)) and not str(no or "").isdigit():
            continue
        isi = {k: ws.cell(r, i + 1).value for i, k in enumerate(kolom)}
        isi["no"] = int(float(no))
        for k in ("npv_setelah", "irr_setelah", "delta_npv", "delta_irr"):
            isi[k] = float(isi[k]) if isi[k] not in (None, "") else None
        hasil.append(isi)
    return hasil


def main(path: str) -> None:
    wv = load_workbook(path, data_only=True)[SH]
    wf = load_workbook(path)[SH]
    v = lambda a: wv[a].value                       # noqa: E731
    num = lambda a: float(wv[a].value or 0)         # noqa: E731

    epc = [dict(nama=v(f"B{r}"), kelompok=v(f"C{r}"), konstruksi=num(f"E{r}"), peralatan=num(f"F{r}"),
                instalasi=num(f"G{r}"), masuk=int(num(f"I{r}"))) for r in range(66, 85) if v(f"B{r}")]
    occ = [dict(nama=v(f"B{r}"), orang=num(f"E{r}"), honor=num(f"F{r}"), bulan=num(f"G{r}"), masuk=int(num(f"I{r}")))
           for r in range(120, 129)]
    org = [dict(jabatan=v(f"B{r}"), status=v(f"C{r}"), orang=num(f"E{r}"), gaji=num(f"F{r}"), kali=num(f"G{r}"),
                dihitung=int(num(f"I{r}"))) for r in range(209, 217)]
    bahan = [dict(nama=str(v(f"B{r}")), satuan=v(f"C{r}"), konsumsi=num(f"E{r}"), harga=num(f"F{r}"),
                  eskalasi=num(f"G{r}"), eskalasi_sd=int(num(f"H{r}")), hari_persediaan=num(f"I{r}"),
                  hari_uang_muka=num(f"J{r}"), hari_utang=num(f"K{r}"),
                  rumus_konsumsi=str(wf[f"E{r}"].value) if str(wf[f"E{r}"].value).startswith("=") else None,
                  rumus_harga=str(wf[f"F{r}"].value) if str(wf[f"F{r}"].value).startswith("=") else None)
             for r in BAHAN_P1]
    d = {
        "sumber": "Desember 26-kertas kerja ACWA manyar NBO.xlsx — sheet Panduan NPV-IRR-PP",
        "umum": dict(umur=int(num("E49")), metode_wacc=int(num("E50")), f_harga_salt=num("E51"), f_harga_air=num("E52"),
                     f_pendapatan=num("E53"), f_utilisasi=num("E54"), f_listrik=num("E55"), f_investasi=num("E56")),
        "investasi": dict(referensi_usd=num("E61"), kurs=num("E62"), kurs_rmb=num("E64"), epc=epc, lahan=num("E88"),
                          konsultan=[dict(nama=v(f"B{r}"), nilai=num(f"E{r}")) for r in range(91, 105)],
                          hari_startup=num("E107"), occ=occ, biaya_dinas=num("F129"), biaya_dinas_masuk=int(num("I129")),
                          ppn=num("E132"), idc=num("E133"), porsi_ki=num("E135"), bunga_ki=num("E137"),
                          tenor_ki=int(num("E138")), porsi_kmk=num("E139"), bunga_kmk=num("E140"), tenor_kmk=int(num("E141"))),
        "produksi": dict(hari_setahun=num("E146"), libur=num("E147"), minggu=num("E148"), sabtu=num("E149"),
                         downtime_jam=num("E151"), laju_salt=num("E155"), jam_per_hari=num("E156"),
                         tambahan_jam=num("E157"), oee=[num("E160"), num("E161"), num("E162")], laju_air=num("E164"),
                         hari_operasi=num("E166"), utilisasi=num("E169"), harga_salt=num("E170"),
                         eskalasi_salt=num("E171"), harga_air=num("E172"), eskalasi_air=num("E173"),
                         hari_persediaan_produk=num("E174"), hari_piutang_salt=num("E175"),
                         hari_piutang_air=num("E176"), hari_kas_minimum=num("E177")),
        "bahan": bahan,
        "energi": dict(gas_m3_jam=num("E193"), konversi_gas=num("E194"), daya_kw=num("E196"), steam_ref=num("E198"),
                       produksi_ref=num("E199"), harga_gas_usd=num("E201")),
        "biaya_lain": dict(organisasi=org,
                           handling=[dict(nama=v(f"B{r}"), liter_jam=num(f"E{r}"), harga=num(f"F{r}"), dipakai=int(num(f"I{r}")))
                                     for r in range(220, 223)],
                           kemasan=[dict(nama=v(f"B{r}"), jumlah=num(f"E{r}"), harga=num(f"F{r}")) for r in range(226, 229)],
                           kemasan_dipakai=int(num("E230")), eskalasi_gaji=num("E236"), overhead_tk=num("E237"),
                           rm_pct=num("E238"), asuransi_pct=num("E239"), pemasaran_pct=num("E240"), admin_pct=num("E241")),
        "pajak_wacc": dict(pajak=num("E245"), umur_depresiasi=int(num("E246")), umur_amortisasi=int(num("E247")),
                           wacc_ketik=num("E248"), kd=num("E249"), porsi_utang=num("E250"), rf=num("E252"),
                           beta=num("E253"), mrp=num("E257")),
        "pil2": dict(
            alur=int(num("M36")), kapasitas_salt=None if str(wf["M42"].value) == "=$E$167" else num("M42"),
            eksponen_sipil=num("M47"), eksponen_tk=num("M49"),
            kurs_usd=None if str(wf["M54"].value) == "=$E$62" else num("M54"),
            kurs_rmb=None if str(wf["M55"].value) == "=$E$64" else num("M55"),
            pos_tetap={"Project Management Team": 50_000_000_000, "Civil, Structure, Architectural (Building)": 5 * 3_350_000_000,
                       "Site Preparation": 5 * 20_336_000_000, "Civil Pond & Foundation Work": 5 * 48_469_330_000,
                       "Structure & Architectural Work (Building)": 5 * 32_585_000_000, "Fencing Work": 5 * 1_121_800_000,
                       "Road & Pavement Work": 5 * 24_871_600_000, "Drainage Work": 5 * 4_006_600_000},
            konsultan=[dict(nama=v(f"L{r}"), nilai=num(f"O{r}")) for r in range(91, 105)],
            bahan_bom=dict(eskalasi=num("R190"), eskalasi_sd=int(num("S190")), hari_persediaan=num("T190"),
                           hari_uang_muka=num("U190"), hari_utang=num("V190")),
            konversi_gas=num("P193"), rm_manual=num("P237"), pilihan_rm=int(num("P241")),
            pola_membran=int(num("U246")), umur_membran=[int(num("U247")), int(num("U248")), int(num("U249"))],
            pilihan_instalasi=int(num("W73")), faktor_instalasi_manual=num("W71"),
        ),
    }
    for r, kunci in ((67, "Project Management Team"), (69, "Civil, Structure, Architectural (Building)"),
                     (77, "Site Preparation"), (82, "Drainage Work")):      # cek konstanta pos tetap = Excel
        assert abs(num(f"M{r}") / (num("M48") or 1) - d["pil2"]["pos_tetap"][kunci]) < 1, (r, kunci)

    # ---------------- nilai acuan (cache Excel)
    baris_lini = {"produksi_salt": 267, "pendapatan": 275, "bahan_baku": 311, "persediaan_bahan": 347, "gaji": 352,
                  "rm": 354, "asuransi": 355, "biaya_produksi": 356, "hpp": 358, "pemasaran": 359, "admin": 360,
                  "ebitda": 362, "depresiasi": 365, "amortisasi": 366, "ebit": 367, "bunga_ki": 373,
                  "pencairan_kmk": 374, "bunga": 380, "pajak": 384, "eat": 385, "kas_minimum": 388,
                  "kenaikan_modal_kerja": 397, "arus_kas": 405, "pv": 412}
    hasil = {"npv": 422, "irr": 424, "pot": 425, "payback": 426, "payback_diskonto": 427, "pi": 428, "bcr": 429}
    acuan = {}
    for pil, c0, ck in (("pil1", "E", "E"), ("pil2", "AK", "AK")):
        cols = kolom(c0)
        acuan[pil] = {"lini": {k: [float(wv[f"{c}{r}"].value or 0) for c in cols] for k, r in baris_lini.items()},
                      "hasil": {k: wv[f"{ck}{r}"].value for k, r in hasil.items()}}
    acuan["pil1"]["turunan"] = dict(capex=num("E87"), pra_proyek=num("E131"), investasi=num("E134"), kredit=num("E136"),
                                   jumlah_tk=num("E234"), gaji_per_orang=num("E235"), handling=num("E232") + num("E233"),
                                   wacc=num("E260"), kapasitas_salt=num("E167"), kapasitas_air=num("E168"))
    # pil 2: parameter turunan BOM yang dipakai Panduan (untuk menguji lini masa terpisah dari mesin BOM)
    acuan["pil2"]["bom"] = dict(
        rp_mie=num("R67"), rp_mech=num("R69"), rp_elec=num("R71"), rp_inst=num("R73"), rp_mech_inst=num("R76"),
        rp_ei_inst=num("R77"), jumlah_train=num("M51"),
        konsumsi=[num(f"P{r}") for r in BAHAN_P2], harga=[num(f"Q{r}") for r in BAHAN_P2],
        gas_m3_jam=num("P192"), daya_kw=num("P195"), steam_t_thn=num("P197"), harga_gas_usd=num("P200"),
        rm_pct_bom=num("P239"), rm_pct_bom_mem=num("P240"), rm_mem_rp=num("U237") * 1e6, rm_cart_rp=num("U239") * 1e6,
        set_membran=[num("U250"), num("U251"), num("U252")])
    acuan["pil2"]["turunan"] = dict(capex_rp=num("M85"), capex=num("M87"), pra_proyek=num("O131"), investasi=num("O134"),
                                   kredit=num("O136"), jumlah_tk=num("M50"), rm_pct=num("P242"),
                                   kapasitas_salt=num("M42"), kapasitas_air=num("M45"))

    acuan["pil2"]["bom_oaro"] = bom_oaro(path)
    lama = REPO / "tests" / "data" / "acuan_desember26.json"
    if lama.exists():                               # skenario what-if (dihitung Excel lewat otomasi) dipertahankan
        simpan = json.loads(lama.read_text(encoding="utf-8"))
        for kunci in ("skenario", "skenario_bom"):
            acuan[kunci] = simpan.get(kunci, {})

    (REPO / "data" / "fs").mkdir(parents=True, exist_ok=True)
    (REPO / "data" / "fs" / "koreksi_model.json").write_text(json.dumps(koreksi_model(path), ensure_ascii=False, indent=1),
                                                            encoding="utf-8")
    (REPO / "data" / "fs" / "desember26.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    (REPO / "tests" / "data").mkdir(parents=True, exist_ok=True)
    (REPO / "tests" / "data" / "acuan_desember26.json").write_text(json.dumps(acuan, ensure_ascii=False, indent=1),
                                                                   encoding="utf-8")
    print("ok: data/fs/desember26.json & tests/data/acuan_desember26.json")


if __name__ == "__main__":
    main(sys.argv[1])
