"""Tahap 7: Metodologi — penjelasan model, asumsi, rumus, validasi, dan referensi."""
import pandas as pd
import streamlit as st

from core import ui
from core import flowsheet_ui as fu
from core import rantai as rn

ui.kepala("Metodologi", "Ringkasan cara kerja aplikasi untuk keperluan dokumentasi dan bab metodologi laporan.",
          jejak="Proyek / Desalinasi air laut → NaCl / Referensi")

st.header("1. Gambaran umum")
st.markdown(
    """
Aplikasi ini adalah antarmuka web di atas pustaka **WaterTAP** (Water Treatment Technoeconomic
Assessment Platform) yang dibangun di atas **IDAES** dan **Pyomo**, dengan solver **IPOPT**.
WaterTAP dipakai sebagai pustaka tanpa diubah. Ada dua mode:

* **Model Tunggal** — menjalankan satu flowsheet WaterTAP dengan definisi input/output yang sama seperti
  aplikasi resmi WaterTAP (Flowsheet Processor): opsi konfigurasi, nilai, status *fixed*/bebas, dan batas.
* **Rantai Proses** — merangkai beberapa flowsheet menjadi rantai produksi garam dengan **urutan tahap bebas**.
  Susunan bawaan (9 tahap): air laut → koagulasi-flokulasi → clarifier → UF → antiscalant + cartridge filter
  (keempatnya unit *zero-order* WaterTAP) → NF → SWRO + pressure exchanger → LSRRO → MVC → kristalisasi → NaCl.
  Setiap posisi boleh diisi model apa pun, tahap bisa ditambah, dihapus, atau digeser, dan satu posisi boleh
  memiliki lebih dari satu model untuk dibandingkan.
"""
)

st.header("2. Model yang dipakai")
baris = []
for kunci, judul in rn.KELOMPOK:
    for m in rn.model_untuk_kelompok(kunci):
        sumber = ("Bukan model — aliran diteruskan tanpa perubahan" if rn.lewati(m.id) else
                  "Model sederhana buatan aplikasi (bukan WaterTAP)" if m.id in ("TAMBAK_SURYA", "KRISTAL_SEDERHANA") else
                  "Unit zero-order WaterTAP (`watertap.unit_models.zero_order`), definisi input dibuat aplikasi"
                  if m.kelompok == "pretreatment" else
                  "WaterTAP, definisi input dibuat aplikasi" if m.id in ("KRISTAL_WT", "MD_PEM") else
                  "WaterTAP (definisi input resmi `_ui.py`)")
        baris.append({"Kelompok": judul, "Model": m.nama, "Sumber": sumber,
                      "Diteruskan": "air terolah/permeat" if m.teruskan == "produk" else "konsentrat/brine",
                      "Keterangan": m.keterangan})
st.dataframe(pd.DataFrame(baris), hide_index=True, width="stretch")
st.markdown(
    """
Mode Model Tunggal menyediakan ke-12 flowsheet resmi WaterTAP yang memiliki `_ui.py` (RO, SWRO, NF, LSRRO,
OARO, MVC, ED, generic train, GAC, dye, BSM2, BSM2-P) ditambah Crystallizer dan MD.

**Koreksi terhadap `_ui.py` WaterTAP 1.8.0.** Semua kombinasi opsi konfigurasi telah diuji. Opsi bertipe
"True/False" (LSRRO, BSM2-P) di WaterTAP 1.8.0 terbaca keliru sehingga pilihan "False" diabaikan; aplikasi ini
membacanya sebagai boolean sungguhan. Pilihan yang selalu gagal karena bug fungsi export WaterTAP (LSRRO tanpa
pressure drop, NF dengan bypass, OARO 1 tahap) tidak ditampilkan. Saat simulasi dijalankan hanya input yang
diubah pengguna yang ditulis ke model; bila solver gagal, input digeser bertahap dari solusi sebelumnya
(kontinuasi), dan bila tetap gagal model dikembalikan ke kondisi semula.

**Ion exchange tidak dipakai di rantai.** Pada salinitas air laut, resin penukar ion cepat jenuh oleh Mg²⁺ dan
Na⁺ yang konsentrasinya ratusan kali lipat Ca²⁺, sehingga tidak praktis. Fungsi pelunakan (*softening*) sudah
dijalankan oleh tahap NF.
"""
)

