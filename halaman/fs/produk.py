"""Langkah 2 · Produk — katalog produk berkelompok (A existing · B trending · C mineral & air laut · D custom) dengan
harga lokal/impor/dipakai, matriks spesifikasi garam (standar, trending, offtaker), form produk custom, dan output ke
analisis sensitivitas; lalu hasil (cek kapasitas, ringkasan kategori, perhitungan per tahun, referensi spesifikasi)."""
import pandas as pd
import streamlit as st

from core import fs_model as fm
from core import fs_produk as fp
from core import fs_ui as fu
from core import sesi_fs as sf
from core import ui
from core.fs_model import Produk
from core.tampilan import format_angka

KATEGORI = ["Garam", "Air", "Mineral"]
KOLOM_SPEK = ["Parameter", "Satuan", "Syarat", "Batas standar", "Standar / sumber", "Kualitas rencana"]
INFO_SPEK = ("Kelompok", "Syarat", "Parameter", "Satuan")
PITA_WARNA = {"Eksisting · Standar": "#1D4ED8", "Trending": "#0E9F6E", "Offtaker": "#7C3AED", "Internal / lainnya": "#64748B"}

fu.kepala(2, "Produk", "Katalog produk yang dijual (existing, trending, mineral & air laut, custom), harga lokal/impor, "
          "harga dipakai, volume, spesifikasi garam terhadap standar & offtaker. Harga katalog bawaan adalah ilustrasi — "
          "ganti dengan data pasar; spesifikasi standar dibaca dari sheet PRODUK Excel.")
s = sf.keadaan()
fu.bar_skenario(versi=False)
fu.kartu_excel("produk")
t = sf.target()
a1 = t["v1"]
kunci = sf.kunci_widget()
spes = s["excel"].spesifikasi if s["excel"] else []
grup_spes = s["excel"].spesifikasi_grup if s["excel"] else {}
standar_ada = [k for k in (spes[0] if spes else {}) if k not in INFO_SPEK]
gen = st.session_state.setdefault("fs_kat_gen", 0)

# produk lama (tanpa kelompok) → kelompok menurut kategori
if any(not p.kelompok for p in a1.produk):
    sf.ubah(lambda a: [setattr(p, "kelompok", p.kelompok or ("D" if p.kategori == "Garam" else "C")) for p in a.produk])
produk = a1.produk


def _simpan(baru: list[Produk]) -> None:
    sf.ubah(lambda a: setattr(a, "produk", [Produk(**vars(p)) for p in baru]))
    st.session_state["fs_kat_gen"] = st.session_state.get("fs_kat_gen", 0) + 1


def _teks(x) -> str:
    return "" if x is None or (not isinstance(x, str) and pd.isna(x)) else str(x).strip()


fu.bagian("INPUT", "Input produk", "Isian yang dapat diubah. Perubahan berlaku untuk Versi 1 dan Versi 2.")

# ------------------------------------------------------------------ kapasitas & operasi
with ui.kartu("produk-kapasitas"):
    ui.judul_kartu("Kapasitas pabrik & operasi", "produksi & operasi",
                   "Kapasitas dipakai untuk cek volume produk dan dasar biaya handling (Rp/jam ÷ ton/jam). "
                   "Kapasitas 0 = sama dengan volume garam yang dicentang.")
    c = st.columns(3)
    kap = c[0].number_input("Kapasitas produksi garam (t/tahun)", 0.0, value=float(a1.kapasitas_garam), step=10_000.0,
                            format="%.0f", key=f"fs_kap_garam_{kunci}")
    kap_air = c[1].number_input("Kapasitas produksi air tawar (m³/tahun)", 0.0, value=float(a1.kapasitas_air),
                                step=100_000.0, format="%.0f", key=f"fs_kap_air_{kunci}")
    jam = c[2].number_input("Jam efektif operasi (jam/tahun)", 1.0, 8784.0, float(a1.jam_operasi), 100.0,
                            key=f"fs_jam_{kunci}")
    if (kap, kap_air, jam) != (a1.kapasitas_garam, a1.kapasitas_air, a1.jam_operasi):
        sf.ubah(lambda a: (setattr(a, "kapasitas_garam", kap), setattr(a, "kapasitas_air", kap_air),
                           setattr(a, "jam_operasi", jam)))


