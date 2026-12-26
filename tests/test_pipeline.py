"""Test untuk src/pipeline.py: pembersihan, dedupe, validasi, dan Parquet marts."""

import duckdb
import polars as pl
import pytest

from src import pipeline as p

KOLOM_RAW = """
    id VARCHAR,
    case_number VARCHAR,
    date TIMESTAMP,
    primary_type VARCHAR,
    description VARCHAR,
    iucr VARCHAR,
    fbi_code VARCHAR,
    location_description VARCHAR,
    arrest BOOLEAN,
    domestic BOOLEAN,
    beat VARCHAR,
    district VARCHAR,
    ward INTEGER,
    community_area VARCHAR,
    latitude DOUBLE,
    longitude DOUBLE,
    year INTEGER,
    updated_on TIMESTAMP
"""


def _tulis_raw(tmp_path, nama="crimes_raw.parquet"):
    con = duckdb.connect()
    con.execute(f"CREATE TABLE raw ({KOLOM_RAW})")
    con.executemany(
        "INSERT INTO raw VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            (
                "1", "C1", "2024-01-05 10:00:00", "THEFT", "desc", "1", "A",
                "STREET", True, False, "111", "1", 42, "32", 41.88, -87.63,
                2024, "2024-01-10 00:00:00",
            ),
            (
                "1", "C2", "2024-01-05 10:00:00", "BATTERY", "desc", "2", "B",
                "STREET", False, True, "111", "1", 42, "32", 41.88, -87.63,
                2024, "2024-02-01 00:00:00",
            ),
            (
                "2", "C3", None, "THEFT", "desc", "1", "A", "STREET", False,
                False, "111", "1", 42, "32", 41.88, -87.63, 2024,
                "2024-01-10 00:00:00",
            ),
            (
                "3", "C4", "2024-02-10 05:00:00", "THEFT", "desc", "3", "C",
                "STREET", True, False, "222", "2", 10, "1", 10.0, 10.0,
                2024, "2024-02-11 00:00:00",
            ),
            (
                "4", "C5", "2024-02-15 23:00:00", None, "desc", "4", "D",
                "STREET", False, False, None, None, None, None, 41.90, -87.65,
                2024, "2024-02-16 00:00:00",
            ),
            (
                "5", "C6", "2024-03-01 12:00:00", "THEFT", "desc", "5", "E",
                "STREET", True, False, "333", "3", 42, "5", 41.85, -87.70,
                2024, "2024-03-02 00:00:00",
            ),
        ],
    )
    path = tmp_path / nama
    con.execute(f"COPY raw TO '{path}' (FORMAT PARQUET)")
    con.close()
    return path


def test_pipeline_bersih_dedupe_dan_marts(tmp_path):
    _tulis_raw(tmp_path)
    con = duckdb.connect()
    hasil = p.jalankan_pipeline(
        pola_raw=str(tmp_path / "crimes_*.parquet"),
        out_dir=tmp_path / "processed",
        intermediate_dir=tmp_path / "intermediate",
        con=con,
    )
    validasi = hasil["validasi"]
    assert validasi["jumlah_mentah"] == 6
    assert validasi["jumlah_bersih"] == 4
    assert validasi["duplikat"] == 0
    assert validasi["tanggal_min"].isoformat() == "2024-01-05"
    assert validasi["tanggal_max"].isoformat() == "2024-03-01"

    bersih = con.sql(
        "SELECT id, primary_type, community_area, district, latitude, longitude "
        "FROM crimes_clean ORDER BY id"
    ).pl()
    assert bersih["id"].to_list() == ["1", "3", "4", "5"]
    baris1 = bersih.filter(pl.col("id") == "1").to_dicts()[0]
    assert baris1["primary_type"] == "BATTERY"
    baris3 = bersih.filter(pl.col("id") == "3").to_dicts()[0]
    assert baris3["latitude"] is None and baris3["longitude"] is None
    baris4 = bersih.filter(pl.col("id") == "4").to_dicts()[0]
    assert baris4["primary_type"] == "UNKNOWN"
    assert baris4["community_area"] == "UNKNOWN"
    assert baris4["district"] == "UNKNOWN"

    assert (tmp_path / "intermediate" / "crimes_clean.parquet").exists()
    marts = hasil["marts"]
    assert set(marts.keys()) == {"incidents_fact", "hourly_pattern", "map_grid"}
    for path in marts.values():
        assert path.exists()

    fact = pl.read_parquet(marts["incidents_fact"])
    assert set(fact.columns) == {
        "month", "primary_type", "community_area", "district",
        "arrest", "domestic", "incidents",
    }
    assert fact["incidents"].sum() == 4

    jam = pl.read_parquet(marts["hourly_pattern"])
    assert jam["incidents"].sum() == 4
    assert set(jam.columns) == {
        "day_of_week", "hour", "primary_type", "community_area", "district",
        "arrest", "domestic", "incidents",
    }
    assert sorted(jam["hour"].to_list()) == [5, 10, 12, 23]

    peta = pl.read_parquet(marts["map_grid"])
    assert peta["incidents"].sum() == 3
    assert peta["lat_bin"].to_list().count(41.88) == 1
    con.close()


def test_validasi_gagal_untuk_tanggal_sebelum_2001(tmp_path):
    con = duckdb.connect()
    con.execute(f"CREATE TABLE raw ({KOLOM_RAW})")
    con.execute("""
        INSERT INTO raw VALUES (
            '1', 'C1', TIMESTAMP '1999-01-01 00:00:00', 'THEFT', 'desc', '1',
            'A', 'STREET', TRUE, FALSE, '111', '1', 42, '32', 41.88, -87.63,
            1999, TIMESTAMP '1999-01-02 00:00:00'
        )
    """)
    path = tmp_path / "rusak.parquet"
    con.execute(f"COPY raw TO '{path}' (FORMAT PARQUET)")
    with pytest.raises(ValueError, match="tanggal_min sebelum 2001-01-01"):
        p.jalankan_pipeline(
            pola_raw=str(path),
            out_dir=tmp_path / "processed",
            intermediate_dir=tmp_path / "intermediate",
            con=con,
        )
    con.close()


def test_raw_tidak_ditemukan_menimbulkan_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        p.jalankan_pipeline(
            pola_raw=str(tmp_path / "tidak_ada_*.parquet"),
            out_dir=tmp_path / "processed",
            intermediate_dir=tmp_path / "intermediate",
        )
