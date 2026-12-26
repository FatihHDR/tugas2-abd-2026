"""Ekstraksi dataset Chicago Crimes (2001-sekarang) dari SODA API ke Parquet.

Skrip ini mengunduh data secara bertahap per partisi bulan menggunakan DuckDB +
httpfs, lalu menyimpannya ke ``data/raw/``. Data mentah tidak di-commit.

Contoh:
    python scripts/unduh_data.py --mulai 2001-01-01 --selesai 2027-01-01
    python scripts/unduh_data.py --mulai 2024-01-01 --selesai 2024-02-01
"""

from __future__ import annotations

import argparse
import shutil
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

import duckdb

SODA_ENDPOINT = "https://data.cityofchicago.org/resource/ijzp-q8t2.csv"

KOLOM = [
    "id",
    "case_number",
    "date",
    "primary_type",
    "description",
    "iucr",
    "fbi_code",
    "location_description",
    "arrest",
    "domestic",
    "beat",
    "district",
    "ward",
    "community_area",
    "latitude",
    "longitude",
    "year",
    "updated_on",
]

SQL_CAST = """
    CAST(id AS VARCHAR) AS id,
    CAST(case_number AS VARCHAR) AS case_number,
    TRY_CAST(date AS TIMESTAMP) AS date,
    CAST(primary_type AS VARCHAR) AS primary_type,
    CAST(description AS VARCHAR) AS description,
    CAST(iucr AS VARCHAR) AS iucr,
    CAST(fbi_code AS VARCHAR) AS fbi_code,
    CAST(location_description AS VARCHAR) AS location_description,
    COALESCE(TRY_CAST(arrest AS BOOLEAN), FALSE) AS arrest,
    COALESCE(TRY_CAST(domestic AS BOOLEAN), FALSE) AS domestic,
    CAST(beat AS VARCHAR) AS beat,
    CAST(district AS VARCHAR) AS district,
    TRY_CAST(ward AS INTEGER) AS ward,
    CAST(community_area AS VARCHAR) AS community_area,
    TRY_CAST(latitude AS DOUBLE) AS latitude,
    TRY_CAST(longitude AS DOUBLE) AS longitude,
    TRY_CAST(year AS INTEGER) AS year,
    TRY_CAST(updated_on AS TIMESTAMP) AS updated_on
"""


def _escape_sql(text: str) -> str:
    return text.replace("'", "''")


def buat_url_partisi(where: str, limit: int, offset: int) -> str:
    """Membangun URL SODA API untuk satu halaman partisi (parameter ber-? aman)."""
    pasangan = [
        ("$select", ", ".join(KOLOM)),
        ("$where", where),
        ("$order", "id"),
        ("$limit", str(int(limit))),
        ("$offset", str(int(offset))),
    ]
    query = "&".join(
        f"{kunci}={quote(str(nilai), safe='')}" for kunci, nilai in pasangan
    )
    return f"{SODA_ENDPOINT}?{query}"


def daftar_partisi_bulan(mulai: date, selesai: date) -> list[tuple[date, date]]:
    """Membuat daftar partisi bulanan half-open [awal, akhir) dari mulai sampai selesai."""
    if selesai <= mulai:
        raise ValueError("Tanggal selesai harus lebih besar dari tanggal mulai.")
    hasil: list[tuple[date, date]] = []
    tahun, bulan = mulai.year, mulai.month
    while True:
        awal_bulan = date(tahun, bulan, 1)
        if awal_bulan >= selesai:
            break
        awal = max(awal_bulan, mulai)
        if bulan == 12:
            akhir = date(tahun + 1, 1, 1)
            tahun, bulan = tahun + 1, 1
        else:
            akhir = date(tahun, bulan + 1, 1)
            bulan += 1
        akhir = min(akhir, selesai)
        hasil.append((awal, akhir))
    return hasil


def _siapkan_koneksi() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    try:
        con.execute("INSTALL httpfs")
    except Exception:
        pass
    con.execute("LOAD httpfs")
    return con