st.header("3. Merangkai tahap (rantai berurutan)")
st.markdown(
    """
Tahap dihitung **berurutan** sesuai susunan pengguna: aliran keluar satu tahap menjadi umpan tahap berikutnya.
Aliran yang diteruskan ditentukan jenis model: unit **pretreatment** dan **NF** meneruskan air terolah/permeat
(limbah/konsentratnya dibuang), sedangkan **RO, LSRRO, OARO, ED, MD, MVC, dan kristalisator** meneruskan
konsentrat/brine karena garamnya yang dipekatkan (air tawarnya menjadi produk). Antar tahap dibawa laju massa
**air**, **TDS**, dan **TSS** (kg/jam) serta **komposisi ion relatif** air laut (diperbarui oleh NF).

* Unit pretreatment memakai model **zero-order** WaterTAP (paket properti H₂O + TDS + TSS, biaya
  `ZeroOrderCosting` dengan definisi studi kasus *Seawater RO Desalination*, USD 2018): koagulasi-flokulasi
  (dosis alum & polimer, volume bak dari waktu tinggal, daya dari gradien kecepatan G), clarifier, UF, serta
  antiscalant + cartridge filter. Parameter recovery, penyisihan, energi, dan kurva biaya diambil dari database
  WaterTAP (`watertap/data/techno_economic/*.yaml`). Garam terlarut lolos: fraksi TDS ke limbah = 1 − recovery air,
  sehingga konsentrasi TDS air terolah sama dengan umpan.
* Model membran WaterTAP tidak menghitung fouling; bila TSS umpan membran > 1 mg/L aplikasi memberi peringatan
  agar pretreatment ditambahkan.

* NF memakai model multi-ion (Na⁺, K⁺, Ca²⁺, Mg²⁺, SO₄²⁻, HCO₃⁻, Cl⁻); Cl⁻ dapat dihitung dari neraca muatan.
* Setelah NF, model hanya mengenal TDS (dianggap NaCl untuk paket properti NaCl, atau TDS untuk paket air laut).
  Komposisi ion relatif dianggap tetap dan dipakai untuk menghitung NaCl yang dapat mengkristal serta kemurnian.
* Model NF memakai densitas konstan 1000 kg/m³; konsentrasi umpan NF dikoreksi agar rasio TDS/air sama persis
  dengan aliran masuk sehingga neraca massa tertutup.
* Daur ulang antar tahap tidak dimodelkan dan rantai tidak dioptimasi secara bersamaan.
"""
)

st.header("4. Skala plant: modul identik paralel")
st.markdown(
    """
Flowsheet WaterTAP dikalibrasi pada debit acuan tertentu dan sering gagal konvergen jauh dari debit itu.
Karena itu setiap tahap disolve pada **debit acuan WaterTAP** lalu besaran ekstensif (debit, luas, daya,
biaya) dikalikan **faktor skala** = rasio debit air umpan sebenarnya terhadap debit air model. Secara fisik ini
setara dengan memasang modul identik secara paralel. Untuk RO 0D telah diverifikasi bahwa SEC, LCOW,
luas/debit, dan daya/debit identik hingga 6 angka desimal untuk debit 0,36; 3,6; dan 36 m³/jam yang disolve
langsung.

Pengecualian: **kristalisator** dan **unit pretreatment zero-order** disolve langsung pada debit per train
karena korelasi biaya kapitalnya memiliki skala ekonomi (eksponen < 1).

Karena seluruh rantai linear terhadap debit, kapasitas plant dihitung dari target produksi:
"""
)
st.latex(r"Q_{\text{air laut}} = Q_{\text{basis}}\cdot\frac{\dot m_{\text{NaCl, target}}}{\dot m_{\text{NaCl, basis}}},\qquad"
         r"N_{\text{train}} = \left\lceil \frac{Q_{\text{air laut}}}{Q_{\text{per train}}} \right\rceil")
st.markdown(
    """
**Flowchart.** Tab *Flowchart* menggambar alur plant (setiap tahap = tumpukan N train) dan flowchart rinci tiap
tahap. Flowchart rinci dibangkitkan dari model yang benar-benar dipakai menghitung: simpul = blok unit model,
panah = `Arc` (`pyomo.network`) flowsheet WaterTAP, angka panah = aliran pada blok state port asalnya. Model tanpa
diagram resmi WaterTAP (zero-order, MVC, kristalisator, ED, MD) tetap tergambar karena sambungannya dibaca dari model;
tambak surya & kristalisasi sederhana digambar dari logika neraca massanya. Angka di dalam train = nilai basis × F/N
(beban tiap train, F = kebutuhan plant dalam satuan train-basis); jumlah pressure vessel dan unit PX memakai rumus
Excel perhitungan (elemen 8″ 37 m²; 7 elemen/PV RO, 6 elemen/PV NF; PX 68 m³/jam per unit).

**Gambar proses (PFD).** Tampilan bawaan tab *Flowchart* menggambar topologi yang sama sebagai drawing: simbol
equipment standar (pompa, membran, turbin/ERD, pressure exchanger, evaporator, kristalisator, bak, tangki dosing),
garis berwarna menurut fluida, dan garis energi putus-putus dari ERD ke pompa tekanan tinggi. Posisi disusun otomatis
sebagai graf berlapis: aliran balik (brine ke PX, resirkulasi) = panah menuju simbol yang lebih dekat ke umpan; kolom =
jalur terpanjang dari umpan; urutan dalam kolom meminimalkan persilangan; tinggi tiap simbol = median berbobot posisi
tetangganya dengan jarak minimum (regresi isotonik). Tag berakhiran A~T menandai jumlah train identik.
"""
)

