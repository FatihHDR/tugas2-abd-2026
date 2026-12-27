# Panduan Dataset — Chicago Crimes (Kriminalitas & Keamanan Publik)

Folder ini untuk dataset dashboard **SafeScope Chicago**. Data mentah dan hasil
olahan berukuran besar **tidak di-commit** (sudah masuk `.gitignore`); Parquet
marts dipublikasikan di HuggingFace Datasets.

---

## Informasi Dataset Kelompok

- **Nama Dataset:** Crimes — 2001 to Present (Chicago Police Department / CPD CLEAR)
- **Sumber Data:** Chicago Data Portal — https://data.cityofchicago.org/Public-Safety/Crimes-2001-to-Present/ijzp-q8t2
- **Endpoint SODA API:** `https://data.cityofchicago.org/resource/ijzp-q8t2.csv`
- **Referensi sumber:** https://github.com/nikmarch/open-data-duck/issues/723
- **Ukuran File Mentah:** ±8,7 juta baris; hasil unduhan nyata 8.704.885 baris (2001-01-01 s.d. 2026-12-18), Parquet mentah ±318 MB, Parquet bersih intermediate ±350 MB, marts olahan ±4,1 MB
- **Jumlah Baris:** 8.704.885 baris (memenuhi syarat >1 juta baris / >500 MB)
- **Format File:** CSV via SODA API → Parquet
- **Dimensi Waktu:** 2001-01-01 s.d. data terbaru; diperbarui harian
- **Grain:** 1 baris = 1 insiden dilaporkan (pembunuhan 1 baris per korban); alamat dipotong ke level blok, koordinat digeser acak dalam blok yang sama

### Lisensi, Atribusi, dan Disclaimer

