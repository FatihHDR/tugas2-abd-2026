"""Kueri DuckDB berparameter dan transformasi Polars untuk dashboard SafeScope Chicago.

Marts Parquet dibaca dari HuggingFace Datasets lewat protokol ``hf://``. Fungsi
query menerima objek filter dengan kunci opsional:

- ``tanggal_mulai`` / ``tanggal_selesai``: batas bulan (``YYYY-MM-DD``, inklusif)
- ``primary_types``: daftar jenis kejahatan (``primary_type``)
- ``community_areas``: daftar community area
- ``districts``: daftar district
- ``arrest``: boolean (True/False) atau None
- ``domestic``: boolean atau None
"""

from __future__ import annotations

import os
from typing import Any, Mapping, Sequence

import duckdb
import polars as pl

DEFAULT_DATASET_BASE = "hf://datasets/HaydenHDR/chicago-crimes-safety"

MART_FILES = {
    "incidents_fact": "incidents_fact.parquet",
    "hourly_pattern": "hourly_pattern.parquet",
    "map_grid": "map_grid.parquet",
    "model_metrics": "model_metrics.parquet",
    "model_predictions_monthly": "model_predictions_monthly.parquet",
    "model_feature_importance": "model_feature_importance.parquet",
}

CORE_MARTS = ("incidents_fact", "hourly_pattern", "map_grid")


def _escape_sql(teks: str) -> str:
    return teks.replace("'", "''")


def _ke_polars(
    con: duckdb.DuckDBPyConnection, sql: str, params: Sequence[Any] | None = None
) -> pl.DataFrame:
    daftar = list(params or [])
    try:
        relasi = con.sql(sql, params=daftar)
        try:
            return relasi.pl()
        except AttributeError:
            return pl.from_arrow(relasi.arrow())
    except TypeError:
        hasil = con.execute(sql, daftar)
        if hasattr(hasil, "to_arrow_table"):
            return pl.from_arrow(hasil.to_arrow_table())
        if hasattr(hasil, "fetch_arrow_table"):
            return pl.from_arrow(hasil.fetch_arrow_table())
        return pl.from_arrow(hasil.arrow())


def buat_koneksi(
    dataset_base: str | None = None, token: str | None = None
) -> duckdb.DuckDBPyConnection:
    """Membuat koneksi DuckDB dengan view atas Parquet marts.

    Args:
        dataset_base: Prefix lokasi marts, misal ``hf://datasets/<user>/<dataset>``
            atau direktori lokal ``data/processed``. Bila None, memakai env
            ``HF_DATASET_BASE`` lalu fallback ke ``DEFAULT_DATASET_BASE``.
        token: Token HuggingFace opsional untuk dataset privat.
    """
    basis = (
        dataset_base
        or os.environ.get("HF_DATASET_BASE")
        or DEFAULT_DATASET_BASE
    ).rstrip("/")
    con = duckdb.connect()
    if basis.startswith("hf://"):
        try:
            con.execute("INSTALL httpfs; LOAD httpfs;")
        except Exception:
            pass
        if token:
            aman = _escape_sql(token)
            try:
                con.execute(
                    f"CREATE OR REPLACE SECRET safescope_hf "
                    f"(TYPE HUGGINGFACE, TOKEN '{aman}')"
                )
            except Exception:
                pass
    for nama_tabel, nama_berkas in MART_FILES.items():
        lokasi = f"{basis}/{nama_berkas}"
        try:
            con.execute(
                f"CREATE OR REPLACE TABLE {nama_tabel} AS "
                f"SELECT * FROM read_parquet('{_escape_sql(lokasi)}')"
            )
        except Exception:
            if nama_tabel in CORE_MARTS:
                raise
    return con


def _normalisasi_daftar(nilai: Any) -> list[str]:
    if nilai is None:
        return []
    if isinstance(nilai, str):
        return [nilai]
    return [str(item) for item in nilai]


