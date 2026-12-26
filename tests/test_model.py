"""Test untuk src/model.py: split waktu, metrik evaluasi, dan output Parquet model."""

import math

import duckdb
import joblib
import polars as pl
import pytest

from src import model as m


def _buat_tabel_contoh(con):
    con.execute("""
        CREATE TABLE crimes_clean AS
        SELECT
            TIMESTAMP '2024-01-01 00:00:00'
                + INTERVAL (range % 366) DAYS
                + INTERVAL (range % 24) HOURS AS date,
            CASE WHEN range % 3 = 0 THEN 'THEFT'
                 WHEN range % 3 = 1 THEN 'BATTERY'
                 ELSE 'ASSAULT' END AS primary_type,
            CAST(range % 5 + 1 AS VARCHAR) AS district,
            CAST(range % 10 + 1 AS VARCHAR) AS community_area,
            (range % 4 = 0) AS domestic,
            ((range % 7) IN (0, 1, 2)) AS arrest
        FROM range(3000)
    """)


def test_latih_model_menghasilkan_output_dan_metrik(tmp_path):
    con = duckdb.connect()
    _buat_tabel_contoh(con)
    hasil = m.latih_model(
        con,
        out_dir=tmp_path,
        test_days=90,
        max_rows_latih=1500,
        max_rows_uji=500,
    )

    for path in hasil["paths"].values():
        assert path.exists()

    artefak = joblib.load(hasil["paths"]["model_artefak"])
    assert artefak["nama_model"] == "logistic_regression"
    assert artefak["kolom_kategori"] == ["primary_type", "district", "community_area"]
    assert hasattr(artefak["model"], "predict_proba")

    metrik = pl.read_parquet(hasil["paths"]["model_metrics"])
    assert set(metrik.columns) == {"model", "metric", "value"}
    nama_metrik = set(metrik["metric"].to_list())
    assert {"roc_auc", "f1", "precision", "recall", "n_latih", "n_uji"} <= nama_metrik
    nilai = dict(zip(metrik["metric"].to_list(), metrik["value"].to_list()))
    assert not math.isnan(nilai["roc_auc"])
    assert 0.0 <= nilai["f1"] <= 1.0
    assert 0 < nilai["n_latih"] <= 1500
    assert 0 < nilai["n_uji"] <= 500

    prediksi = pl.read_parquet(hasil["paths"]["model_predictions_monthly"])
    assert set(prediksi.columns) == {"month", "actual", "predicted"}
    assert prediksi.height >= 1
    assert prediksi["month"].is_sorted()
    assert (prediksi["actual"] >= 0).all()
    assert (prediksi["predicted"] >= 0).all()

    importance = pl.read_parquet(hasil["paths"]["model_feature_importance"])
    assert set(importance.columns) == {"feature", "importance"}
    assert "primary_type" in importance["feature"].to_list()
    assert (importance["importance"] >= 0).all()
    assert importance["importance"].is_sorted(descending=True)
    assert hasil["cutoff"].year == 2024
    con.close()


def test_latih_model_gagal_jika_data_latih_kosong():
    con = duckdb.connect()
    con.execute("""
        CREATE TABLE crimes_clean AS
        SELECT
            TIMESTAMP '2024-06-01 10:00:00' AS date,
            'THEFT' AS primary_type,
            '1' AS district,
            '32' AS community_area,
            FALSE AS domestic,
            TRUE AS arrest
        FROM range(10)
    """)
    with pytest.raises(ValueError, match="kosong"):
        m.latih_model(con, out_dir="/tmp/tidak_dipakai", test_days=365)
    con.close()
