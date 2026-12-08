"""BOM — estimasi CAPEX & OPEX bersumber untuk langkah 2 · Teknologi & Kapasitas.

Kuantitas diambil dari hasil simulasi rantai (basis 1 train): luas membran, daya, panas, debit tiap
tahap, dosis kimia model WaterTAP, dan biaya kapital tiap equipment. Kuantitas lalu diskalakan ke
kapasitas 100–500 ribu t NaCl/tahun:

* faktor plant  F_K = (K / jam operasi) / produksi NaCl 1 train;  jumlah train  N_K = ceil(F_K)
* kebutuhan variabel (kimia, listrik, panas, kantong, angkutan) ∝ K
* elemen membran = ceil(luas × F_K / luas elemen) → isi awal (first fill) masuk CAPEX fisik (aset, seperti WaterTAP);
  penggantiannya → OPEX tetap. Pressure vessel = ceil(elemen / elemen per vessel) → CAPEX
* biaya pra-operasi dirinci per fase (flushing, commissioning & uji kinerja, persiapan membran, suku cadang &
  supervisi vendor, tim operasi & pelatihan, sertifikasi & izin) dan dipisah dari CAPEX fisik;
  total investasi = CAPEX fisik + pra-operasi. Stok awal bahan kimia = modal kerja (tidak termasuk)
* bahan baku & utilitas (air laut, uap beli kawasan JIIPE Gresik, listrik, CNG, air make-up, packing bag) memakai harga
  lampiran pengguna; tarif PLN, LNG ESDM, dan karung Indotrading tetap tercantum sebagai pembanding/opsi
* equipment per train (pompa, ERD, evaporator, kompresor, kristalisator, unit pretreatment) × N_K
  (train berukuran penuh dipasang paralel → harga per kapasitas berbeda karena pembulatan train)
* fasilitas bersama plant (intake, outfall, tangki, gudang) memakai korelasi berpangkat < 1
  (skala ekonomi).

Setiap harga satuan membawa jenis sumber (vendor, tarif resmi, indeks pasar, korelasi literatur
WaterTAP, atau ASUMSI) dan tautannya. Semua harga dapat ditimpa (penawaran vendor) lewat `timpa`.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from core import rantai as rn

KAPASITAS = (100_000, 200_000, 300_000, 400_000, 500_000)
TGL_TELUSUR = "07-12-2026"

# jenis sumber -> (label, status badge)
JENIS = {
    "vendor": ("Daftar harga vendor", "ok"),
    "resmi": ("Tarif / data resmi", "ok"),
    "indeks": ("Indeks harga pasar", "sim"),
    "korelasi": ("Korelasi biaya (literatur, WaterTAP)", "netral"),
    "pengguna": ("Data proyek (lampiran pengguna)", "sim"),
    "asumsi": ("Estimasi / ASUMSI", "warn"),
}

DOK = "https://watertap.readthedocs.io/en/latest/technical_reference/costing/"
DOK_ZO = "https://watertap.readthedocs.io/en/latest/technical_reference/unit_models/zero_order_unit_models/"
GH = "https://github.com/watertap-org/watertap/blob/main/watertap/"
YAML_SW = GH + "flowsheets/seawater_RO_desalination/seawater_RO_desalination_global_costing.yaml"
MANUAL_RO = ("https://www.dupont.com/content/dam/dupont/amer/us/en/water-solutions/public/documents/en/"
             "RO-NF-FilmTec-Manual-45-D01504-en.pdf")


@dataclass(frozen=True)
class Harga:
    kode: str
    item: str
    kategori: str
    nilai: float | None          # None = rumus/korelasi (lihat catatan)
    mata_uang: str               # IDR | USD | CNY | "-" (indeks)
    satuan: str                  # per apa (kg, t, elemen, kWh, ...)
    jenis: str                   # kunci JENIS
    sumber: str
    url: str = ""
    tanggal: str = ""
    catatan: str = ""
    impor: bool = False          # dikalikan faktor impor (kirim, asuransi, bea, distributor)

    @property
    def label_satuan(self) -> str:
        mu = {"IDR": "Rp", "USD": "USD", "CNY": "CNY"}.get(self.mata_uang, "")
        return f"{mu}/{self.satuan}" if mu else self.satuan


_URL_SW = "https://www.xylem.com/en-us/catalog/parts--consumables/ecommerce/membranes/seawater-membranes/8-seawater-membranes/"
_URL_NF = "https://prod.xylem.com/en-us/catalog/parts--consumables/ecommerce/membranes/nanofiltration-membranes/8-nf-membranes/"
_URL_PV = "https://www.xylem.com/en-us/catalog/parts--consumables/ecommerce/pressure-vessels/seawater-vessels/8-seawater-vessels/"

HARGA: list[Harga] = [
    # ---------------------------------------------------------------- indeks, tarif & kurs
    Harga("kurs", "Kurs JISDOR USD → Rupiah", "Indeks & kurs", 18_392, "IDR", "USD", "resmi",
          "Bank Indonesia — JISDOR 30-11-2026", "https://www.bi.go.id/id/statistik/informasi-kurs/jisdor/Default.aspx",
          "30-11-2026", "Nilai default BOM; tab Ekonomi memakai kurs ASUMSI tersendiri."),
    Harga("kurs_cny", "Kurs CNY → USD", "Indeks & kurs", 0.14, "USD", "CNY", "asumsi",
          "Pendekatan ±7,1 CNY/USD (cek kurs transaksi BI)", "https://www.bi.go.id/id/statistik/informasi-kurs/transaksi-bi/Default.aspx",
          TGL_TELUSUR, "Hanya untuk harga indeks Tiongkok (SMBS, asam sitrat, PAM)."),
    # ---------------------------------------------------------------- bahan baku & utilitas (lampiran pengguna)
    Harga("air_laut", "Air laut (bahan baku)", "Bahan baku & utilitas", 500, "IDR", "m³", "pengguna",
          "Lampiran pengguna — Harga Bahan Baku + Utilitas: Rp 0,0005 juta/m³", "", TGL_TELUSUR,
          "Dikenakan pada seluruh air laut masuk. Bila air laut dipasok kawasan, baris CAPEX intake dapat dinolkan."),
    Harga("uap", "Uap (steam) — beli dari kawasan JIIPE Gresik", "Bahan baku & utilitas", 5_000, "IDR", "t", "pengguna",
          "Lampiran pengguna — vapour/steam Rp 0,0050 juta/t; pemasok utilitas kawasan PT BKMS (JIIPE)",
          "https://esdm.go.id/id/media-center/arsip-berita/sahkan-ruptl-pt-bkms-kementerian-esdm-dukung-keandalan-listrik-kek-gresik",
          TGL_TELUSUR, "Harga uap JIIPE tidak dipublikasikan — konfirmasi ke pemasaran BKMS. Kebutuhan t uap = panas ÷ "
          "entalpi kondensasi (parameter). Pembanding biaya uap dari boiler CNG ditampilkan di tab."),
    Harga("cng", "CNG (bahan bakar boiler, opsi produksi uap sendiri)", "Bahan baku & utilitas", 165_000, "IDR", "MMBTU",
          "pengguna", "Lampiran pengguna — CNG Rp 0,1650 juta/MMBTU", "", TGL_TELUSUR,
          "Dipakai bila sumber uap = boiler CNG. Harga panas = CNG ÷ 293,07 kWh/MMBTU ÷ η boiler."),
    Harga("listrik", "Listrik kawasan JIIPE Gresik (pasokan PT BKMS)", "Bahan baku & utilitas", 1_500, "IDR", "kWh", "pengguna",
          "Lampiran pengguna — listrik Rp 0,0015 juta/kWh",
          "https://esdm.go.id/id/media-center/arsip-berita/sahkan-ruptl-pt-bkms-kementerian-esdm-dukung-keandalan-listrik-kek-gresik",
          TGL_TELUSUR, "Tautan: pengesahan RUPTL PT BKMS (pemegang wilayah usaha listrik KEK Gresik/JIIPE)."),
    Harga("air_makeup", "Air make-up (air tawar proses, CIP & domestik)", "Bahan baku & utilitas", 100, "IDR", "m³", "pengguna",
          "Lampiran pengguna — make-up water Rp 0,0001 juta/m³", "", TGL_TELUSUR,
          "Kebutuhan: larutan & bilasan CIP, domestik 0,1 m³/orang·hari, make-up boiler 10 % uap (opsi boiler)."),
    Harga("packing", "Packing bag (per ton garam)", "Bahan baku & utilitas", 3_800, "IDR", "t", "pengguna",
          "Lampiran pengguna — packing bag Rp 0,0038 juta/t", "", TGL_TELUSUR,
          "Pembanding: karung PP 50 kg Rp 1.900/lembar × 20 = Rp 38.000/t (Indotrading)."),
    # ---------------------------------------------------------------- pembanding / opsi utilitas
    Harga("listrik_i4", "Pembanding: tarif listrik PLN I-4/TT (≥ 30.000 kVA)", "Utilitas (pembanding)", 996.74, "IDR", "kWh", "resmi",
          "Tarif tenaga listrik triwulan IV-2026 (Okt–Des, tidak berubah) — dikutip Metro TV",
          "https://www.metrotvnews.com/read/k8oCOmnB-ini-tarif-listrik-pln-per-kwh-periode-23-30-november-2026",
          "Okt–Des 2026", "Dipakai bila pasokan listrik = PLN dan beban plant ≥ 30 MVA (daya ÷ 0,85)."),
    Harga("listrik_i3", "Pembanding: tarif listrik PLN I-3/TM (> 200 kVA)", "Utilitas (pembanding)", 1_114.74, "IDR", "kWh", "resmi",
          "Tarif tenaga listrik triwulan IV-2026 — dikutip Okezone",
          "https://economy.okezone.com/read/2026/11/03/320/3251766/tarif-listrik-pln-terbaru-di-november-2026?page=all",
          "Okt–Des 2026", "Dipakai bila pasokan listrik = PLN dan beban plant < 30 MVA."),
    Harga("gas", "Pembanding: gas bumi/LNG industri non-HGBT", "Utilitas (pembanding)", 13.0, "USD", "MMBTU", "resmi",
          "Kebijakan ESDM harga LNG industri non-HGBT US$13/MMBTU (1-7-2026 s.d. 31-12-2026) — dikutip Katadata",
          "https://katadata.co.id/berita/energi/6a4343dc03f06/pgn-siap-jual-lng-untuk-industri-sesuai-harga-baru-us-13-per-mmbtu",
          "Jul–Des 2026", "Pembanding harga CNG lampiran (US$13 × kurs JISDOR ≈ Rp 239.000/MMBTU)."),
    Harga("umk", "Upah minimum kabupaten (UMK) Sumenep 2026", "Tenaga kerja", 2_553_688, "IDR", "orang·bulan", "resmi",
          "Kepgub Jatim No. 100.3.3.1/937/013/2025 — dikutip Jawa Pos",
          "https://www.jawapos.com/surabaya-raya/016996043/resmi-ini-daftar-umk-38-kabupatenkota-di-jawa-timur-2026-surabaya-nyaris-rp-53-juta",
          "2026", "Lokasi contoh: sentra garam Madura. Ganti dengan UMK lokasi proyek."),
    Harga("cepci18", "CEPCI 2018 (mata uang dasar WaterTAP)", "Indeks & kurs", 603.1, "-", "indeks", "resmi",
          "Chemical Engineering Plant Cost Index (dipakai WaterTAP)", DOK + "watertap_costing.html", "2018"),
    Harga("cepci25", "CEPCI 2025 (eskalasi harga korelasi)", "Indeks & kurs", 812.0, "-", "indeks", "asumsi",
          "Rata-rata 2024 ≈ 800 naik ±1,6 % (Chemical Engineering, rata-rata tahunan 2025)",
          "https://www.chemengonline.com/inflationary-pressures-push-2025-cepci-annual-average-higher-than-2024/",
          "2025", "Rata-rata resmi 2023 = 797,9. Ganti dengan nilai terbit bila tersedia."),
    # ---------------------------------------------------------------- bahan kimia
    Harga("naocl", "Natrium hipoklorit (NaOCl) 12 %", "Bahan kimia", 4_500, "IDR", "kg", "vendor",
          "Indotrading — listing NaOCl 12 % penjual Bandung (belum PPN)", "https://en.indotrading.com/bandung/jual-sodium-hypochlorite",
          TGL_TELUSUR, "Pembanding: Intratec Asia Tenggara USD 271/t (Apr 2026) ≈ Rp 5.000/kg."),
    Harga("smbs", "Natrium metabisulfit (SMBS) 96,5 %", "Bahan kimia", 3_983, "CNY", "t", "indeks",
          "Guidechem — harga domestik Tiongkok (15-07-2026)", "https://www.guidechem.com/price/en/7681-57-4.html",
          "15-07-2026", "SunSirs Sep 2026: 3.970 CNY/t (konsisten).", impor=True),
    Harga("dbnpa", "Biosida DBNPA 20 %", "Bahan kimia", 4_900, "USD", "t", "indeks",
          "ECHEMI — penawaran FOB US$4.800–5.000/t", "https://www.echemi.com/produce/pr2602061001-2-2-dibromo-2-cyanoacetamide-dbnpa-cas-10222-01-2.html",
          TGL_TELUSUR, "Dipakai sebagai dosis kejut (intermiten).", impor=True),
    Harga("antiskalan", "Antiscalant RO (fosfonat)", "Bahan kimia", 3.49, "USD", "kg", "korelasi",
          "WaterTAP seawater_RO_desalination_global_costing.yaml (anti-scalant, USD₂₀₂₀)", YAML_SW, "2020",
          "Harga yang juga dipakai simulasi. Pembanding bahan baku fosfonat Q2-2026: Tiongkok USD 2,46/kg; AS USD 3,52/kg "
          "(Expert Market Research)."),
    Harga("tawas", "Koagulan tawas / aluminium sulfat (sesuai model WaterTAP: alum)", "Bahan kimia", 6_660, "IDR", "kg", "vendor",
          "Indotrading — aluminium sulfat Rp 333.000 per zak 50 kg", "https://en.indotrading.com/jual-aluminium-sulphate",
          TGL_TELUSUR, "Pembanding WaterTAP/CatCost: alum 0,67 USD₂₀₂₃/kg."),
    Harga("pam", "Polimer flokulan PAM (poliakrilamida)", "Bahan kimia", 6_800, "CNY", "t", "indeks",
          "SunSirs — proyeksi 2026 Tiongkok Timur 5.800–7.800 CNY/t (nilai tengah)",
          "https://www.sunsirs.com/uk/detail_news-29506.html", "2026", "Pembanding WaterTAP: polymer 0,79 USD₂₀₁₇/kg.", impor=True),
    Harga("hcl", "Asam klorida (HCl) 32 %", "Bahan kimia", 1_600, "IDR", "kg", "vendor",
          "Indotrading — listing HCl 32 % penjual Sidoarjo (belum PPN)", "https://en.indotrading.com/jual-hydrochloric-acid",
          TGL_TELUSUR, "Listing lain Rp 1.221/kg termasuk PPN (min. 1.000 kg)."),
    Harga("naoh", "Soda kaustik (NaOH) 100 %", "Bahan kimia", 445, "USD", "t", "indeks",
          "Argus Chlor-Alkali — impor CFR Asia Tenggara, minggu 21/2026 (US$430–460/dmt)",
          "https://view.argusmedia.com/rs/584-BUW-606/images/CHE-Sample-report-Chlor-Alkali-20260522.pdf", "22-05-2026",
          "Pembanding Intratec Asia Tenggara Apr 2026: USD 376/t.", impor=True),
    Harga("sitrat", "Asam sitrat anhidrat (CIP membran)", "Bahan kimia", 6_200, "CNY", "t", "indeks",
          "Guidechem — harga domestik Tiongkok (06-08-2026)", "https://www.guidechem.com/price/en/77-92-9.html",
          "06-08-2026", "", impor=True),
    Harga("defoamer", "Defoamer / antifoam silikon (evaporator & kristalisator)", "Bahan kimia", 2.88, "USD", "kg", "indeks",
          "Expert Market Research — defoamer Tiongkok Q1-2026", "https://www.expertmarketresearch.com/price-forecast/defoamer-surfactant-price-trends",
          "Q1-2026", "AS USD 4,00/kg; India USD 3,74/kg.", impor=True),
    # ---------------------------------------------------------------- membran & consumable
    Harga("el_swro", "Elemen SWRO 8\"×40\" DuPont FilmTec SW30HRLE-440i (41 m²)", "Membran & consumable", 1_049, "USD", "elemen",
          "vendor", "Xylem/Evoqua e-catalog (list price)", _URL_SW, "29-11-2026", "Harga daftar ≤ 12 elemen; proyek via penawaran.",
          impor=True),
    Harga("el_nf", "Elemen NF 8\"×40\" DuPont FilmTec NF270-400/34i (37 m²)", "Membran & consumable", 1_047, "USD", "elemen",
          "vendor", "Xylem/Evoqua e-catalog (list price)", _URL_NF, "29-11-2026", "", impor=True),
    Harga("el_uhp", "Elemen RO tekanan ultra-tinggi 8\" (≤ 120 bar, kelas DuPont XUS180808)", "Membran & consumable", 2_622.5,
          "USD", "elemen", "asumsi", "Harga SWRO × 75/30 (rasio WaterTAP high_pressure_membrane_cost ÷ membrane_cost)",
          DOK + "reverse_osmosis.html", TGL_TELUSUR, "Harga pabrikan tidak dipublikasikan — minta penawaran.", impor=True),
    Harga("el_lsr", "Elemen RO rejeksi rendah 8\" (LSRRO tahap ≥ 2)", "Membran & consumable", 1_748.3, "USD", "elemen", "asumsi",
          "Harga SWRO × 50/30 (rasio biaya membran flowsheet LSRRO WaterTAP)", DOK + "reverse_osmosis.html", TGL_TELUSUR,
          "Produk khusus — minta penawaran pabrikan.", impor=True),
    Harga("pv", "Pressure vessel FRP 8\" Codeline 1000 psi (end entry)", "Membran & consumable", 2_730, "USD", "vessel", "vendor",
          "Xylem/Evoqua e-catalog (list price)", _URL_PV, "29-11-2026", "", impor=True),
    Harga("pv_uhp", "Pressure vessel FRP 8\" kelas 1800 psi (LSRRO > 82,7 bar)", "Membran & consumable", 4_095, "USD", "vessel",
          "asumsi", "Harga Codeline 1000 psi × 1,5", _URL_PV, TGL_TELUSUR, "Minta penawaran vessel UHP.", impor=True),
    Harga("uf_modul", "Modul UF hollow fiber PVDF 8\" (kelas 77 m²)", "Membran & consumable", 1_495, "USD", "modul", "vendor",
          "Made-in-China — Wuhan Tanal, modul setara IP-77, FOB US$805–1.495 (nilai atas)",
          "https://tanalwater.en.made-in-china.com/product/RFMtsWhUhrAl/China-Hollow-Fiber-UF-Membrane-Module-for-Ultrafiltration-Membrane-IP-77XP-Equivalent.html",
          TGL_TELUSUR, "Luas per modul 77 m² (ASUMSI kelas); fluks desain UF air laut 60 LMH (ASUMSI).", impor=True),
    Harga("cartridge", "Cartridge filter 5 µm 40\" melt-blown (Fulflo MBN5M40)", "Membran & consumable", 58.83, "USD", "pcs",
          "vendor", "Zoro — US$352,99 per pak 6 (US$58,83/pcs), aplikasi pra-filtrasi RO",
          "https://zoro.com/fulflo-melt-blown-filter-cartridge-20-gpm-5-micron-2-716-od-40-in-h-6-pk-mbn5m40/i/G0091047",
          TGL_TELUSUR, "Rating 20 gpm; desain 2,7 m³/jam per cartridge (60 % rating).", impor=True),
    Harga("karung", "Pembanding: karung PP woven 50 kg (56 × 90 cm)", "Logistik", 1_900, "IDR", "lembar", "vendor",
          "Indotrading — CV Berkat Cahaya Plastindo, Sidoarjo (belum PPN)", "https://en.indotrading.com/jual-karung-plastik",
          TGL_TELUSUR, "20 karung per ton garam — pembanding harga packing bag lampiran."),
    # ---------------------------------------------------------------- logistik & bangunan
    Harga("angkut", "Angkutan truk garam ke pelanggan", "Logistik", 1_000, "IDR", "t·km", "asumsi",
          "Estimasi di antara Rp 465/t·km (rute tol Gedebage–Patimban, Jurnal Teknik Industri UIN Suska) dan sewa truk engkel "
          "Rp 3.000–5.000/km (Deliveree 2026)", "https://ejournal.uin-suska.ac.id/index.php/jti/article/download/21466/8884",
          TGL_TELUSUR, "Jarak ke pelanggan diatur di parameter."),
    Harga("gudang", "Bangunan gudang garam (rangka baja, lantai beton)", "Bangunan", 3_500_000, "IDR", "m²", "asumsi",
          "Estimasi — ganti dengan Harga Satuan Bangunan Gedung Negara (HSBGN) provinsi atau penawaran kontraktor", "",
          TGL_TELUSUR, "Luas = stok × hari simpan ÷ (1,2 t/m³ × tumpukan 4 m) × 1,3 lorong."),
    Harga("bagging", "Lini pengantongan otomatis 40 t/jam (timbang, jahit, konveyor)", "Equipment", 250_000, "USD", "lini",
          "asumsi", "Estimasi — harga mesin pengantongan tidak dipublikasikan, minta penawaran", "", TGL_TELUSUR, "", impor=True),
    Harga("supervisi", "Supervisi teknisi vendor saat commissioning", "Jasa pra-operasi", 1_200, "USD", "orang·hari", "asumsi",
          "Estimasi tarif field service engineer (termasuk perjalanan & akomodasi dirata-rata) — ganti dengan penawaran vendor",
          "", TGL_TELUSUR, "Jumlah = paket teknologi × teknisi × (hari commissioning + uji kinerja)."),
    Harga("pelatihan", "Pelatihan & sertifikasi operator", "Jasa pra-operasi", 15_000_000, "IDR", "orang", "asumsi",
          "Estimasi — pelatihan vendor (membran, evaporator, kristalisator) & sertifikasi K3 operator", "", TGL_TELUSUR, ""),
    Harga("izin", "Uji laboratorium produk, sertifikasi SNI garam & izin operasi", "Jasa pra-operasi", 500_000_000, "IDR",
          "paket", "asumsi", "Estimasi — ganti dengan penawaran laboratorium terakreditasi & LSPro", "", TGL_TELUSUR, ""),
    # ---------------------------------------------------------------- korelasi biaya (WaterTAP)
    Harga("wt_intake", "Intake air laut onshore", "Korelasi equipment", None, "USD", "unit", "korelasi",
          "Voutchkov (2018) via WaterTAP sw_onshore_intake: 3.624 USD₂₀₁₈ × Q[m³/jam]^0,8888 (≤ 400.000 m³/hari)",
          GH + "data/techno_economic/sw_onshore_intake.yaml", "2018"),
    Harga("wt_outfall", "Outfall / pembuangan brine & limbah", "Korelasi equipment", None, "USD", "unit", "korelasi",
          "Lenntech via WaterTAP surface_discharge: 647,78 USD₂₀₂₀ × Q[m³/hari]^0,8759 (≤ 200.000 m³/hari)",
          GH + "data/techno_economic/surface_discharge.yaml", "2020"),
    Harga("wt_tangki", "Tangki air produk (cone roof)", "Korelasi equipment", None, "USD", "unit", "korelasi",
          "Process Equipment Cost Estimation (2002) via WaterTAP storage_tank: 3.440 USD₁₉₉₈ × V[m³]^0,7209 (191–37.854 m³)",
          GH + "data/techno_economic/storage_tank.yaml", "1998"),
    Harga("wt_pompa", "Pompa (tekanan tinggi & rendah)", "Korelasi equipment", None, "USD", "unit", "korelasi",
          "WaterTAP pump costing: 1,908 USD₂₀₁₈/W (Bartholomew dkk. 2018)", DOK + "pump.html", "2018"),
    Harga("wt_px", "Pressure exchanger / ERD", "Korelasi equipment", None, "USD", "unit", "korelasi",
          "WaterTAP: 535 USD₂₀₁₈ per m³/jam aliran", DOK + "pressure_exchanger.html", "2018"),
    Harga("wt_evap", "Evaporator, HX, kompresor & mixer MVC", "Korelasi equipment", None, "USD", "unit", "korelasi",
          "WaterTAP: evaporator 1.000 USD₂₀₂₀/m², HX 300 USD₂₀₂₀/m², kompresor El-Sayed 2001, mixer 361 USD/(L/s)",
          DOK + "evaporator.html", "2020"),
    Harga("wt_kristal", "Kristalisator forced-circulation", "Korelasi equipment", None, "USD", "unit", "korelasi",
          "Woods (2007) via WaterTAP: FOB 675.000 USD₂₀₀₇ × (ṁ/1 kg/s)^0,53 × IEC 1,43", DOK + "crystallizer.html", "2007"),
    Harga("wt_zo", "Unit pretreatment zero-order (koag-flok, clarifier, UF, dosing, cartridge)", "Korelasi equipment", None,
          "USD", "unit", "korelasi", "WaterTAP ZeroOrderCosting (database WT3, kurva a·(Q/Q_ref)^b)", DOK_ZO, "2007–2020"),
    Harga("wt_paket", "Paket equipment model WaterTAP (tanpa rincian unit)", "Korelasi equipment", None, "USD", "unit", "korelasi",
          "Total capital cost flowsheet WaterTAP", DOK + "watertap_costing.html", "2018"),
    Harga("faktor_tic", "Faktor biaya terpasang (TIC)", "Indeks & kurs", 2.0, "-", "×", "korelasi",
          "WaterTAP Costing Package: TIC = 2", DOK + "watertap_costing.html", "2018",
          "Harga peralatan × TIC = biaya terpasang (pipa, listrik, instrumen, sipil, pemasangan)."),
]
HARGA_KODE = {h.kode: h for h in HARGA}


@dataclass(frozen=True)
class ParameterBOM:
    faktor_impor: float = 1.25        # CIF + asuransi + bea masuk + margin distributor (ASUMSI)
    sumber_uap: str = "jiipe"         # jiipe (beli uap kawasan) | boiler (boiler CNG sendiri)
    sumber_listrik: str = "kawasan"   # kawasan (harga lampiran) | pln (golongan I-3/I-4 otomatis)
    entalpi_uap: float = 2_100.0      # kJ/kg panas kondensasi uap jenuh ±4 bar yang dipakai pemanas
    efisiensi_boiler: float = 0.85
    pengali_gaji: float = 1.6         # gaji operator terampil ÷ UMK (ASUMSI)
    bulan_gaji: float = 14.0          # 12 bulan + THR + bonus
    beban_jaminan: float = 0.11       # BPJS ketenagakerjaan & kesehatan porsi pemberi kerja
    staf_harian: int = 12             # lab, pemeliharaan, gudang, administrasi
    jarak_km: float = 150.0
    hari_simpan: float = 30.0
    pemeliharaan: float = 0.02        # × CAPEX equipment per tahun
    asuransi: float = 0.005           # × CAPEX total per tahun
    lab_lain: float = 0.001           # × CAPEX total per tahun
    overhead: float = 0.10            # × (tenaga kerja + pemeliharaan)
    siklus_cip_thn: float = 4.0
    ganti_cartridge_thn: float = 4.0
    umur_uf_thn: float = 7.0
    # pra-operasi (start-up & commissioning) — ASUMSI kelas studi, ganti dengan jadwal kontraktor EPC
    hari_flushing: float = 7.0        # pre-commissioning: flushing & uji tekan pipa/tangki
    hari_komisi: float = 45.0         # commissioning bertahap per seksi (pretreatment → membran → termal → kristal)
    beban_komisi: float = 0.5         # beban rata-rata selama commissioning
    hari_uji: float = 14.0            # uji kinerja (performance/guarantee test) pada beban penuh
    bulan_pra: float = 3.0            # tim operasi direkrut sebelum COD
    suku_cadang_komisi: float = 0.01  # × CAPEX equipment & fasilitas
    cadangan_membran: float = 0.02    # elemen cadangan start-up × isi awal membran
    orang_vendor: float = 2.0         # teknisi vendor per paket teknologi


# Dosis kimia ASUMSI (mg/L sebagai produk komersial kecuali disebut lain) dan rujukannya
RUJUKAN_DOSIS = ("DuPont FilmTec RO/NF Technical Manual (45-D01504-en): klorinasi intake, deklorinasi SMBS, biosida, "
                 "antiscalant, dan CIP", MANUAL_RO)
DOSIS = {
    "naocl": 12.0,        # 1,5 mg/L NaOCl aktif ÷ 12 % ≈ 12 mg/L produk, pada air laut masuk
    "smbs": 3.0,          # deklorinasi sebelum membran pertama
    "dbnpa": 20.0,        # dosis kejut 1 jam, 2×/minggu
    "dbnpa_duty": 2 / 168,
    "antiskalan_membran": 3.0,
    "antiskalan_termal": 5.0,
    "defoamer": 2.0,
    "hcl_termal": 60.0,   # HCl 32 % untuk pengendalian pH/dekarbonasi umpan evaporator
    "naoh_termal": 10.0,  # NaOH 100 % rata-rata untuk pembersihan evaporator
    "cip_L_elemen": 40.0, "cip_sitrat": 0.02, "cip_naoh": 0.001, "cip_hcl": 0.002,
}
FLUKS_UF_LMH = 60.0
A_UF = 77.0
Q_CARTRIDGE = 2.7
AIR_DOMESTIK = 0.1            # m³/orang·hari
BILAS_CIP = 3.0               # volume air CIP = larutan + 2 bilasan
MAKEUP_BOILER = 0.10          # make-up boiler (blowdown + kondensat hilang) × uap
KAT_ISI_AWAL = "Isi awal membran & consumable (first fill)"
KAT_KOMISI = "Biaya pra-operasi (start-up & commissioning)"
KODE_TURUNAN = "turunan"      # baris yang harganya diturunkan dari tabel BOM lain (kimia, isi awal membran)
BEBAN_FLUSHING = 0.30         # debit flushing ÷ debit desain
DAYA_FLUSHING = 0.10          # daya pompa intake & transfer saat flushing ÷ daya terpasang
FASE_PRA = ("1. Pre-commissioning (flushing & uji tekan)", "2. Commissioning & uji kinerja",
            "3. Persiapan membran & consumable", "4. Suku cadang & supervisi vendor", "5. Tim operasi & pelatihan",
            "6. Laboratorium, sertifikasi & perizinan")
URL_FLUKS = "https://www.lenntech.com/data-sheets/filmtec-membrane-design-guidlines-l.pdf"
URL_SWCC = "https://swcc01.atit.sa/uploads/Capital-Cost-Elements-Report2023.pdf"
URL_MVC = "https://research.unipd.it/retrieve/89f76893-253f-4893-be73-9e2e39f25dca/10.5541-ijot.673573-1122540.pdf"


# ------------------------------------------------------------------ hasil
@dataclass
class BarisCapex:
    tahap: str
    kategori: str          # Equipment proses | Membran & vessel | Fasilitas plant
    item: str
    spesifikasi: str
    jumlah: float
    satuan: str
    harga_satuan_usd: float | None
    faktor_instalasi: float
    total_rp: float
    kode: str


@dataclass
class BarisOpex:
    kelompok: str          # Commissioning | Variabel | Tetap
    sub: str
    item: str
    rp_thn: float
    dasar: str
    kode: str | None = None


@dataclass
class BarisKimia:
    zat: str
    kode: str
    fungsi: str
    titik: str
    dosis: str
    dasar: str
    t_thn: float           # produk komersial
    rp_thn: float


@dataclass
class HasilBOM:
    kapasitas_t: float
    faktor: float
    jumlah_train: int
    debit_m3_jam: float
    daya_mw: float
    golongan_listrik: str
    capex: list[BarisCapex] = field(default_factory=list)          # CAPEX fisik (termasuk isi awal membran)
    praoperasi: list[BarisCapex] = field(default_factory=list)     # biaya pra-operasi, dipisah dari CAPEX fisik
    validasi: list[dict] = field(default_factory=list)
    opex: list[BarisOpex] = field(default_factory=list)
    kimia: list[BarisKimia] = field(default_factory=list)
    membran: list[dict] = field(default_factory=list)
    utilitas: list[dict] = field(default_factory=list)   # tabel bahan baku & utilitas (format lampiran)
    capex_watertap_rp: float = 0.0
    crf: float = 0.0               # faktor pemulihan modal (suku bunga & umur dari tab Ekonomi)
    uap_t_thn: float = 0.0
    biaya_uap_cng_rp_t: float = 0.0  # pembanding: biaya produksi 1 t uap dengan boiler CNG

    @property
    def modal_rp(self) -> float:
        """Total investasi = CAPEX fisik + biaya pra-operasi."""
        return self.capex_rp + self.praoperasi_rp

    @property
    def praoperasi_rp(self) -> float:
        return sum(b.total_rp for b in self.praoperasi)

    @property
    def biaya_total_rp_t(self) -> float:
        """(modal × CRF + OPEX) ÷ produksi."""
        return (self.modal_rp * self.crf + self.opex_rp_thn) / self.kapasitas_t

    @property
    def capex_rp(self) -> float:
        return sum(b.total_rp for b in self.capex)

    def capex_kategori(self, *kategori: str) -> float:
        return sum(b.total_rp for b in self.capex if b.kategori in kategori)

    @property
    def isi_awal_rp(self) -> float:
        return self.capex_kategori(KAT_ISI_AWAL)

    def total_opex(self, kelompok: str | None = None) -> float:
        return sum(b.rp_thn for b in self.opex if (b.kelompok == kelompok if kelompok else True))

    @property
    def opex_rp_thn(self) -> float:
        return self.total_opex()

    @property
    def opex_rp_t(self) -> float:
        return self.opex_rp_thn / self.kapasitas_t

    def kode_dipakai(self) -> set[str]:
        return ({b.kode for b in self.capex + self.praoperasi} | {b.kode for b in self.opex if b.kode} | {k.kode for k in self.kimia}
                | {"kurs", "faktor_tic", "cepci18", "cepci25"})


# ------------------------------------------------------------------ harga
class Buku:
    """Harga dengan timpaan pengguna, dikonversi ke Rupiah."""

    def __init__(self, p: ParameterBOM, timpa: dict[str, float] | None = None):
        self.p = p
        self.timpa = {k: v for k, v in (timpa or {}).items() if k in HARGA_KODE and v is not None}

    def nilai(self, kode: str) -> float:
        return float(self.timpa.get(kode, HARGA_KODE[kode].nilai))

    @property
    def kurs(self) -> float:
        return self.nilai("kurs")

    @property
    def eskalasi(self) -> float:
        return self.nilai("cepci25") / self.nilai("cepci18")

    def rp(self, kode: str, per: float = 1.0) -> float:
        """Harga satuan dalam Rupiah (× faktor impor bila barang impor); `per` membagi satuan (mis. 1000 untuk Rp/kg dari /t)."""
        h = HARGA_KODE[kode]
        x = self.nilai(kode)
        if h.mata_uang == "USD":
            x *= self.kurs
        elif h.mata_uang == "CNY":
            x *= self.nilai("kurs_cny") * self.kurs
        if h.impor:
            x *= self.p.faktor_impor
        return x / per

    def usd(self, kode: str) -> float:
        h = HARGA_KODE[kode]
        x = self.nilai(kode) * (self.p.faktor_impor if h.impor else 1.0)
        return x if h.mata_uang == "USD" else x * self.nilai("kurs_cny") if h.mata_uang == "CNY" else x / self.kurs


def _ang(x: float, d: int = 0) -> str:
    return f"{x:,.{d}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _pct(x: float, d: int = 1) -> str:
    return f"{_ang(x * 100, d)} %"


CEPCI = {1998: 389.5, 2007: 525.4, 2018: 603.1, 2020: 596.2}


def _korelasi(b: Buku, a: float, eks: float, x: float, tahun: int, batas: float | None = None) -> tuple[float, int]:
    """Biaya korelasi a·x^eks (USD tahun data) → USD₂₀₂₅; bila x melebihi batas, dipecah jadi n unit identik."""
    n = max(1, math.ceil(x / batas)) if batas else 1
    return n * a * (x / n) ** eks * b.nilai("cepci25") / CEPCI[tahun], n


# ------------------------------------------------------------------ kuantitas dari simulasi
def faktor_plant(r: rn.HasilRantai, kapasitas_t: float, jam: float) -> float:
    garam_t_jam = rn.kristal_kg_jam(r) / 1000
    if garam_t_jam <= 0:
        raise ValueError("Rantai tidak menghasilkan NaCl — BOM tidak bisa dihitung.")
    return (kapasitas_t / jam) / garam_t_jam


def _aktif(r: rn.HasilRantai) -> list[rn.HasilTahap]:
    return [h for h in r.tahap if h.sukses and not rn.lewati(h.model_id)]


def _membran(r: rn.HasilRantai) -> list[dict]:
    """Daftar kelompok elemen membran per train-basis: luas, luas elemen, elemen/vessel, kode harga."""
    hasil = []
    for h in _aktif(r):
        d, k, lb = h.detail, h.faktor_skala, rn.label_tahap(h)
        if not d:
            continue
        if h.model_id == "NF_LAUT":
            hasil.append(dict(tahap=lb, nama="Elemen NF", luas=d["area"] * k, a_el=37.0, n_pv=6, el="el_nf", pv="pv",
                              frep=d.get("frep") or 0.2, tekanan=d.get("P")))
        elif h.model_id == "RO_PX":
            hasil.append(dict(tahap=lb, nama="Elemen SWRO", luas=d["area"] * k, a_el=40.9, n_pv=7, el="el_swro", pv="pv",
                              frep=d.get("frep") or 0.2, tekanan=d.get("P")))
        elif h.model_id == "LSRRO":
            for i, s in enumerate(d["stage"], start=1):
                uhp = (s.get("P") or 0) > 82.7
                hasil.append(dict(tahap=lb, nama=f"Elemen LSRRO tahap {i}", luas=s["area"] * k, a_el=37.0, n_pv=7,
                                  el="el_uhp" if uhp else ("el_lsr" if i > 1 else "el_swro"), pv="pv_uhp" if uhp else "pv",
                                  frep=d.get("frep") or 0.15, tekanan=s.get("P")))
        elif h.model_id == "UF_ZO":
            q = sum(u["Qin"] for u in d["unit"] if u["kelas"] == "UltraFiltrationZO") * k
            hasil.append(dict(tahap=lb, nama="Modul UF", luas=q * 1000 / FLUKS_UF_LMH, a_el=A_UF, n_pv=0, el="uf_modul",
                              pv=None, frep=None, tekanan=None))
    return hasil


ITEM_DETAIL = {   # model -> [(kunci detail, nama item, kode harga)]
    "NF_LAUT": [("C_pump", "Pompa umpan NF tekanan tinggi", "wt_pompa")],
    "RO_PX": [("C_hp", "Pompa tekanan tinggi SWRO", "wt_pompa"), ("C_bp", "Pompa booster PX", "wt_pompa"),
              ("C_px", "Pressure exchanger (ERD)", "wt_px")],
    "MVC": [("C_ev", "Evaporator falling-film", "wt_evap"), ("C_cp", "Kompresor uap", "wt_evap"),
            ("C_hd", "HX pelat distilat", "wt_evap"), ("C_hb", "HX pelat brine", "wt_evap"),
            ("C_mx", "Mixer umpan evaporator", "wt_evap"), ("C_pp", "Pompa umpan, brine & distilat", "wt_pompa")],
    "KRISTAL_WT": [("C", "Kristalisator forced-circulation (termasuk pemanas & pompa sirkulasi)", "wt_kristal")],
}
LABEL_ZO = {"CoagulationFlocculationZO": "Unit koagulasi-flokulasi (rapid mix, flokulator, dosing)",
            "ClarifierZO": "Clarifier", "UltraFiltrationZO": "Sistem ultrafiltrasi (rak, modul, backwash)",
            "ChemicalAdditionZO": "Sistem dosing antiscalant", "CartridgeFiltrationZO": "Cartridge filter (housing & rak)"}
MEMBRAN_WT = {"NF_LAUT": ("C_mem",), "RO_PX": ("C_mem",)}


def _equipment_train(h: rn.HasilTahap) -> tuple[list[tuple[str, float, float, str]], float]:
    """Equipment per train-basis: [(item, biaya terpasang USD₂₀₁₈, TIC, kode)] dan biaya membran WaterTAP yang diganti harga pasar."""
    d, k = h.detail, h.faktor_skala
    if not d:
        return [], 0.0
    tic = d.get("TIC") or 2.0
    item: list[tuple[str, float, float, str]] = []
    mem = 0.0
    if h.model_id in ITEM_DETAIL:
        item = [(nama, (d.get(kunci) or 0.0) * k, tic, kode) for kunci, nama, kode in ITEM_DETAIL[h.model_id]]
        mem = sum((d.get(x) or 0.0) for x in MEMBRAN_WT.get(h.model_id, ())) * k
    elif h.model_id == "LSRRO":
        for i, s in enumerate(d["stage"], start=1):
            item.append((f"Pompa primer tahap {i}", (s.get("pp_C") or 0.0) * k, tic, "wt_pompa"))
            if s.get("bp_C"):
                item.append((f"Pompa booster permeat tahap {i}", s["bp_C"] * k, tic, "wt_pompa"))
            if s.get("erd_C"):
                item.append((f"ERD brine tahap {i}", s["erd_C"] * k, tic, "wt_px"))
            mem += (s.get("C_mem") or 0.0) * k
    elif h.model_id in rn.MODEL and "unit" in d:
        for u in d["unit"]:
            item.append((LABEL_ZO.get(u["kelas"], u["label"]), (u.get("C") or 0.0) * k, u.get("fakt") or 1.0, "wt_zo"))
    return item, mem


def _kimia(r: rn.HasilRantai, F: float, jam: float, b: Buku, membran: list[dict]) -> list[BarisKimia]:
    aktif = _aktif(r)
    hasil: list[BarisKimia] = []

    def tambah(kode, fungsi, titik, dosis, dasar, kg_jam_train):
        t = kg_jam_train * F * jam / 1000
        h = HARGA_KODE[kode]
        per = 1000 if h.satuan == "t" else 1.0          # harga per t -> per kg
        hasil.append(BarisKimia(h.item, kode, fungsi, titik, dosis, dasar, t, t * 1000 * b.rp(kode, per)))

    pre = [h for h in aktif if h.kelompok == "pretreatment"]
    mem = [h for h in aktif if h.kelompok in rn.KELOMPOK_MEMBRAN and h.model_id != "ED_PEM"]
    termal = [h for h in aktif if h.model_id in ("MVC", "KRISTAL_WT", "MD_PEM")]
    asumsi = "ASUMSI desain (manual DuPont FilmTec)"
    if pre or mem:
        tambah("naocl", "Klorinasi intake (anti-biofouling)", "Air laut masuk", f"{DOSIS['naocl']:g} mg/L", asumsi,
               DOSIS["naocl"] * r.umpan.debit / 1000)
    for h in pre:
        if h.model_id == "KOAG_ZO" and h.detail:
            u = next((x for x in h.detail["unit"] if x["kelas"] == "CoagulationFlocculationZO"), None)
            if u:
                tambah("tawas", "Koagulasi", rn.label_tahap(h), f"{_ang(u['dA'], 1)} mg/L", "Model WaterTAP (alum_dose)",
                       (u.get("mA") or 0) * h.faktor_skala)
                tambah("pam", "Flokulasi", rn.label_tahap(h), f"{_ang(u['dP'], 2)} mg/L", "Model WaterTAP (polymer_dose)",
                       (u.get("mP") or 0) * h.faktor_skala)
    if mem:
        q1 = mem[0].umpan.debit
        tambah("smbs", "Deklorinasi sebelum membran", rn.label_tahap(mem[0]), f"{DOSIS['smbs']:g} mg/L", asumsi,
               DOSIS["smbs"] * q1 / 1000)
        tambah("dbnpa", "Biosida kejut (1 jam, 2×/minggu)", rn.label_tahap(mem[0]), f"{DOSIS['dbnpa']:g} mg/L", asumsi,
               DOSIS["dbnpa"] * DOSIS["dbnpa_duty"] * q1 / 1000)
        anti_zo = next((h for h in pre if h.model_id == "ANTISKALAN_ZO" and h.detail), None)
        for i, h in enumerate(mem):
            if i == 0 and anti_zo:
                u = next((x for x in anti_zo.detail["unit"] if x["kelas"] == "ChemicalAdditionZO"), None)
                if u:
                    tambah("antiskalan", "Anti-kerak membran", rn.label_tahap(anti_zo), f"{_ang(u['dosis'], 1)} mg/L",
                           "Model WaterTAP (chemical_dosage)", (u.get("mC") or 0) * anti_zo.faktor_skala)
                    continue
            tambah("antiskalan", "Anti-kerak membran", rn.label_tahap(h), f"{DOSIS['antiskalan_membran']:g} mg/L", asumsi,
                   DOSIS["antiskalan_membran"] * h.umpan.debit / 1000)
        n_el = sum(m["luas"] / m["a_el"] for m in membran if m["el"] != "uf_modul")      # per train-basis
        if n_el > 0:
            # larutan CIP per tahun (≈ kg) = elemen × L/elemen × siklus; dirata-rata per jam operasi
            larutan_kg_jam = n_el * DOSIS["cip_L_elemen"] * b.p.siklus_cip_thn / jam
            cip = f"{DOSIS['cip_L_elemen']:g} L/elemen × {b.p.siklus_cip_thn:g} siklus/tahun"
            dasar_cip = "ASUMSI CIP (manual DuPont FilmTec)"
            tambah("sitrat", "CIP asam (2 % b/v)", "Semua tahap membran", cip, dasar_cip,
                   larutan_kg_jam * DOSIS["cip_sitrat"])
            tambah("naoh", "CIP basa (0,1 %, pH 12)", "Semua tahap membran", cip, dasar_cip,
                   larutan_kg_jam * DOSIS["cip_naoh"])
            tambah("hcl", "CIP asam (HCl 0,2 %) & netralisasi", "Semua tahap membran", cip, dasar_cip,
                   larutan_kg_jam * DOSIS["cip_hcl"] / 0.32)
    for h in termal:
        q = h.umpan.debit
        tambah("antiskalan", "Anti-kerak evaporator", rn.label_tahap(h), f"{DOSIS['antiskalan_termal']:g} mg/L",
               "ASUMSI desain termal", DOSIS["antiskalan_termal"] * q / 1000)
        tambah("defoamer", "Pengendali busa", rn.label_tahap(h), f"{DOSIS['defoamer']:g} mg/L", "ASUMSI desain termal",
               DOSIS["defoamer"] * q / 1000)
        if h.model_id == "MVC":
            tambah("hcl", "Kontrol pH / dekarbonasi umpan", rn.label_tahap(h), f"{DOSIS['hcl_termal']:g} mg/L (32 %)",
                   "ASUMSI desain termal", DOSIS["hcl_termal"] * q / 1000)
            tambah("naoh", "Pembersihan evaporator", rn.label_tahap(h), f"{DOSIS['naoh_termal']:g} mg/L", "ASUMSI desain termal",
                   DOSIS["naoh_termal"] * q / 1000)
    return hasil


# ------------------------------------------------------------------ BOM per kapasitas
def hitung_bom(r: rn.HasilRantai, kapasitas_t: float, jam: float, p: ParameterBOM | None = None,
               timpa: dict[str, float] | None = None, suku_bunga: float = 0.10, umur: int = 20) -> HasilBOM:
    p = p or ParameterBOM()
    b = Buku(p, timpa)
    kurs, esk = b.kurs, b.eskalasi
    F = faktor_plant(r, kapasitas_t, jam)
    N = max(1, math.ceil(F - 1e-9))
    aktif = _aktif(r)
    daya_kw = sum(h.daya_kw for h in aktif) * F
    if p.sumber_listrik == "pln":
        i4 = daya_kw / 0.85 >= 30_000
        kode_listrik = "listrik_i4" if i4 else "listrik_i3"
        golongan = "PLN I-4/TT (≥ 30 MVA)" if i4 else "PLN I-3/TM (> 200 kVA)"
    else:
        kode_listrik, golongan = "listrik", "Kawasan JIIPE (lampiran)"
    hb = HasilBOM(kapasitas_t, F, N, r.umpan.debit * F, daya_kw / 1000, golongan)
    hb.capex_watertap_rp = sum(h.capex_usd for h in aktif) * F * kurs * esk

    # ---------------- CAPEX: equipment proses
    tic_umum = b.nilai("faktor_tic")
    for h in aktif:
        lb = rn.label_tahap(h)
        item, mem = _equipment_train(h)
        for nama, c, tic, kode in item:
            if c <= 0:
                continue
            satuan_usd = c / tic * esk
            hb.capex.append(BarisCapex(lb, "Equipment proses", nama, f"1 unit per train × {N} train", N, "unit", satuan_usd, tic,
                                       satuan_usd * tic * N * kurs, kode))
        sisa = h.capex_usd - sum(c for _, c, _, _ in item) - mem
        if not item:
            hb.capex.append(BarisCapex(lb, "Equipment proses", f"Paket {h.nama_model}", "Total capital cost WaterTAP per train "
                                       "(rincian unit belum tersedia untuk model ini)", N, "train", h.capex_usd / tic_umum * esk,
                                       tic_umum, h.capex_usd * esk * N * kurs, "wt_paket"))
        elif sisa > 0.005 * h.capex_usd:
            hb.capex.append(BarisCapex(lb, "Equipment proses", "Lahan, modal kerja & biaya lain (WaterTAP)",
                                       "Selisih total capital cost WaterTAP terhadap rincian unit", N, "lot", sisa * esk, 1.0,
                                       sisa * esk * N * kurs, "wt_zo" if "unit" in (h.detail or {}) else "wt_paket"))

    # ---------------- CAPEX: membran & vessel (harga pasar)
    membran = _membran(r)
    for m in membran:
        n_el = math.ceil(m["luas"] * F / m["a_el"] - 1e-9)
        m["jumlah"] = n_el
        if m["el"] == "uf_modul":       # modul UF sudah termasuk kurva biaya unit UF zero-order
            m["vessel"] = 0
            continue
        n_pv = math.ceil(n_el / m["n_pv"])
        m["vessel"] = n_pv
        harga_pv = b.usd(m["pv"])
        hb.capex.append(BarisCapex(m["tahap"], "Pressure vessel membran", f"Pressure vessel ({m['nama'].replace('Elemen ', '')})",
                                   f"{m['n_pv']} elemen/vessel · {_ang(n_el)} elemen · luas {_ang(m['luas'] * F)} m² · "
                                   f"P {m['tekanan'] or 0:.0f} bar", n_pv, "vessel", harga_pv, tic_umum,
                                   harga_pv * tic_umum * n_pv * kurs, m["pv"]))
    hb.membran = membran

    # ---------------- CAPEX: fasilitas plant (balance of plant)
    q_sw = r.umpan.debit * F
    c, n = _korelasi(b, 3624, 0.888803, q_sw, 2018, 400_000 / 24)
    hb.capex.append(BarisCapex("Plant", "Fasilitas plant", "Intake air laut onshore (pompa, screen, pipa)",
                               f"Q {q_sw:,.0f} m³/jam".replace(",", "."), n, "unit", c / n, 1.0, c * kurs, "wt_intake"))
    q_buang = rn.debit_keluar_m3_jam(r, "limbah", "brine", "bittern") * F * 24
    if q_buang > 0:
        c, n = _korelasi(b, 647.78, 0.8759, q_buang, 2020, 200_000)
        hb.capex.append(BarisCapex("Plant", "Fasilitas plant", "Outfall brine, bittern & limbah pretreatment",
                                   f"Q {q_buang:,.0f} m³/hari".replace(",", "."), n, "unit", c / n, 1.0, c * kurs, "wt_outfall"))
    q_air = rn.air_tawar_kg_jam(r) / 1000 * F
    if q_air > 0:
        v = q_air * 6
        c, n = _korelasi(b, 3440, 0.72093, max(v, 191.2), 1998, 30_000)
        hb.capex.append(BarisCapex("Plant", "Fasilitas plant", "Tangki air produk (simpan 6 jam)",
                                   f"Volume {v:,.0f} m³".replace(",", "."), n, "tangki", c / n, 1.0, c * kurs, "wt_tangki"))
    kristal = sum(x.total_rp for x in hb.capex if x.kode == "wt_kristal")
    if kristal > 0:
        hb.capex.append(BarisCapex("Plant", "Fasilitas plant", "Penanganan garam: sentrifus, pengering, konveyor",
                                   "25 % × CAPEX kristalisator (ASUMSI, minta penawaran)", 1, "lot", None, 1.0,
                                   0.25 * kristal, "wt_kristal"))
    t_jam = kapasitas_t / jam
    lini = max(1, math.ceil(t_jam / 40))
    hb.capex.append(BarisCapex("Plant", "Fasilitas plant", "Lini pengantongan 50 kg", f"{t_jam:.1f} t/jam · 40 t/jam per lini",
                               lini, "lini", b.usd("bagging"), 1.0, lini * b.rp("bagging"), "bagging"))
    luas_gudang = kapasitas_t / 365 * p.hari_simpan / (1.2 * 4) * 1.3
    hb.capex.append(BarisCapex("Plant", "Fasilitas plant", "Gudang garam", f"Stok {p.hari_simpan:g} hari · "
                               f"{luas_gudang:,.0f} m²".replace(",", "."), luas_gudang, "m²", b.rp("gudang") / kurs, 1.0,
                               luas_gudang * b.rp("gudang"), "gudang"))

    capex_equip = hb.capex_rp          # dasar pemeliharaan: equipment, vessel & fasilitas (tanpa isi awal)

    # ---------------- CAPEX: isi awal membran & consumable (first fill, dikapitalisasi)
    for m in membran:
        if m["el"] == "uf_modul":       # modul UF sudah termasuk kurva biaya sistem UF zero-order (hindari hitung ganda)
            continue
        hb.capex.append(BarisCapex(m["tahap"], KAT_ISI_AWAL, f"Isi awal {m['nama'].lower()}",
                                   f"{_ang(m['jumlah'])} elemen · luas {_ang(m['luas'] * F)} m² (first fill, tanpa instalasi; "
                                   "biaya membran model WaterTAP diganti harga pasar)",
                                   m["jumlah"], "elemen", b.usd(m["el"]), 1.0, m["jumlah"] * b.rp(m["el"]), m["el"]))
    n_cart = _jumlah_cartridge(r, F)
    if n_cart:
        hb.capex.append(BarisCapex("Plant", KAT_ISI_AWAL, "Isi awal cartridge filter 5 µm 40\"",
                                   f"{_ang(n_cart)} cartridge · {Q_CARTRIDGE:g} m³/jam per cartridge", n_cart, "pcs",
                                   b.usd("cartridge"), 1.0, n_cart * b.rp("cartridge"), "cartridge"))

    # ---------------- OPEX variabel: bahan baku & utilitas (format lampiran)
    hb.opex = []
    orang = 4 * (3 + math.ceil(N / 2)) + p.staf_harian
    tarif = b.rp(kode_listrik)
    panas_kwh = sum(h.panas_kw for h in aktif) * F * jam
    uap_t = panas_kwh * 3600 / p.entalpi_uap / 1000
    rp_kwh_th_cng = b.rp("cng") / 293.071 / p.efisiensi_boiler
    hb.uap_t_thn = uap_t
    hb.biaya_uap_cng_rp_t = rp_kwh_th_cng * p.entalpi_uap / 3.6        # Rp/kWh_th × kWh_th per t uap
    n_el = sum(m["jumlah"] for m in membran if m["el"] != "uf_modul")
    air_cip = n_el * DOSIS["cip_L_elemen"] * p.siklus_cip_thn * BILAS_CIP / 1000
    air_dom = orang * AIR_DOMESTIK * jam / 24
    air_boiler = MAKEUP_BOILER * uap_t if p.sumber_uap == "boiler" else 0.0

    def util(sub, item, kode, jumlah, satuan, dasar, harga=None):
        harga = b.rp(kode) if harga is None else harga
        hb.utilitas.append(dict(item=item, kode=kode, satuan=satuan, harga_rp=harga, jumlah=jumlah, rp_thn=jumlah * harga))
        hb.opex.append(BarisOpex("Variabel", sub, item, jumlah * harga, dasar, kode))

    BB = "Bahan baku & utilitas"
    util(BB, "Air laut (bahan baku)", "air_laut", hb.debit_m3_jam * jam, "m³",
         f"{_ang(hb.debit_m3_jam * jam / 1e6, 2)} juta m³/tahun × Rp {_ang(b.rp('air_laut'))}/m³")
    if uap_t > 0:
        if p.sumber_uap == "boiler":
            mmbtu = panas_kwh / 293.071 / p.efisiensi_boiler
            util(BB, "CNG boiler uap (produksi uap sendiri)", "cng", mmbtu, "MMBTU",
                 f"{_ang(panas_kwh / 1e6, 1)} GWh_th ÷ η {p.efisiensi_boiler * 100:.0f} % = {_ang(mmbtu / 1e6, 2)} juta MMBTU/tahun "
                 f"(≈ {_ang(uap_t / 1e6, 2)} juta t uap)")
        else:
            util(BB, "Uap (steam) beli kawasan JIIPE Gresik", "uap", uap_t, "t",
                 f"{_ang(panas_kwh / 1e6, 1)} GWh_th ÷ {_ang(p.entalpi_uap)} kJ/kg = {_ang(uap_t / 1e6, 2)} juta t uap/tahun "
                 f"({_ang(uap_t / jam, 1)} t/jam)")
    kwh_total = daya_kw * jam
    hb.utilitas.append(dict(item=f"Listrik ({golongan})", kode=kode_listrik, satuan="kWh", harga_rp=tarif, jumlah=kwh_total,
                            rp_thn=kwh_total * tarif))
    for h in aktif:
        if h.daya_kw > 0:
            kwh = h.daya_kw * F * jam
            hb.opex.append(BarisOpex("Variabel", "Listrik", f"Listrik {rn.label_tahap(h)}", kwh * tarif,
                                     f"{_ang(kwh / 1e6, 1)} GWh/tahun × Rp {_ang(tarif, 2)}/kWh", kode_listrik))
    util(BB, "Air make-up (CIP, domestik" + (", boiler)" if air_boiler else ")"), "air_makeup", air_cip + air_dom + air_boiler, "m³",
         f"CIP {_ang(air_cip)} + domestik {_ang(air_dom)}" + (f" + boiler {_ang(air_boiler)}" if air_boiler else "") + " m³/tahun")
    util(BB, "Packing bag", "packing", kapasitas_t, "t", f"{_ang(kapasitas_t)} t garam × harga per ton")

    # ---------------- OPEX variabel: bahan kimia & angkutan
    hb.kimia = _kimia(r, F, jam, b, membran)
    for k in hb.kimia:
        sub = "Bahan kimia termal (MVC/kristalisator)" if "evaporator" in k.fungsi or k.fungsi in (
            "Pengendali busa", "Kontrol pH / dekarbonasi umpan") else "Bahan kimia pretreatment & membran"
        hb.opex.append(BarisOpex("Variabel", sub, f"{k.zat.split(' (')[0]} — {k.fungsi}", k.rp_thn,
                                 f"{k.titik} · {k.dosis} · {_ang(k.t_thn, 1)} t/tahun", k.kode))
    hb.opex.append(BarisOpex("Variabel", "Angkutan", "Angkutan ke pelanggan", kapasitas_t * p.jarak_km * b.rp("angkut"),
                             f"{p.jarak_km:g} km × tarif per t·km", "angkut"))

    # ---------------- biaya pra-operasi (start-up & commissioning) — dipisah dari CAPEX fisik
    gaji = b.rp("umk") * p.pengali_gaji * p.bulan_gaji * (1 + p.beban_jaminan)
    hb.praoperasi = _praoperasi(r, hb, p, b, jam, capex_equip, n_el, n_cart, orang, gaji)
    capex_total = hb.capex_rp

    # ---------------- OPEX tetap
    pemeliharaan = p.pemeliharaan * capex_equip
    hb.opex.append(BarisOpex("Tetap", "Pemeliharaan", "Pemeliharaan equipment", pemeliharaan,
                             f"{_pct(p.pemeliharaan)} × CAPEX equipment per tahun (ASUMSI; WaterTAP f_MLC 3 % termasuk tenaga kerja & kimia)",
                             "faktor_tic"))
    for m in membran:
        harga = b.rp(m["el"])
        frep = 1 / p.umur_uf_thn if m["el"] == "uf_modul" else m["frep"]
        hb.opex.append(BarisOpex("Tetap", "Penggantian membran", m["nama"].replace("Elemen", "Membran"),
                                 m["jumlah"] * harga * frep, f"{_pct(frep, 0)} elemen/modul diganti per tahun", m["el"]))
    if n_cart:
        hb.opex.append(BarisOpex("Tetap", "Cartridge filter", "Penggantian cartridge filter",
                                 n_cart * p.ganti_cartridge_thn * b.rp("cartridge"),
                                 f"{n_cart:,} cartridge × {p.ganti_cartridge_thn:g}×/tahun (ASUMSI)".replace(",", "."), "cartridge"))
    tenaga = orang * gaji
    hb.opex.append(BarisOpex("Tetap", "Tenaga kerja", "Operator & staf", tenaga,
                             f"{orang} orang (4 regu × {3 + math.ceil(N / 2)} + {p.staf_harian} staf harian) × "
                             f"{_ang(p.pengali_gaji, 1)} × UMK × {p.bulan_gaji:g} bulan + {_pct(p.beban_jaminan, 0)} BPJS", "umk"))
    hb.opex.append(BarisOpex("Tetap", "Lain-lain", "Uji laboratorium & lain-lain", p.lab_lain * capex_total,
                             f"{_pct(p.lab_lain)} × CAPEX (ASUMSI)", None))
    hb.opex.append(BarisOpex("Tetap", "Asuransi", "Asuransi aset", p.asuransi * capex_total, f"{_pct(p.asuransi)} × CAPEX (ASUMSI)",
                             None))
    hb.opex.append(BarisOpex("Tetap", "Overhead", "Overhead pabrik", p.overhead * (tenaga + pemeliharaan),
                             f"{_pct(p.overhead, 0)} × (tenaga kerja + pemeliharaan) (ASUMSI)", None))
    hb.crf = suku_bunga * (1 + suku_bunga) ** umur / ((1 + suku_bunga) ** umur - 1) if suku_bunga > 0 else 1 / umur
    hb.validasi = validasi(r, hb, jam)
    return hb


def _praoperasi(r: rn.HasilRantai, hb: HasilBOM, p: ParameterBOM, b: Buku, jam: float, capex_equip: float, n_el: float,
                n_cart: int, orang: int, gaji: float) -> list[BarisCapex]:
    """Biaya pra-operasi per fase. Kuantitas utilitas & kimia diturunkan dari OPEX variabel (per jam operasi) × durasi."""
    kurs = b.kurs
    baris: list[BarisCapex] = []

    def tambah(fase, item, spes, jumlah, satuan, harga_rp, kode):
        baris.append(BarisCapex(FASE_PRA[fase], KAT_KOMISI, item, spes, jumlah, satuan, harga_rp / kurs, 1.0,
                                jumlah * harga_rp, kode))

    # 1. pre-commissioning: flushing & uji tekan pipa, tangki, dan rak membran (tanpa elemen) dengan air laut
    jam_fl = p.hari_flushing * 24
    tambah(0, "Air laut flushing & uji tekan", f"{p.hari_flushing:g} hari × {_pct(BEBAN_FLUSHING, 0)} debit desain "
           f"{_ang(hb.debit_m3_jam)} m³/jam (ASUMSI)", hb.debit_m3_jam * BEBAN_FLUSHING * jam_fl, "m³", b.rp("air_laut"), "air_laut")
    listrik = next(u for u in hb.utilitas if u["satuan"] == "kWh")
    tambah(0, "Listrik pompa intake & transfer saat flushing", f"{p.hari_flushing:g} hari × {_pct(DAYA_FLUSHING, 0)} daya "
           f"terpasang {_ang(hb.daya_mw, 1)} MW (ASUMSI)", hb.daya_mw * 1000 * DAYA_FLUSHING * jam_fl, "kWh", listrik["harga_rp"],
           listrik["kode"])

    # 2. commissioning bertahap + uji kinerja: hari ekuivalen beban penuh
    hari_ekv = p.hari_komisi * p.beban_komisi + p.hari_uji
    durasi = (f"({p.hari_komisi:g} hari × {_pct(p.beban_komisi, 0)} + {p.hari_uji:g} hari uji kinerja × 100 %) = "
              f"{_ang(hari_ekv, 1)} hari beban penuh")
    for u in hb.utilitas:
        if u["kode"] == "packing":
            continue
        q = u["jumlah"] / jam * 24 * hari_ekv
        tambah(1, u["item"].split(" (")[0] if u["satuan"] == "kWh" else u["item"],
               f"{_ang(u['jumlah'] / jam * 24, 0)} {u['satuan']}/hari × {durasi}", q, u["satuan"], u["harga_rp"], u["kode"])
    kimia_hari = sum(k.rp_thn for k in hb.kimia) / jam * 24
    if kimia_hari > 0:
        tambah(1, "Bahan kimia operasi (dosing & CIP)", f"Rp {_ang(kimia_hari / 1e6, 1)} juta/hari × {durasi}; harga per zat "
               "di tabel Bahan kimia", hari_ekv, "hari", kimia_hari, KODE_TURUNAN)

    # 3. membran: flushing pengawet + CIP awal, elemen cadangan, set cartridge tambahan
    if n_el > 0:
        cip_siklus = sum(k.rp_thn for k in hb.kimia if k.fungsi.startswith("CIP")) / max(p.siklus_cip_thn, 1e-9)
        air = n_el * DOSIS["cip_L_elemen"] * BILAS_CIP / 1000 * b.rp("air_makeup")
        tambah(2, "Flushing pengawet & CIP awal membran (1 siklus)", f"{_ang(n_el)} elemen × {DOSIS['cip_L_elemen']:g} L × "
               f"{BILAS_CIP:g} (larutan + 2 bilasan); kimia CIP per siklus", n_el, "elemen", (cip_siklus + air) / n_el, KODE_TURUNAN)
        mem_awal = sum(x.total_rp for x in hb.capex if x.kategori == KAT_ISI_AWAL and x.kode != "cartridge")
        n_cad = sum(math.ceil(m["jumlah"] * p.cadangan_membran) for m in hb.membran if m["el"] != "uf_modul")
        tambah(2, "Elemen membran cadangan start-up", f"{_pct(p.cadangan_membran, 0)} × isi awal ({_ang(n_cad)} elemen; harga per "
               "elemen di CAPEX fisik) — pengganti elemen rusak/terkontaminasi saat start-up (ASUMSI)",
               n_cad, "elemen", mem_awal * p.cadangan_membran / max(n_cad, 1), KODE_TURUNAN)
    if n_cart:
        tambah(2, "Set cartridge filter tambahan", "1 set ganti ekstra — cartridge cepat tersumbat saat flushing & start-up "
               "(ASUMSI)", n_cart, "pcs", b.rp("cartridge"), "cartridge")

    # 4. suku cadang & supervisi vendor
    tambah(3, "Suku cadang commissioning & start-up", f"{_pct(p.suku_cadang_komisi, 1)} × CAPEX equipment & fasilitas "
           f"{_ang(capex_equip / 1e9, 1)} M (ASUMSI; ganti dengan daftar suku cadang vendor)", 1, "lot",
           p.suku_cadang_komisi * capex_equip, None)
    paket = sorted({h.kelompok for h in _aktif(r) if h.kelompok != "lewati"}, key=[k for k, _ in rn.KELOMPOK].index)
    hari_vendor = p.hari_komisi + p.hari_uji
    oh = len(paket) * p.orang_vendor * hari_vendor
    tambah(3, "Supervisi teknisi vendor", f"{len(paket)} paket ({', '.join(rn.NAMA_KELOMPOK[k] for k in paket)}) × "
           f"{p.orang_vendor:g} orang × {hari_vendor:g} hari", oh, "orang·hari", b.rp("supervisi"), "supervisi")

    # 5. tim operasi & pelatihan
    tambah(4, "Gaji tim operasi pra-produksi", f"{orang} orang × {p.bulan_pra:g} bulan sebelum COD "
           "(gaji tahunan ÷ 12, termasuk BPJS)", orang * p.bulan_pra, "orang·bulan", gaji / 12, "umk")
    tambah(4, "Pelatihan & sertifikasi operator", f"{orang} orang", orang, "orang", b.rp("pelatihan"), "pelatihan")

    # 6. laboratorium, sertifikasi & perizinan
    tambah(5, "Uji laboratorium, sertifikasi SNI & izin operasi", "1 paket (ASUMSI)", 1, "paket", b.rp("izin"), "izin")
    return baris


def _fluks_lmh(r: rn.HasilRantai) -> list[tuple[str, str, float]]:
    """Fluks rata-rata (L/m²·jam) tiap tahap membran tekanan dari hasil WaterTAP."""
    hasil = []
    for h in _aktif(r):
        d = h.detail or {}
        if h.model_id in ("NF_LAUT", "RO_PX") and d.get("area") and d.get("Qp"):
            hasil.append((rn.label_tahap(h), "NF" if h.model_id == "NF_LAUT" else "SWRO", d["Qp"] * 3.6e6 / d["area"]))
        elif h.model_id == "LSRRO":
            for i, st in enumerate(d.get("stage") or [], start=1):
                if st.get("J") and st.get("r", 0) > 0.02:
                    hasil.append((f"{rn.label_tahap(h)} · tahap {i}", "LSRRO", st["J"] * 3600))   # kg/m²·s → L/m²·jam
    return hasil


def validasi(r: rn.HasilRantai, hb: HasilBOM, jam: float) -> list[dict]:
    """Cek kewajaran angka BOM terhadap ukuran equipment & acuan bersumber. status: ok | warn | info."""
    hasil: list[dict] = []
    F = hb.faktor

    def cek(aspek, objek, nilai, acuan, status, catatan, sumber, url):
        hasil.append(dict(aspek=aspek, objek=objek, nilai=nilai, acuan=acuan, status=status, catatan=catatan,
                          sumber=sumber, url=url))

    # 1. fluks membran vs pedoman desain FilmTec (air laut, pretreatment UF/MF: 13–20 LMH; open intake 11–17 LMH)
    for objek, jenis, j in _fluks_lmh(r):
        ok = j <= 20.5
        cek("Fluks membran", objek, f"{_ang(j, 1)} L/m²·jam", "≤ 20 L/m²·jam (air laut, umpan UF/MF, SDI < 3)",
            "ok" if ok else "warn",
            "Sesuai pedoman." if ok else
            f"Fluks {_ang(j / 20, 1)}× batas atas pedoman → jumlah elemen & vessel BOM terlalu sedikit (risiko fouling). "
            "Batasi fluks/luas membran di simulasi.",
            "FilmTec membrane system design guidelines (8\" seawater)", URL_FLUKS)
    # 2. porsi CAPEX intake & pretreatment pada bagian desalinasi vs SWCC 2023
    aktif = {rn.label_tahap(h): h for h in _aktif(r)}
    termal = {lb for lb, h in aktif.items() if h.model_id in ("MVC", "KRISTAL_WT", "KRISTAL_SEDERHANA", "MD_PEM")}
    desal = [c for c in hb.capex if c.tahap not in termal and c.kode not in ("wt_kristal", "bagging", "gudang")]
    total_desal = sum(c.total_rp for c in desal)
    if total_desal > 0:
        pre = sum(c.total_rp for c in desal if c.tahap in aktif and aktif[c.tahap].kelompok == "pretreatment")
        intake = sum(c.total_rp for c in desal if c.kode == "wt_intake")
        for nama, x, acuan in (("Pretreatment", pre, 0.0524), ("Intake", intake, 0.0545)):
            if x <= 0:
                continue
            porsi = x / total_desal
            ok = porsi <= 2.5 * acuan
            cek("Porsi CAPEX", f"{nama} terhadap CAPEX bagian desalinasi", _pct(porsi), f"± {_pct(acuan, 2)} (rata-rata SWRO)",
                "ok" if ok else "warn",
                "Wajar." if ok else f"{_ang(porsi / acuan, 1)}× acuan — kurva biaya zero-order WaterTAP (WT3) cenderung tinggi; "
                "ganti dengan penawaran vendor / hitungan bottom-up.",
                "SWCC — Capital Cost Elements Report 2023", URL_SWCC)
    # 3. energi spesifik MVC & kristalisator
    for lb, h in aktif.items():
        d = h.detail or {}
        if h.model_id == "MVC" and d.get("md"):
            sec = h.daya_kw / (d["md"] * h.faktor_skala * 3.6)        # kg/s → m³/jam
            ok = 10 <= sec <= 35
            cek("Energi spesifik", f"{lb} (kWh/m³ distilat)", f"{_ang(sec, 1)} kWh/m³", "± 10–35 kWh/m³ (MVC satu efek, garam tinggi)",
                "ok" if ok else "warn", "Wajar untuk brine concentrator." if ok else "Di luar rentang literatur.",
                "Studi MVC satu efek (Int. J. of Thermodynamics) & unit kristalisasi MVC 30,3 kWh/m³", URL_MVC)
        if h.model_id == "KRISTAL_WT" and d.get("Q") and d.get("mv"):
            kwh_t = d["Q"] / d["mv"] / 3.6               # kW ÷ kg/s → kJ/kg → kWh/t uap air
            cek("Energi spesifik", f"{lb} (panas per t air diuapkan)", f"{_ang(kwh_t, 0)} kWh_th/t",
                "satu efek ≈ 650–700 kWh_th/t (panas laten penguapan)", "info",
                f"Kristalisator satu efek memakai {_ang(h.panas_kw * F / 1000, 0)} MW_th → biaya uap dominan. Pertimbangkan "
                "kristalisator MVR atau multi-efek.", "WaterTAP crystallizer (neraca energi)", DOK + "crystallizer.html")
    return hasil


def _jumlah_cartridge(r: rn.HasilRantai, F: float) -> int:
    """Cartridge 40\" sebelum membran pertama: dari unit CartridgeFiltrationZO bila ada, selain itu debit umpan membran pertama."""
    aktif = _aktif(r)
    q = 0.0
    for h in aktif:
        if h.model_id == "ANTISKALAN_ZO" and h.detail:
            q = sum(u["Qin"] for u in h.detail["unit"] if u["kelas"] == "CartridgeFiltrationZO") * h.faktor_skala
            break
    if q <= 0:
        mem = [h for h in aktif if h.kelompok in rn.KELOMPOK_MEMBRAN and h.model_id != "ED_PEM"]
        q = mem[0].umpan.debit if mem else 0.0
    return math.ceil(q * F / Q_CARTRIDGE) if q > 0 else 0


def ringkasan_kapasitas(r: rn.HasilRantai, jam: float, p: ParameterBOM | None = None, timpa: dict | None = None,
                        suku_bunga: float = 0.10, umur: int = 20, kapasitas=KAPASITAS) -> list[HasilBOM]:
    return [hitung_bom(r, K, jam, p, timpa, suku_bunga, umur) for K in kapasitas]