def _bangun_where(
    filter: Mapping[str, Any] | None, dukung_bulan: bool = True
) -> tuple[str, list[Any]]:
    f = filter or {}
    kondisi: list[str] = []
    params: list[Any] = []

    if dukung_bulan:
        if f.get("tanggal_mulai") not in (None, ""):
            kondisi.append("month >= date_trunc('month', CAST(? AS DATE))")
            params.append(str(f["tanggal_mulai"]))
        if f.get("tanggal_selesai") not in (None, ""):
            kondisi.append("month <= date_trunc('month', CAST(? AS DATE))")
            params.append(str(f["tanggal_selesai"]))

    for kunci, kolom in (
        ("primary_types", "primary_type"),
        ("community_areas", "community_area"),
        ("districts", "district"),
    ):
        if kunci in f and f[kunci] is not None:
            daftar = _normalisasi_daftar(f[kunci])
            if daftar:
                placeholders = ", ".join(["?"] * len(daftar))
                kondisi.append(f"{kolom} IN ({placeholders})")
                params.extend(daftar)
            else:
                kondisi.append("FALSE")

    for kunci in ("arrest", "domestic"):
        nilai = f.get(kunci)
        if nilai is not None:
            kondisi.append(f"{kunci} = ?")
            params.append(bool(nilai))

    where = (" WHERE " + " AND ".join(kondisi)) if kondisi else ""
    return where, params


def query_kpi(
    con: duckdb.DuckDBPyConnection, filter: Mapping[str, Any] | None = None
) -> pl.DataFrame:
    """Menghitung total insiden, penangkapan, domestik, dan persentasenya."""
    where, params = _bangun_where(filter)
    sql = f"""
        SELECT
            CAST(COALESCE(SUM(incidents), 0) AS BIGINT) AS total_insiden,
            CAST(
                COALESCE(SUM(CASE WHEN arrest THEN incidents ELSE 0 END), 0) AS BIGINT
            ) AS total_penangkapan,
            CAST(
                COALESCE(SUM(CASE WHEN domestic THEN incidents ELSE 0 END), 0) AS BIGINT
            ) AS insiden_domestik,
            ROUND(
                100.0 * COALESCE(
                    SUM(CASE WHEN arrest THEN incidents ELSE 0 END), 0
                ) / NULLIF(SUM(incidents), 0),
                2
            ) AS tingkat_penangkapan_persen,
            ROUND(
                100.0 * COALESCE(
                    SUM(CASE WHEN domestic THEN incidents ELSE 0 END), 0
                ) / NULLIF(SUM(incidents), 0),
                2
            ) AS persen_domestik
        FROM incidents_fact
        {where}
    """
    return _ke_polars(con, sql, params)


def query_tren_bulanan(
    con: duckdb.DuckDBPyConnection, filter: Mapping[str, Any] | None = None
) -> pl.DataFrame:
    """Agregasi insiden, penangkapan, dan domestik per bulan."""
    where, params = _bangun_where(filter)
    sql = f"""
        SELECT
            month,
            CAST(SUM(incidents) AS BIGINT) AS incidents,
            CAST(
                SUM(CASE WHEN arrest THEN incidents ELSE 0 END) AS BIGINT
            ) AS arrests,
            CAST(
                SUM(CASE WHEN domestic THEN incidents ELSE 0 END) AS BIGINT
            ) AS domestic_incidents,
            ROUND(
                100.0 * SUM(CASE WHEN arrest THEN incidents ELSE 0 END)
                / NULLIF(SUM(incidents), 0),
                2
            ) AS tingkat_penangkapan_persen
        FROM incidents_fact
        {where}
        GROUP BY month
        ORDER BY month
    """
    return _ke_polars(con, sql, params)


def query_top_jenis(
    con: duckdb.DuckDBPyConnection,
    filter: Mapping[str, Any] | None = None,
    n: int = 10,
) -> pl.DataFrame:
    """Menampilkan Top-N jenis kejahatan pada data terfilter."""
    where, params = _bangun_where(filter)
    sql = f"""
        WITH terfilter AS (
            SELECT * FROM incidents_fact {where}
        )
        SELECT
            primary_type,
            CAST(SUM(incidents) AS BIGINT) AS incidents,
            CAST(
                SUM(CASE WHEN arrest THEN incidents ELSE 0 END) AS BIGINT
            ) AS arrests,
            CAST(
                SUM(CASE WHEN domestic THEN incidents ELSE 0 END) AS BIGINT
            ) AS domestic_incidents,
            ROUND(
                100.0 * SUM(incidents)
                / NULLIF((SELECT SUM(incidents) FROM terfilter), 0),
                2
            ) AS persentase_insiden
        FROM terfilter
        GROUP BY primary_type
        ORDER BY incidents DESC, primary_type ASC
        LIMIT ?
    """
    return _ke_polars(con, sql, [*params, int(n)])