# ------------------------------------------------------------------ katalog produk
def _df_kelompok(idx: list[int]) -> pd.DataFrame:
    rows = []
    for i in idx:
        p = produk[i]
        k = fp.konversi(p)
        rows.append({"_id": i, "✓": p.aktif, "Produk": p.nama, "Segmen": p.segmen, "Spesifikasi kunci": p.spek_kunci,
                     "Lokal": p.harga_referensi / k or float("nan"), "Impor": p.harga_impor / k or float("nan"),
                     "Harga dipakai": p.harga / k, "Basis harga": p.basis if p.basis in fp.BASIS else "Custom",
                     "Volume": p.volume, "Satuan": p.satuan, "Pendapatan (Rp M/th)": p.volume * p.harga / 1e9 if p.aktif
                     else 0.0})
    return pd.DataFrame(rows, columns=["_id", "✓", "Produk", "Segmen", "Spesifikasi kunci", "Lokal", "Impor", "Harga dipakai",
                                       "Basis harga", "Volume", "Satuan", "Pendapatan (Rp M/th)"])


def _terapkan(p: Produk, r) -> Produk:
    """Baris editor → Produk. Basis Lokal/Impor menyalin harganya; mengubah harga dipakai → basis Custom."""
    x = Produk(**vars(p))
    x.satuan = _teks(r["Satuan"]) or p.satuan or "ton"
    k = fp.konversi(x)
    x.aktif = bool(r["✓"]) if not pd.isna(r["✓"]) else False
    x.nama = _teks(r["Produk"]) or p.nama
    x.segmen, x.spek_kunci = _teks(r["Segmen"]), _teks(r["Spesifikasi kunci"])
    x.harga_referensi = fu.angka(r["Lokal"]) * k
    x.harga_impor = fu.angka(r["Impor"]) * k
    x.volume = fu.angka(r["Volume"])
    basis = r["Basis harga"] if r["Basis harga"] in fp.BASIS else "Custom"
    ketik = fu.angka(r["Harga dipakai"]) * k
    if basis == p.basis and abs(ketik - p.harga) > 1e-6:
        basis = "Custom"
    x.basis = basis
    x.harga = {"Lokal": x.harga_referensi, "Impor": x.harga_impor}.get(basis, ketik)
    return x


