# Desalination Plant Simulator

Aplikasi web Streamlit untuk mensimulasikan rantai produksi garam dan air tawar
dari air laut — **NF → SWRO → LSRRO → MVC/Kristalisasi → NaCl** — berbasis model
[WaterTAP](https://github.com/watertap-org/watertap) 1.8.0.

> Status: **v0.6 — Tahap 6 (laporan PDF)**.

## Fitur saat ini

- **Laporan PDF "Desalination Plant Result"** (Bahasa Indonesia, A4) untuk skenario terpilih:
  sampul, ringkasan, data umpan & parameter, diagram alir, tabel aliran & neraca massa, energi &
  biaya per tahap, hasil model per tahap, analisis sensitivitas (opsional), asumsi & batasan, serta
  lampiran input lengkap. File konfigurasi (.json) ikut diunduh agar hasil bisa dihitung ulang persis.

- **Model tambahan** — pemekatan brine: LSRRO, OARO, elektrodialisis, membrane distillation;
  kristalisasi: Crystallizer NaCl WaterTAP (pemanas uap), tambak evaporasi tenaga surya (model
  sederhana, bukan WaterTAP), atau neraca massa sederhana. Perkiraan kemurnian NaCl kristal,
  energi termal, emisi CO₂ dari listrik + uap, dan luas tambak. Crystallizer dan MD tidak punya
  `_ui.py` di WaterTAP, sehingga definisi inputnya dibuat aplikasi ini dengan format yang sama.

- **Perbandingan skenario** — pilih satu atau lebih model per tahap (mis. SWRO dengan PX,
  pompa-turbin, atau tanpa ERD; dengan/tanpa NF; dengan/tanpa LSRRO). Semua kombinasi (maks. 8)
  dihitung, tahap yang sama antarskenario dihitung sekali, lalu dibandingkan dalam tabel & grafik.
  Skenario dengan biaya bersih terendah dipilih otomatis untuk detail dan laporan.
- **Analisis Sensitivitas** — parameter sweep 1D (grafik garis) dan 2D (peta warna) untuk input
  WaterTAP, parameter rantai, maupun parameter ekonomi; grafik tornado (±%) untuk melihat
  parameter yang paling berpengaruh terhadap biaya per ton NaCl. Model disimpan selama analisis
  (warm start) sehingga titik kedua dst. ±8× lebih cepat. Sweep juga tersedia di Model Tunggal.

- **Rantai Proses** — air laut → NF → SWRO (PX) → LSRRO → MVC → kristalisasi → NaCl.
  Setiap tahap memakai model WaterTAP dengan input gaya WaterTAP; umpan tiap tahap diisi
  otomatis dari tahap sebelumnya. Kapasitas plant dihitung sebagai train paralel agar produksi
  NaCl tepat sama dengan target. Hasil: ekonomi dalam Rupiah (CAPEX, biaya per ton NaCl,
  biaya bersih setelah pendapatan air, payback), energi spesifik, emisi CO₂, volume bittern,
  diagram aliran massa (Sankey), dan pemeriksaan neraca massa otomatis. Preset "Skema 3
  (default)" dan simpan/muat konfigurasi JSON.
- **Model Tunggal** — menjalankan ke-12 flowsheet UI resmi WaterTAP (RO, SWRO, NF,
  LSRRO, OARO, MVC, ED, generic train, GAC, dye, BSM2, BSM2-P) dengan input yang sama
  seperti aplikasi resmi WaterTAP: opsi konfigurasi, nilai, status *fixed*/bebas, dan
  batas bawah–atas. Tampilan **Ringkas** (±10 input utama) atau **Lengkap** (semua input).
  Hasil dapat diunduh (CSV) dan konfigurasi dapat disimpan/dimuat ulang (JSON).
- **Bahasa Indonesia penuh** — 1.649 istilah WaterTAP diterjemahkan lewat
  `data/terjemahan.csv` (898 entri) + aturan pola untuk istilah berulang.
- **Uji Model RO (skala)** — model RO dengan penskalaan modul paralel untuk debit plant.

## Menjalankan di laptop (Windows)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
idaes get-extensions          # mengunduh solver IPOPT (sekali saja)
copy .streamlit\secrets.toml.example .streamlit\secrets.toml   # lalu isi password
streamlit run app.py
```

Tes otomatis: `pytest -q`

## Deploy ke Streamlit Community Cloud

1. Buka <https://share.streamlit.io>, login dengan akun GitHub.
2. **Create app** → *Deploy a public app from GitHub*:
   | Kolom | Isi |
   |---|---|
   | Repository | `riskibaihaqienergy98-prog/Desalinasi` |
   | Branch | `main` |
   | Main file path | `app.py` |
3. **Advanced settings** → Python version **3.11**, lalu di kotak **Secrets** isi:
   ```toml
   APP_PASSWORD = "password-anda"
   ```
4. Klik **Deploy**. Pemasangan pertama memakan beberapa menit; saat aplikasi pertama
   dibuka, solver IPOPT diunduh otomatis (1–3 menit, hanya sekali per server).

Setiap push ke branch `main` otomatis memperbarui aplikasi.

## Struktur

```
app.py               file utama Streamlit (login + navigasi)
halaman/             halaman-halaman aplikasi
core/                autentikasi, penyiapan solver, utilitas tampilan
models/              adapter model WaterTAP (satu file per model)
data/preset/         preset skenario rantai (Skema 3 default)
data/katalog/        definisi input/output tiap flowsheet (hasil tools/buat_katalog.py)
data/terjemahan.csv  kamus Inggris -> Indonesia (boleh direvisi langsung)
data/ringkas.json    daftar input utama per flowsheet untuk tampilan Ringkas
tools/               alat pengembang: buat_katalog.py, ekstrak_teks.py
tests/               tes otomatis (pytest)
requirements.txt     paket Python (versi dikunci)
packages.txt         pustaka sistem Linux untuk solver (dibaca Streamlit Cloud)
```

## Catatan teknis

- **Skala debit.** Flowsheet RO WaterTAP dikalibrasi pada debit 3,6 m³/jam. Model
  di-solve pada debit acuan itu lalu besaran ekstensif (debit, luas, daya) dikalikan
  faktor skala — setara modul identik yang dipasang paralel. SEC, LCOW, tekanan, dan
  konsentrasi terbukti identik (6 desimal) terhadap solve langsung.
- **Solver di Linux.** IDAES tidak mengenali Debian 11/12 secara otomatis, sehingga
  `core/solver.py` mencoba build `ubuntu2204`, `ubuntu2004`, lalu `el8`.
- **Rantai & kontinuasi.** Model WaterTAP dibangun pada kondisi bawaannya (pasti konvergen),
  lalu umpan dan input pengguna digeser bertahap ke target (`core/rantai.py::geser_ke_target`,
  langkah adaptif + snapshot), sehingga juga bekerja untuk flowsheet berbentuk optimasi.
- **NF untuk air laut.** Flowsheet NF-DSPM-DE bawaan dikalibrasi untuk air payau. Mode rantai
  memakai simulasi NF (tekanan & recovery di-fix) dengan parameter membran default yang
  dikalibrasi (pori 0,40 nm) agar rejeksi sesuai rentang literatur NF air laut (ASUMSI).
- **Ion exchange tidak dipakai di rantai.** Resin IX cepat jenuh oleh Mg²⁺/Na⁺ pada salinitas
  air laut; fungsi softening sudah dijalankan oleh NF.
- **Menambah/merevisi terjemahan.** Ubah `data/terjemahan.csv`, lalu jalankan
  `python tools/ekstrak_teks.py` untuk melihat istilah yang belum diterjemahkan.
  Kunci boleh memakai templat angka, mis. `RO Stage {0} width` → `Lebar RO tahap {0}`.
- **Password** tidak pernah disimpan di repo; hanya di `.streamlit/secrets.toml`
  (lokal, di-*ignore*) dan di Secrets Streamlit Cloud.

## Kredit

Model proses dari **WaterTAP** (National Alliance for Water Innovation, BSD-3-Clause)
dan **IDAES**. Aplikasi ini memakai WaterTAP sebagai pustaka tanpa mengubah kodenya.