st.header("5. Kontinuasi (menggeser model ke kondisi target)")
st.markdown(
    """
Setiap model dibangun pada kondisi bawaan WaterTAP (pasti konvergen), lalu variabel umpan dan input yang diubah
pengguna **digeser bertahap** dari nilai awal ke nilai target. Pada setiap langkah model disolve; bila gagal,
keadaan dikembalikan ke *snapshot* terakhir yang berhasil dan ukuran langkah dibagi dua (adaptif). Berbeda dengan
utilitas *homotopy* IDAES, cara ini juga bekerja untuk flowsheet berbentuk **optimasi** (derajat kebebasan > 0),
seperti LSRRO, OARO, dan MVC yang meminimalkan LCOW.

Pada parameter sweep, model tiap tahap disimpan di memori (*warm start*) sehingga titik berikutnya dicapai
dengan kontinuasi dari titik sebelumnya; titik dikunjungi berurutan "ular" agar jarak antar titik kecil.
"""
)

st.header("6. Kalibrasi NF untuk air laut")
kat = fu.baca_katalog("NF_LAUT") or {}
rej = [(e["name"].split(" ")[0], e["value"]) for e in kat.get("exports", []) if e["name"].endswith("obs. rejection")]
st.markdown(
    """
Flowsheet NF-DSPM-DE bawaan WaterTAP memakai parameter membran NF270 yang dikalibrasi untuk air payau. Pada
salinitas air laut, parameter bawaan menghasilkan rejeksi yang tidak realistis (misalnya rejeksi Mg²⁺ negatif)
karena efek eksklusi Donnan tertutupi kekuatan ion yang tinggi. Mode rantai memakai NF dalam **mode simulasi**
(tekanan dan recovery di-fix) dengan **jari-jari pori 0,40 nm** dan muatan membran −50 mol/m³ (ASUMSI hasil
kalibrasi), sehingga rejeksi berada pada rentang tipikal NF air laut:
"""
)
if rej:
    st.dataframe(pd.DataFrame([{"Ion": i, "Rejeksi teramati (model, 30 bar, recovery 50 %)": round(v, 3)} for i, v in rej]),
                 hide_index=False, width="content")

st.header("7. Ekonomi dan lingkungan")
st.markdown("Biaya WaterTAP (USD, tahun dasar model) dikonversi dengan kurs. Untuk setiap tahap *i*:")
st.latex(r"\text{CRF} = \frac{i(1+i)^n}{(1+i)^n-1}")
st.latex(r"""C_{\text{tahunan}} = \text{CRF}\cdot\sum_i \text{CAPEX}_i
         + E_{\text{listrik}}\cdot\text{tarif} + \sum_i \text{OPEX}_{\text{lain},i}""")
st.latex(r"""\text{Biaya per ton} = \frac{C_{\text{tahunan}}}{\dot m_{\text{NaCl}}},\qquad
         \text{Biaya bersih per ton} = \frac{C_{\text{tahunan}} - V_{\text{air}}\cdot p_{\text{air}}}{\dot m_{\text{NaCl}}}""")
st.latex(r"""\text{Payback} = \frac{\text{CAPEX}}{\text{Pendapatan} - \text{OPEX}},\qquad
         \text{CO}_2 = E_{\text{listrik}}\,f_{\text{listrik}} + E_{\text{panas}}\,f_{\text{panas}}""")
st.markdown(
    """
WaterTAP menghitung OPEX = biaya tetap (perawatan, tenaga kerja, penggantian membran) + Σ biaya aliran
(listrik, uap, bahan kimia) × faktor utilisasi bawaan model. Aplikasi memisahkannya: **listrik** dihitung ulang
dari daya × jam operasi plant × tarif Rupiah; **biaya aliran lain** (mis. uap kristalisator) dihitung per jam
operasi × jam operasi plant; **biaya tetap** diambil apa adanya. Dengan begitu jam operasi, kurs, tarif, dan
harga dapat diubah tanpa simulasi ulang. Biaya dihitung tanpa skala ekonomi antar train (konservatif).
"""
)