aktif_n = sum(p.aktif for p in produk)
kiri = st.container()
with kiri, ui.kartu("produk-katalog"):
    ui.judul_kartu("Katalog produk & harga jual", f"{aktif_n} dari {len(produk)} dicentang",
                   "Centang ✓ untuk memasukkan produk ke pendapatan. Basis harga Lokal/Impor menyalin harga kolomnya; "
                   "mengetik Harga dipakai menjadikan basis Custom. Harga Rp/kg (produk air: Rp/m³, volume m³/th).")
    hitung = {k: sum(p.kelompok == k for p in produk) for k in fp.KELOMPOK}
    c = st.columns([4, 1.6, 1], vertical_alignment="center")
    filt = c[0].segmented_control(
        "Filter kelompok", ["Semua"] + list(fp.KELOMPOK), default="Semua", key="fs_prod_filter", label_visibility="collapsed",
        format_func=lambda k: f"Semua ({len(produk)})" if k == "Semua" else f"{fp.KELOMPOK[k][1]} ({hitung[k]})") or "Semua"
    cari = c[1].text_input("Cari produk", key="fs_prod_cari", placeholder="Cari produk…", label_visibility="collapsed")
    if c[2].button("Impor Excel", icon=":material/upload_file:", disabled=not s["excel"], key="fs_prod_impor",
                   help="Masukkan ulang produk sheet PRODUK Excel ke katalog (unggah Excel di atas)", width="stretch"):
        _simpan(fp.gabung(s["excel"].v1.produk, spes))
        st.rerun()
    for kode, (judul, _, warna) in fp.KELOMPOK.items():
        if filt not in ("Semua", kode):
            continue
        idx = [i for i, p in enumerate(produk) if p.kelompok == kode and (not cari or cari.lower() in p.nama.lower())]
        semua_k = [p for p in produk if p.kelompok == kode]
        seg = " · ".join(dict.fromkeys(p.segmen for p in semua_k if p.segmen))
        st.html(f'<div style="background:{warna}12;border-left:4px solid {warna};border-radius:6px;padding:6px 10px;'
                f'margin:10px 0 2px;font-size:12.5px;display:flex;justify-content:space-between;gap:8px">'
                f'<span><b style="color:{warna}">{kode} · {ui.esc(judul.upper())}</b> &nbsp;{ui.esc(seg)}</span>'
                f'<span style="color:#475467">{sum(p.aktif for p in semua_k)} dari {len(semua_k)} dicentang</span></div>')
        if not idx and kode != "D":
            st.caption("Tidak ada produk yang cocok.")
            continue
        kunci_ed = f"fs_kat_{kode}_{kunci}_{gen}_{abs(hash(tuple(idx)))}"
        ed = fu.editor(
            kunci_ed, lambda idx=idx: _df_kelompok(idx), hide_index=True, width="stretch",
            num_rows="dynamic" if kode == "D" else "fixed",
            column_order=["✓", "Produk", "Segmen", "Spesifikasi kunci", "Lokal", "Impor", "Harga dipakai", "Basis harga",
                          "Volume", "Satuan", "Pendapatan (Rp M/th)"],
            disabled=["Pendapatan (Rp M/th)"] + ([] if kode == "D" else ["Produk", "Satuan"]),
            height=min(38 + 35 * (len(idx) + (kode == "D")), 640),
            column_config={
                "✓": st.column_config.CheckboxColumn(width=40),
                "Produk": st.column_config.TextColumn(width=215),
                "Segmen": st.column_config.TextColumn(width=95),
                "Spesifikasi kunci": st.column_config.TextColumn("Spesifikasi", width=125),
                "Lokal": st.column_config.NumberColumn("Lokal", format="localized", min_value=0.0, width=80,
                                                       help="Harga lokal 2026 (Rp/kg; air Rp/m³)"),
                "Impor": st.column_config.NumberColumn("Impor", format="localized", min_value=0.0, width=80,
                                                       help="Harga impor 2026 (Rp/kg; air Rp/m³)"),
                "Harga dipakai": st.column_config.NumberColumn("Dipakai ✎", format="localized", min_value=0.0, width=90,
                                                               help="Harga dipakai (Rp/kg; air Rp/m³). Diketik → basis Custom"),
                "Basis harga": st.column_config.SelectboxColumn("Basis", options=fp.BASIS, required=True, width=80),
                "Volume": st.column_config.NumberColumn("Volume", format="localized", min_value=0.0, width=100,
                                                        help="t/th (air: m³/th)"),
                "Satuan": st.column_config.SelectboxColumn("Sat.", options=["ton", "m3"], width=55),
                "Pendapatan (Rp M/th)": st.column_config.NumberColumn("Rp M/th", format="%.1f", width=80,
                                                                      help="Pendapatan (Rp miliar/tahun)"),
            })
        baru = list(produk)
        ada = set()
        tambah = []
        for _, r in ed.iterrows():
            if pd.isna(r["_id"]):
                if _teks(r["Produk"]):
                    tambah.append(_terapkan(Produk(_teks(r["Produk"]), "Garam", "ton", 0.0, 0.0, aktif=True, basis="Custom",
                                                   kelompok=kode, segmen="Custom", sumber="Input pengguna"), r))
                continue
            i = int(r["_id"])
            ada.add(i)
            baru[i] = _terapkan(produk[i], r)
        hapus = set(idx) - ada
        baru = [p for i, p in enumerate(baru) if i not in hapus] + tambah
        if baru != produk:
            _simpan(baru)
            st.rerun()
    st.caption("Harga & volume katalog bawaan = ilustrasi. Produk Excel (sheet PRODUK) dimasukkan ke kelompoknya; "
               "yang tidak ada di katalog masuk D (garam) atau C (air/mineral). Tambah baris di tabel D atau pakai form "
               "Tambah produk di bawah.")

