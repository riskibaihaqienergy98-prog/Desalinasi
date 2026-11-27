"""Tahap 2: Mode Model Tunggal — semua flowsheet UI WaterTAP, input gaya WaterTAP."""
from __future__ import annotations

import math

import pandas as pd
import plotly.express as px
import streamlit as st

from core import flowsheet_ui as fu
from core import sweep as sw
from core.form_input import angka_teks, form_input
from core.tampilan import format_angka, kunci_solver, status_solver
from core.terjemahan import t


# ------------------------------------------------------------------ util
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

path_gambar = fu.path_diagram(fid, fsi_baru)   # tampil sejak flowsheet dipilih, sebelum dibangun
if path_gambar:
    with kol_diagram:
        st.image(str(path_gambar), caption="Diagram flowsheet (sumber: WaterTAP)")

opsi_dipilih: dict = {}
catatan_opsi: list[str] = []
if opsi_def:
    st.subheader("1 · Opsi konfigurasi")
    kolom = st.columns(min(3, len(opsi_def)))
    for i, (nama, o) in enumerate(opsi_def.items()):
        awal = (muat or {}).get("opsi", {}).get(nama, s.get("opsi", {}).get(nama, o.value))
        label = t(o.display_name) or nama
        with kolom[i % len(kolom)]:
            kunci = f"opsi_{fid}_{nama}"
            if isinstance(o.values_allowed, list):
                tidak = fu.OPSI_TIDAK_DIDUKUNG.get(fid, {}).get(nama, {})
                tampil = list(o.display_values) if o.display_values else list(o.values_allowed)
                peta = dict(zip(o.values_allowed, tampil))
                nilai_ok = [v for v in o.values_allowed if v not in tidak]
                catatan_opsi += [f"**{label}** = *{t(str(peta.get(v, v)))}* tidak tersedia: {alasan}."
                                 for v, alasan in tidak.items()]
                idx = nilai_ok.index(awal) if awal in nilai_ok else 0
                opsi_dipilih[nama] = st.selectbox(
                    label, nilai_ok, index=idx, key=kunci, disabled=len(nilai_ok) == 1,
                    format_func=lambda v, p=peta: t(str(p.get(v, v))),
                    help=t(o.description),
                )
            elif o.values_allowed == "int":
                batas_min, alasan = fu.BATAS_MIN_OPSI.get((fid, nama), (o.min_val, None))
                if alasan:
                    catatan_opsi.append(f"**{label}** minimal {batas_min}: {alasan}.")
                opsi_dipilih[nama] = int(st.number_input(
                    label, value=max(int(awal), int(batas_min)) if batas_min is not None else int(awal),
                    step=1, key=kunci,
                    min_value=None if batas_min is None else int(batas_min),
                    max_value=None if o.max_val is None else int(o.max_val),
                    help=t(o.description),
                ))
            elif o.values_allowed == "float":
                # langkah +/- mengikuti orde nilai (mis. BMax 3,5e-6 -> 1e-7)
                langkah = 10.0 ** (math.floor(math.log10(abs(float(awal)))) - 1) if float(awal) else 0.01
                opsi_dipilih[nama] = float(st.number_input(
                    label, value=float(awal), key=kunci, format="%g", step=langkah,
                    min_value=None if o.min_val is None else float(o.min_val),
                    max_value=None if o.max_val is None else float(o.max_val),
                    help=t(o.description),
                ))
            else:
                opsi_dipilih[nama] = st.text_input(label, value=str(awal), key=kunci)
    if catatan_opsi:
        st.caption("Keterbatasan WaterTAP 1.8.0 — " + " ".join(catatan_opsi))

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
            dibangun = hasil.sukses
            if dibangun:
                # Beberapa _ui.py tidak memeriksa hasil solve saat build: pastikan solusi awal valid.
                cek = fu.selesaikan(fsi)
                if not cek.sukses:
                    hasil = fu.HasilLangkah(False, "Model berhasil dibangun, tetapi solusi awal dengan input bawaan "
                                            f"WaterTAP tidak konvergen ({cek.pesan}).", hasil.waktu_detik)
    if not dibangun:
        st.error(f"Gagal membangun model: {hasil.pesan}", icon=":material/error:")
        st.stop()
    s.update(fsi=fsi, opsi=dict(opsi_dipilih), input=fu.baca_input(fsi), solve=hasil, awal=True,
             peringatan=[], pernah_sukses=hasil.sukses)
    s.pop("sweep", None)
    if muat is not None:
        for key, nilai in muat["input"].items():
            if key in s["input"]:
                s["input"][key].update(nilai)
        st.toast("Konfigurasi dimuat. Klik **Jalankan simulasi** untuk menghitung.")
    naikkan_versi()
    perlu_bangun = False

