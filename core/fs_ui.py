"""Komponen UI bersama halaman studi kelayakan (langkah 2, 4–9)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from core import sesi_fs as sf
from core import ui
from core.fs_excel import ExcelFSError, baca_excel
from core.tampilan import format_angka

JUMLAH_LANGKAH = 9


def rp(x_juta: float | None, d: int = 1) -> str:
    """Rp juta → teks ringkas (T/M/jt)."""
    if x_juta is None:
        return "–"
    a = abs(x_juta)
    tanda = "−" if x_juta < 0 else ""
    if a >= 1e6:
        return f"{tanda}Rp {format_angka(a / 1e6, 2)} T"
    if a >= 1e3:
        return f"{tanda}Rp {format_angka(a / 1e3, d)} M"
    return f"{tanda}Rp {format_angka(a, d)} jt"


def tile(x_juta: float) -> tuple[str, str]:
    a = abs(x_juta)
    t = "−" if x_juta < 0 else ""
    if a >= 1e6:
        return t + format_angka(a / 1e6, 2), "triliun Rp"
    if a >= 1e3:
        return t + format_angka(a / 1e3, 1), "miliar Rp"
    return t + format_angka(a, 1), "juta Rp"


def angka(x, default: float = 0.0) -> float:
    """Nilai sel editor → float (kosong/NaN → default)."""
    try:
        if x is None or pd.isna(x):
            return default
        return float(x)
    except (TypeError, ValueError):
        return default


def pct(x: float | None, d: int = 2) -> str:
    return "–" if x is None else f"{format_angka(x * 100, d)} %"


def tahun(x: float | None) -> str:
    return "> umur proyek" if x is None else f"{format_angka(x, 2)} tahun"


def kepala(no: int, judul: str, sub: str) -> None:
    ui.kepala(judul, sub, jejak=f"Proyek / Studi kelayakan desalinasi → NaCl / Langkah {no} dari {JUMLAH_LANGKAH}")


GAYA_TABEL = """<style>
.xl-wrap{overflow:auto;border:1px solid #D9DEE7;border-radius:10px}
.xl{border-collapse:collapse;width:100%;font-size:13px;font-family:inherit}
.xl th{background:#E7ECF7;color:#1F2A44;font-weight:600;text-align:left;padding:6px 10px;position:sticky;top:0;z-index:1}
.xl td{padding:4px 10px;border-top:1px solid #EEF1F5;color:#1F2A44;vertical-align:top}
.xl td.n,.xl th.n{text-align:right;white-space:nowrap}
.xl tr.grup td{background:#F3F5F9;font-weight:700}
.xl tr.anak td:first-child{padding-left:26px}
.xl tr.bom td{background:#EAF6F1}
.xl tr.mati td{color:#98A2B3}
.xl tr.total td{font-weight:700;border-top:2px solid #1F2A44;background:#FFF}
.xl tr.ket td{font-style:italic;color:#5B6576}
.xl td.input{background:#FFF7DD;color:#1D4ED8}
.xl .na{color:#D92D20}
</style>"""


def tabel_html(kolom: list[tuple[str, str, str]], baris: list[dict], tinggi: int | None = None) -> None:
    """Tabel HTML bergaya Excel. kolom = [(kunci, judul, 'n' untuk angka rata kanan | '')]; baris berisi teks terformat,
    '_kelas' (grup | anak | bom | mati | total | ket) dan opsional '_input' = set kunci sel input (kuning)."""
    kepala_ = "".join(f'<th class="{k[2]}">{ui.esc(k[1])}</th>' for k in kolom)
    isi = []
    for b in baris:
        sel = "".join(f'<td class="{k[2]}{" input" if k[0] in b.get("_input", ()) else ""}">{b.get(k[0], "")}</td>'
                      for k in kolom)
        isi.append(f'<tr class="{b.get("_kelas", "")}">{sel}</tr>')
    gaya = f' style="max-height:{tinggi}px"' if tinggi else ""
    st.html(f'{GAYA_TABEL}<div class="xl-wrap"{gaya}><table class="xl"><thead><tr>{kepala_}</tr></thead>'
            f'<tbody>{"".join(isi)}</tbody></table></div>')


def bagian(jenis: str, judul: str, ket: str = "") -> None:
    """Pembatas bagian halaman: INPUT (isian pengguna) atau HASIL (dihitung otomatis)."""
    ui.spanduk("sim" if jenis == "INPUT" else "ok", jenis, judul, ket)


def bar_skenario(versi: bool = True) -> int:
    """Baris pemilih skenario aktif + versi (V1/V2). Mengembalikan versi terpilih."""
    s = sf.keadaan()
    nama = list(s["skenario"])
    k1, k2, k3 = st.columns([1.3, 1.1, 1.6], vertical_alignment="bottom")
    if nama:
        pilih = k1.selectbox("Skenario aktif", nama, index=nama.index(s["aktif"]) if s["aktif"] in nama else 0,
                             key="fs_bar_skenario", help="Buat/buka skenario di langkah 3 · Teknologi & Kapasitas")
        if pilih != s["aktif"]:
            sf.buka_skenario(pilih)
            st.rerun()
    else:
        k1.html(ui.badge("Belum ada skenario — nilai dasar", "warn"))
    v = s["versi"]
    if versi:
        v = k2.segmented_control("Versi perhitungan", [1, 2], default=s["versi"], key="fs_bar_versi",
                                 format_func=lambda x: "V1 · Excel" if x == 1 else "V2 · BOM") or s["versi"]
        s["versi"] = v
    k3.html(f'<div class="ui-ket">{ui.esc(sf.sumber_data())}</div>')
    return v


def kartu_excel(kunci: str = "fs_excel") -> None:
    s = sf.keadaan()
    with ui.kartu(f"excel-{kunci}"):
        ui.judul_kartu("Kertas kerja Excel FS", s["excel"].nama_berkas if s["excel"] else "belum diunggah",
                       "Unggah kertas kerja FS (.xlsx) agar parameter mengikuti Excel Anda: produk, harga, konsumsi, "
                       "organisasi, lampiran Versi 2, pendanaan, pajak, dan modal kerja. Berkas hanya dibaca di sesi ini, "
                       "tidak disimpan di server/GitHub. Tanpa Excel, aplikasi memakai asumsi umum.")
        c1, c2 = st.columns([2, 1], vertical_alignment="bottom")
        berkas = c1.file_uploader("Pilih berkas Excel", type=["xlsx", "xlsm"], key=f"{kunci}_unggah",
                                  label_visibility="collapsed")
        if berkas is not None and c2.button("Pakai Excel ini", type="primary", icon=":material/upload_file:",
                                            key=f"{kunci}_pakai", width="stretch"):
            try:
                data = baca_excel(berkas.getvalue(), berkas.name)
            except ExcelFSError as e:
                st.error(str(e))
            else:
                sf.pasang_excel(data)
                st.success(f"Excel dibaca: {berkas.name}. Versi aktif di Excel: V{data.versi_aktif}.")
                st.rerun()
        if s["excel"] and c2.button("Lepas Excel (reset)", key=f"{kunci}_lepas", width="stretch",
                                    help="Hapus data Excel & skenario dari sesi, kembali ke asumsi umum"):
            sf.lepas_excel()
            st.rerun()


def editor(kunci: str, buat_df, **kw) -> pd.DataFrame:
    """st.data_editor dengan data sumber stabil per key (edit tidak diterapkan ganda saat model diperbarui).

    Key memuat skenario & generasi (sf.kunci_widget), sehingga sumber dibuat ulang saat skenario/Excel berganti.
    """
    src = f"{kunci}__src"
    if src not in st.session_state:
        st.session_state[src] = buat_df()
    return st.data_editor(st.session_state[src], key=kunci, **kw)


def tabel(df: pd.DataFrame, desimal: dict | None = None, **kw):
    fmt = {}
    for c in df.columns:
        if pd.api.types.is_numeric_dtype(df[c]):
            d = (desimal or {}).get(c, 1)
            fmt[c] = (lambda d: (lambda x: "" if pd.isna(x) else format_angka(x, d)))(d)
    st.dataframe(df.style.format(fmt), hide_index=True, width="stretch", **kw)


def tabel_tahunan(h, baris: list[str], sampai: int | None = None) -> pd.DataFrame:
    n = sampai or h.asumsi.umur_proyek
    data = {"Uraian (Rp juta)": baris}
    for t in range(0, n + 1):
        data[f"Th {t}"] = [h.baris[b][t] for b in baris]
    return pd.DataFrame(data)


def wajib_skenario() -> bool:
    """Info bila belum ada skenario; halaman tetap bisa dipakai dengan nilai dasar."""
    if not sf.keadaan()["skenario"]:
        st.info("Belum ada skenario bernama. Buat skenario di **langkah 3 · Teknologi & Kapasitas** agar input & hasil "
                "tersimpan per skenario; sementara ini perubahan disimpan ke nilai dasar.", icon=":material/info:")
        return False
    return True
