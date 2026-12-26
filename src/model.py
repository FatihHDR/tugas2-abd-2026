"""Model klasifikasi peluang penangkapan (``arrest``) pada insiden Chicago Crimes.

Model dilatih offline memakai scikit-learn dengan split berbasis waktu (periode
lama untuk latih, periode terbaru untuk uji), lalu output ringkas disimpan
sebagai Parquet untuk dashboard: metrik, prediksi bulanan, dan kontribusi fitur.
"""

from __future__ import annotations

import argparse
import glob
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Sequence

import duckdb
import joblib
import numpy as np
import polars as pl
from scipy.sparse import csr_matrix, hstack as sparse_hstack
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, precision_score, recall_score, roc_auc_score
from sklearn.preprocessing import OneHotEncoder, StandardScaler

KOLOM_KATEGORI = ["primary_type", "district", "community_area"]
KOLOM_NUMERIK = ["domestic", "hour", "day_of_week", "month", "year"]
NAMA_MODEL = "logistic_regression"

FITUR_SQL = """
    SELECT
        date,
        CAST(primary_type AS VARCHAR) AS primary_type,
        CAST(district AS VARCHAR) AS district,
        CAST(community_area AS VARCHAR) AS community_area,
        CAST(domestic AS INTEGER) AS domestic,
        CAST(EXTRACT(HOUR FROM date) AS INTEGER) AS hour,
        CAST(isodow(date) AS INTEGER) AS day_of_week,
        CAST(EXTRACT(MONTH FROM date) AS INTEGER) AS month,
        CAST(EXTRACT(YEAR FROM date) AS INTEGER) AS year,
        CAST(arrest AS INTEGER) AS arrest
    FROM {tabel}
    WHERE date IS NOT NULL
      AND arrest IS NOT NULL
      AND primary_type IS NOT NULL
      AND district IS NOT NULL
      AND community_area IS NOT NULL
      AND domestic IS NOT NULL
"""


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


def _ambil_split(
    con: duckdb.DuckDBPyConnection,
    tabel: str,
    kondisi: str,
    params: list[Any],
    max_baris: int,
    random_state: int,
) -> pl.DataFrame:
    dasar = FITUR_SQL.format(tabel=tabel) + f" AND {kondisi}"
    jumlah = int(
        con.execute(f"SELECT count(*) FROM ({dasar})", params).fetchall()[0][0]
    )
    if jumlah == 0:
        raise ValueError(f"Data untuk split '{kondisi}' kosong.")
    if jumlah > max_baris:
        sql = (
            f"SELECT * FROM ({dasar}) "
            f"USING SAMPLE reservoir({int(max_baris)} ROWS) "
            f"REPEATABLE ({int(random_state)})"
        )
    else:
        sql = dasar
    return _ke_polars(con, sql, params)


def _nama_fitur_asli(nama: str) -> str:
    for kolom in KOLOM_KATEGORI:
        if nama.startswith(kolom + "_"):
            return kolom
    return nama


