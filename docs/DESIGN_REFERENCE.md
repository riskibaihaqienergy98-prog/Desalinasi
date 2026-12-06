# Referensi UI: Aplikasi FS Pabrik Garam

Pasangan dari mockup 4 artboard (Hasil FS, Sensitivitas, Simulasi Teknologi, Design Tokens). Semua angka di mockup
adalah data ilustrasi.

## Penerapan di aplikasi ini (Streamlit)

| Referensi | Implementasi |
|---|---|
| Tokens (warna, radius, jarak) | `core/ui.py` (`T`, `CSS`) + `.streamlit/config.toml` (tema, font Inter, sidebar gelap) |
| Sidebar stepper 8 langkah + status | `app.py` (`st.navigation(position="hidden")` + `st.page_link`; titik status via container ber-key `lk-<no>-<status>`) |
| PageHeader | `ui.kepala()` |
| KpiTile, StatusBadge, banner | `ui.kpi()`, `ui.badge()`, `ui.spanduk()` |
| KpiPreviewStrip | `ui.strip_kpi()` (halaman Simulasi) |
| SegmentedControl | `st.radio` di container ber-key `segmen-…` (CSS) atau `st.segmented_control` |
| Kartu | `ui.kartu()` (container ber-key `kartu-…`) |
| Ringkasan eksekutif | `ui.ringkasan()` |
| Grafik | `ui.grafik()` (Plotly: font Inter, seri warna, grid halus) |
| Langkah yang belum aktif | `halaman/fs/*.py` → `ui.halaman_kosong()` |

Langkah 2 · Teknologi & Kapasitas = sistem simulasi WaterTAP (Simulasi rantai proses, Sensitivitas proses, Model
tunggal). Langkah 1 dan 3–8 menunggu logika perhitungan.

## 1. Struktur layar

```
AppShell
├─ Sidebar (248px, #0F2A35): stepper 8 langkah + status per langkah
└─ Main (padding 24px 28px, gap 20px)
   ├─ PageHeader: breadcrumb, h1, aksi (skenario, simpan, ekspor)
   ├─ (halaman Teknologi) KpiPreviewStrip: indikator utama + status
   └─ konten halaman (kartu)
```

Langkah: 1 Produk & Pasar · 2 Teknologi & Kapasitas · 3 CAPEX · 4 OPEX · 5 Pendanaan · 6 Hasil FS · 7 Sensitivitas ·
8 Laporan. Status tiap langkah: `ok` (hijau) · `warn` (kuning) · `empty` (abu).

## 2. Tokens

```css
:root {
  --ink: #14212B;        --slate: #5B6B76;
  --border: #E3E8EB;     --border-input: #CBD5DA;
  --surface: #FFFFFF;    --canvas: #F3F6F7;
  --sidebar: #0F2A35;    --sidebar-active: #1B4453;
  --sidebar-text: #CFE3EA; --sidebar-muted: #8FB0BC;
  --accent: #0B6E7F;     --accent-tint: #EAF5F7;  --focus-ring: #CFE6EA;
  --ok-bg: #E3F3EA;      --ok-fg: #14653D;
  --warn-bg: #FFF1D6;    --warn-fg: #8A5200;      --warn-border: #B7791F;
  --bad-bg: #FCE4E1;     --bad-fg: #A3201A;
  --neutral-bg: #EEF2F4; --neutral-fg: #3E4C56;
  --source-sim-bg: #D8EEF2; --source-sim-fg: #08525F;
  --chart-bad: #C0392B;  --chart-good: #0B6E7F;  --chart-marker: #8A5200;
  --radius-input: 8px; --radius-button: 10px; --radius-card: 14px;
  --gap-block: 20px;   --gap-card: 14px;
}
```

Seri warna grafik: `#0B6E7F, #3A93A3, #7DBAC6, #B6DAE1, #5B6B76, #A7B3BA`.

## 3. Tipografi (Inter)

| Peran | Ukuran / bobot |
|---|---|
| Angka KPI | 32 / 700, tabular-nums |
| h1 halaman | 26 / 700 |
| h2 kartu | 16 / 600 |
| Isi, tabel | 14 (tabel 13,5) / 400 |
| Keterangan | 12,5 / 400, warna slate |
| Label bagian | 12 / 600, huruf besar, letter-spacing .06em |

## 4. Komponen dan aturan

- **KpiTile**: label, angka + satuan, pil status terhadap batas. Selalu ada pembanding.
- **StatusBadge**: `ok | warn | bad | neutral`; status tidak hanya warna, selalu ada teks.
- **SourceBadge** pada input: `Default` (netral), `Dari simulasi` (teal), `Manual override` (kuning).
- **FinancialTable**: angka rata kanan, baris total tebal, negatif merah dalam kurung `(108,8)`, kosong "–".
- **Target sentuh** minimal 44px; fokus keyboard outline accent.
- Format angka id-ID: titik ribuan, koma desimal, satuan di header.

## 5. Perilaku

- Ganti skenario/teknologi memperbarui KPI, banner, dan ringkasan.
- Ambang status FS (untuk langkah 6–7 nanti): IRR vs hurdle 12%, NPV > 0 pada WACC 11%, payback ≤ 7 tahun,
  DSCR ≥ 1,20 (kuning bila margin < 0,1).
- Heatmap IRR: < 11% merah, 11–14% kuning, 14–22% hijau, ≥ 22% hijau tua; sel Base diberi outline tebal.
- Tornado: kiri memburuk, kanan membaik, garis putus NPV = 0, urut dari pengaruh terbesar.