if "fsi" not in s:
    st.info("Pilih opsi konfigurasi lalu klik **Bangun model**.")
    st.stop()

if perlu_bangun:
    st.warning("Opsi konfigurasi berubah — klik **Bangun ulang** agar input & hasil sesuai opsi baru.")

fsi = s["fsi"]
semua = fu.daftar_export(fsi)

# ---------------------------------------------------------------- input
st.subheader("2 · Input")
mode = st.segmented_control(
    "Tampilan input", ["Ringkas", "Lengkap"], default="Ringkas",
    key=f"mode_{fid}", on_change=naikkan_versi,
)
src = s["input"]
form_input(f"mt_{fid}", fid, semua, src, s.get("versi", 0), mode=mode or "Ringkas", nilai_bebas=True)

if st.button("Jalankan simulasi", type="primary", icon=":material/play_arrow:"):
    with st.spinner("Menjalankan solver…"):
        with kunci_solver():
            s["solve"], s["peringatan"] = fu.jalankan(fsi, src)
    s["awal"] = False
    s["pernah_sukses"] = s.get("pernah_sukses") or s["solve"].sukses
    # Variabel bebas (tidak di-fix) kini berisi nilai hasil solve: tampilkan di form.
    for key, v in fu.baca_input(fsi).items():
        if key in src and not src[key]["fixed"]:
            src[key]["value"] = v["value"]
    naikkan_versi()
    st.rerun()

for p in s.get("peringatan", []):
    st.warning(p)

# ---------------------------------------------------------------- hasil
st.subheader("3 · Hasil")
hasil = s.get("solve")
if hasil is not None:
    if hasil.sukses:
        teks = "Hasil awal dari pembangunan model (input bawaan)." if s.get("awal") else hasil.pesan
        st.success(f"{teks} Waktu {format_angka(hasil.waktu_detik, 1)} detik.", icon=":material/check_circle:")
    else:
        st.error(f"Simulasi gagal: {hasil.pesan}", icon=":material/error:")
        if not s.get("pernah_sukses"):
            st.caption("Nilai di bawah belum merupakan solusi yang valid. Ubah input (mis. recovery lebih "
                       "rendah) lalu klik **Jalankan simulasi**.")
        else:
            st.caption("Hasil di bawah adalah solusi terakhir yang berhasil. Input Anda tetap tersimpan; "
                       "ubah nilainya (mis. lebih dekat ke nilai sebelumnya) lalu jalankan lagi.")

output_list = [e for e in semua if e["is_output"]]
kpi_tampil = fu.pilih_kpi(semua)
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

# ---------------------------------------------------------- parameter sweep
st.subheader("5 · Parameter sweep")
tetap = [e for e in fu.daftar_export(fsi) if e["is_input"] and not e["is_readonly"] and e["fixed"]
         and e["value"] not in (None, 0)]
keluaran_ada = [e["name"] for e in fu.daftar_export(fsi) if e["is_output"]]
if not tetap:
    st.caption("Tidak ada input fixed yang bisa di-sweep.")