aktif = [p for p in produk if p.aktif]
garam = sum(p.volume for p in aktif if p.kategori == "Garam")
air = sum(p.volume for p in aktif if p.kategori == "Air")
pend_total = sum(p.volume * p.harga for p in aktif) / 1e6
with kiri:
    ui.baris_kpi([
        ui.kpi("Produk dicentang", f"{len(aktif)} dari {len(produk)}", ""),
        ui.kpi("Volume garam", format_angka(garam, 0), "t/th"),
        ui.kpi("Volume air", format_angka(air, 0), "m³/th"),
        ui.kpi("Pendapatan total", format_angka(pend_total / 1e3, 0), "Rp M/th", status="sim"),
    ])


# ------------------------------------------------------------------ matriks spesifikasi
def _nilai(kolom: str, label: str, pola):
    if kolom in a1.spek_offtaker:
        return a1.spek_offtaker[kolom].get(label, "")
    return fp.nilai_matriks(spes, kolom, pola)


def _fmt(v) -> str:
    """Nilai matriks → teks (angka format Indonesia tanpa nol di belakang); disimpan sebagai teks agar stabil di editor."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return format_angka(float(v), 4).rstrip("0").rstrip(",")
    return "" if v is None else str(v)


def _sel(v) -> str:
    v = _fmt(v)
    v = ui.esc(str(v)) if v not in (None, "") else "–"
    return f'<span style="color:#D92D20">{v}</span>' if v.lower() == "n/a" else v


kol_m, kanan = st.columns([1.5, 1], gap="medium")
with kol_m, ui.kartu("produk-matriks"):
    c1, c2 = st.columns([3, 1.3], vertical_alignment="center")
    with c1:
        ui.judul_kartu("Spesifikasi garam", "standar, trending & offtaker")
    with c2.popover("Kolom offtaker", icon=":material/add:", width="stretch"):
        nama_k = st.text_input("Nama kolom offtaker", key=f"fs_off_nama_{kunci}")
        sumber_k = st.selectbox("Salin nilai dari", ["(kosong)"] + standar_ada + list(a1.spek_offtaker),
                                key=f"fs_off_salin_{kunci}")
        if st.button("Tambah kolom", key=f"fs_off_tambah_{kunci}", type="primary", disabled=not nama_k.strip()):
            isi = {lb: ("" if sumber_k == "(kosong)" else _fmt(_nilai(sumber_k, lb, pola))) for lb, pola in fp.PARAM_RINGKAS}
            sf.ubah(lambda a: a.spek_offtaker.__setitem__(nama_k.strip(), dict(isi)))
            st.rerun()
        if a1.spek_offtaker:
            hapus_k = st.selectbox("Hapus kolom", list(a1.spek_offtaker), key=f"fs_off_hapus_{kunci}")
            if st.button("Hapus", key=f"fs_off_hapus_b_{kunci}"):
                sf.ubah(lambda a: a.spek_offtaker.pop(hapus_k, None))
                st.rerun()
    awal = [k for k in standar_ada if fp.kelompok_pita(grup_spes.get(k, "")) != "Internal / lainnya"][:5]
    dipakai = [p.standar for p in aktif if p.standar in standar_ada]
    pilih = st.multiselect("Kolom standar ditampilkan", standar_ada, default=list(dict.fromkeys(awal + dipakai)),
                           key=f"fs_mat_kolom_{kunci}", placeholder="Unggah Excel untuk kolom standar",
                           disabled=not standar_ada)
    kolom = [(k, fp.kelompok_pita(grup_spes.get(k, ""))) for k in pilih] + [(k, "Offtaker") for k in a1.spek_offtaker]
    kolom.sort(key=lambda x: list(PITA_WARNA).index(x[1]))
    if kolom:
        pita = []
        for k, g in kolom:
            if pita and pita[-1][0] == g:
                pita[-1][1] += 1
            else:
                pita.append([g, 1])
        h1 = "".join(f'<th colspan="{n}" style="background:{PITA_WARNA[g]}1A;color:{PITA_WARNA[g]};text-align:center">'
                     f'{ui.esc(g.upper())}</th>' for g, n in pita)
        h2 = "".join(f'<th class="n" style="font-size:11px;white-space:normal;min-width:60px">{ui.esc(k)}</th>'
                     for k, _ in kolom)
        badan = ""
        for i, (lb, pola) in enumerate(fp.PARAM_RINGKAS):
            gaya = ' style="background:#FFF7DD;font-weight:600"' if i == 0 else ""
            badan += (f"<tr{gaya}><td>{ui.esc(lb)}</td>"
                      + "".join(f'<td class="n">{_sel(_nilai(k, lb, pola))}</td>' for k, _ in kolom) + "</tr>")
        st.html(f'{fu.GAYA_TABEL}<div class="xl-wrap" style="max-height:420px"><table class="xl"><thead>'
                f'<tr><th rowspan="2">Parameter uji</th>{h1}</tr><tr>{h2}</tr></thead><tbody>{badan}</tbody></table></div>')
    else:
        st.caption("Belum ada kolom. Unggah Excel (kolom standar dari sheet PRODUK) atau tambah kolom offtaker.")
    if a1.spek_offtaker:
        with st.expander("Edit nilai kolom offtaker"):
            df_off = pd.DataFrame({k: [_fmt(v.get(lb, "")) for lb, _ in fp.PARAM_RINGKAS] for k, v in a1.spek_offtaker.items()},
                                  index=[lb for lb, _ in fp.PARAM_RINGKAS])
            ed = fu.editor(f"fs_off_ed_{kunci}_{abs(hash(tuple(a1.spek_offtaker)))}", lambda: df_off, width="stretch")
            baru_off = {k: {lb: _teks(ed.loc[lb, k]) for lb, _ in fp.PARAM_RINGKAS} for k in ed.columns}
            if baru_off != a1.spek_offtaker:
                sf.ubah(lambda a: setattr(a, "spek_offtaker", {k: dict(v) for k, v in baru_off.items()}))
    st.caption("n/a = data belum ditemukan (merah) · – = tidak dipersyaratkan. Kolom standar dari sheet PRODUK (bagian E); "
               "kolom offtaker diisi di aplikasi dan ikut tersimpan di berkas skenario (.json).")

# ------------------------------------------------------------------ form produk custom
with kanan, ui.kartu("produk-custom"):
    ui.judul_kartu("Tambah produk / garam custom", "tabel custom · kelompok D")
    kolom_acuan = standar_ada + list(a1.spek_offtaker)
    with st.form(f"fs_form_custom_{kunci}", clear_on_submit=True, border=False):
        c = st.columns(2)
        f_nama = c[0].text_input("Nama produk")
        f_kel = c[1].selectbox("Kelompok", list(fp.KELOMPOK), index=3, format_func=lambda k: f"{k} · {fp.KELOMPOK[k][0]}")
        f_off = c[0].text_input("Offtaker")
        f_acuan = c[1].selectbox("Spek acuan (salin dari)", ["(tanpa)"] + kolom_acuan)
        f_nacl = c[0].number_input("NaCl min (%)", 0.0, 100.0, 99.0, 0.1)
        f_camg = c[1].number_input("Ca + Mg maks (%)", 0.0, 10.0, 0.0, 0.01, format="%.3f")
        f_harga = c[0].number_input("Harga (Rp/kg)", 0.0, value=0.0, step=100.0)
        f_vol = c[1].number_input("Volume (t/th)", 0.0, value=0.0, step=1_000.0)
        b1, b2 = st.columns(2)
        simpan = b1.form_submit_button("Simpan produk", type="primary", icon=":material/save:", width="stretch")
        ke_matriks = b2.form_submit_button("+ Kolom matriks", width="stretch",
                                           help="Simpan produk dan tambahkan kolom offtaker di matriks spesifikasi")
    if simpan or ke_matriks:
        nama = f_nama.strip()
        if not nama or any(p.nama == nama for p in produk):
            st.error("Nama produk wajib diisi dan belum dipakai produk lain.")
        else:
            spek = f"NaCl ≥{f_nacl:g}%".replace(".", ",") + (f" · Ca+Mg ≤{f_camg:g}%".replace(".", ",") if f_camg else "")
            p_baru = Produk(nama, "Garam", "ton", f_vol, f_harga * 1000, aktif=True, basis="Custom", kelompok=f_kel,
                            segmen=f"Offtaker {f_off}".strip() if f_off else "Custom", spek_kunci=spek, offtaker=f_off,
                            standar=f_acuan if f_acuan in standar_ada else "", sumber="Input pengguna")
            _simpan(produk + [p_baru])
            if ke_matriks:
                kol = f_off.strip() or nama
                isi = {lb: ("" if f_acuan == "(tanpa)" else _fmt(_nilai(f_acuan, lb, pola))) for lb, pola in fp.PARAM_RINGKAS}
                isi["NaCl, adbk (min %)"] = _fmt(f_nacl)
                if f_camg:
                    isi["Ca + Mg (maks %)"] = _fmt(f_camg)
                sf.ubah(lambda a: a.spek_offtaker.__setitem__(kol, dict(isi)))
            st.rerun()

# ------------------------------------------------------------------ output ke sensitivitas
garam_aktif = [p for p in aktif if p.kategori == "Garam"]
air_aktif = [p for p in aktif if p.kategori == "Air"]
h_garam = sum(p.volume * p.harga for p in garam_aktif) / garam / 1000 if garam else 0.0
h_air = sum(p.volume * p.harga for p in air_aktif) / air if air else 0.0
with kol_m, ui.kartu("produk-output"):
    ui.judul_kartu("Output ke analisis sensitivitas", "langkah 7 · FS & Sensitivitas")
    ui.baris_kpi([
        ui.kpi("Harga garam basis", f"Rp {format_angka(h_garam, 1)}", "/kg", "rata-rata tertimbang"),
        ui.kpi("Harga air basis", f"Rp {format_angka(h_air, 0)}", "/m³"),
        ui.kpi("Volume garam rancangan", format_angka(garam, 0), "t/th"),
    ])

# ------------------------------------------------------------------ input: F & G spesifikasi air / mineral
def _df_spek(baris: list[dict]) -> pd.DataFrame:
    return pd.DataFrame([{k: str(r.get(k, "")) for k in KOLOM_SPEK} for r in baris], columns=KOLOM_SPEK, dtype=str)


with ui.kartu("produk-spek-input"):
    ui.judul_kartu("Spesifikasi air & mineral (sheet PRODUK F–G)", "isian mutu",
                   "Isi parameter mutu, syarat (min/maks), batas standar, dan kualitas rencana; hasil cek tampil di bagian "
                   "HASIL. Tabel ini masih kosong di Excel dan dapat diisi di sini (tambah baris di bawah tabel).")
    tab_air, tab_min = st.tabs(["F. Air minum / air industri", "G. Mineral (Mg, K, dll.)"])
    for tab, attr, nama in ((tab_air, "spek_air", "air"), (tab_min, "spek_mineral", "mineral")):
        with tab:
            ed = fu.editor(f"fs_spek_{nama}_{kunci}", lambda attr=attr: _df_spek(getattr(a1, attr)), num_rows="dynamic",
                           hide_index=True, width="stretch",
                           column_config={"Syarat": st.column_config.SelectboxColumn(options=["min", "maks"]),
                                          "Parameter": st.column_config.TextColumn(width="medium")})
            rows = [{k: _teks(r[k]) for k in KOLOM_SPEK} for _, r in ed.iterrows() if _teks(r["Parameter"])]
            if rows != getattr(a1, attr):
                sf.ubah(lambda a, attr=attr, rows=rows: setattr(a, attr, [dict(x) for x in rows]))

# ================================================================== HASIL
fu.bagian("HASIL", "Hasil produk", "Dihitung otomatis dari input di atas (sebelum utilisasi & sensitivitas).")
pend = {k: sum(p.volume * p.harga for p in aktif if p.kategori == k) / 1e6 for k in KATEGORI}
total = sum(pend.values())
kap_g = a1.kapasitas_garam or garam
cek_ok = garam <= kap_g + 1e-6

with ui.kartu("produk-kategori"):
    ui.judul_kartu("Ringkasan per kategori & cek kapasitas", fu.rp(total) + " · tahun 1")
    fu.tabel(pd.DataFrame([{
        "Kategori": k,
        "Produk dicentang": sum(p.kategori == k for p in aktif),
        "Volume aktif": sum(p.volume for p in aktif if p.kategori == k),
        "Satuan": next((p.satuan for p in aktif if p.kategori == k), "-"),
        "Pendapatan potensial th-1 (Rp juta)": pend[k],
        "Porsi (%)": 100 * pend[k] / total if total else 0,
    } for k in KATEGORI]), {"Produk dicentang": 0, "Volume aktif": 0, "Pendapatan potensial th-1 (Rp juta)": 0})
    if cek_ok:
        st.success(f"Cek kapasitas garam: OK — total garam dicentang {format_angka(garam, 0)} t ≤ kapasitas pabrik "
                   f"{format_angka(kap_g, 0)} t/tahun.", icon=":material/check_circle:")
    else:
        st.error(f"Cek kapasitas garam: MELEBIHI — total garam dicentang {format_angka(garam, 0)} t > kapasitas pabrik "
                 f"{format_angka(kap_g, 0)} t/tahun.", icon=":material/error:")
    if a1.kapasitas_air and air > a1.kapasitas_air + 1e-6:
        st.warning(f"Volume air dicentang {format_angka(air, 0)} m³ melebihi kapasitas air "
                   f"{format_angka(a1.kapasitas_air, 0)} m³/tahun.", icon=":material/warning:")
    r = (s["skenario"].get(s["aktif"]) or {}).get("rantai") if s["aktif"] else st.session_state.get("rantai")
    if r is not None and r.get("skenario") is not None:
        tgt = r["skenario"].target_nacl_t_thn
        if abs(tgt - garam) > 1:
            st.caption(f"Catatan: target simulasi WaterTAP {format_angka(tgt, 0)} t/tahun, sedangkan volume garam FS "
                       f"{format_angka(garam, 0)} t/tahun. BOM Versi 2 dihitung pada volume garam FS.")

# ------------------------------------------------------------------ spesifikasi per produk (Excel N:AB)
if spes:
    dgn_std = [p for p in produk if p.standar in standar_ada]
    if dgn_std:
        with ui.kartu("produk-spek-produk"):
            ui.judul_kartu("Spesifikasi per produk", "otomatis dari standar acuan",
                           "Batas mutu produk yang punya standar acuan Excel (kolom N–AB sheet PRODUK).")
            param = [b for b in spes if b["Kelompok"] != "Keterangan" and not b["Parameter"].startswith("Angka di sumber")]
            st.dataframe(pd.DataFrame([{
                "Produk": p.nama, "Status": "dicentang" if p.aktif else "–", "Standar": p.standar,
                **{f"{b['Parameter']} ({b['Syarat']}; {b['Satuan']})": str(b.get(p.standar, "")) for b in param},
            } for p in dgn_std]), hide_index=True, width="stretch")

# ------------------------------------------------------------------ C. perhitungan per tahun
with ui.kartu("produk-tahunan"):
    n = fm.HORIZON
    ui.judul_kartu("Perhitungan per tahun", f"tahun operasi 1–{n}",
                   "Volume × harga dipakai × eskalasi harga per produk dicentang (dibaca oleh perhitungan FS; sebelum "
                   "utilisasi & sensitivitas).")
    g_aktif = [p for p in aktif if p.kategori == "Garam"]
    l_aktif = [p for p in aktif if p.kategori != "Garam"]
    th = range(1, n + 1)
    pend_g = [sum(p.volume * p.harga * fm._idx(p.eskalasi, y) for p in g_aktif) / 1e6 for y in th]
    baris = {
        "Volume garam aktif (ton)": [garam for _ in th],
        "Pendapatan garam (Rp juta)": pend_g,
        "Harga rata-rata tertimbang garam (Rp juta/ton)": [v / garam if garam else 0.0 for v in pend_g],
        "Pendapatan air & mineral / produk sampingan (Rp juta)":
            [sum(p.volume * p.harga * fm._idx(p.eskalasi, y) for p in l_aktif) / 1e6 for y in th],
        "Biaya proses tambahan semua produk (Rp juta)": [sum(p.volume * p.biaya_proses for p in aktif) / 1e6 for _ in th],
    }
    df = pd.DataFrame({"Uraian": list(baris), **{f"Th {y}": [v[y - 1] for v in baris.values()] for y in th}})
    st.dataframe(df.style.format({c: (lambda x: format_angka(x, 4 if abs(x) < 100 else 0)) for c in df.columns[1:]}),
                 hide_index=True, width="stretch")
    if n > a1.umur_proyek:
        st.caption(f"Umur proyek {a1.umur_proyek} tahun: tahun > {a1.umur_proyek} tidak dipakai dalam NPV/IRR.")


# ------------------------------------------------------------------ F–G cek spesifikasi air/mineral
def _cek(r: dict) -> str:
    syarat = str(r.get("Syarat", "")).lower()
    try:
        batas = float(str(r["Batas standar"]).replace(",", "."))
        nilai = float(str(r["Kualitas rencana"]).replace(",", "."))
    except (TypeError, ValueError, KeyError):
        return "–"
    if "min" in syarat:
        return "Sesuai" if nilai >= batas else "Di bawah batas"
    if "maks" in syarat:
        return "Sesuai" if nilai <= batas else "Melebihi batas"
    return "–"


if a1.spek_air or a1.spek_mineral:
    with ui.kartu("produk-spek-cek"):
        ui.judul_kartu("Hasil cek spesifikasi air & mineral", "kualitas rencana vs batas standar")
        for judul, rows in (("Air minum / air industri", a1.spek_air), ("Mineral", a1.spek_mineral)):
            if rows:
                ui.label_bagian(judul)
                st.dataframe(pd.DataFrame([{**{k: str(r.get(k, "")) for k in KOLOM_SPEK}, "Hasil cek": _cek(r)}
                                           for r in rows]), hide_index=True, width="stretch")

# ------------------------------------------------------------------ E. referensi spesifikasi garam (lengkap)
with ui.kartu("produk-spek"):
    ui.judul_kartu("Referensi spesifikasi garam (sheet PRODUK E)",
                   f"{len(standar_ada)} kolom acuan" if spes else "tersedia setelah Excel diunggah",
                   "Tabel lengkap: standar resmi, industri, pelanggan, dan spesifikasi internal. Pilih kelompok sumber lalu "
                   "kolom yang ditampilkan.")
    if spes:
        df = pd.DataFrame(spes)
        grup = list(dict.fromkeys(grup_spes.get(k, "Lainnya") for k in standar_ada))
        c1, c2 = st.columns([1, 2])
        pilih_g = c1.multiselect("Kelompok sumber", grup, default=grup[:2], key=f"fs_spek_grup_{kunci}")
        calon = [k for k in standar_ada if grup_spes.get(k, "Lainnya") in pilih_g]
        pilih_k = c2.multiselect("Kolom ditampilkan", calon, default=calon,
                                 key=f"fs_spek_pilih_{kunci}_{abs(hash(tuple(pilih_g)))}")
        st.dataframe(df[list(INFO_SPEK) + pilih_k].astype(str), hide_index=True, width="stretch",
                     height=min(36 * len(df) + 40, 680))
        cat = s["excel"].catatan_produk
        if cat:
            with st.expander("Catatan sheet PRODUK"):
                st.markdown("\n".join(f"{i}. {c}" for i, c in enumerate(cat, 1)))
    else:
        st.caption("Unggah Excel untuk menampilkan tabel referensi spesifikasi.")