def _unduh_partisi(
    con: duckdb.DuckDBPyConnection,
    output_path: Path,
    awal: date,
    akhir: date,
    limit: int = 50_000,
    percobaan: int = 3,
) -> int:
    where = (
        f"date>='{awal.isoformat()}T00:00:00' "
        f"AND date<'{akhir.isoformat()}T00:00:00'"
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    halaman: list[Path] = []
    dengan_berkas_sementara = tempfile.TemporaryDirectory()
    temp_dir = Path(dengan_berkas_sementara.name)

    try:
        offset = 0
        nomor_halaman = 0
        total_baris = 0
        while True:
            url = buat_url_partisi(where, limit, offset)
            berkas_halaman = temp_dir / f"halaman_{nomor_halaman}.parquet"
            sql_halaman = (
                f"SELECT {SQL_CAST} FROM "
                f"read_csv_auto('{_escape_sql(url)}', header=true, all_varchar=true)"
            )
            jumlah = 0
            for upaya in range(percobaan):
                try:
                    con.execute(
                        f"COPY ({sql_halaman}) TO "
                        f"'{_escape_sql(str(berkas_halaman))}' (FORMAT PARQUET)"
                    )
                    jumlah = int(
                        con.execute(
                            f"SELECT count(*) FROM read_parquet("
                            f"'{_escape_sql(str(berkas_halaman))}')"
                        ).fetchall()[0][0]
                    )
                    break
                except Exception:
                    if upaya == percobaan - 1:
                        raise
                    time.sleep(2**upaya)
            if jumlah == 0:
                berkas_halaman.unlink(missing_ok=True)
                break
            halaman.append(berkas_halaman)
            total_baris += jumlah
            nomor_halaman += 1
            if jumlah < limit:
                break
            offset += limit

        if not halaman:
            return 0

        berkas_gabungan = temp_dir / "gabungan.parquet"
        if len(halaman) == 1:
            shutil.copyfile(halaman[0], berkas_gabungan)
        else:
            daftar = ", ".join(f"'{_escape_sql(str(p))}'" for p in halaman)
            con.execute(
                f"COPY (SELECT * FROM read_parquet([{daftar}], union_by_name=true)) "
                f"TO '{_escape_sql(str(berkas_gabungan))}' (FORMAT PARQUET)"
            )

        target_sementara = output_path.with_name(output_path.name + ".tmp")
        shutil.copyfile(berkas_gabungan, target_sementara)
        target_sementara.replace(output_path)
        return total_baris
    finally:
        dengan_berkas_sementara.cleanup()


def unduh_data(
    mulai: date,
    selesai: date,
    output_dir: str | Path = "data/raw",
    limit: int = 50_000,
    lewati_ada: bool = False,
) -> dict[str, int]:
    """Mengunduh seluruh partisi bulan ke Parquet dan mengembalikan ringkasan baris."""
    con = _siapkan_koneksi()
    keluaran = Path(output_dir)
    keluaran.mkdir(parents=True, exist_ok=True)
    ringkasan: dict[str, int] = {}

    for awal, akhir in daftar_partisi_bulan(mulai, selesai):
        nama_partisi = awal.strftime("%Y-%m")
        path_partisi = keluaran / f"crimes_{nama_partisi}.parquet"
        if lewati_ada and path_partisi.exists() and path_partisi.stat().st_size > 0:
            print(f"[{nama_partisi}] dilewati (sudah ada)")
            continue
        jumlah = _unduh_partisi(con, path_partisi, awal, akhir, limit=limit)
        ringkasan[nama_partisi] = jumlah
        print(f"[{nama_partisi}] {jumlah:,} baris -> {path_partisi}")
    con.close()
    return ringkasan


def _parse_tanggal(nilai: str) -> date:
    return date.fromisoformat(nilai)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Unduh dataset Chicago Crimes dari SODA API ke Parquet per bulan."
    )
    parser.add_argument(
        "--mulai",
        type=_parse_tanggal,
        default=date(2001, 1, 1),
        help="Tanggal mulai unduhan (inklusif), format YYYY-MM-DD.",
    )
    parser.add_argument(
        "--selesai",
        type=_parse_tanggal,
        default=date.today() + timedelta(days=1),
        help="Tanggal selesai unduhan (eksklusif), format YYYY-MM-DD.",
    )
    parser.add_argument(
        "--output",
        default="data/raw",
        help="Direktori keluaran Parquet mentah (default: data/raw).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=50_000,
        help="Jumlah baris maksimum per request SODA (maks 50000).",
    )
    parser.add_argument(
        "--lewati-ada",
        action="store_true",
        help="Lewati partisi yang file Parquet-nya sudah ada.",
    )
    args = parser.parse_args()
    if not (1 <= args.limit <= 50_000):
        parser.error("--limit harus di antara 1 dan 50000.")
    ringkasan = unduh_data(
        mulai=args.mulai,
        selesai=args.selesai,
        output_dir=args.output,
        limit=args.limit,
        lewati_ada=args.lewati_ada,
    )
    total = sum(ringkasan.values())
    print(f"Selesai: {len(ringkasan)} partisi, {total:,} baris diunduh.")


if __name__ == "__main__":
    main()