st.header("8. Kristalisasi, kemurnian, dan tambak surya")
st.markdown("NaCl yang dapat mengkristal dibatasi oleh Na⁺ atau Cl⁻ yang tersedia:")
st.latex(r"""\dot m_{\text{NaCl, tersedia}} = \dot m_{\text{TDS}}\cdot \min\!\left(\frac{w_{\text{Na}}}{M_{\text{Na}}},
         \frac{w_{\text{Cl}}}{M_{\text{Cl}}}\right) M_{\text{NaCl}},\qquad
         \dot m_{\text{kristal}} = Y\cdot \dot m_{\text{NaCl, tersedia}}""")
st.markdown("Perkiraan kemurnian (% berat kering) menganggap gipsum ikut mengendap dan sebagian cairan induk menempel:")
st.latex(r"""\text{Kemurnian} = \frac{\dot m_{\text{kristal}}}{\dot m_{\text{kristal}} + \dot m_{\text{gipsum}}
         + \phi\,\dot m_{\text{kristal}}\,\frac{\dot m_{\text{non-NaCl}}}{\dot m_{\text{bittern}}}}""")
st.markdown("Tambak surya (model sederhana, bukan WaterTAP) menghitung luas dari laju evaporasi bersih:")
st.latex(r"A = \frac{\dot V_{\text{uap}}\;[\text{m}^3/\text{jam}]\cdot t_{\text{operasi}}\;[\text{jam/tahun}]}"
         r"{e_{\text{bersih}}\;[\text{m/tahun}]\cdot\eta}")
st.caption("Brine dihasilkan selama jam operasi plant, sedangkan tambak menguapkan sepanjang tahun "
           "(brine ditampung), sehingga volume tahunan memakai jam operasi plant.")

st.header("9. Validasi dan pengujian")
st.markdown(
    """
* **Dibandingkan dengan hasil WaterTAP 1.8.0 sebelumnya** (skrip pengguna): LSRRO 3 tahap, umpan 66 g/L,
  recovery ±60 % → SEC 9,60 kWh/m³ (sebelumnya 9,86) dan brine 163 g/L (167); MVC umpan ±0,15 → brine 0,26
  → SEC 24,9 kWh/m³ (25,7).
* **Invariansi skala RO** terverifikasi hingga 6 desimal (bagian 4).
* **Neraca massa** diperiksa otomatis setiap run; pada skenario default galat < 0,001 %.
* **Excel perhitungan equipment** (halaman Rantai Proses → *Buat Excel perhitungan*) menuliskan ulang persamaan tiap
  tahap sebagai rumus Excel: unit pretreatment zero-order (recovery/penyisihan, daya rapid mix & flokulator, dosis bahan kimia, kurva biaya), neraca ion NF, fluks solution-diffusion RO di ujung masuk/keluar, neraca daur ulang LSRRO
  n tahap, kompresor & evaporator MVC (LMTD Chen), neraca entalpi dan ukuran kristalisator, serta costing WaterTAP.
  Parameter hasil solver/optimasi (rejeksi ion NF, tekanan & luas optimum, polarisasi konsentrasi) diambil dari model.
  Hasil utama Excel berselisih < 1 % dari aplikasi; ini juga diuji otomatis untuk kasus default dan kasus yang diubah.
* **Pengujian otomatis** (pytest) dijalankan di GitHub Actions pada setiap perubahan kode: model, rantai penuh,
  model alternatif, sweep/tornado, laporan PDF, Excel perhitungan, terjemahan, dan semua halaman aplikasi.
"""
)

st.header("10. Batasan dan pengembangan lanjutan")
st.markdown(
    """
* Hasil untuk tahap **screening/studi kelayakan awal**, bukan desain detail.
* Rantai berurutan tanpa daur ulang dan tanpa optimasi lintas tahap.
* Model setelah NF hanya mengenal TDS/NaCl; presipitasi CaSO₄/Mg tidak dimodelkan secara termodinamika.
* ED satu stack dan MD dengan pemanas listrik bersifat pembanding; MD layak bila tersedia panas buangan.
* Biaya dalam USD tahun dasar model tanpa koreksi inflasi; tanpa skala ekonomi antar train.
* Nilai ekonomi, faktor emisi, parameter tambak, dan kemurnian adalah ASUMSI yang perlu diganti data lokasi.

Ide pengembangan: optimasi lintas tahap, daur ulang diluat/kondensat, model presipitasi multi-garam
(mis. dengan Reaktoro), dan kalibrasi NF dengan data uji membran sebenarnya.
"""
)

st.header("11. Referensi")
st.markdown(
    """
* WaterTAP — National Alliance for Water Innovation (NAWI), https://github.com/watertap-org/watertap (BSD-3-Clause).
* IDAES Process Modeling Framework — https://idaes.org.
* Pyomo — Python Optimization Modeling Objects — https://www.pyomo.org.
* IPOPT — Interior Point Optimizer — https://github.com/coin-or/Ipopt.
* Streamlit — https://streamlit.io.
"""
)
