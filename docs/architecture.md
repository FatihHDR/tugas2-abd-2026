# Dokumen Arsitektur & Pitch Proposal Produk Data (Phase 1)

**Mata Kuliah:** Analisis Big Data  
**Target Check-in:** Pertemuan 10 (Diumumkan Pertemuan 8, repositori dibagikan Pertemuan 9)  
**Nama Tim:** SafeScope Chicago  
**Topik / Judul Produk Data:** SafeScope Chicago — Dashboard Kriminalitas & Keamanan Publik  

---

## 1. Problem Statement & Sasaran Pengguna (The Pitch)

### 1.1 Latar Belakang Masalah
Data insiden kriminalitas yang dilaporkan Chicago Police Department (CPD) tersedia
publik melalui Chicago Data Portal, tetapi volumenya sangat besar (±8,7 juta baris
sejak 2001, diperbarui harian) sehingga tidak praktis dieksplorasi manual. Pengguna
membutuhkan cara cepat untuk melihat pola waktu, sebaran wilayah, jenis kejahatan,
tingkat penangkapan, dan insiden domestik. Karena itu data besar ini perlu disajikan
lewat dashboard interaktif yang membaca Parquet marts di HuggingFace Datasets melalui
DuckDB, sehingga eksplorasi tetap ringan dan hemat memori.

### 1.2 Target Pengguna (Target Audience)
- **Analis keamanan publik / perencana kota** yang memantau hotspot dan tren.
- **Peneliti / jurnalis data** yang butuh eksplorasi dan verifikasi angka agregat.
- **Masyarakat umum** yang ingin memahami tren kejahatan di tingkat community area
  (bukan alamat/blok individual).

### 1.3 Nilai Tambah & Wawasan Utama
Pengguna dapat memfilter rentang tanggal, jenis kejahatan, community area/district,
serta flag penangkapan/domestik untuk melihat KPI, tren bulanan dengan moving average,
Top-10 jenis kejahatan, heatmap jam × hari, sebaran wilayah/peta grid, tingkat
penangkapan per district, serta hasil model klasifikasi `arrest` (ROC-AUC, F1,
aktual vs prediksi, feature importance). Minimal lima narasi insight berangka dan
pembahasan etika/UU PDP disajikan langsung di dashboard untuk mendukung keputusan
berbasis data secara bertanggung jawab.

---

## 2. Sumber Dataset & Skala Data

| Parameter | Keterangan |
|-----------|------------|
| **Nama Dataset** | Crimes — 2001 to Present (Chicago Police Department / CPD CLEAR system) |
| **Sumber Resmi** | Chicago Data Portal — https://data.cityofchicago.org/Public-Safety/Crimes-2001-to-Present/ijzp-q8t2 |
| **Format Awal** | CSV via Socrata Open Data (SODA) API — `https://data.cityofchicago.org/resource/ijzp-q8t2.csv` |
| **Ukuran Data** | ±8,7 juta baris (8.698.204 baris per 2026-12-14), memenuhi syarat >1 juta baris |
| **Dimensi Waktu / Temporal** | 1 Januari 2001 s.d. data terbaru, diperbarui harian |
| **Fitur / Kolom Kunci** | `date`, `primary_type`, `description`, `iucr`, `fbi_code`, `arrest`, `domestic`, `community_area`, `district`, `beat`, `ward`, `latitude`, `longitude`, `year`, `updated_on` |

Catatan penting dataset:

- **Grain:** 1 baris = 1 insiden dilaporkan (pembunuhan 1 baris per korban); alamat dipotong ke level blok, koordinat digeser acak dalam blok yang sama.
- **Lisensi & atribusi:** City of Chicago Data Portal Terms of Use; atribusi Chicago Police Department; sertakan disclaimer City dan jangan menyiratkan endorsement.
- **Kualitas data:** data kepolisian preliminer (bukan statistik resmi UCR/NIBRS), dapat berubah pasca-fakta (reklasifikasi/penangkapan menyusul). SODA default membatasi 1.000 baris sehingga ekstraksi wajib memakai filter tanggal half-open (`>=` dan `<`), `$order=id`, `$limit`, dan `$offset`; kolom geografi teks (`community_area`, `district`, `beat`) harus dikutip di SoQL.

---

## 3. Diagram Arsitektur Data & Aliran Informasi

```mermaid
flowchart TD
    A[SODA API Chicago Crimes ~8.7M baris] -->|scripts/unduh_data.py: unduh per partisi bulan dengan $select, $where, $order, $limit, $offset| B[data/raw/*.parquet - lokal, gitignored]
    B --> C[src/pipeline.py: DuckDB validasi, bersih, dedupe, agregasi]
    C --> D[data/intermediate/crimes_clean.parquet]
    C --> E[data/processed/: Parquet marts -> incidents_fact, hourly_pattern, map_grid]
    D --> F[src/model.py: scikit-learn klasifikasi arrest]
    F --> E2[model_metrics, model_predictions_monthly, model_feature_importance]
    E -->|hf upload| G[HuggingFace Datasets]
    E2 -->|hf upload| G
    G -->|read_parquet hf://| H[DuckDB berparameter ? di src/queries.py]
    H -->|@st.cache_data| I[Streamlit cache layer]
    I --> J[app.py: sidebar filters, KPI, Plotly/Altair charts, insight]
```

---

## 4. Rencana Pemrosesan Data & Strategi Caching

