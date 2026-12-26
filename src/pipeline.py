"""Pipeline pembersihan, validasi, dan pembentukan Parquet marts Chicago Crimes."""

from __future__ import annotations

import argparse
import glob
from datetime import date
from pathlib import Path
from typing import Any

import duckdb

BATAS_LAT = (41.6, 42.2)
BATAS_LON = (-88.0, -87.4)
TANGGAL_MIN_VALID = date(2001, 1, 1)
MAKS_SELISIH_HARI = 2


def _daftar_berkas_parquet(pola: str) -> list[str]:
    berkas = sorted(str(p) for p in glob.glob(pola) if Path(p).is_file())
    if not berkas:
        raise FileNotFoundError(f"Tidak ada berkas Parquet yang cocok dengan pola: {pola}")
    return berkas


def _escape_sql(teks: str) -> str:
    return teks.replace("'", "''")


def _literal_daftar_berkas(berkas: list[str]) -> str:
    return "[" + ", ".join(f"'{_escape_sql(p)}'" for p in berkas) + "]"


def _tulis_parquet(con: duckdb.DuckDBPyConnection, sql: str, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sementara = path.with_name(path.name + ".tmp")
    sementara.unlink(missing_ok=True)
    con.execute(
        f"COPY ({sql}) TO '{_escape_sql(str(sementara))}' (FORMAT PARQUET)"
    )
    sementara.replace(path)


def siapkan_tabel_bersih(
    con: duckdb.DuckDBPyConnection,
    berkas_parquet: list[str],
    nama_tabel: str = "crimes_clean",
) -> dict[str, int]:
    """Membaca raw Parquet, membuang null/duplikat, dan menulis tabel bersih."""
    sumber = f"read_parquet({_literal_daftar_berkas(berkas_parquet)}, union_by_name=true)"
    jumlah_mentah = int(con.execute(f"SELECT count(*) FROM {sumber}").fetchall()[0][0])

    sql = f"""
        WITH mentah AS (
            SELECT * FROM {sumber}
        ),
        terdeduplikasi AS (
            SELECT *,
                   row_number() OVER (
                       PARTITION BY id
                       ORDER BY updated_on DESC NULLS LAST, date DESC
                   ) AS _rn
            FROM mentah
            WHERE id IS NOT NULL
              AND trim(CAST(id AS VARCHAR)) <> ''
              AND TRY_CAST(date AS TIMESTAMP) IS NOT NULL
        )
        SELECT
            CAST(id AS VARCHAR) AS id,
            CAST(case_number AS VARCHAR) AS case_number,
            TRY_CAST(date AS TIMESTAMP) AS date,
            COALESCE(NULLIF(trim(CAST(primary_type AS VARCHAR)), ''), 'UNKNOWN') AS primary_type,
            CAST(description AS VARCHAR) AS description,
            CAST(iucr AS VARCHAR) AS iucr,
            CAST(fbi_code AS VARCHAR) AS fbi_code,
            CAST(location_description AS VARCHAR) AS location_description,
            COALESCE(TRY_CAST(arrest AS BOOLEAN), FALSE) AS arrest,
            COALESCE(TRY_CAST(domestic AS BOOLEAN), FALSE) AS domestic,
            COALESCE(NULLIF(trim(CAST(beat AS VARCHAR)), ''), 'UNKNOWN') AS beat,
            COALESCE(NULLIF(trim(CAST(district AS VARCHAR)), ''), 'UNKNOWN') AS district,
            TRY_CAST(ward AS INTEGER) AS ward,
            COALESCE(NULLIF(trim(CAST(community_area AS VARCHAR)), ''), 'UNKNOWN') AS community_area,
            CASE
                WHEN TRY_CAST(latitude AS DOUBLE) BETWEEN {BATAS_LAT[0]} AND {BATAS_LAT[1]}
                 AND TRY_CAST(longitude AS DOUBLE) BETWEEN {BATAS_LON[0]} AND {BATAS_LON[1]}
                THEN TRY_CAST(latitude AS DOUBLE)
            END AS latitude,
            CASE
                WHEN TRY_CAST(latitude AS DOUBLE) BETWEEN {BATAS_LAT[0]} AND {BATAS_LAT[1]}
                 AND TRY_CAST(longitude AS DOUBLE) BETWEEN {BATAS_LON[0]} AND {BATAS_LON[1]}
                THEN TRY_CAST(longitude AS DOUBLE)
            END AS longitude,
            COALESCE(
                TRY_CAST(year AS INTEGER),
                CAST(EXTRACT(YEAR FROM TRY_CAST(date AS TIMESTAMP)) AS INTEGER)
            ) AS year,
            TRY_CAST(updated_on AS TIMESTAMP) AS updated_on
        FROM terdeduplikasi
        WHERE _rn = 1
    """
    con.execute(f"CREATE OR REPLACE TABLE {nama_tabel} AS {sql}")
    jumlah_bersih = int(con.execute(f"SELECT count(*) FROM {nama_tabel}").fetchall()[0][0])
    return {"jumlah_mentah": jumlah_mentah, "jumlah_bersih": jumlah_bersih}


def validasi_tabel(
    con: duckdb.DuckDBPyConnection, nama_tabel: str = "crimes_clean"
) -> dict[str, Any]:
    """Menjalankan aturan validasi kualitas data; gagal dengan jelas bila rusak."""
    sql = f"""
        SELECT
            count(*) AS jumlah,
            count(*) FILTER (WHERE id IS NULL OR trim(CAST(id AS VARCHAR)) = '') AS id_kosong,
            count(DISTINCT id) AS id_unik,
            count(*) FILTER (WHERE date IS NULL) AS tanggal_kosong,
            min(date) AS tanggal_min,
            max(date) AS tanggal_max,
            count(*) FILTER (WHERE arrest IS NULL OR domestic IS NULL) AS flag_kosong,
            count(*) FILTER (
                WHERE primary_type IS NULL OR trim(CAST(primary_type AS VARCHAR)) = ''
            ) AS jenis_kosong,
            count(*) FILTER (
                WHERE community_area IS NULL OR trim(CAST(community_area AS VARCHAR)) = ''
                   OR district IS NULL OR trim(CAST(district AS VARCHAR)) = ''
            ) AS wilayah_kosong,
            count(*) FILTER (
                WHERE latitude IS NOT NULL
                  AND (latitude < {BATAS_LAT[0]} OR latitude > {BATAS_LAT[1]})
            ) AS lat_invalid,
            count(*) FILTER (
                WHERE longitude IS NOT NULL
                  AND (longitude < {BATAS_LON[0]} OR longitude > {BATAS_LON[1]})
            ) AS lon_invalid
        FROM {nama_tabel}
    """
    baris = con.execute(sql).fetchall()[0]
    kolom = [deskripsi[0] for deskripsi in con.description]
    statistik: dict[str, Any] = dict(zip(kolom, baris))
    statistik["duplikat"] = int(statistik["jumlah"]) - int(statistik["id_unik"])

    pelanggaran: list[str] = []
    if int(statistik["jumlah"]) == 0:
        pelanggaran.append("tabel bersih kosong")
    if int(statistik["id_kosong"]) > 0:
        pelanggaran.append(f"id kosong: {statistik['id_kosong']}")
    if int(statistik["duplikat"]) > 0:
        pelanggaran.append(f"id duplikat: {statistik['duplikat']}")
    if int(statistik["tanggal_kosong"]) > 0:
        pelanggaran.append(f"tanggal kosong: {statistik['tanggal_kosong']}")
    if int(statistik["flag_kosong"]) > 0:
        pelanggaran.append(f"flag arrest/domestic kosong: {statistik['flag_kosong']}")
    if int(statistik["jenis_kosong"]) > 0:
        pelanggaran.append(f"primary_type kosong: {statistik['jenis_kosong']}")
    if int(statistik["wilayah_kosong"]) > 0:
        pelanggaran.append(f"community_area/district kosong: {statistik['wilayah_kosong']}")
    if int(statistik["lat_invalid"]) > 0 or int(statistik["lon_invalid"]) > 0:
        pelanggaran.append(
            f"koordinat di luar Chicago: lat={statistik['lat_invalid']}, "
            f"lon={statistik['lon_invalid']}"
        )

    tanggal_min = statistik["tanggal_min"]
    tanggal_max = statistik["tanggal_max"]
    if tanggal_min is not None and tanggal_min.date() < TANGGAL_MIN_VALID:
        pelanggaran.append(f"tanggal_min sebelum 2001-01-01: {tanggal_min}")
    if tanggal_max is not None:
        batas_maks = date.today().toordinal() + MAKS_SELISIH_HARI
        if tanggal_max.date().toordinal() > batas_maks:
            pelanggaran.append(f"tanggal_max berada di masa depan: {tanggal_max}")

    if pelanggaran:
        raise ValueError("Validasi data gagal: " + "; ".join(pelanggaran))

    statistik["tanggal_min"] = tanggal_min.date() if tanggal_min else None
    statistik["tanggal_max"] = tanggal_max.date() if tanggal_max else None
    return statistik


def _sql_marts(nama_tabel: str = "crimes_clean") -> dict[str, str]:
    return {
        "incidents_fact": f"""
            SELECT
                CAST(date_trunc('month', date) AS DATE) AS month,
                primary_type,
                community_area,
                district,
                arrest,
                domestic,
                CAST(count(*) AS BIGINT) AS incidents
            FROM {nama_tabel}
            GROUP BY ALL
            ORDER BY month, primary_type, community_area, district, arrest, domestic
        """,
        "hourly_pattern": f"""
            SELECT
                CAST(isodow(date) AS INTEGER) AS day_of_week,
                CAST(EXTRACT(HOUR FROM date) AS INTEGER) AS hour,
                primary_type,
                community_area,
                district,
                arrest,
                domestic,
                CAST(count(*) AS BIGINT) AS incidents
            FROM {nama_tabel}
            GROUP BY ALL
            ORDER BY day_of_week, hour, primary_type, community_area, district,
                     arrest, domestic
        """,
        "map_grid": f"""
            SELECT
                CAST(ROUND(latitude, 2) AS DOUBLE) AS lat_bin,
                CAST(ROUND(longitude, 2) AS DOUBLE) AS lon_bin,
                community_area,
                district,
                primary_type,
                arrest,
                domestic,
                CAST(count(*) AS BIGINT) AS incidents
            FROM {nama_tabel}
            WHERE latitude IS NOT NULL AND longitude IS NOT NULL
            GROUP BY ALL
            ORDER BY lat_bin, lon_bin, community_area, district, primary_type,
                     arrest, domestic
        """,
    }


def bangun_marts(
    con: duckdb.DuckDBPyConnection,
    nama_tabel: str = "crimes_clean",
    out_dir: str | Path = "data/processed",
) -> dict[str, Path]:
    """Membentuk Parquet marts agregat yang siap dibaca dashboard."""
    keluaran = Path(out_dir)
    keluaran.mkdir(parents=True, exist_ok=True)
    hasil: dict[str, Path] = {}
    for nama, sql in _sql_marts(nama_tabel).items():
        path = keluaran / f"{nama}.parquet"
        _tulis_parquet(con, sql, path)
        hasil[nama] = path
    return hasil


def jalankan_pipeline(
    pola_raw: str = "data/raw/*.parquet",
    out_dir: str | Path = "data/processed",
    intermediate_dir: str | Path = "data/intermediate",
    nama_tabel: str = "crimes_clean",
    con: duckdb.DuckDBPyConnection | None = None,
) -> dict[str, Any]:
    """Menjalankan pipeline lengkap dari raw Parquet sampai marts."""
    koneksi = con or duckdb.connect()
    try:
        berkas = _daftar_berkas_parquet(pola_raw)
        statistik = siapkan_tabel_bersih(koneksi, berkas, nama_tabel)
        validasi = validasi_tabel(koneksi, nama_tabel)
        intermediate = Path(intermediate_dir) / "crimes_clean.parquet"
        _tulis_parquet(koneksi, f"SELECT * FROM {nama_tabel}", intermediate)
        marts = bangun_marts(koneksi, nama_tabel, out_dir)
        validasi.update(statistik)
        return {
            "validasi": validasi,
            "marts": marts,
            "intermediate": intermediate,
        }
    finally:
        if con is None:
            koneksi.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Pipeline bersih, validasi, dan agregasi dataset Chicago Crimes."
    )
    parser.add_argument("--raw", default="data/raw/*.parquet")
    parser.add_argument("--processed", default="data/processed")
    parser.add_argument("--intermediate", default="data/intermediate")
    args = parser.parse_args()
    hasil = jalankan_pipeline(
        pola_raw=args.raw,
        out_dir=args.processed,
        intermediate_dir=args.intermediate,
    )
    v = hasil["validasi"]
    print(
        "Pipeline selesai: "
        f"{v['jumlah_mentah']:,} baris mentah -> {v['jumlah_bersih']:,} baris bersih; "
        f"rentang {v['tanggal_min']} s.d. {v['tanggal_max']}."
    )
    for nama, path in hasil["marts"].items():
        print(f"  - {nama}: {path}")
    print(f"  - intermediate: {hasil['intermediate']}")


if __name__ == "__main__":
    main()