def _tulis_parquet(df: pl.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sementara = path.with_name(path.name + ".tmp")
    sementara.unlink(missing_ok=True)
    df.write_parquet(sementara)
    sementara.replace(path)


def latih_model(
    con: duckdb.DuckDBPyConnection,
    tabel: str = "crimes_clean",
    out_dir: str | Path = "data/processed",
    test_days: int = 365,
    max_rows_latih: int = 300_000,
    max_rows_uji: int = 300_000,
    random_state: int = 42,
) -> dict[str, Any]:
    """Melatih model arrest dengan split waktu dan menulis Parquet output model."""
    tgl_min, tgl_max = con.execute(
        f"SELECT min(date), max(date) FROM {tabel}"
    ).fetchall()[0]
    if tgl_min is None or tgl_max is None:
        raise ValueError(f"Tabel '{tabel}' tidak memiliki data tanggal.")
    cutoff = tgl_max - timedelta(days=int(test_days))

    df_latih = _ambil_split(
        con,
        tabel,
        "date < CAST(? AS TIMESTAMP)",
        [cutoff.isoformat()],
        max_rows_latih,
        random_state,
    )
    df_uji = _ambil_split(
        con,
        tabel,
        "date >= CAST(? AS TIMESTAMP)",
        [cutoff.isoformat()],
        max_rows_uji,
        random_state + 1,
    )

    x_kat_latih = np.asarray(
        df_latih.select(KOLOM_KATEGORI).cast(pl.String).to_numpy(), dtype=object
    )
    x_num_latih = np.asarray(
        df_latih.select(KOLOM_NUMERIK).cast(pl.Float64).to_numpy(), dtype=float
    )
    y_latih = np.asarray(
        df_latih["arrest"].cast(pl.Int8).to_numpy(), dtype=int
    ).ravel()

    x_kat_uji = np.asarray(
        df_uji.select(KOLOM_KATEGORI).cast(pl.String).to_numpy(), dtype=object
    )
    x_num_uji = np.asarray(
        df_uji.select(KOLOM_NUMERIK).cast(pl.Float64).to_numpy(), dtype=float
    )
    y_uji = np.asarray(df_uji["arrest"].cast(pl.Int8).to_numpy(), dtype=int).ravel()

    encoder = OneHotEncoder(handle_unknown="ignore", sparse_output=True)
    encoder.fit(x_kat_latih)
    scaler = StandardScaler()
    scaler.fit(x_num_latih)

    def _gabung_fitur(x_kat: np.ndarray, x_num: np.ndarray) -> csr_matrix:
        kat = encoder.transform(x_kat)
        num = csr_matrix(scaler.transform(x_num))
        return sparse_hstack([kat, num], format="csr")

    x_latih = _gabung_fitur(x_kat_latih, x_num_latih)
    x_uji = _gabung_fitur(x_kat_uji, x_num_uji)

    model = LogisticRegression(max_iter=200, solver="lbfgs")
    model.fit(x_latih, y_latih)

    proba = model.predict_proba(x_uji)[:, 1]
    prediksi = (proba >= 0.5).astype(int)

    try:
        roc_auc = float(roc_auc_score(y_uji, proba))
    except ValueError:
        roc_auc = float("nan")
    metrik_nilai: list[tuple[str, float]] = [
        ("roc_auc", roc_auc),
        ("f1", float(f1_score(y_uji, prediksi, zero_division=0))),
        ("precision", float(precision_score(y_uji, prediksi, zero_division=0))),
        ("recall", float(recall_score(y_uji, prediksi, zero_division=0))),
        ("n_latih", float(len(y_latih))),
        ("n_uji", float(len(y_uji))),
        ("n_fitur", float(x_latih.shape[1])),
    ]
    df_metrik = pl.DataFrame(
        {
            "model": [NAMA_MODEL] * len(metrik_nilai),
            "metric": [nama for nama, _ in metrik_nilai],
            "value": [nilai for _, nilai in metrik_nilai],
        }
    )

    nama_fitur = [
        *encoder.get_feature_names_out(KOLOM_KATEGORI),
        *KOLOM_NUMERIK,
    ]
    koefisien = np.abs(model.coef_[0])
    importance: dict[str, float] = {}
    for nama, nilai in zip(nama_fitur, koefisien):
        asli = _nama_fitur_asli(str(nama))
        importance[asli] = importance.get(asli, 0.0) + float(nilai)
    df_importance = (
        pl.DataFrame(
            {
                "feature": list(importance.keys()),
                "importance": list(importance.values()),
            }
        )
        .sort("importance", descending=True)
        .with_columns(pl.col("importance").round(6))
    )

    df_uji_prediksi = df_uji.with_columns(
        pl.Series("proba_pred", proba),
        pl.col("date").dt.truncate("1mo").cast(pl.Date).alias("month"),
    )
    df_prediksi_bulanan = (
        df_uji_prediksi.group_by("month")
        .agg(
            [
                pl.col("arrest").cast(pl.Int64).sum().alias("actual"),
                pl.col("proba_pred").sum().round(2).alias("predicted"),
            ]
        )
        .sort("month")
    )

    keluaran = Path(out_dir)
    berkas = {
        "model_metrics": keluaran / "model_metrics.parquet",
        "model_predictions_monthly": keluaran / "model_predictions_monthly.parquet",
        "model_feature_importance": keluaran / "model_feature_importance.parquet",
    }
    _tulis_parquet(df_metrik, berkas["model_metrics"])
    _tulis_parquet(df_prediksi_bulanan, berkas["model_predictions_monthly"])
    _tulis_parquet(df_importance, berkas["model_feature_importance"])

    path_artefak = keluaran / "model_arrest.joblib"
    joblib.dump(
        {
            "model": model,
            "encoder": encoder,
            "scaler": scaler,
            "kolom_kategori": KOLOM_KATEGORI,
            "kolom_numerik": KOLOM_NUMERIK,
            "cutoff": cutoff.date(),
            "nama_model": NAMA_MODEL,
        },
        path_artefak,
    )
    berkas["model_artefak"] = path_artefak

    return {
        "metrics": df_metrik,
        "predictions_monthly": df_prediksi_bulanan,
        "feature_importance": df_importance,
        "paths": berkas,
        "cutoff": cutoff.date(),
    }


def _daftar_berkas(pola: str) -> list[str]:
    berkas = sorted(p for p in glob.glob(pola) if Path(p).is_file())
    if not berkas and Path(pola).is_file():
        berkas = [pola]
    if not berkas:
        raise FileNotFoundError(f"Input data model tidak ditemukan: {pola}")
    return berkas


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Latih model klasifikasi arrest dari data bersih dan simpan outputnya."
    )
    parser.add_argument(
        "--input",
        default="data/intermediate/crimes_clean.parquet",
        help="Path atau glob Parquet data bersih.",
    )
    parser.add_argument("--output", default="data/processed")
    parser.add_argument("--test-days", type=int, default=365)
    parser.add_argument("--max-rows-latih", type=int, default=300_000)
    parser.add_argument("--max-rows-uji", type=int, default=300_000)
    args = parser.parse_args()

    berkas = _daftar_berkas(args.input)
    literal = "[" + ", ".join(f"'{_escape_sql(p)}'" for p in berkas) + "]"
    con = duckdb.connect()
    con.execute(
        f"CREATE OR REPLACE VIEW crimes_clean AS "
        f"SELECT * FROM read_parquet({literal}, union_by_name=true)"
    )
    hasil = latih_model(
        con,
        tabel="crimes_clean",
        out_dir=args.output,
        test_days=args.test_days,
        max_rows_latih=args.max_rows_latih,
        max_rows_uji=args.max_rows_uji,
    )
    print(f"Model {NAMA_MODEL} selesai; cutoff uji = {hasil['cutoff']}.")
    print(hasil["metrics"])
    print(f"Artefak model: {hasil['paths']['model_artefak']}")
    con.close()


if __name__ == "__main__":
    main()