def query_sebaran_area(
    con: duckdb.DuckDBPyConnection,
    filter: Mapping[str, Any] | None = None,
    n: int | None = None,
) -> pl.DataFrame:
    """Ringkasan insiden dan tingkat penangkapan per community area."""
    where, params = _bangun_where(filter)
    where = (
        f"{where} AND community_area NOT IN ('UNKNOWN', '0')"
        if where
        else " WHERE community_area NOT IN ('UNKNOWN', '0')"
    )
    limit_sql = ""
    if n is not None:
        limit_sql = " LIMIT ?"
        params = [*params, int(n)]
    sql = f"""
        SELECT
            community_area,
            CAST(SUM(incidents) AS BIGINT) AS incidents,
            CAST(
                SUM(CASE WHEN arrest THEN incidents ELSE 0 END) AS BIGINT
            ) AS arrests,
            CAST(
                SUM(CASE WHEN domestic THEN incidents ELSE 0 END) AS BIGINT
            ) AS domestic_incidents,
            ROUND(
                100.0 * SUM(CASE WHEN arrest THEN incidents ELSE 0 END)
                / NULLIF(SUM(incidents), 0),
                2
            ) AS tingkat_penangkapan_persen
        FROM incidents_fact
        {where}
        GROUP BY community_area
        ORDER BY incidents DESC, community_area ASC
        {limit_sql}
    """
    return _ke_polars(con, sql, params)


def query_sebaran_district(
    con: duckdb.DuckDBPyConnection,
    filter: Mapping[str, Any] | None = None,
    n: int | None = None,
) -> pl.DataFrame:
    """Ringkasan insiden dan tingkat penangkapan per district."""
    where, params = _bangun_where(filter)
    where = (
        f"{where} AND district <> 'UNKNOWN'"
        if where
        else " WHERE district <> 'UNKNOWN'"
    )
    limit_sql = ""
    if n is not None:
        limit_sql = " LIMIT ?"
        params = [*params, int(n)]
    sql = f"""
        SELECT
            district,
            CAST(SUM(incidents) AS BIGINT) AS incidents,
            CAST(
                SUM(CASE WHEN arrest THEN incidents ELSE 0 END) AS BIGINT
            ) AS arrests,
            CAST(
                SUM(CASE WHEN domestic THEN incidents ELSE 0 END) AS BIGINT
            ) AS domestic_incidents,
            ROUND(
                100.0 * SUM(CASE WHEN arrest THEN incidents ELSE 0 END)
                / NULLIF(SUM(incidents), 0),
                2
            ) AS tingkat_penangkapan_persen
        FROM incidents_fact
        {where}
        GROUP BY district
        ORDER BY incidents DESC, district ASC
        {limit_sql}
    """
    return _ke_polars(con, sql, params)


def query_pola_jam(
    con: duckdb.DuckDBPyConnection, filter: Mapping[str, Any] | None = None
) -> pl.DataFrame:
    """Pola insiden per hari (ISO 1-7) dan jam (0-23); filter bulan diabaikan."""
    where, params = _bangun_where(filter, dukung_bulan=False)
    sql = f"""
        SELECT
            day_of_week,
            hour,
            CAST(SUM(incidents) AS BIGINT) AS incidents,
            CAST(
                SUM(CASE WHEN arrest THEN incidents ELSE 0 END) AS BIGINT
            ) AS arrests,
            CAST(
                SUM(CASE WHEN domestic THEN incidents ELSE 0 END) AS BIGINT
            ) AS domestic_incidents
        FROM hourly_pattern
        {where}
        GROUP BY day_of_week, hour
        ORDER BY day_of_week, hour
    """
    return _ke_polars(con, sql, params)


def query_peta_grid(
    con: duckdb.DuckDBPyConnection, filter: Mapping[str, Any] | None = None
) -> pl.DataFrame:
    """Sebaran insiden agregat per grid 0.01 derajat; filter bulan diabaikan."""
    where, params = _bangun_where(filter, dukung_bulan=False)
    sql = f"""
        SELECT
            CAST(lat_bin AS DOUBLE) AS lat_bin,
            CAST(lon_bin AS DOUBLE) AS lon_bin,
            community_area,
            CAST(SUM(incidents) AS BIGINT) AS incidents,
            CAST(
                SUM(CASE WHEN arrest THEN incidents ELSE 0 END) AS BIGINT
            ) AS arrests,
            CAST(
                SUM(CASE WHEN domestic THEN incidents ELSE 0 END) AS BIGINT
            ) AS domestic_incidents
        FROM map_grid
        {where}
        GROUP BY lat_bin, lon_bin, community_area
        ORDER BY incidents DESC
    """
    return _ke_polars(con, sql, params)