### 4.1 Peran DuckDB (SQL Engine)
- **Ekstraksi & penyimpanan:** DuckDB + `httpfs` membaca endpoint SODA CSV per partisi waktu (`read_csv_auto`), menormalisasi tipe, lalu menulis Parquet ke `data/raw/`; data mentah tidak pernah di-commit.
- **Pembersihan & agregasi:** `read_parquet('data/raw/*.parquet')` diproses in-process: buang baris tanpa `id`/`date`, dedupe `id` dengan `row_number() OVER (PARTITION BY id ORDER BY updated_on DESC)`, validasi koordinat Chicago, lalu agregasi ke Parquet marts.
- **Query dashboard:** `src/queries.py` membuat view atas `hf://datasets/<user>/<dataset>/<mart>.parquet` dan menjalankan kueri berparameter (`?`) untuk KPI, tren bulanan, top jenis kejahatan, sebaran wilayah, heatmap jam × hari, grid peta, serta output model. DuckDB hanya mengembalikan hasil ringkas ke Streamlit.

### 4.2 Peran Polars (Transformasi Data)
- Mengonversi hasil DuckDB ke Polars (`.pl()` / `pl.from_arrow`) untuk kompatibilitas lintas versi.
- Transformasi lanjutan di dashboard/model: moving average (`rolling_mean`), deteksi pencilan IQR, fitur waktu (jam, hari, bulan, tahun), serta pemilihan fitur dan agregasi prediksi bulanan.

### 4.3 Strategi Optimasi Memori & Caching Streamlit
- Dataset mentah ~8,7 juta baris **tidak** dimuat ke memori Streamlit Community Cloud (~1 GB). Yang dibaca dashboard hanya Parquet marts agregat berukuran ribuan–ratusan ribu baris dari HuggingFace Datasets via `hf://`.
- Koneksi DuckDB dan view dibuat sekali dengan `@st.cache_resource`; hasil kueri per kombinasi filter di-cache dengan `@st.cache_data` (TTL bila perlu).
- Pipeline menulis marts ringan yang mendukung filter global (waktu, jenis kejahatan, wilayah, flag arrest/domestic); data mentah & intermediate berada di folder gitignored.
- Model dilatih offline dengan split berbasis waktu dan sampling terbatas (strategi hemat memori); output berupa Parquet kecil untuk dashboard.

---

## 5. Rencana Tampilan Dashboard (Wireframe & Fitur UI)

1. **Header & Key Metrics KPI:**
   - Header SafeScope Chicago dengan badge sumber data (HF/lokal), periode, total insiden terfilter, dan jumlah marts.
   - 4 kartu metrik (`st.metric`): Total insiden (sesuai metrik terpilih), Tingkat Penangkapan (%), Insiden Domestik (%), Jenis Kejahatan Teratas.
2. **Filter Interaktif (Sidebar):**
   - Rentang tanggal (date range), jenis kejahatan (`primary_type` multiselect),
     community area & district (multiselect), checkbox Hanya Penangkapan dan Hanya
     Insiden Domestik, plus tombol Reset Filter. Semua filter diteruskan sebagai
     parameter ke kueri DuckDB `?` di `src/queries.py` dan di-cache `@st.cache_data`.
3. **Panel Visualisasi Utama (Tab):**
   - **Tab 1 — Tren & Waktu:** line chart tren bulanan dengan moving average 3 bulan
     (Polars) + heatmap jam × hari (ISO 1–7).
   - **Tab 2 — Distribusi:** Top-10 jenis kejahatan (bar horizontal) dan donut
     komposisi insiden domestik vs non-domestik.
   - **Tab 3 — Peta & Wilayah:** bar Top-15 community area, peta sebaran grid 0,01°
     (scatter_map OSM, dengan fallback bar), dan bar tingkat penangkapan per district.
   - **Tab 4 — Model ML:** kartu metrik ROC-AUC/F1/Precision/Recall, grafik aktual vs
     prediksi penangkapan bulanan, feature importance, serta catatan keadilan model.
   - **Tab 5 — Insight & Etika:** minimal 5 narasi insight berangka yang dihitung dari
     hasil query, ditambah penjelasan etika data, disclaimer CPD, dan UU PDP.
4. **Penanganan Hasil Kosong:** setiap chart menampilkan `st.info`/`st.warning` bila
   kombinasi filter tidak menghasilkan data, bukan error.

---

## 6. Pembagian Tugas & Tanggung Jawab Anggota Tim

Setiap anggota memegang satu peran, dan nilai perorangan dihitung dari rubrik peran tersebut (lihat bagian **Penilaian** di `README.md`). Kelompok 2 orang: Anggota 1 merangkap **Repo & Deploy Maintainer**.

| Anggota Tim | Peran | Tanggung Jawab Utama di Phase 1 - 4 |
|-------------|-------|-------------------------------------|
| Fatahillah Al-Fatih (`@FatihHDR`) | Data Backend + Repo & Deploy Maintainer | `scripts/unduh_data.py`, `src/pipeline.py`, `src/queries.py`, `src/model.py`, `tests/`, `data/README.md`, `.github/`, branch protection & review PR, CI, `Dockerfile`, `requirements.txt`, deploy Streamlit Community Cloud, cron, `README.md`, rilis `v1.0` |
| Zamzam (`@KingITIP`) | Aplikasi Frontend | `app.py`, `.streamlit/config.toml`: filter sidebar, KPI, visualisasi Plotly/Altair, caching, narasi insight, tata letak |
