"""Test untuk src/queries.py: kueri DuckDB berparameter, filter, dan helper Polars."""

import duckdb
import polars as pl
import pytest

from src import queries as q


@pytest.fixture
def con():
    con = duckdb.connect()
    con.execute("""
        CREATE TABLE incidents_fact AS
        SELECT * FROM (VALUES
            (DATE '2024-01-01', 'THEFT',   '32', '1',  TRUE,  FALSE, 10),
            (DATE '2024-01-01', 'THEFT',   '32', '1',  FALSE, FALSE, 20),
            (DATE '2024-01-01', 'BATTERY', '1',  '18', TRUE,  TRUE,  5),
            (DATE '2024-01-01', 'BATTERY', '1',  '18', FALSE, TRUE,  5),
            (DATE '2024-02-01', 'THEFT',   '32', '1',  TRUE,  FALSE, 4),
            (DATE '2024-02-01', 'BATTERY', '1',  '18', FALSE, FALSE, 6)
        ) AS t(month, primary_type, community_area, district, arrest, domestic, incidents)
    """)
    con.execute("""
        CREATE TABLE hourly_pattern AS
        SELECT * FROM (VALUES
            (1, 8,  'THEFT',   '32', '1',  TRUE,  FALSE, 7),
            (1, 8,  'BATTERY', '1',  '18', FALSE, TRUE,  3),
            (2, 20, 'THEFT',   '32', '1',  FALSE, FALSE, 5)
        ) AS t(day_of_week, hour, primary_type, community_area, district,
               arrest, domestic, incidents)
    """)
    con.execute("""
        CREATE TABLE map_grid AS
        SELECT * FROM (VALUES
            (41.88, -87.63, '32', '1',  'THEFT',   TRUE,  FALSE, 10),
            (41.88, -87.63, '32', '1',  'THEFT',   FALSE, FALSE, 20),
            (41.90, -87.65, '1',  '18', 'BATTERY', TRUE,  TRUE,  5)
        ) AS t(lat_bin, lon_bin, community_area, district, primary_type,
               arrest, domestic, incidents)
    """)
    con.execute("""
        CREATE TABLE model_metrics AS
        SELECT * FROM (VALUES
            ('logistic_regression', 'roc_auc', 0.8),
            ('logistic_regression', 'f1', 0.6)
        ) AS t(model, metric, value)
    """)
    con.execute("""
        CREATE TABLE model_predictions_monthly AS
        SELECT * FROM (VALUES
            (DATE '2024-01-01', 10, 9.5),
            (DATE '2024-02-01', 12, 11.2)
        ) AS t(month, actual, predicted)
    """)
    con.execute("""
        CREATE TABLE model_feature_importance AS
        SELECT * FROM (VALUES
            ('primary_type', 0.5),
            ('hour', 0.2)
        ) AS t(feature, importance)
    """)
    return con


def _kpi(con, filter=None):
    return q.query_kpi(con, filter).to_dicts()[0]


def test_kpi_tanpa_filter(con):
    hasil = _kpi(con)
    assert hasil["total_insiden"] == 50
    assert hasil["total_penangkapan"] == 19
    assert hasil["insiden_domestik"] == 10
    assert hasil["tingkat_penangkapan_persen"] == pytest.approx(38.0)
    assert hasil["persen_domestik"] == pytest.approx(20.0)


def test_kpi_filter_jenis_dan_rentang_bulan(con):
    hasil = _kpi(con, {"primary_types": ["THEFT"], "tanggal_mulai": "2024-02-01"})
    assert hasil["total_insiden"] == 4
    assert hasil["total_penangkapan"] == 4
    assert hasil["insiden_domestik"] == 0
    assert hasil["tingkat_penangkapan_persen"] == pytest.approx(100.0)


def test_kpi_filter_wilayah_dan_flag(con):
    hasil_area = _kpi(con, {"community_areas": ["1"]})
    assert hasil_area["total_insiden"] == 16
    assert hasil_area["total_penangkapan"] == 5
    assert hasil_area["insiden_domestik"] == 10

    hasil_arrest = _kpi(con, {"arrest": True})
    assert hasil_arrest["total_insiden"] == 19
    assert hasil_arrest["tingkat_penangkapan_persen"] == pytest.approx(100.0)


def test_tren_bulanan_terurut(con):
    hasil = q.query_tren_bulanan(con)
    assert hasil.height == 2
    assert hasil["month"].cast(pl.String).to_list() == ["2024-01-01", "2024-02-01"]
    assert hasil["incidents"].to_list() == [40, 10]
    assert hasil["arrests"].to_list() == [15, 4]
    assert hasil["domestic_incidents"].to_list() == [10, 0]


def test_top_jenis_dan_limit(con):
    semua = q.query_top_jenis(con, n=10)
    assert semua["primary_type"].to_list() == ["THEFT", "BATTERY"]
    assert semua["incidents"].to_list() == [34, 16]
    assert semua["persentase_insiden"].to_list() == pytest.approx([68.0, 32.0])

    teratas = q.query_top_jenis(con, n=1)
    assert teratas.height == 1
    assert teratas["primary_type"][0] == "THEFT"