def query_pilihan_filter(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    """Mengembalikan opsi filter sidebar (jenis, area, district, rentang bulan)."""
    jenis = [
        baris[0]
        for baris in con.execute(
            "SELECT DISTINCT primary_type FROM incidents_fact "
            "WHERE primary_type IS NOT NULL ORDER BY primary_type"
        ).fetchall()
    ]
    area = [
        baris[0]
        for baris in con.execute(
            "SELECT DISTINCT community_area FROM incidents_fact "
            "WHERE community_area IS NOT NULL ORDER BY community_area"
        ).fetchall()
    ]
    district = [
        baris[0]
        for baris in con.execute(
            "SELECT DISTINCT district FROM incidents_fact "
            "WHERE district IS NOT NULL ORDER BY district"
        ).fetchall()
    ]
    tanggal_min, tanggal_max = con.execute(
        "SELECT min(month), max(month) FROM incidents_fact"
    ).fetchall()[0]
    bulan = [
        baris[0].strftime("%Y-%m")
        for baris in con.execute(
            "SELECT DISTINCT month FROM incidents_fact ORDER BY month"
        ).fetchall()
    ]
    return {
        "primary_types": jenis,
        "community_areas": area,
        "districts": district,
        "months": bulan,
        "tanggal_min": tanggal_min,
        "tanggal_max": tanggal_max,
    }


def query_metrik_model(con: duckdb.DuckDBPyConnection) -> pl.DataFrame:
    """Metrik evaluasi model klasifikasi arrest."""
    return _ke_polars(
        con,
        """
        SELECT model, metric, CAST(value AS DOUBLE) AS value
        FROM model_metrics
        ORDER BY model, metric
        """,
    )


def query_prediksi_bulanan(con: duckdb.DuckDBPyConnection) -> pl.DataFrame:
    """Perbandingan jumlah penangkapan aktual vs prediksi per bulan pada data uji."""
    return _ke_polars(
        con,
        """
        SELECT
            month,
            CAST(actual AS BIGINT) AS actual,
            CAST(predicted AS DOUBLE) AS predicted
        FROM model_predictions_monthly
        ORDER BY month
        """,
    )


def query_feature_importance(con: duckdb.DuckDBPyConnection) -> pl.DataFrame:
    """Kontribusi fitur model (nilai absolut koefisien)."""
    return _ke_polars(
        con,
        """
        SELECT feature, CAST(importance AS DOUBLE) AS importance
        FROM model_feature_importance
        ORDER BY importance DESC, feature ASC
        """,
    )


def hitung_moving_average_polars(
    df: pl.DataFrame,
    col_name: str = "incidents",
    window_size: int = 3,
    alias: str | None = None,
) -> pl.DataFrame:
    """Menambahkan kolom rata-rata bergerak menggunakan ekspresi Polars."""
    nama_alias = alias or f"ma_{window_size}"
    return df.with_columns(
        pl.col(col_name)
        .cast(pl.Float64)
        .rolling_mean(window_size=window_size)
        .round(2)
        .alias(nama_alias)
    )


def deteksi_anomali_iqr_polars(
    df: pl.DataFrame,
    col_name: str = "incidents",
    multiplier: float = 1.5,
) -> pl.DataFrame:
    """Menandai pencilan dengan metode Interquartile Range (IQR) di Polars."""
    if df.is_empty():
        return df.with_columns(pl.lit(False).alias("is_outlier"))
    q1 = df[col_name].quantile(0.25)
    q3 = df[col_name].quantile(0.75)
    iqr = q3 - q1
    batas_bawah = q1 - (multiplier * iqr)
    batas_atas = q3 + (multiplier * iqr)
    return df.with_columns(
        (
            (pl.col(col_name) < batas_bawah) | (pl.col(col_name) > batas_atas)
        ).alias("is_outlier")
    )
