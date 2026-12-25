# Desalination Plant Simulator

Aplikasi web Streamlit untuk mensimulasikan rantai produksi **garam (NaCl) dan air tawar dari air laut**
berbasis model [WaterTAP](https://github.com/watertap-org/watertap) 1.8.0 (IDAES/Pyomo, solver IPOPT).
Seluruh tampilan dan laporan berbahasa Indonesia.

> Versi **2.4.2**

## Fitur

Navigasi mengikuti alur **Feasibility Study 9 langkah** di sidebar. Langkah 3 · Teknologi & Kapasitas menjalankan
simulasi WaterTAP (buat skenario bernama sebelum simulasi). Langkah 1–2 dan 4–9 (Pasar, Produk, CAPEX, OPEX,
Pendanaan, FS, Laporan, Asumsi) memakai mesin kertas kerja **Desember 26** yang tervalidasi sama dengan Excel
(selisih relatif ≤ 1e-9). CAPEX, OPEX, dan Pendanaan punya **Versi 1 · Referensi** dan **Versi 2 · WaterTAP BOM**
(alur 1 LSRRO atau alur 2 OARO). Isian bawaan = nilai Excel; tombol *Reset ke nilai Excel* mengembalikannya. Tampilan memakai design tokens di `core/ui.py` (lihat
`docs/DESIGN_REFERENCE.md`).

| Halaman | Isi |
|---|---|
| **Panduan & status sistem** | Cara memakai, status solver, versi komponen, peta jalan. |
| **Simulasi rantai proses** (langkah 3) | Rantai air laut → … → NaCl dengan **urutan tahap bebas**: setiap posisi boleh diisi model apa pun, tahap bisa ditambah, dihapus, dan digeser (maks. 15). Bawaan 9 tahap: koagulasi-flokulasi → clarifier → UF → antiscalant + cartridge → NF → SWRO → LSRRO → MVC → kristalisasi. Satu posisi boleh berisi lebih dari satu model untuk dibandingkan (maks. 8 skenario); pilih satu skenario untuk detail, laporan PDF, dan Excel. |
| **BOM — Estimasi CAPEX dan OPEX Resmi** (tab di Simulasi) | Dari hasil simulasi: bahan kimia yang dibutuhkan (dosis model WaterTAP atau ASUMSI manual DuPont), pemakaian bahan baku, utilitas & consumable per teknologi, daftar equipment & membran (elemen, vessel, modul UF, cartridge), fasilitas plant (intake, outfall, tangki, gudang, pengantongan), dan tabel OPEX format referensi (commissioning tahun pertama, biaya variabel, biaya tetap, Rp/t & Rp/kg). Kapasitas 100–500 ribu t/tahun dihitung bersamaan (train dibulatkan ke atas, skala ekonomi fasilitas). Setiap harga punya sumber & tautan; harga dapat diganti penawaran vendor dan diunduh sebagai Excel. |
| **Pasar · Produk** (langkah 1–2) | Ukuran pasar, eskalasi harga, utilisasi, offtaker; katalog produk (garam NaCl & air tawar dari kertas kerja, produk lain sebagai ilustrasi) dengan cek kapasitas dan pendapatan per tahun. |
| **CAPEX · OPEX · Pendanaan** (langkah 4–6) | Tabel pra-proyek/start-up (konsultan, bahan start-up, tim OCC) yang masuk ke CAPEX; struktur biaya operasi; depresiasi & amortisasi di Pendanaan. Versi 1 · Referensi dan Versi 2 · WaterTAP BOM (Detail BOM Desember 26, alur 1 LSRRO / alur 2 OARO, 6 opsi faktor instalasi, 3 opsi R&M, pola umur membran per jenis / rata-rata); kolom Custom untuk timpa pos; pinjaman, WACC, modal kerja, tabel 25 tahun, DSCR. |
| **FS & Sensitivitas** (langkah 7) | NPV, IRR, payback Versi 1 vs Versi 2, arus kas kumulatif, tornado, titik impas harga garam, heatmap dua arah, slider WACC. |
| **Laporan · Asumsi** (langkah 8–9) | Laporan FS format A4 (24 halaman, pilih bagian, pratinjau di layar, unduh PDF/Excel/JSON); Laporan Teknis = PDF hasil simulasi langkah 3; simpan/muat skenario JSON, asumsi global, faktor sensitivitas, audit koreksi model. |
| **Sensitivitas proses** (langkah 3) | Parameter sweep 1D/2D dan grafik tornado untuk skenario terpilih. |
| **Model tunggal** (langkah 3) | Menjalankan satu flowsheet WaterTAP (12 flowsheet resmi + Crystallizer + MD) dengan input yang sama seperti aplikasi resmi WaterTAP; termasuk parameter sweep. |
| **Metodologi** | Model, asumsi, rumus, validasi, batasan, dan referensi — siap dikutip untuk laporan. |
| **Uji Model RO (skala)** | Halaman uji: RO dengan penskalaan modul paralel. |

**Model yang dapat ditempatkan di posisi mana pun**

| Kelompok | Model | Aliran yang diteruskan |
|---|---|---|
| Pretreatment (zero-order WaterTAP) | Koagulasi-flokulasi · clarifier · ultrafiltrasi (UF) · antiscalant + cartridge filter | air terolah (lumpur/backwash dibuang) |
| Softening | Nanofiltrasi NF-DSPM-DE (mode air laut, dikalibrasi) | permeat (konsentrat dibuang) |
| Desalinasi RO | SWRO + pressure exchanger · SWRO + pompa-turbin · SWRO tanpa ERD | brine (permeat = air tawar) |
| Pemekatan brine | LSRRO · OARO · elektrodialisis · membrane distillation | brine/konsentrat |
| Evaporasi termal | Mechanical vapor compression (MVC) | brine (distilat = air tawar) |
| Kristalisasi | Crystallizer NaCl WaterTAP · tambak evaporasi surya (model sederhana) · neraca massa sederhana | bittern |
| Lainnya | Lewati tahap (pembanding dengan/tanpa suatu tahap) | aliran utuh |

Unit pretreatment memakai model *zero-order* WaterTAP 1.8.0 (`watertap.unit_models.zero_order`) dengan parameter dan
kurva biaya database WaterTAP (`ZeroOrderCosting`, studi kasus *Seawater RO Desalination*). Tahap membran memberi
peringatan bila TSS umpannya > 1 mg/L.

**Keluaran**: produksi NaCl dan air tawar, kebutuhan air laut dan jumlah train, energi listrik & termal per ton,
biaya per ton NaCl dalam Rupiah (dan biaya bersih setelah pendapatan air), CAPEX, payback, emisi CO₂, bittern,
perkiraan kemurnian garam, luas tambak, diagram aliran massa (Sankey), **flowchart** berupa gambar proses bergaya
drawing (rangkaian sistem plant satu lembar + PFD tiap tahap dengan simbol equipment, tag A~T sesuai jumlah train,
nomor & tabel aliran, unduh SVG) atau diagram blok (alur plant dengan train bertumpuk + flowchart rinci tiap tahap),
pemeriksaan neraca massa otomatis,
**laporan PDF "Desalination Plant Result"** beserta file konfigurasi (.json), dan **Excel perhitungan equipment**
(.xlsx) berisi input, rumus, output, jumlah stage & elemen tiap tahap, ringkasan overall, **bill of material** (spesifikasi,
jumlah, harga model WaterTAP vs harga pasar) dan sumber harga bertautan.

## Cara memakai (singkat)

1. Masuk dengan password.
2. Halaman awal = langkah **3 · Teknologi & Kapasitas → Simulasi rantai proses** (buat skenario dulu); preset **Skema 3 · 9 tahap dengan pretreatment (default)** sudah termuat (data ion air
   laut lokasi; TSS 20 mg/L ASUMSI). Preset *5 tahap tanpa pretreatment* (susunan v1.0–v1.2) juga tersedia.
3. Atur urutan di tab **Susunan & parameter** (ganti model, ↑/↓ geser, ✕ hapus, *Tambah tahap* di posisi tertentu;
   pilih tahap di bagian *Parameter tahap* untuk mengisi inputnya, tampilan *Ringkas* atau *Lengkap*), lalu periksa
   tab **Umpan & target** dan **Ekonomi & lingkungan**
   (nilai default bertanda ASUMSI — ganti dengan data terbaru).
4. Untuk membandingkan, isi kolom *Bandingkan dengan* pada satu atau beberapa posisi.
5. Klik **Jalankan simulasi** (kanan atas). Run pertama ±2–4 menit; run berikutnya lebih cepat (model disimpan).
   Strip *Hasil simulasi* di atas tab dan titik status langkah 3 di sidebar ikut diperbarui.
6. Tinjau tab **Hasil** (banner status, KPI berpembanding, ringkasan eksekutif) dan **Flowchart**, lalu (opsional)
   jalankan sweep/tornado di **Sensitivitas proses**.
7. Tab **BOM (Estimasi CAPEX dan OPEX Resmi)** → pilih kapasitas 100–500 ribu t/tahun dan sumber uap (beli JIIPE /
   boiler CNG); CAPEX fisik + biaya pra-operasi (rinci per fase, durasi dapat diubah) = total investasi; cek kartu
   Validasi; ganti harga dengan penawaran vendor di kartu *Daftar harga & sumber* bila ada; **Unduh BOM (.xlsx)**.
8. Langkah 8 **Laporan** → kartu **Laporan Teknis** (8 halaman A4) → **Ekspor PDF / Word / Excel** (Excel perhitungan equipment).

## Menjalankan di laptop (Windows)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
idaes get-extensions          # mengunduh solver IPOPT (sekali saja)
streamlit run app.py          # password ada di data/akses.toml
```

Tes otomatis: `pytest -q` (±3–6 menit; termasuk menjalankan rantai penuh WaterTAP).

## Deploy ke Streamlit Community Cloud

1. Buka <https://share.streamlit.io>, login dengan akun GitHub.
2. **Create app** → *Deploy a public app from GitHub*:

   | Kolom | Isi |
   |---|---|
   | Repository | `riskibaihaqienergy98-prog/Desalinasi` |
   | Branch | `main` |
   | Main file path | `app.py` |

3. **Advanced settings** → Python version **3.11**. Kotak **Secrets** boleh dikosongkan karena password dibaca
   dari `data/akses.toml` di repo. Bila Secrets diisi `APP_PASSWORD`, nilai Secrets yang dipakai.
4. Klik **Deploy**. Pemasangan pertama memakan beberapa menit; saat aplikasi pertama dibuka, solver IPOPT
   diunduh otomatis (1–3 menit, hanya sekali per server).

Setiap push ke branch `main` otomatis memperbarui aplikasi. Aplikasi gratis akan "tidur" bila lama tidak
dibuka — buka beberapa menit sebelum presentasi.

## Struktur

```
app.py                 file utama Streamlit (login + navigasi)
halaman/               halaman aplikasi (beranda, rantai, analisis, model_tunggal, metodologi, uji_ro)
halaman/fs/            halaman langkah studi kelayakan (pembungkus tipis core/fs_hal_*.py)
docs/DESIGN_REFERENCE.md  referensi UI (tokens, tipografi, komponen)
core/
  ui.py                design system: tokens, CSS, kartu, KPI tile, badge, banner, sidebar stepper
  rantai.py            mesin rantai: urutan tahap bebas, aliran, adapter tiap model, kontinuasi, neraca massa
  ekonomi.py           ekonomi & lingkungan plant (Rupiah), train paralel
  sweep.py             skenario, warm start, parameter sweep, tornado
  laporan.py           laporan PDF "Desalination Plant Result"
  excel_perhitungan.py Excel perhitungan equipment (rumus hidup + pembanding WaterTAP)
  fs_lini.py, fs_desember.py  mesin FS kertas kerja Desember 26 (lini masa, langkah 1–6, pil 1 & pil 2)
  bom_desember.py      Detail BOM CAPEX/OPEX Desember 26 (alur 1 LSRRO, alur 2 OARO)
  fs_hitung.py         hitung FS + override, tornado, titik impas, dua arah, DSCR
  fs_sesi.py, fs_hal_a/b/c.py, fs_produk_katalog.py  status sesi & halaman langkah FS
  fs_komponen.py       komponen HTML gaya mock-up (pita kelompok, batang, tabel porsi, strip, legenda)
  laporan_fs_a4.py     isi & PDF laporan FS A4 (24 halaman) + pratinjau HTML
  bom.py               BOM: daftar harga bersumber, kebutuhan kimia/utilitas, CAPEX & OPEX per kapasitas
  bom_ui.py            tab "BOM (Estimasi CAPEX dan OPEX Resmi)"
  detail_model.py      nilai model WaterTAP per tahap untuk Excel
  flowchart.py         topologi unit & Arc model -> flowchart DOT (alur plant + rinci per tahap)
  gambar_proses.py     gambar proses SVG: simbol equipment, tata letak otomatis, PFD per tahap & rangkaian plant
  flowsheet_ui.py      mesin Mode Model Tunggal (FlowsheetInterface WaterTAP)
  model_kristal.py     Crystallizer WaterTAP sebagai FlowsheetInterface (tanpa _ui.py resmi)
  model_md.py          Membrane distillation sebagai FlowsheetInterface (tanpa _ui.py resmi)
  model_zo.py          pretreatment zero-order WaterTAP (koagulasi-flokulasi, clarifier, UF, antiscalant + cartridge)
  form_input.py        form input gaya WaterTAP (Ringkas/Lengkap)
  terjemahan.py        penerjemah istilah (kamus + aturan pola)
  preset.py, sesi_rantai.py, solver.py, auth.py, tampilan.py, versi.py
models/ro_erd.py       adapter RO halaman uji (penskalaan modul paralel)
data/katalog/          definisi input/output tiap model (hasil tools/buat_katalog.py)
data/preset/           preset skenario (9 tahap default; 5 tahap tanpa pretreatment)
data/terjemahan.csv    kamus Inggris → Indonesia (boleh direvisi langsung)
data/ringkas.json      daftar input utama per model untuk tampilan Ringkas
tools/                 buat_excel.py, buat_katalog.py, ekstrak_teks.py
docs/                  contoh Excel perhitungan kasus default (500.000 t/tahun)
tests/                 tes otomatis (pytest)
requirements.txt       paket Python (versi dikunci)
packages.txt           pustaka sistem Linux untuk solver (dibaca Streamlit Cloud)
```

## Catatan teknis

- **Modul identik paralel.** Tiap tahap disolve pada debit acuan WaterTAP lalu besaran ekstensif dikalikan
  faktor skala; untuk RO terverifikasi identik hingga 6 desimal terhadap solve langsung. Kristalisator disolve
  pada debit per train karena biaya kapitalnya berskala ekonomi.
- **Kontinuasi.** Model dibangun pada kondisi bawaannya lalu umpan & input digeser bertahap ke target
  (`core/rantai.py::geser_ke_target`, langkah adaptif + snapshot) — juga untuk flowsheet berbentuk optimasi.
- **NF untuk air laut.** NF-DSPM-DE bawaan dikalibrasi untuk air payau; mode rantai memakai simulasi NF dengan
  pori 0,40 nm agar rejeksi sesuai rentang NF air laut (ASUMSI).
- **Ion exchange tidak dipakai di rantai**: resin IX cepat jenuh oleh Mg²⁺/Na⁺ pada salinitas air laut; fungsi
  softening sudah dijalankan NF.
- **Koreksi `_ui.py` WaterTAP 1.8.0 (Model Tunggal)**, hasil audit semua kombinasi opsi build:
  opsi `"True"/"False"` (LSRRO, BSM2-P) dibaca sebagai boolean sungguhan (sebelumnya "False" diabaikan);
  pilihan yang pasti gagal karena bug export WaterTAP disembunyikan beserta alasannya (LSRRO tanpa pressure drop,
  NF dengan bypass, OARO 1 tahap); diagram dicari juga lewat konvensi `<modul>.png`; label satuan LCOW GAC
  dikoreksi ke $/m³. Saat **Jalankan simulasi**, hanya input yang berubah yang ditulis ke model; bila solve gagal,
  input digeser bertahap dari solusi sebelumnya, dan bila tetap gagal model dikembalikan ke kondisi semula.
- **OPEX (v1.0.2).** WaterTAP menghitung OPEX = biaya tetap + Σ biaya aliran × faktor utilisasi. Aplikasi
  memisahkan listrik (daya × jam operasi × tarif Rupiah), biaya aliran lain seperti uap (per jam operasi), dan
  biaya tetap. Luas & CAPEX tambak surya mengikuti jam operasi plant (brine hanya dihasilkan saat plant beroperasi).
- **Solver di Linux.** IDAES tidak mengenali Debian 11/12 secara otomatis; `core/solver.py` mencoba build
  `ubuntu2204`, `ubuntu2004`, lalu `el8`.
- **Terjemahan.** Ubah `data/terjemahan.csv`, lalu jalankan `python tools/ekstrak_teks.py` untuk melihat istilah
  yang belum diterjemahkan. Kunci boleh memakai templat angka, mis. `RO Stage {0} width` → `Lebar RO tahap {0}`.
- **Katalog model.** Bila versi WaterTAP diganti, jalankan `python tools/buat_katalog.py` untuk memperbarui
  `data/katalog/`.
- **Password** disimpan di `data/akses.toml` di dalam repo atas keputusan pemilik (repo publik, jadi password
  dapat dibaca di GitHub). Secrets Streamlit Cloud (`APP_PASSWORD`) diutamakan bila diisi. Catatan: Streamlit
  Cloud menimpa `.streamlit/secrets.toml` milik repo dengan isi kotak Secrets, sehingga file itu tidak dipakai
  untuk menyimpan password di server. Untuk menyembunyikan password, jadikan repo *private*.

- **Urutan tahap bebas (v1.3.0).** Konfigurasi .json menyimpan daftar `tahap` berurutan (model, input, opsi per posisi);
  file dari v1.0–v1.2 tetap bisa dimuat dan diubah otomatis ke urutan 5 tahap. Model yang sama boleh dipakai di lebih dari
  satu posisi dengan input berbeda. Unit zero-order & kristalisator disolve pada debit per train (biaya berskala pangkat
  < 1), jadi biaya pretreatment bergantung pada *kapasitas satu train*: pretreatment terpusat untuk seluruh plant akan lebih
  murah per m³.
- **Flowchart (v1.4.0).** Dibangkitkan dari model yang dipakai menghitung tiap tahap: simpul = unit model, panah = `Arc`
  (`pyomo.network`) flowsheet WaterTAP, dengan nilai aliran dari blok state port asalnya. Kristalisator WaterTAP (satu
  unit) dilengkapi simpul batas dari port-nya; tambak surya & kristalisasi sederhana dari logika neraca massanya. Satu train
  digambar rinci, train lain ditumpuk vertikal di antara header pembagi/pengumpul; panah keluar menuju equipment input
  tahap berikutnya. Jumlah PV & PX memakai rumus dan asumsi yang sama dengan Excel. Diagram resmi WaterTAP (bila ada)
  ditampilkan sebagai pembanding.
- **Gambar proses / PFD (v1.5.0).** Tampilan bawaan tab Flowchart (diagram blok v1.4 tetap bisa dipilih). Topologi sama,
  digambar sebagai SVG bergaya drawing teknik: simbol pompa, membran (kotak bergaris diagonal), turbin/ERD dengan garis
  energi putus-putus ke pompa tekanan tinggi, pressure exchanger, evaporator, kompresor, kristalisator, bak koagulasi,
  clarifier, UF, tangki dosing. Tata letak otomatis: graf berlapis (aliran balik dipilih dari jarak BFS ke umpan, lapis =
  jalur terpanjang, urutan barycenter, posisi tegak median berbobot + regresi isotonik), garis ortogonal di kanal
  antarkolom, resirkulasi lewat jalur bawah. Tag equipment `P-601 A~T` = pompa tahap 6, unit di 20 train (A–T); PV/PX
  per train digambar bertumpuk (×n). Lembar PFD per tahap memuat header train, nomor & tabel aliran per train, daftar
  equipment (per train & plant), kotak judul; lembar rangkaian sistem plant memuat semua tahap bersambung seperti
  drawing. Penampil mendukung zoom (tombol / Ctrl + scroll) dan unduhan SVG.
- **Excel perhitungan equipment (v1.1.0), BOM (v1.2.0), pretreatment (v1.3.0).** Didukung untuk susunan
  [pretreatment zero-order, opsional, urutan bebas] → NF → SWRO + PX → LSRRO (n tahap) → MVC → Crystallizer WaterTAP;
  nomor sheet mengikuti nomor tahap (mis. *1-4 Pretreatment*, *5 NF*, …). Sel kuning (ekonomi, ukuran elemen, fluks desain) boleh diubah langsung di Excel. Bila
  parameter proses berubah, jalankan kasus baru lalu buat Excel lagi — dari aplikasi, atau lokal:
  `python tools/buat_excel.py --konfigurasi file.json --keluaran kasus.xlsx` (file .json dari tombol *Unduh
  konfigurasi*). Hasil utama Excel berselisih < 1 % dari aplikasi (diuji otomatis). Sheet *BOM* menjumlahkan
  semua komponen CAPEX WaterTAP (Σ BOM = CAPEX) dan membandingkan harga peralatan model dengan harga daftar pasar
  (sheet *Sumber harga*, dengan tautan dokumentasi costing WaterTAP dan katalog pemasok; diakses 29-11-2026).

Penjelasan lengkap model, rumus, validasi, dan batasan ada di halaman **Metodologi** aplikasi.

## Kredit

Model proses dari **WaterTAP** (National Alliance for Water Innovation, BSD-3-Clause), **IDAES**, dan
**Pyomo** dengan solver **IPOPT**. Aplikasi ini memakai WaterTAP sebagai pustaka tanpa mengubah kodenya.
