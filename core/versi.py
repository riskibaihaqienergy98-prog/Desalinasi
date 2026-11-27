"""Versi aplikasi dan peta jalan pembangunan."""

VERSI_APLIKASI = "0.5.0"

# (nomor, nama tahap, status)  status: "selesai" | "berjalan" | "rencana"
PETA_JALAN = [
    (1, "Fondasi & uji deploy", "selesai"),
    (2, "Mode Model Tunggal (12 flowsheet, Bahasa Indonesia, Ringkas/Lengkap)", "selesai"),
    (3, "Rantai proses skema 3, train paralel, ekonomi Rupiah, neraca massa, CO₂", "selesai"),
    (4, "Multi-model per tahap, perbandingan skenario, parameter sweep, tornado", "selesai"),
    (5, "Model tambahan: OARO, MD, ED, Crystallizer, tambak surya, kemurnian", "selesai"),
    (6, "Laporan PDF \"Desalination Plant Result\"", "berjalan"),
    (7, "Metodologi, README, pengujian lengkap, rilis v1.0", "rencana"),
]
