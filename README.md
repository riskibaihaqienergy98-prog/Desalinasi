# Desalination Plant Simulator

Aplikasi web Streamlit untuk mensimulasikan rantai produksi garam dan air tawar
dari air laut — **NF → SWRO → LSRRO → MVC/Kristalisasi → NaCl** — berbasis model
[WaterTAP](https://github.com/watertap-org/watertap) 1.8.0.

> Status: **v0.1 — Tahap 1 (fondasi & uji deploy)**. Saat ini tersedia halaman
> uji model *RO with energy recovery* untuk memastikan WaterTAP dan solver IPOPT
> berjalan di server.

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
- **Password** tidak pernah disimpan di repo; hanya di `.streamlit/secrets.toml`
  (lokal, di-*ignore*) dan di Secrets Streamlit Cloud.

## Kredit

Model proses dari **WaterTAP** (National Alliance for Water Innovation, BSD-3-Clause)
dan **IDAES**. Aplikasi ini memakai WaterTAP sebagai pustaka tanpa mengubah kodenya.
