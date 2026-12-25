"""Versi aplikasi dan peta jalan pembangunan."""

VERSI_APLIKASI = "2.4.2"

# (nomor, nama tahap, status)  status: "selesai" | "berjalan" | "rencana"
PETA_JALAN = [
    (1, "Fondasi & uji deploy", "selesai"),
    (2, "Mode Model Tunggal (14 flowsheet, Bahasa Indonesia, Ringkas/Lengkap) — diaudit v1.0.1", "selesai"),
    (3, "Rantai proses skema 3, train paralel, ekonomi Rupiah, neraca massa, CO₂ — diaudit v1.0.2", "selesai"),
    (4, "Multi-model per tahap, perbandingan skenario, parameter sweep, tornado", "selesai"),
    (5, "Model tambahan: OARO, MD, ED, Crystallizer, tambak surya, kemurnian", "selesai"),
    (6, "Laporan PDF \"Desalination Plant Result\"", "selesai"),
    (7, "Metodologi, README, pengujian lengkap, rilis v1.0", "selesai"),
    (8, "Excel perhitungan equipment, BOM & sumber harga (rumus hidup + pembanding WaterTAP) — v1.2.0", "selesai"),
    (9, "Urutan tahap bebas + pretreatment zero-order WaterTAP (koagulasi-flokulasi, clarifier, UF, antiscalant + "
        "cartridge); skema 9 tahap default — v1.3.0", "selesai"),
    (10, "Tab Flowchart: alur plant bertumpuk per train + flowchart rinci tiap tahap dari topologi model WaterTAP "
         "(debit, ukuran & jumlah equipment) — v1.4.0", "selesai"),
    (11, "Gambar proses (PFD) bergaya drawing: simbol equipment, garis energi ERD → pompa, rangkaian sistem plant "
         "satu lembar, tag A~T, nomor & tabel aliran, unduh SVG; diagram blok v1.4 tetap tersedia — v1.5.0", "selesai"),
    (12, "UI/UX baru mengikuti referensi FS: sidebar stepper 8 langkah (simulasi di langkah 2 · Teknologi & "
         "Kapasitas, langkah lain kosong), design tokens, kartu, KPI tile berpembanding, banner status, strip KPI, "
         "ringkasan eksekutif, 6 tab — v1.6.0", "selesai"),
    (13, "Tab BOM (Estimasi CAPEX dan OPEX Resmi): kebutuhan bahan kimia & utilitas per teknologi, equipment & membran, "
         "OPEX format referensi (commissioning, variabel, tetap, Rp/t & Rp/kg), kapasitas 100–500 ribu t/tahun, setiap "
         "harga bersumber (tautan vendor, tarif resmi, indeks pasar, korelasi WaterTAP, atau ASUMSI) & dapat ditimpa "
         "penawaran — v1.7.0", "selesai"),
    (14, "Revisi BOM: isi awal membran & commissioning dikapitalisasi ke CAPEX; uap dibeli dari kawasan JIIPE Gresik "
         "(opsi boiler CNG); harga bahan baku + utilitas dari lampiran pengguna (air laut, uap, CNG, listrik, air make-up, "
         "packing bag) dengan PLN/LNG/karung sebagai pembanding — v1.7.1", "selesai"),
    (15, "BOM: CAPEX fisik (termasuk isi awal membran) dipisah dari biaya pra-operasi → total investasi; kartu Validasi "
         "BOM terhadap equipment (fluks membran vs pedoman FilmTec, porsi CAPEX vs SWCC 2023, energi spesifik MVC & "
         "kristalisator) — v1.7.2", "selesai"),
    (16, "Biaya pra-operasi dirinci per fase: flushing & uji tekan, commissioning & uji kinerja (listrik, uap, air laut, "
         "air make-up, bahan kimia), persiapan membran (CIP awal, elemen cadangan, cartridge), suku cadang & supervisi "
         "vendor, tim operasi & pelatihan, sertifikasi & izin; durasi & persentase dapat diubah — v1.7.3", "selesai"),
    (17, "Modul studi kelayakan 9 langkah: unggah kertas kerja Excel FS di aplikasi; produk & harga; skenario bernama "
         "sebelum simulasi; CAPEX/OPEX Versi 1 (Excel) & Versi 2 (BOM + pos non-BOM Excel); modal kerja & pendanaan; "
         "NPV/IRR/payback tervalidasi terhadap Excel; pivot sensitivitas dua arah; perbandingan skenario; laporan FS "
         "(PDF/Markdown); halaman asumsi — v1.8.0", "selesai"),
    (18, "Revisi FS: asuransi V2 dihitung sekali (% × EPC); jabatan aktif/non aktif untuk jumlah pegawai (Excel: 180); "
         "biaya operator dihapus dari OPEX BOM (biaya pegawai dari struktur organisasi); IDC asumsi 0 — v1.8.1", "selesai"),
    (19, "Produk lengkap seperti sheet PRODUK (kapasitas & cek, harga referensi vs dipakai, spesifikasi per produk, "
         "pendapatan per tahun, referensi spesifikasi per kelompok sumber, spesifikasi air & mineral); CAPEX & OPEX "
         "disusun INPUT → HASIL (prediksi EPC, lahan/PPN, commissioning, komponen handling & kemasan, Lampiran V2 "
         "dengan kolom Dipakai) — v1.8.2", "selesai"),
    (20, "Produk bergaya katalog (kelompok A–D: existing, trending, mineral & air laut, custom; harga lokal/impor/dipakai "
         "dengan basis harga; matriks spesifikasi standar/trending/offtaker; form produk custom; output harga basis ke "
         "sensitivitas). CAPEX Versi 2 merinci tabel referensi Excel (kode, biaya referensi, ikut skala, biaya "
         "disesuaikan); Mechanical/Instrument/Electrical/Piping dari BOM dengan detail teknologi, jumlah, harga & sumber; "
         "engineering MIEP = rasio Excel × CAPEX BOM; pra proyek BOM dijabarkan; working capital rumus Excel "
         "(1. ASUMSI B33) — v1.8.3", "selesai"),
    (21, "Mesin studi kelayakan lama (replika rumus Excel, pembaca Excel, halaman produk/CAPEX/OPEX/pendanaan/FS/laporan/"
         "asumsi) dilepas; simulasi, flowchart, BOM, dan laporan simulasi tetap — v1.9.0", "selesai"),
    (22, "Studi kelayakan baru: mesin FS & BOM kertas kerja Desember 26 (tervalidasi sama dengan Excel, rel 1e-9, "
         "termasuk 8 skenario what-if BOM); langkah 1–9 mengikuti mock-up (Pasar, Produk, CAPEX/OPEX/Pendanaan "
         "Versi 1 Referensi & Versi 2 WaterTAP BOM, FS & sensitivitas, Laporan, Asumsi & audit); alur 1 LSRRO & "
         "alur 2 OARO; isian bawaan = nilai Excel, tombol reset — v2.0.0", "selesai"),
    (23, "Isi mock-up dengan mesin Desember 26: Produk bergaya katalog (sumber Excel, kapasitas, ringkasan, form produk "
         "custom, spesifikasi, output ke sensitivitas); CAPEX dengan tabel pra-proyek/start-up (konsultan, bahan "
         "start-up, tim OCC) yang masuk ke CAPEX; struktur biaya operasi (rekap komponen total OPEX); depresiasi & "
         "amortisasi di Pendanaan; Laporan FS A4 24 halaman (pratinjau + PDF); tampilan Simulasi langkah 3 mengikuti "
         "mock-up (hero, skenario FS, tab bernomor) dengan mesin simulasi tetap — v2.1.0", "selesai"),
    (24, "Tampilan langkah 1–9 dikoreksi persis mengikuti mock-up: CAPEX & OPEX (alur bernomor, donut, kolom Custom, R&M "
         "tiga pilihan, pola membran, uji tarif, tenaga kerja); Pendanaan (alur 13 langkah dari CAPEX/OPEX, penyusutan & "
         "pajak, pinjaman, WACC tulis/rumus, sumber dana, saldo KI & bunga, tabel EBITDA→arus kas 25 tahun, DSCR, modal "
         "kerja); FS & Sensitivitas (vonis Versi 1/2, indikator berpil, tornado, titik impas harga/CAPEX/utilisasi, grid "
         "dua arah klik-sel dengan parameter utama investasi, sensitivitas WACC); Asumsi (isian bersumber Excel/Default/"
         "Manual, audit 31 butir); Laporan Teknis 8 halaman + ekspor Word; perbaikan tombol hero yang tak terbaca — "
         "v2.2.0", "selesai"),
    (25, "Kartu sumber simulasi CAPEX Versi 2 menampilkan tahap yang masuk BOM (UF ikut bila memakai hasil langkah 3; "
         "pilihan alur terkunci saat sumber langkah 3); petunjuk edit tabel tim OCC & tenaga kerja, tipe kolom stabil — "
         "v2.2.1", "selesai"),
    (26, "Laboratorium Virtual SaltSim 3D di tab Flowchart (langkah 3): pabrik 3D interaktif mengikuti susunan tahap "
         "(urutan, tahap dilewati, jumlah train paralel hasil run terakhir), klik tahap untuk penjelasan; hanya diagram "
         "alir tanpa angka desain — v2.3.0", "selesai"),
    (27, "Lab 3D: nomor tahap = posisi di tab Susunan (tahap dilewati tetap terhitung); koagulasi, clarifier, dan "
         "antiscalant + cartridge digambar sebagai satu sistem bersama plant seperti BOM; teks info khusus untuk ED, MD, "
         "tambak surya, SWRO tanpa ERD/PAT, dan kristalisasi sederhana — v2.3.1", "selesai"),
    (28, "Lab 3D zona logistik (tombol Logistik): konveyor → lab QC → pengantongan karung \"Garam Olahan 50 Kg\" berlogo "
         "SaltSim → gudang → truk bak & dump truck ke pelanggan, jembatan timbang & pos jaga, stuffing kontainer → trailer "
         "flatbed → dermaga dengan gantry crane & kapal; tambak 3D dengan pekerja penyerok; pipa air tawar ke kawasan "
         "sebelah; pekerja di tiap aktivitas; jumlah kontainer 20 t / 40 t per hari dari produksi run ÷ hari operasi FS — "
         "v2.4.0", "selesai"),
    (29, "Lab 3D tombol Layar penuh (atau tekan F; keluar dengan tombol yang sama, F, atau Esc): Fullscreen API, dengan "
         "cadangan membentangkan lab menutupi jendela bila browser menolak (mis. Safari iPhone); kanvas ikut menyesuaikan "
         "ukuran saat bilah tombol berganti lipatan — v2.4.1", "selesai"),
    (30, "Lab 3D kapal bergantian tiap 1.500 t: dua trailer membawa kontainer 20 t dan 40 t bergantian (50 kontainer per "
         "kapal), crane berjalan di rel dermaga, muatan awal masuk palka lalu dek; kapal penuh berangkat dan kapal "
         "berikutnya datang, berputar, lalu sandar; muatan kapal tampil di label dan panel Dermaga; tombol Aliran ikut "
         "mempercepat kendaraan; label muatan di truk, trailer, dan kapal (stuffing karung, disegel, menunggu kapal, "
         "lashing & dokumen) dengan jeda muat sebelum berangkat — v2.4.2", "selesai"),
]