else:
    dua = st.toggle("Sweep 2 input (peta warna)", key=f"mts_dua_{fid}")
    jenis = "2d" if dua else "1d"      # key widget dipisah per mode (batas jumlah berbeda)

    def _pilih(prefix, maks):
        i = st.selectbox("Input", range(len(tetap)), key=f"{prefix}_{fid}",
                         format_func=lambda i: f"{t(tetap[i]['name'])} ({t(tetap[i]['display_units'])})")
        e = tetap[i]
        c = st.columns(3)
        a = c[0].number_input("Dari", value=float(e["value"]) * 0.8, format="%g", key=f"{prefix}_a_{fid}_{i}")
        b = c[1].number_input("Sampai", value=float(e["value"]) * 1.2, format="%g", key=f"{prefix}_b_{fid}_{i}")
        n = c[2].number_input("Jumlah titik", 2, maks, min(5, maks), key=f"{prefix}_n_{fid}_{jenis}")
        return e, sw.rentang(a, b, int(n))

    e1, v1 = _pilih("mts1", 6 if dua else 12)
    e2, v2 = _pilih("mts2", 6) if dua else (None, None)
    maks_out = 1 if dua else 4
    bawaan = [e["name"] for label, e in fu.pilih_kpi(fu.daftar_export(fsi))
              if label in ("LCOW", "SEC") and e["name"] in keluaran_ada] or keluaran_ada[:1]
    pilih_out = st.multiselect("Output yang ditampilkan", keluaran_ada, default=bawaan[:min(2, maks_out)],
                               format_func=t, key=f"mts_out_{fid}_{jenis}", max_selections=maks_out)
    if st.button("Jalankan sweep", icon=":material/insights:", key=f"mts_jalan_{fid}"):
        with st.status("Menjalankan sweep…", expanded=True) as status:
            bar = st.progress(0.0)
            with kunci_solver():
                baris = sw.sweep_model_tunggal(fsi, (e1["key"], v1), (e2["key"], v2) if e2 else None,
                                               kemajuan=lambda teks, f: bar.progress(min(1.0, f), text=teks))
            status.update(label="Sweep selesai", state="complete")
        s["sweep"] = {"baris": baris, "e1": e1, "e2": e2}
    hasil_sw = s.get("sweep")
    if hasil_sw and pilih_out:
        df = pd.DataFrame(hasil_sw["baris"])
        x_label = f"{t(hasil_sw['e1']['name'])} ({t(hasil_sw['e1']['display_units'])})"
        ada = [o for o in pilih_out if o in df]
        if not ada:
            st.error("Tidak ada titik yang berhasil dihitung.")
        elif hasil_sw["e2"] is None:
            panjang = df.melt(id_vars=["x"], value_vars=ada, var_name="Output", value_name="Nilai")
            panjang["Output"] = panjang["Output"].map(t)
            st.plotly_chart(px.line(panjang, x="x", y="Nilai", color="Output", markers=True, facet_row="Output",
                                    labels={"x": x_label}).update_yaxes(matches=None), width="stretch")
        else:
            peta = df.pivot(index="y", columns="x", values=ada[0])
            st.plotly_chart(px.imshow(peta, aspect="auto", origin="lower", color_continuous_scale="Viridis",
                                      labels={"x": x_label, "y": t(hasil_sw["e2"]["name"]), "color": t(ada[0])}),
                            width="stretch")
        if (~df["sukses"]).any():
            st.warning(f"{int((~df['sukses']).sum())} titik gagal (infeasible) dan ditampilkan kosong.")
        st.download_button("Unduh hasil sweep (CSV)", fu.tabel_ke_csv(df.drop(columns=["i", "j"]).to_dict("records")),
                           file_name=f"sweep_{fid}.csv", mime="text/csv", icon=":material/table:", key=f"mts_dl_{fid}")
