"""Tahap 2: Mode Model Tunggal — semua flowsheet UI WaterTAP, input gaya WaterTAP."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd
import streamlit as st

from core import flowsheet_ui as fu
from core.tampilan import format_angka, kunci_solver, status_solver
from core.terjemahan import t

FILE_RINGKAS = Path(__file__).resolve().parent.parent / "data" / "ringkas.json"
KPI = [
    ("LCOW", re.compile(r"levelized cost of water|\bLCOW\b", re.I)),
    ("SEC", re.compile(r"specific energy consumption|\bSEC\b", re.I)),
    ("Recovery", re.compile(r"water (mass |volumetric )?recovery|system recovery", re.I)),
]


# ------------------------------------------------------------------ util
def angka_teks(nilai, pembulatan) -> str:
    if nilai is None:
        return "–"
    d = max(0, int(pembulatan or 0))
    if nilai != 0 and abs(nilai) < 10 ** (-d):
        return f"{nilai:.3e}".replace(".", ",")
    return format_angka(nilai, d)


def format_input(nilai, pembulatan) -> str:
    d = max(0, int(pembulatan or 0))
    if nilai and abs(nilai) < 10 ** (-max(d, 1)):
        return "%.3e"
    return f"%.{max(d, 2)}f"


def daftar_ringkas(fid: str) -> list[str]:
    try:
        return json.loads(FILE_RINGKAS.read_text(encoding="utf-8")).get(fid, [])
    except (OSError, ValueError):
        return []


def keadaan() -> dict:
    return st.session_state.setdefault("mt", {})


def naikkan_versi() -> None:
    keadaan()["versi"] = keadaan().get("versi", 0) + 1


# ------------------------------------------------------------------ halaman
st.title("Mode Model Tunggal")
st.caption(
    "Jalankan satu flowsheet WaterTAP dengan input yang sama seperti aplikasi resmi "
    "WaterTAP (Flowsheet Processor): opsi konfigurasi, nilai, status fixed/bebas, dan batas."
)

if not status_solver().tersedia:
    st.error("Solver IPOPT belum tersedia. Buka halaman Beranda untuk melihat log.")
    st.stop()

# Muat konfigurasi tertunda (dari tombol "Terapkan konfigurasi")
muat = st.session_state.pop("mt_muat", None)

pilihan = list(fu.DAFTAR_FLOWSHEET)
fid = st.selectbox(
    "Pilih flowsheet",
    pilihan,
    key="mt_pilih",
    format_func=lambda k: f"{fu.DAFTAR_FLOWSHEET[k].kelompok} · {fu.DAFTAR_FLOWSHEET[k].nama}",
)
info = fu.DAFTAR_FLOWSHEET[fid]
katalog = fu.baca_katalog(fid) or {}

s = keadaan()
if s.get("fid") != fid:
    st.session_state["mt"] = s = {"fid": fid, "versi": 0}

kol_info, kol_diagram = st.columns([3, 2], gap="large")
with kol_info:
    st.write(info.ringkasan)
    if katalog.get("status") == "ok":
        n_in = sum(1 for e in katalog["exports"] if e["is_input"] and not e["is_readonly"])
        n_out = sum(1 for e in katalog["exports"] if e["is_output"])
        st.caption(
            f"{n_in} input · {n_out} output · perkiraan waktu bangun ±"
            f"{format_angka(katalog.get('waktu_build_detik', 0), 0)} detik (di laptop pengembang)"
        )
    if info.kelompok == "Air limbah (biologis)":
        st.warning(
            "Model air limbah biologis ini berat dan lama. Di server gratis bisa kehabisan "
            "memori atau waktu.", icon=":material/warning:"
        )

# ---------------------------------------------------------- opsi konfigurasi
fsi_baru = fu.buat_interface(fid) if "fsi" not in s else s["fsi"]
opsi_def = fsi_baru.fs_exp.build_options
opsi_dipilih: dict = {}
if opsi_def:
    st.subheader("1 · Opsi konfigurasi")
    kolom = st.columns(min(3, len(opsi_def)))
    for i, (nama, o) in enumerate(opsi_def.items()):
        awal = (muat or {}).get("opsi", {}).get(nama, s.get("opsi", {}).get(nama, o.value))
        label = t(o.display_name) or nama
        with kolom[i % len(kolom)]:
            kunci = f"opsi_{fid}_{nama}"
            if isinstance(o.values_allowed, list):
                nilai_ok = list(o.values_allowed)
                tampil = list(o.display_values) if o.display_values else nilai_ok
                peta = dict(zip(nilai_ok, tampil))
                idx = nilai_ok.index(awal) if awal in nilai_ok else 0
                opsi_dipilih[nama] = st.selectbox(
                    label, nilai_ok, index=idx, key=kunci,
                    format_func=lambda v, p=peta: t(str(p.get(v, v))),
                    help=t(o.description),
                )
            elif o.values_allowed == "int":
                opsi_dipilih[nama] = int(st.number_input(
                    label, value=int(awal), step=1, key=kunci,
                    min_value=None if o.min_val is None else int(o.min_val),
                    max_value=None if o.max_val is None else int(o.max_val),
                    help=t(o.description),
                ))
            elif o.values_allowed == "float":
                opsi_dipilih[nama] = float(st.number_input(
                    label, value=float(awal), key=kunci, format="%g",
                    min_value=None if o.min_val is None else float(o.min_val),
                    max_value=None if o.max_val is None else float(o.max_val),
                    help=t(o.description),
                ))
            else:
                opsi_dipilih[nama] = st.text_input(label, value=str(awal), key=kunci)

perlu_bangun = "fsi" not in s or s.get("opsi") != opsi_dipilih
label_bangun = "Bangun model" if "fsi" not in s else "Bangun ulang dengan opsi ini"
tekan_bangun = st.button(
    label_bangun, type="primary" if perlu_bangun else "secondary",
    icon=":material/construction:", disabled=not perlu_bangun and muat is None,
)

if tekan_bangun or muat is not None:
    fsi = fu.buat_interface(fid)
    with st.spinner("Membangun dan menginisialisasi model WaterTAP…"):
        with kunci_solver():
            hasil = fu.bangun(fsi, opsi_dipilih)
    if not hasil.sukses:
        st.error(f"Gagal membangun model: {hasil.pesan}", icon=":material/error:")
        st.stop()
    s.update(fsi=fsi, opsi=dict(opsi_dipilih), input=fu.baca_input(fsi), solve=hasil, awal=True)
    if muat is not None:
        for key, nilai in muat["input"].items():
            if key in s["input"]:
                s["input"][key].update(nilai)
        st.toast("Konfigurasi dimuat. Klik **Jalankan simulasi** untuk menghitung.")
    naikkan_versi()

if "fsi" not in s:
    st.info("Pilih opsi konfigurasi lalu klik **Bangun model**.")
    st.stop()

if perlu_bangun:
    st.warning("Opsi konfigurasi berubah — klik **Bangun ulang** agar input & hasil sesuai opsi baru.")

fsi = s["fsi"]
semua = fu.daftar_export(fsi)
peta_export = {e["key"]: e for e in semua}
input_list = [e for e in semua if e["is_input"] and not e["is_readonly"]]

# ---------------------------------------------------------------- input
st.subheader("2 · Input")
mode = st.segmented_control(
    "Tampilan input", ["Ringkas", "Lengkap"], default="Ringkas",
    key=f"mode_{fid}", on_change=naikkan_versi,
)
versi = s.get("versi", 0)
src = s["input"]

if mode == "Lengkap":
    st.caption(
        "Centang **Fixed** agar nilai dikunci. Hilangkan centang agar variabel **bebas** "
        "dan dioptimasi oleh solver di antara batas bawah–atas (seperti di aplikasi WaterTAP)."
    )
    kategori = {}
    for e in input_list:
        kategori.setdefault(e["input_category"] or "Lainnya", []).append(e)
    for i, (kat, isi) in enumerate(kategori.items()):
        with st.expander(f"{t(kat)} ({len(isi)})", expanded=(i == 0)):
            df = pd.DataFrame(
                [
                    {
                        "key": e["key"],
                        "Parameter": t(e["name"]),
                        "Nilai": src[e["key"]]["value"],
                        "Satuan": t(e["display_units"]),
                        "Fixed": src[e["key"]]["fixed"],
                        "Batas bawah": src[e["key"]]["lb"],
                        "Batas atas": src[e["key"]]["ub"],
                        "Keterangan": t(e["description"]),
                    }
                    for e in isi
                ]
            )
            hasil_edit = st.data_editor(
                df,
                key=f"de_{fid}_{versi}_{i}",
                hide_index=True,
                width="stretch",
                disabled=["key", "Parameter", "Satuan", "Keterangan"],
                column_config={
                    "key": None,
                    "Nilai": st.column_config.NumberColumn(format="%.6g"),
                    "Batas bawah": st.column_config.NumberColumn(format="%.6g"),
                    "Batas atas": st.column_config.NumberColumn(format="%.6g"),
                },
            )
            for _, r in hasil_edit.iterrows():
                tujuan = src[r["key"]]
                tujuan["value"] = None if pd.isna(r["Nilai"]) else float(r["Nilai"])
                tujuan["fixed"] = bool(r["Fixed"])
                tujuan["lb"] = None if pd.isna(r["Batas bawah"]) else float(r["Batas bawah"])
                tujuan["ub"] = None if pd.isna(r["Batas atas"]) else float(r["Batas atas"])
else:
    nama_ringkas = daftar_ringkas(fid)
    terpilih = [e for e in input_list if e["name"] in nama_ringkas] or input_list[:10]
    st.caption(
        f"Menampilkan {len(terpilih)} input utama dari {len(input_list)}. "
        "Pilih **Lengkap** untuk semua input, status fixed/bebas, dan batas."
    )
    kolom = st.columns(2)
    for i, e in enumerate(terpilih):
        v = src[e["key"]]
        with kolom[i % 2]:
            label = f"{t(e['name'])} ({t(e['display_units'])})"
            if not v["fixed"]:
                st.text_input(
                    label, value=f"tidak di-fix — dihitung/dioptimasi model "
                    f"(batas {angka_teks(v['lb'], e['rounding'])} … {angka_teks(v['ub'], e['rounding'])})",
                    disabled=True, key=f"rk_{fid}_{versi}_{i}", help=t(e["description"]),
                )
            else:
                v["value"] = st.number_input(
                    label, value=float(v["value"] or 0.0), key=f"rk_{fid}_{versi}_{i}",
                    format=format_input(v["value"], e["rounding"]), help=t(e["description"]),
                )

if st.button("Jalankan simulasi", type="primary", icon=":material/play_arrow:"):
    with st.spinner("Menjalankan solver…"):
        with kunci_solver():
            peringatan = fu.terapkan_input(fsi, src)
            s["solve"] = fu.selesaikan(fsi)
    s["awal"] = False
    for p in peringatan:
        st.warning(p)
    semua = fu.daftar_export(fsi)

# ---------------------------------------------------------------- hasil
st.subheader("3 · Hasil")
hasil = s.get("solve")
if hasil is not None:
    if hasil.sukses:
        teks = "Hasil awal dari pembangunan model (input bawaan)." if s.get("awal") else hasil.pesan
        st.success(f"{teks} Waktu {format_angka(hasil.waktu_detik, 1)} detik.", icon=":material/check_circle:")
    else:
        st.error(f"Simulasi gagal: {hasil.pesan}", icon=":material/error:")
        st.caption("Nilai di bawah adalah kondisi terakhir model dan mungkin tidak valid.")

output_list = [e for e in semua if e["is_output"]]
kpi_tampil = []
for label, pola in KPI:
    cocok = next((e for e in output_list if pola.search(e["name"] or "")), None)
    if cocok:
        kpi_tampil.append((label, cocok))
if kpi_tampil:
    for kolom_kpi, (label, e) in zip(st.columns(len(kpi_tampil)), kpi_tampil):
        kolom_kpi.metric(f"{label}", f"{angka_teks(e['value'], max(e['rounding'], 2))} {t(e['display_units'])}",
                         help=t(e["name"]))

kategori_out: dict[str, list] = {}
for e in output_list:
    kategori_out.setdefault(e["output_category"] or "Lainnya", []).append(e)
tab = st.tabs([t(k) for k in kategori_out]) if kategori_out else []
for tb, (kat, isi) in zip(tab, kategori_out.items()):
    with tb:
        st.dataframe(
            pd.DataFrame(
                [{"Parameter": t(e["name"]), "Nilai": angka_teks(e["value"], e["rounding"]),
                  "Satuan": t(e["display_units"]), "Keterangan": t(e["description"])} for e in isi]
            ),
            hide_index=True, width="stretch",
        )

# ---------------------------------------------------------- unduh / muat
st.subheader("4 · Simpan & muat")
k1, k2, k3 = st.columns(3)
k1.download_button(
    "Unduh hasil (CSV)", data=fu.tabel_ke_csv(
        [{"kategori": t(e["output_category"] or e["input_category"] or ""), "parameter": t(e["name"]),
          "nilai": e["value"], "satuan": t(e["display_units"]), "input": e["is_input"],
          "output": e["is_output"], "fixed": e["fixed"]} for e in semua]
    ),
    file_name=f"hasil_{fid}.csv", mime="text/csv", icon=":material/table:",
)
k2.download_button(
    "Unduh konfigurasi (JSON)", data=fu.konfigurasi_ke_json(fid, s["opsi"], src),
    file_name=f"konfigurasi_{fid}.json", mime="application/json", icon=":material/save:",
)
with k3.popover("Muat konfigurasi", icon=":material/upload_file:"):
    berkas = st.file_uploader("File konfigurasi (.json)", type=["json"], key="mt_unggah")
    if berkas is not None:
        try:
            fid_baru, opsi_baru, input_baru = fu.konfigurasi_dari_json(berkas.getvalue().decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            st.error(str(exc))
        else:
            def _terapkan(f=fid_baru, o=opsi_baru, i=input_baru):
                st.session_state["mt_pilih"] = f
                for nama, nilai in o.items():
                    st.session_state[f"opsi_{f}_{nama}"] = nilai
                st.session_state["mt_muat"] = {"opsi": o, "input": i}
            st.button(f"Terapkan ({fu.DAFTAR_FLOWSHEET[fid_baru].nama})", on_click=_terapkan)

path_gambar = fu.path_diagram(fid, fsi)
if path_gambar:
    with kol_diagram:
        st.image(str(path_gambar), caption=t("Flowsheet diagram") or "Diagram flowsheet")