def test_sebaran_area_dan_tingkat_penangkapan(con):
    hasil = q.query_sebaran_area(con)
    assert hasil.height == 2
    assert hasil["community_area"].to_list() == ["32", "1"]
    assert hasil["incidents"].to_list() == [34, 16]
    assert hasil["arrests"].to_list() == [14, 5]
    assert hasil["tingkat_penangkapan_persen"].to_list() == pytest.approx(
        [41.18, 31.25]
    )


def test_sebaran_district_dan_tingkat_penangkapan(con):
    hasil = q.query_sebaran_district(con)
    assert hasil.height == 2
    assert hasil["district"].to_list() == ["1", "18"]
    assert hasil["incidents"].to_list() == [34, 16]
    assert hasil["arrests"].to_list() == [14, 5]
    assert hasil["domestic_incidents"].to_list() == [0, 10]
    assert hasil["tingkat_penangkapan_persen"].to_list() == pytest.approx(
        [41.18, 31.25]
    )


def test_pola_jam_filter_jenis_dan_bulan_diabaikan(con):
    hasil = q.query_pola_jam(
        con, {"primary_types": ["THEFT"], "tanggal_mulai": "2020-01-01"}
    )
    assert hasil.height == 2
    assert hasil["incidents"].sum() == 12
    assert hasil["arrests"].sum() == 7
    assert hasil["domestic_incidents"].sum() == 0
    assert hasil["day_of_week"].to_list() == [1, 2]


def test_peta_grid_filter_jenis(con):
    semua = q.query_peta_grid(con)
    assert semua.height == 2

    hanya_theft = q.query_peta_grid(con, {"primary_types": ["THEFT"]})
    assert hanya_theft.height == 1
    assert hanya_theft["incidents"][0] == 30
    assert hanya_theft["arrests"][0] == 10
    assert hanya_theft["domestic_incidents"][0] == 0
    assert hanya_theft["lat_bin"][0] == pytest.approx(41.88)


def test_filter_tanggal_bulan_parsial_dan_list_kosong(con):
    hasil = q.query_kpi(
        con, {"tanggal_mulai": "2024-01-15", "tanggal_selesai": "2024-01-31"}
    ).to_dicts()[0]
    assert hasil["total_insiden"] == 40

    kosong = q.query_kpi(con, {"primary_types": []}).to_dicts()[0]
    assert kosong["total_insiden"] == 0


def test_pilihan_filter(con):
    pilihan = q.query_pilihan_filter(con)
    assert pilihan["primary_types"] == ["BATTERY", "THEFT"]
    assert pilihan["community_areas"] == ["1", "32"]
    assert pilihan["districts"] == ["1", "18"]
    assert pilihan["months"] == ["2024-01", "2024-02"]
    assert str(pilihan["tanggal_min"]) == "2024-01-01"
    assert str(pilihan["tanggal_max"]) == "2024-02-01"


def test_nilai_filter_terparameter_aman_dari_injeksi(con):
    hasil = q.query_kpi(con, {"primary_types": ["THEFT') OR 1=1 --"]}).to_dicts()[0]
    assert hasil["total_insiden"] == 0


def test_query_model(con):
    metrik = q.query_metrik_model(con)
    assert metrik.height == 2
    assert metrik["metric"].to_list() == ["f1", "roc_auc"]

    prediksi = q.query_prediksi_bulanan(con)
    assert prediksi["actual"].to_list() == [10, 12]
    assert prediksi["predicted"].to_list() == pytest.approx([9.5, 11.2])

    penting = q.query_feature_importance(con)
    assert penting["feature"].to_list() == ["primary_type", "hour"]
    assert penting["importance"][0] == pytest.approx(0.5)


def test_buat_koneksi_lokal_membaca_marts(con, tmp_path):
    for nama_view, nama_berkas in q.MART_FILES.items():
        target = tmp_path / nama_berkas
        con.execute(
            f"COPY (SELECT * FROM {nama_view}) TO '{target}' (FORMAT PARQUET)"
        )
    con_lokal = q.buat_koneksi(str(tmp_path))
    assert _kpi(con_lokal)["total_insiden"] == 50
    assert q.query_metrik_model(con_lokal).height == 2
    con_lokal.close()


def test_moving_average_polars():
    df = pl.DataFrame({"incidents": [1.0, 2.0, 3.0, 4.0]})
    hasil = q.hitung_moving_average_polars(df, window_size=2)
    assert "ma_2" in hasil.columns
    assert hasil["ma_2"][1] == pytest.approx(1.5)
    assert hasil["ma_2"][3] == pytest.approx(3.5)


def test_deteksi_anomali_iqr_polars():
    df = pl.DataFrame({"incidents": [1.0, 2.0, 3.0, 100.0]})
    hasil = q.deteksi_anomali_iqr_polars(df)
    assert hasil["is_outlier"].to_list()[-1] is True
    assert hasil["is_outlier"].to_list()[0] is False