- Lisensi: City of Chicago Data Portal Terms of Use (`license_url`: https://www.chicago.gov/city/en/narr/foia/data_disclaimer.html).
- Atribusi: Chicago Police Department, "Crimes - 2001 to Present", City of Chicago Data Portal (https://www.chicagopolice.org/data-statistics/).
- Sertakan disclaimer City of Chicago; jangan menyiratkan endorsement City.
- Data adalah laporan kepolisian **preliminer**, bukan statistik resmi UCR/NIBRS, dan dapat berubah pasca-fakta.

---

## Instruksi Pengunduhan & Penyiapan Data

Jalankan dari akar repositori (Python 3.12, dependencies di `requirements.txt`):

```bash
# 1) Unduh CSV SODA API bertahap per bulan -> data/raw/*.parquet (gitignored)
python scripts/unduh_data.py --mulai 2001-01-01 --selesai 2027-01-01 --output data/raw

# Contoh uji cepat satu bulan:
python scripts/unduh_data.py --mulai 2024-01-01 --selesai 2024-02-01 --output data/raw

# 2) Bersihkan, validasi, dedupe, dan bentuk Parquet marts -> data/processed/
python src/pipeline.py --raw "data/raw/*.parquet" --processed data/processed --intermediate data/intermediate

# 3) Latih model klasifikasi arrest (split waktu) -> output model di data/processed/
python src/model.py --input data/intermediate/crimes_clean.parquet --output data/processed
```

Catatan:

- `scripts/unduh_data.py` memakai DuckDB + `httpfs`, request SODA dibatasi `$limit=50000`, `$order=id`, `$offset`, dan `$where` half-open `date>='…' AND date<'…'`. Gunakan `--lewati-ada` agar partisi yang sudah terunduh dilewati.
- `src/pipeline.py` idempoten; keluar dengan kode ≠ 0 (ValueError) jika aturan validasi gagal.
- Folder `data/raw/`, `data/intermediate/`, `data/processed/` semuanya gitignored.

### Publikasi ke HuggingFace Datasets

```bash
pip install -U huggingface_hub
hf auth login   # token Write, jangan ditulis di kode/commit
hf upload HaydenHDR/chicago-crimes-safety data/processed . --repo-type dataset \
  --commit-message "Upload Parquet marts SafeScope Chicago"
```

Dataset: https://huggingface.co/datasets/HaydenHDR/chicago-crimes-safety

Dashboard membaca marts lewat `hf://datasets/HaydenHDR/chicago-crimes-safety/<nama_mart>.parquet` (lihat `src/queries.py`; default `DEFAULT_DATASET_BASE` sudah menunjuk ke dataset ini, bisa dioverride env/secret `HF_DATASET_BASE` atau argumen `buat_koneksi`). Seluruh file marts berada di **root** dataset (sejajar `README.md`).

---

## Skema Struktur Kolom Data

### Tabel bersih (`data/intermediate/crimes_clean.parquet`)

| Nama Kolom | Tipe Data | Deskripsi Makna Bisnis |
|------------|:---------:|------------------------|
| `id` | VARCHAR | Id unik insiden (kunci dedupe) |
| `case_number` | VARCHAR | Nomor laporan kasus |
| `date` | TIMESTAMP | Waktu kejadian |
| `primary_type` | VARCHAR | Jenis kejahatan utama (`UNKNOWN` bila kosong) |
| `description` | VARCHAR | Deskripsi kejahatan |
| `iucr` | VARCHAR | Kode kejahatan Illinois |
| `fbi_code` | VARCHAR | Kode kategori gaya NIBRS/FBI |
| `location_description` | VARCHAR | Deskripsi lokasi (bukan alamat lengkap) |
| `arrest` | BOOLEAN | Apakah ada penangkapan |
| `domestic` | BOOLEAN | Apakah insiden domestik |
| `beat` | VARCHAR | Beat kepolisian (`UNKNOWN` bila kosong) |
| `district` | VARCHAR | District kepolisian (`UNKNOWN` bila kosong) |
| `ward` | INTEGER | Ward kota (boleh null) |
| `community_area` | VARCHAR | Community area (`UNKNOWN` bila kosong) |
| `latitude` | DOUBLE | Lintang (null jika di luar bounding box Chicago) |
| `longitude` | DOUBLE | Bujur (null jika di luar bounding box Chicago) |
| `year` | INTEGER | Tahun kejadian |
| `updated_on` | TIMESTAMP | Waktu pembaruan terakhir |

### Parquet marts (`data/processed/`, diunggah ke HF)

| Mart | Kolom | Fungsi |
|------|-------|--------|
| `incidents_fact.parquet` | `month`, `primary_type`, `community_area`, `district`, `arrest`, `domestic`, `incidents` | Fakta agregat bulanan; sumber KPI, tren, distribusi, wilayah, model |
| `hourly_pattern.parquet` | `day_of_week` (ISO 1–7), `hour` (0–23), `primary_type`, `community_area`, `district`, `arrest`, `domestic`, `incidents` | Heatmap jam × hari (filter bulan diabaikan) |
| `map_grid.parquet` | `lat_bin`, `lon_bin` (grid 0.01°), `community_area`, `district`, `primary_type`, `arrest`, `domestic`, `incidents` | Peta sebaran agregat (filter bulan diabaikan) |
| `model_metrics.parquet` | `model`, `metric`, `value` | Metrik evaluasi model (ROC-AUC, F1, precision, recall, n_latih, n_uji, n_fitur) |
| `model_predictions_monthly.parquet` | `month`, `actual`, `predicted` | Aktual vs prediksi jumlah penangkapan bulanan pada data uji |
| `model_feature_importance.parquet` | `feature`, `importance` | Kontribusi fitur (jumlah absolut koefisien) |

Model juga disimpan sebagai `data/processed/model_arrest.joblib` (joblib berisi model
`LogisticRegression`, encoder, scaler, daftar fitur, dan metadata cutoff) untuk reproduksi
atau prediksi ulang. File ini ikut terunggah bila folder `data/processed/` diunggah ke HF.

---

## Aturan Kualitas & Validasi (`src/pipeline.py`)

- Buang baris dengan `id` kosong atau `date` null.
- Dedupe `id` memakai `updated_on` terbaru (fallback `date`).
- Nilai kosong pada `primary_type`, `district`, `community_area`, `beat` → `UNKNOWN`; `arrest`/`domestic` null → `FALSE`.
- Koordinat di luar bounding box Chicago (lat 41.6–42.2, lon -88.0 s.d. -87.4) → `NULL`.
- Validasi gagal dengan jelas bila: tabel kosong, id kosong/duplikat, tanggal kosong, flag null, wilayah/jenis kosong, koordinat invalid, tanggal sebelum 2001-01-01, atau tanggal masa depan.

## Sampel Validasi Terpinned

Uji cepat pada **community_area `'32'` (Loop), Januari 2024** (read-only, nilai dari sumber):

- 692 insiden, 21 jenis kejahatan, 161 penangkapan, 31 insiden domestik.
- Top jenis: THEFT 256, DECEPTIVE PRACTICE 104, BATTERY 91.

Hasil pipeline/query untuk sampel ini juga sudah cocok (CA 32 Januari 2024:
692 insiden, 161 penangkapan, 31 domestik). Data penuh yang diproses:
8.704.885 insiden, 2.169.496 penangkapan (24,92%), 1.508.223 domestik (17,33%);
model `arrest` ROC-AUC 0,789 / F1 0,495.
