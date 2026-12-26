from __future__ import annotations

import calendar
import html
import math
import os
import random
from datetime import date
from pathlib import Path

import duckdb
import plotly.express as px
import plotly.graph_objects as go
import polars as pl
import streamlit as st

st.set_page_config(
    page_title="SafeScope Chicago — Analitik Kriminalitas",
    page_icon="🚓",
    layout="wide",
    initial_sidebar_state="expanded",
)

MARTS = (
    "temporal_monthly",
    "temporal_area_monthly",
    "area_summary",
    "hourly_pattern",
    "map_grid",
    "model_metrics",
    "model_predictions_monthly",
    "model_feature_importance",
)
MARTS_BACKEND = (
    "incidents_fact",
    "hourly_pattern",
    "map_grid",
    "model_metrics",
    "model_predictions_monthly",
    "model_feature_importance",
)
MODEL_MARTS = ("model_metrics", "model_predictions_monthly", "model_feature_importance")

AMBER = "#f5c518"
BLUE = "#4ea8de"
RED = "#e5484d"
GREEN = "#46c78a"
PLOT_BG = "#11141a"
GRID_COLOR = "#262b34"
TEXT = "#e6e9ef"
DAYS = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
MEASURE_LABEL = {
    "incidents": "Total Insiden",
    "arrests": "Insiden Berujung Penangkapan",
    "domestic_incidents": "Insiden Domestik",
}

CSS = r"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@600;700;800&display=swap');
:root {
  --ss-bg: #0b0c0e;
  --ss-surface: #15181e;
  --ss-surface-2: #1b1f26;
  --ss-border: #2a2f38;
  --ss-text: #f2f4f7;
  --ss-muted: #9aa3b2;
  --ss-dim: #6c7788;
  --ss-amber: #f5c518;
  --ss-danger: #e5484d;
}
[data-testid="stAppViewContainer"] {
  background:
    radial-gradient(1100px 480px at 82% -8%, rgba(245, 197, 24, 0.07), transparent 62%),
    repeating-linear-gradient(0deg, transparent 0 39px, rgba(255,255,255,0.014) 39px 40px),
    repeating-linear-gradient(90deg, transparent 0 39px, rgba(255,255,255,0.014) 39px 40px),
    var(--ss-bg);
  color: var(--ss-text);
}
[data-testid="stSidebar"] {
  background: #101317;
  border-right: 1px solid var(--ss-border);
}
[data-testid="stSidebar"] > div:first-child { padding-top: 1.4rem; }
.block-container { padding-top: 1.4rem; padding-bottom: 3rem; max-width: 92rem; }
h1, h2, h3 { font-family: "Barlow Condensed", "Arial Narrow", "Bahnschrift", "Segoe UI", sans-serif; letter-spacing: 0.02em; }
[data-testid="stMetric"] {
  background: linear-gradient(180deg, #191d24, #13161b);
  border: 1px solid var(--ss-border);
  border-top: 3px solid var(--ss-amber);
  border-radius: 4px;
  padding: 14px 16px 12px;
}
[data-testid="stMetricLabel"] {
  color: var(--ss-muted);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.12em;
  text-transform: uppercase;
}
[data-testid="stMetricValue"] {
  color: var(--ss-text);
  font-family: "Barlow Condensed", "Arial Narrow", "Segoe UI", sans-serif;
  font-size: 30px;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}
[data-testid="stMetricDelta"] { font-size: 11px; }
[data-testid="stTabs"] [data-baseweb="tab-list"] {
  gap: 6px;
  border-bottom: 1px solid var(--ss-border);
  padding-bottom: 0;
}
[data-testid="stTabs"] [data-baseweb="tab"] {
  color: var(--ss-muted);
  font-family: "Barlow Condensed", "Arial Narrow", "Segoe UI", sans-serif;
  font-size: 15px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  padding: 10px 16px;
  border-radius: 4px 4px 0 0;
}
[data-testid="stTabs"] [data-baseweb="tab"][aria-selected="true"] {
  color: var(--ss-amber);
  background: #171b22;
  border-bottom: 2px solid var(--ss-amber);
}
[data-testid="stTabs"] [data-baseweb="tab-highlight"] { display: none; }
[data-testid="stPlotlyChart"] {
  background: #11141a;
  border: 1px solid var(--ss-border);
  border-radius: 4px;
  padding: 8px 8px 2px;
}
.stButton > button {
  background: #1b1f26;
  color: var(--ss-text);
  border: 1px solid var(--ss-border);
  border-radius: 4px;
  font-family: "Barlow Condensed", "Arial Narrow", "Segoe UI", sans-serif;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}
.stButton > button:hover { border-color: var(--ss-amber); color: var(--ss-amber); }
[role="checkbox"], [role="radiogroup"] { accent-color: var(--ss-amber); }

.ss-hero {
  position: relative;
  display: flex;
  overflow: hidden;
  margin-bottom: 1.1rem;
  border: 1px solid var(--ss-border);
  border-left: 5px solid var(--ss-amber);
  border-radius: 4px;
  background:
    radial-gradient(680px 300px at 88% 10%, rgba(245, 197, 24, 0.12), transparent 60%),
    linear-gradient(112deg, #171b22, #0e1014 72%);
}
.ss-hero::after {
  content: "";
  position: absolute;
  top: 0;
  right: 0;
  width: 180px;
  height: 8px;
  background: repeating-linear-gradient(115deg, var(--ss-amber) 0 12px, #0b0c0e 12px 24px);
  opacity: 0.85;
}
.ss-hero-body { padding: 20px 26px 18px; width: 100%; }
.ss-eyebrow {
  font-family: "IBM Plex Mono", "Consolas", ui-monospace, monospace;
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.18em;
  color: var(--ss-amber);
  text-transform: uppercase;
  margin-bottom: 6px;
}
.ss-hero h1 {
  margin: 0;
  font-size: clamp(30px, 4vw, 46px);
  font-weight: 800;
  line-height: 1;
  letter-spacing: 0.01em;
  text-transform: uppercase;
}
.ss-hero h1 span { color: var(--ss-amber); }
.ss-hero p { margin: 9px 0 13px; max-width: 860px; color: var(--ss-muted); font-size: 13px; }
.ss-badges { display: flex; flex-wrap: wrap; gap: 7px; }
.ss-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px 9px;
  border: 1px solid var(--ss-border);
  border-radius: 3px;
  background: rgba(11, 12, 14, 0.72);
  color: var(--ss-muted);
  font-family: "IBM Plex Mono", "Consolas", ui-monospace, monospace;
  font-size: 10px;
  letter-spacing: 0.08em;
}
.ss-badge b { color: var(--ss-text); }
.ss-badge .dot { width: 7px; height: 7px; border-radius: 50%; background: var(--ss-amber); }
.ss-badge .dot.live { background: var(--ss-danger); box-shadow: 0 0 8px rgba(229, 72, 77, 0.8); }

.ss-side-title {
  font-family: "Barlow Condensed", "Arial Narrow", "Segoe UI", sans-serif;
  font-size: 22px;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--ss-text);
  border-bottom: 2px solid var(--ss-amber);
  padding-bottom: 7px;
  margin-bottom: 4px;
}
.ss-side-sub {
  font-family: "IBM Plex Mono", "Consolas", ui-monospace, monospace;
  font-size: 10px;
  letter-spacing: 0.1em;
  color: var(--ss-dim);
  margin-bottom: 18px;
}
.ss-section-label {
  margin: 22px 0 10px;
  padding-left: 9px;
  border-left: 3px solid var(--ss-amber);
  font-family: "IBM Plex Mono", "Consolas", ui-monospace, monospace;
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.16em;
  color: var(--ss-amber);
  text-transform: uppercase;
}
.ss-card {
  border: 1px solid var(--ss-border);
  border-left: 3px solid var(--ss-amber);
  border-radius: 4px;
  background: #13161c;
  padding: 14px 16px;
  margin-bottom: 10px;
}
.ss-card h4 {
  margin: 0 0 5px;
  font-family: "Barlow Condensed", "Arial Narrow", "Segoe UI", sans-serif;
  font-size: 17px;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--ss-text);
}
.ss-card p { margin: 0; font-size: 12.5px; line-height: 1.6; color: var(--ss-muted); }
.ss-card strong { color: var(--ss-amber); font-variant-numeric: tabular-nums; }
.ss-insight {
  display: flex;
  gap: 13px;
  align-items: flex-start;
  padding: 14px 16px;
  border: 1px solid var(--ss-border);
  border-radius: 4px;
  background: linear-gradient(115deg, #181c23, #11141a);
  margin-bottom: 10px;
}
.ss-insight-num {
  flex: 0 0 auto;
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border: 1px solid rgba(245, 197, 24, 0.45);
  background: rgba(245, 197, 24, 0.1);
  color: var(--ss-amber);
  font-family: "IBM Plex Mono", "Consolas", ui-monospace, monospace;
  font-size: 13px;
  font-weight: 700;
}
.ss-insight h4 {
  margin: 0 0 4px;
  font-family: "Barlow Condensed", "Arial Narrow", "Segoe UI", sans-serif;
  font-size: 17px;
  font-weight: 700;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}
.ss-insight p { margin: 0; font-size: 12.5px; line-height: 1.6; color: var(--ss-muted); }
.ss-insight strong { color: var(--ss-amber); font-variant-numeric: tabular-nums; }
.ss-note {
  border: 1px solid rgba(245, 197, 24, 0.28);
  background: rgba(245, 197, 24, 0.07);
  border-radius: 4px;
  padding: 12px 15px;
  font-size: 12px;
  line-height: 1.6;
  color: #e3d5a5;
}
.ss-note strong { color: var(--ss-amber); }
.ss-footer {
  margin-top: 26px;
  padding-top: 12px;
  border-top: 1px solid var(--ss-border);
  font-family: "IBM Plex Mono", "Consolas", ui-monospace, monospace;
  font-size: 10px;
  line-height: 1.7;
  letter-spacing: 0.04em;
  color: var(--ss-dim);
}
@media (max-width: 768px) {
  .block-container { padding-left: 0.8rem; padding-right: 0.8rem; }
  .ss-hero-body { padding: 16px 15px; }
  .ss-hero h1 { font-size: 30px; }
  [data-testid="stMetricValue"] { font-size: 24px; }
}
</style>
"""


def _fmt(value: int | float) -> str:
    return f"{int(round(value)):,}".replace(",", ".")


def _month_bounds(month_str: str) -> tuple[date, date]:
    year, month = (int(part) for part in month_str.split("-"))
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def _to_date(month_str: str) -> date:
    year, month = (int(part) for part in month_str.split("-"))
    return date(year, month, 1)


def _to_month(value: date) -> str:
    return f"{value.year:04d}-{value.month:02d}"


def _demo_marts() -> dict[str, pl.DataFrame]:
    rng = random.Random(2026)
    months = [f"{y:04d}-{m:02d}" for y in range(2022, 2027) for m in range(1, 13)]
    type_spec = [
        ("THEFT", 2500, 0.18, 0.08),
        ("BATTERY", 1850, 0.24, 0.28),
        ("DECEPTIVE PRACTICE", 1250, 0.09, 0.05),
        ("CRIMINAL DAMAGE", 1120, 0.11, 0.12),
        ("NARCOTICS", 950, 0.52, 0.02),
        ("ASSAULT", 890, 0.21, 0.16),
        ("BURGLARY", 740, 0.14, 0.09),
        ("MOTOR VEHICLE THEFT", 690, 0.12, 0.04),
        ("ROBBERY", 560, 0.19, 0.04),
        ("WEAPONS OFFENSE", 340, 0.48, 0.03),
        ("MURDER", 45, 0.61, 0.09),
        ("ARSON", 55, 0.20, 0.06),
    ]
    area_spec = [
        ("25", "001", 3), ("32", "001", 1), ("28", "002", 2), ("35", "002", 3),
        ("36", "003", 3), ("5", "004", 2), ("30", "004", 4), ("23", "006", 5),
        ("19", "006", 6), ("22", "007", 5), ("8", "008", 2), ("15", "009", 4),
        ("49", "010", 5), ("44", "011", 7),
    ]
    area_weights = [1.45, 1.30, 0.95, 0.85, 0.80, 1.10, 1.05, 0.92, 0.78, 0.88, 0.83, 0.74, 0.90, 0.70]

    tm_rows = []
    for idx, month in enumerate(months):
        m_num = int(month[-2:])
        seasonal = 1.0 + 0.09 * math.sin((m_num - 3) * math.pi / 6)
        trend = 1.04 - 0.0035 * idx
        for name, base, arrest_p, domestic_p in type_spec:
            incidents = max(1, int(round(base * seasonal * trend * rng.uniform(0.91, 1.09))))
            arrests = max(0, int(round(incidents * arrest_p * rng.uniform(0.87, 1.13))))
            domestic = max(0, int(round(incidents * domestic_p * rng.uniform(0.82, 1.18))))
            tm_rows.append((month, name, incidents, arrests, domestic))
    temporal_monthly = pl.DataFrame(
        tm_rows,
        schema=["month", "primary_type", "incidents", "arrests", "domestic_incidents"],
        orient="row",
    )

    tam_rows = []
    for idx, month in enumerate(months):
        seasonal = 1.0 + 0.08 * math.sin((int(month[-2:]) - 3) * math.pi / 6)
        trend = 1.04 - 0.0035 * idx
        for (area, district, ward), weight in zip(area_spec, area_weights, strict=True):
            incidents = max(1, int(round(940 * weight * seasonal * trend * rng.uniform(0.90, 1.10))))
            arrests = max(0, int(round(incidents * rng.uniform(0.17, 0.27))))
            tam_rows.append((month, area, district, ward, incidents, arrests))
    temporal_area_monthly = pl.DataFrame(
        tam_rows,
        schema=["month", "community_area", "district", "ward", "incidents", "arrests"],
        orient="row",
    )

    area_rows = []
    for (area, district, ward), weight in zip(area_spec, area_weights, strict=True):
        for name, base, arrest_p, domestic_p in type_spec[:8]:
            incidents = max(1, int(round(base * 0.78 * weight * rng.uniform(0.85, 1.15))))
            arrests = max(0, int(round(incidents * arrest_p * rng.uniform(0.85, 1.15))))
            domestic = max(0, int(round(incidents * domestic_p * rng.uniform(0.80, 1.20))))
            area_rows.append((area, district, ward, name, incidents, arrests, domestic))
    area_summary = pl.DataFrame(
        area_rows,
        schema=["community_area", "district", "ward", "primary_type", "incidents", "arrests", "domestic_incidents"],
        orient="row",
    )

    hourly_rows = []
    hour_curve = [0.28, 0.20, 0.16, 0.14, 0.16, 0.25, 0.42, 0.62, 0.78, 0.85, 0.90, 0.95,
                  1.00, 1.02, 1.00, 1.05, 1.12, 1.28, 1.38, 1.32, 1.18, 0.98, 0.72, 0.46]
    day_curve = [0.92, 0.95, 0.98, 1.00, 1.10, 1.26, 1.14]
    for d_idx, day in enumerate(DAYS):
        for hour in range(24):
            for name, base, _, _ in type_spec[:8]:
                incidents = max(1, int(round(base * 0.11 * hour_curve[hour] * day_curve[d_idx] * rng.uniform(0.9, 1.1))))
                hourly_rows.append((day, hour, name, incidents))
    hourly_pattern = pl.DataFrame(
        hourly_rows,
        schema=["day_of_week", "hour", "primary_type", "incidents"],
        orient="row",
    )

    hotspots = [(41.882, -87.628, 1.5), (41.874, -87.665, 1.1), (41.775, -87.620, 0.9), (41.925, -87.655, 0.7)]
    grid_rows = []
    for lat_step in range(16):
        for lon_step in range(19):
            lat = round(41.66 + lat_step * 0.02, 3)
            lon = round(-87.92 + lon_step * 0.02, 3)
            intensity = sum(w * math.exp(-(((lat - hlat) ** 2 + (lon - hlon) ** 2) / 0.0012)) for hlat, hlon, w in hotspots)
            incidents = int(round(intensity * 145 * rng.uniform(0.75, 1.25)))
            if incidents < 4:
                continue
            area = area_spec[(lat_step * 3 + lon_step) % len(area_spec)][0]
            arrests = max(0, int(round(incidents * rng.uniform(0.16, 0.28))))
            grid_rows.append((lat, lon, area, incidents, arrests))
    map_grid = pl.DataFrame(
        grid_rows,
        schema=["lat_bin", "lon_bin", "community_area", "incidents", "arrests"],
        orient="row",
    )

    model_metrics = pl.DataFrame(
        [("HistGradientBoosting (arrest)", "ROC-AUC", 0.781),
         ("HistGradientBoosting (arrest)", "F1", 0.432),
         ("HistGradientBoosting (arrest)", "Precision", 0.388),
         ("HistGradientBoosting (arrest)", "Recall", 0.488)],
        schema=["model", "metric", "value"],
        orient="row",
    )
    tm_last = temporal_monthly.filter(pl.col("month") >= "2025-01")
    monthly_arrests = tm_last.group_by("month").agg(pl.col("arrests").sum()).sort("month")
    model_predictions_monthly = pl.DataFrame(
        {"month": monthly_arrests["month"],
         "actual": monthly_arrests["arrests"],
         "predicted": [max(1, int(round(v * rng.uniform(0.90, 1.10)))) for v in monthly_arrests["arrests"]]},
    )
    model_feature_importance = pl.DataFrame(
        [("primary_type", 0.312), ("hour", 0.198), ("community_area", 0.164),
         ("domestic", 0.112), ("district", 0.088), ("day_of_week", 0.062),
         ("year", 0.038), ("month", 0.026)],
        schema=["feature", "importance"],
        orient="row",
    )
    return {
        "temporal_monthly": temporal_monthly,
        "temporal_area_monthly": temporal_area_monthly,
        "area_summary": area_summary,
        "hourly_pattern": hourly_pattern,
        "map_grid": map_grid,
        "model_metrics": model_metrics,
        "model_predictions_monthly": model_predictions_monthly,
        "model_feature_importance": model_feature_importance,
    }


def _duckdb_to_polars(con: duckdb.DuckDBPyConnection, sql: str) -> pl.DataFrame:
    try:
        return con.sql(sql).pl()
    except AttributeError:
        return pl.from_arrow(con.execute(sql).arrow())


def _secret(key: str) -> str:
    try:
        return str(st.secrets.get(key, "") or "")
    except Exception:
        return os.getenv(key, "")


def _source_info() -> tuple[str | None, str]:
    hf_dataset = (
        _secret("HF_DATASET_BASE") or _secret("HF_DATASET")
        or os.getenv("HF_DATASET_BASE") or os.getenv("SAFESCOPE_HF_DATASET") or ""
    ).strip()
    if hf_dataset:
        basis = hf_dataset if hf_dataset.startswith("hf://") else f"hf://datasets/{hf_dataset.strip('/')}"
        return basis, "HuggingFace Datasets"
    local_dir = Path(__file__).resolve().parent / "data" / "processed"
    if (local_dir / "incidents_fact.parquet").exists() or (local_dir / "temporal_monthly.parquet").exists():
        return str(local_dir), "Parquet Lokal"
    return None, "Data Contoh"


def _empty_model_marts() -> dict[str, pl.DataFrame]:
    return {
        "model_metrics": pl.DataFrame(schema={"model": pl.String, "metric": pl.String, "value": pl.Float64}),
        "model_predictions_monthly": pl.DataFrame(schema={"month": pl.String, "actual": pl.Int64, "predicted": pl.Float64}),
        "model_feature_importance": pl.DataFrame(schema={"feature": pl.String, "importance": pl.Float64}),
    }


def _derive_from_fact(fact: pl.DataFrame) -> dict[str, pl.DataFrame]:
    return {
        "temporal_monthly": (
            fact.group_by(["month_str", "primary_type"])
            .agg(pl.col("incidents").sum(), pl.col("arrests").sum(), pl.col("domestic_incidents").sum())
            .sort(["month_str", "primary_type"])
        ),
        "temporal_area_monthly": (
            fact.group_by(["month_str", "community_area", "district"])
            .agg(pl.col("incidents").sum(), pl.col("arrests").sum())
            .with_columns(pl.lit("").cast(pl.String).alias("ward"))
            .sort(["month_str", "community_area"])
        ),
        "area_summary": (
            fact.group_by(["community_area", "district", "primary_type"])
            .agg(pl.col("incidents").sum(), pl.col("arrests").sum(), pl.col("domestic_incidents").sum())
            .with_columns(pl.lit("").cast(pl.String).alias("ward"))
            .sort(["incidents"], descending=True)
        ),
    }


@st.cache_data(ttl=3600, show_spinner="Memuat marts agregat melalui DuckDB...")
def load_marts(source: str | None, token: str) -> tuple[dict[str, pl.DataFrame], str, str]:
    if not source:
        return _demo_marts(), "DEMO", "Data contoh deterministik sesuai data contract marts (HF/local belum tersedia)."
    con = duckdb.connect()
    errors = []
    try:
        con.execute("INSTALL httpfs; LOAD httpfs;")
    except Exception:
        pass
    if token and "hf://" in source:
        safe_token = token.replace("'", "''")
        try:
            con.execute(f"CREATE SECRET safescope_hf (TYPE HUGGINGFACE, TOKEN '{safe_token}')")
        except Exception:
            try:
                con.execute(f"SET hf_token='{safe_token}'")
            except Exception:
                pass
    def _baca(name: str) -> pl.DataFrame | None:
        path = f"{source}/{name}.parquet" if source.startswith("hf://") else str(Path(source) / f"{name}.parquet")
        safe_path = path.replace("'", "''")
        try:
            return _duckdb_to_polars(con, f"SELECT * FROM read_parquet('{safe_path}')")
        except Exception as exc:
            errors.append(f"{name}: {exc}")
            return None

    status = "HF" if source.startswith("hf://") else "LOKAL"
    fact = _baca("incidents_fact")
    if fact is not None and not fact.is_empty():
        marts = _derive_from_fact(_normalize(fact))
        for name in ("hourly_pattern", "map_grid"):
            frame = _baca(name)
            marts[name] = _normalize(frame) if frame is not None else pl.DataFrame()
        for name in MODEL_MARTS:
            frame = _baca(name)
            marts[name] = _normalize(frame) if frame is not None else _empty_model_marts()[name]
        con.close()
        return marts, status, ""
    prd = {name: _baca(name) for name in MARTS}
    con.close()
    if all(value is not None for value in prd.values()):
        return prd, status, ""
    demo = _demo_marts()
    detail = "; ".join(errors[:3]) if errors else "beberapa mart tidak ditemukan"
    return demo, "DEMO", f"Gagal memuat mart sumber ({detail}). Menampilkan data contoh sementara."


def _normalize(mart: pl.DataFrame) -> pl.DataFrame:
    df = mart.clone()
    if "month" in df.columns:
        df = df.with_columns(pl.col("month").cast(pl.String).str.slice(0, 7).alias("month_str"))
    for col in ("community_area", "district"):
        if col in df.columns:
            df = df.with_columns(pl.col(col).cast(pl.String))
    for col in ("incidents", "arrests", "domestic_incidents", "actual", "predicted", "hour"):
        if col in df.columns:
            df = df.with_columns(pl.col(col).cast(pl.Int64).fill_null(0))
    if "arrest" in df.columns and "arrests" not in df.columns and "incidents" in df.columns:
        df = df.with_columns(
            pl.when(pl.col("arrest").cast(pl.Boolean))
            .then(pl.col("incidents")).otherwise(0).cast(pl.Int64).alias("arrests")
        )
    if "domestic" in df.columns and "domestic_incidents" not in df.columns and "incidents" in df.columns:
        df = df.with_columns(
            pl.when(pl.col("domestic").cast(pl.Boolean))
            .then(pl.col("incidents")).otherwise(0).cast(pl.Int64).alias("domestic_incidents")
        )
    if "day_of_week" in df.columns:
        day_map = {
            "0": "Senin", "1": "Senin", "2": "Selasa", "3": "Rabu", "4": "Kamis",
            "5": "Jumat", "6": "Sabtu", "7": "Minggu",
            "Monday": "Senin", "Tuesday": "Selasa", "Wednesday": "Rabu", "Thursday": "Kamis",
            "Friday": "Jumat", "Saturday": "Sabtu", "Sunday": "Minggu",
        }
        df = df.with_columns(pl.col("day_of_week").cast(pl.String).replace(day_map))
    return df


def _style(fig: go.Figure, *, height: int = 360, x_title: str | None = None,
           y_title: str | None = None, legend: bool = False, title: str | None = None) -> go.Figure:
    layout = dict(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor=PLOT_BG,
        font=dict(family="Segoe UI, Arial, sans-serif", size=12, color=TEXT),
        margin=dict(l=58, r=22, t=54, b=56),
        height=height,
        showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0),
        hoverlabel=dict(bgcolor="#1b1f26", bordercolor="#3a414d", font=dict(color=TEXT)),
    )
    if title:
        layout["title"] = dict(text=title, x=0.0, y=0.97, font=dict(size=16, color="#f2f4f7"))
    fig.update_layout(**layout)
    fig.update_xaxes(title_text=x_title, gridcolor=GRID_COLOR, linecolor=GRID_COLOR, zerolinecolor=GRID_COLOR)
    fig.update_yaxes(title_text=y_title, gridcolor=GRID_COLOR, linecolor=GRID_COLOR, zerolinecolor=GRID_COLOR)
    return fig


def _empty(title: str) -> None:
    st.info(f"{title}: tidak ada data yang cocok dengan kombinasi filter terpilih.")


def _render_header(status: str, source_label: str, start_month: str, end_month: str, total: int) -> None:
    dot_class = "dot live" if status in ("HF", "LOKAL") else "dot"
    st.markdown(
        f'<div class="ss-hero"><div class="ss-hero-body">'
        f'<div class="ss-eyebrow">CPD DISPATCH // CHICAGO, IL · ANALISIS BIG DATA TUGAS 2</div>'
        f'<h1>SAFESCOPE <span>CHICAGO</span></h1>'
        f'<p>Dashboard analitik kriminalitas &amp; keamanan publik — mengeksplorasi pola waktu, '
        f'sebaran wilayah, jenis kejahatan, tingkat penangkapan, dan insiden domestik dari '
        f'data insiden Chicago Police Department (2001–sekarang).</p>'
        f'<div class="ss-badges">'
        f'<span class="ss-badge"><i class="{dot_class}"></i>SUMBER: <b>{html.escape(source_label)}</b></span>'
        f'<span class="ss-badge">PERIODE: <b>{start_month} → {end_month}</b></span>'
        f'<span class="ss-badge">INSIDEN TERFILTER: <b>{_fmt(total)}</b></span>'
        f'<span class="ss-badge">MART: <b>{len(MARTS)}</b></span>'
        f'</div></div></div>',
        unsafe_allow_html=True,
    )


def _render_sidebar(tm: pl.DataFrame, tam: pl.DataFrame, asum: pl.DataFrame) -> dict:
    st.sidebar.markdown('<div class="ss-side-title">CONTROL PANEL</div>', unsafe_allow_html=True)
    st.sidebar.markdown('<div class="ss-side-sub">SAFESCOPE // FILTER PARAMETERS</div>', unsafe_allow_html=True)

    months = sorted(tm["month_str"].unique().to_list())
    if not months:
        st.sidebar.warning("Tidak ada periode tersedia pada mart temporal.")
        return {}
    min_date, _ = _month_bounds(months[0])
    _, max_date = _month_bounds(months[-1])

    st.sidebar.markdown('<div class="ss-section-label">01 // WAKTU</div>', unsafe_allow_html=True)
    date_range = st.sidebar.date_input(
        "Rentang Tanggal",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
        format="YYYY-MM-DD",
        key="ss_dates",
    )
    if isinstance(date_range, tuple) and len(date_range) == 2:
        start_month, end_month = _to_month(date_range[0]), _to_month(date_range[1])
    elif isinstance(date_range, tuple) and date_range:
        start_month = end_month = _to_month(date_range[0])
    else:
        start_month, end_month = months[0], months[-1]
    if start_month > end_month:
        start_month, end_month = end_month, start_month

    st.sidebar.markdown('<div class="ss-section-label">02 // JENIS KEJAHATAN</div>', unsafe_allow_html=True)
    type_options = sorted(tm["primary_type"].cast(pl.String).unique().to_list())
    selected_types = st.sidebar.multiselect(
        "Pilih Primary Type",
        options=type_options,
        default=type_options,
        key="ss_types",
    )

    st.sidebar.markdown('<div class="ss-section-label">03 // WILAYAH</div>', unsafe_allow_html=True)
    area_options = sorted(set(asum["community_area"].unique().to_list()) | set(tam["community_area"].unique().to_list()))
    selected_areas = st.sidebar.multiselect(
        "Community Area",
        options=area_options,
        default=area_options,
        format_func=lambda value: f"Area {value}",
        key="ss_areas",
    )
    district_options = sorted(set(asum["district"].unique().to_list()) | set(tam["district"].unique().to_list()))
    selected_districts = st.sidebar.multiselect(
        "District",
        options=district_options,
        default=district_options,
        format_func=lambda value: f"District {value}",
        key="ss_districts",
    )

    st.sidebar.markdown('<div class="ss-section-label">04 // FLAG INSIDEN</div>', unsafe_allow_html=True)
    only_arrest = st.sidebar.checkbox("Hanya Penangkapan (arrest)", key="ss_arrest")
    only_domestic = st.sidebar.checkbox("Hanya Insiden Domestik", key="ss_domestic")
    if only_arrest and only_domestic:
        st.sidebar.caption("Marts tidak menyediakan irisan domestik ∩ arrest; metrik utama memakai insiden domestik.")

    st.sidebar.markdown("---")
    if st.sidebar.button("Reset Filter", use_container_width=True):
        for key in ("ss_dates", "ss_types", "ss_areas", "ss_districts", "ss_arrest", "ss_domestic"):
            st.session_state.pop(key, None)
        st.rerun()

    measure = "domestic_incidents" if only_domestic else ("arrests" if only_arrest else "incidents")
    return {
        "start_month": start_month,
        "end_month": end_month,
        "types": selected_types,
        "areas": selected_areas,
        "districts": selected_districts,
        "measure": measure,
    }


def _trend_chart(df: pl.DataFrame, measure: str, label: str) -> go.Figure:
    trend = (
        df.group_by("month_str")
        .agg(pl.col("incidents").sum().alias("incidents"),
             pl.col("arrests").sum().alias("arrests"),
             pl.col("domestic_incidents").sum().alias("domestic_incidents"))
        .sort("month_str")
        .with_columns(pl.col(measure).rolling_mean(window_size=3).alias("ma3"))
    )
    fig = go.Figure()
    if measure != "incidents":
        fig.add_bar(x=trend["month_str"].to_list(), y=trend["incidents"].to_list(),
                    name="Semua Insiden", marker=dict(color="#2a3340"), opacity=0.7)
    fig.add_scatter(x=trend["month_str"].to_list(), y=trend[measure].to_list(),
                    mode="lines+markers", name=label, line=dict(color=AMBER, width=2.4),
                    marker=dict(size=4, color=AMBER))
    fig.add_scatter(x=trend["month_str"].to_list(), y=trend["ma3"].to_list(),
                    mode="lines", name="Moving Average 3 Bulan", line=dict(color=BLUE, width=2, dash="dash"))
    return _style(fig, height=400, x_title="Bulan", y_title="Jumlah Insiden", legend=True,
                  title=f"Tren Bulanan — {label} + Moving Average")


def _top_types_chart(df: pl.DataFrame, measure: str, label: str) -> go.Figure:
    top = (
        df.group_by("primary_type")
        .agg(pl.col(measure).sum().alias("nilai"))
        .sort("nilai", descending=True)
        .head(10)
        .reverse()
    )
    values = top["nilai"].to_list()
    fig = go.Figure(go.Bar(
        x=values,
        y=top["primary_type"].to_list(),
        orientation="h",
        marker=dict(color=values, colorscale=[[0, "#7a5b12"], [0.6, AMBER], [1, "#ff6b4a"]]),
        text=[_fmt(v) for v in values],
        textposition="outside",
        hovertemplate="%{y}: %{x:,}<extra></extra>",
    ))
    return _style(fig, height=420, x_title=label, y_title="Jenis Kejahatan",
                  title="Top 10 Jenis Kejahatan")


def _heatmap_chart(df: pl.DataFrame) -> go.Figure:
    piv = (
        df.group_by(["day_of_week", "hour"])
        .agg(pl.col("incidents").sum().alias("incidents"))
    )
    hours = list(range(24))
    days = [day for day in DAYS if day in piv["day_of_week"].to_list()]
    matrix = [
        [piv.filter((pl.col("day_of_week") == day) & (pl.col("hour") == hour))["incidents"].sum() or 0
         for hour in hours]
        for day in days
    ]
    fig = go.Figure(go.Heatmap(
        z=matrix,
        x=[f"{h:02d}" for h in hours],
        y=days,
        colorscale=[[0, "#14181f"], [0.35, "#6d4b0e"], [0.7, AMBER], [1, "#ff4d4d"]],
        colorbar=dict(title="Insiden", thickness=12),
        hovertemplate="%{y} · %{x}:00 — %{z:,} insiden<extra></extra>",
    ))
    fig = _style(fig, height=340, x_title="Jam (00–23)", y_title="Hari",
                 title="Heatmap Jam × Hari — Pola Waktu Insiden")
    fig.update_xaxes(dtick=2, showgrid=False)
    fig.update_yaxes(showgrid=False, autorange="reversed")
    return fig


def _donut_chart(incidents: int, domestic: int) -> go.Figure:
    non_domestic = max(0, incidents - domestic)
    fig = go.Figure(go.Pie(
        labels=["Insiden Domestik", "Non-Domestik"],
        values=[domestic, non_domestic],
        hole=0.66,
        marker=dict(colors=[RED, "#39424f"], line=dict(color=PLOT_BG, width=2)),
        textinfo="percent+label",
        hovertemplate="%{label}: %{value:,} (%{percent})<extra></extra>",
    ))
    fig = _style(fig, height=360, title="Komposisi Insiden Domestik vs Non-Domestik")
    fig.update_layout(showlegend=True, legend=dict(orientation="h", y=-0.05, x=0.5, xanchor="center"))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


def _arrest_district_chart(df: pl.DataFrame, overall_rate: float) -> go.Figure:
    agg = (
        df.group_by("district")
        .agg(pl.col("incidents").sum().alias("incidents"), pl.col("arrests").sum().alias("arrests"))
        .filter(pl.col("incidents") > 0)
        .with_columns((100 * pl.col("arrests") / pl.col("incidents")).round(1).alias("rate"))
        .sort("rate", descending=True)
    )
    values = agg["rate"].to_list()
    fig = go.Figure(go.Bar(
        x=agg["district"].to_list(),
        y=values,
        marker=dict(color=values, colorscale=[[0, "#39424f"], [0.55, BLUE], [1, AMBER]]),
        text=[f"{v:.1f}%" for v in values],
        textposition="outside",
        hovertemplate="District %{x}: %{y:.1f}%<extra></extra>",
    ))
    fig.add_hline(y=overall_rate, line=dict(color=RED, width=1.6, dash="dash"),
                  annotation_text=f"Rata-rata {overall_rate:.1f}%", annotation_position="top right")
    return _style(fig, height=380, x_title="District", y_title="Tingkat Penangkapan (%)",
                  title="Tingkat Penangkapan per District")


def _area_bar_chart(df: pl.DataFrame, measure: str, label: str) -> go.Figure:
    agg = (
        df.group_by("community_area")
        .agg(pl.col(measure).sum().alias("nilai"))
        .sort("nilai", descending=True)
        .head(15)
        .reverse()
    )
    values = agg["nilai"].to_list()
    fig = go.Figure(go.Bar(
        x=values,
        y=[f"Area {a}" for a in agg["community_area"].to_list()],
        orientation="h",
        marker=dict(color=AMBER),
        text=[_fmt(v) for v in values],
        textposition="outside",
    ))
    return _style(fig, height=460, x_title=label, y_title="Community Area",
                  title="Sebaran Insiden per Community Area (Fallback Peta)")


def _map_chart(grid: pl.DataFrame, measure: str, label: str) -> go.Figure:
    agg = (
        grid.group_by(["lat_bin", "lon_bin", "community_area"])
        .agg(pl.col("incidents").sum().alias("incidents"), pl.col("arrests").sum().alias("arrests"))
    )
    agg = agg.with_columns(pl.col(measure if measure in agg.columns else "incidents").alias("bobot"))
    fig = px.scatter_map(
        agg.to_pandas(),
        lat="lat_bin",
        lon="lon_bin",
        size="bobot",
        color="incidents",
        hover_name="community_area",
        hover_data={"incidents": True, "arrests": True, "lat_bin": False, "lon_bin": False},
        color_continuous_scale=[[0, BLUE], [0.55, AMBER], [1, RED]],
        size_max=26,
        opacity=0.82,
        map_style="open-street-map",
        zoom=10,
        center=dict(lat=41.878, lon=-87.630),
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        font=dict(color=TEXT, size=12),
        margin=dict(l=8, r=8, t=54, b=8),
        height=460,
        title=dict(text=f"Peta Sebaran Agregat (Grid) — {label}", x=0.0, y=0.97, font=dict(size=16, color="#f2f4f7")),
    )
    return fig


def _model_tab(marts: dict[str, pl.DataFrame]) -> tuple[float, float]:
    st.markdown('<div class="ss-section-label">EVALUASI MODEL KLASIFIKASI PENANGKAPAN</div>', unsafe_allow_html=True)
    metrics = _normalize(marts["model_metrics"])
    metric_map = {}
    if not metrics.is_empty():
        for row in metrics.iter_rows(named=True):
            metric_map[str(row["metric"])] = float(row["value"])
        model_name = str(metrics["model"][0]) if "model" in metrics.columns else "Model Arrest"
        st.caption(f"Model: {model_name} · split berbasis waktu (latih data lama, uji periode terbaru)")
        cols = st.columns(4)
        for col, key in zip(cols, ("ROC-AUC", "F1", "Precision", "Recall"), strict=True):
            value = metric_map.get(key)
            col.metric(key, f"{value:.3f}" if value is not None else "—")
    else:
        st.info("Metrik model belum tersedia pada marts.")
    roc_auc = metric_map.get("ROC-AUC", 0.0)
    f1 = metric_map.get("F1", 0.0)

    st.divider()
    preds = _normalize(marts["model_predictions_monthly"]).sort("month_str")
    col_left, col_right = st.columns([1.4, 1])
    with col_left:
        if preds.is_empty():
            _empty("Grafik Aktual vs Prediksi")
        else:
            fig = go.Figure()
            fig.add_scatter(x=preds["month_str"].to_list(), y=preds["actual"].to_list(),
                            mode="lines", name="Aktual", line=dict(color=AMBER, width=2.4))
            fig.add_scatter(x=preds["month_str"].to_list(), y=preds["predicted"].to_list(),
                            mode="lines", name="Prediksi", line=dict(color=BLUE, width=2.2, dash="dash"))
            _style(fig, height=350, x_title="Bulan", y_title="Jumlah Penangkapan", legend=True,
                   title="Aktual vs Prediksi Penangkapan Bulanan")
            st.plotly_chart(fig, width="stretch")
    with col_right:
        importance = marts["model_feature_importance"].sort("importance", descending=True).reverse()
        if importance.is_empty():
            _empty("Feature Importance")
        else:
            values = importance["importance"].to_list()
            fig_imp = go.Figure(go.Bar(
                x=values,
                y=importance["feature"].to_list(),
                orientation="h",
                marker=dict(color=BLUE),
                text=[f"{v:.3f}" for v in values],
                textposition="outside",
            ))
            _style(fig_imp, height=350, x_title="Kontribusi (Importance)", y_title="Fitur",
                   title="Kontribusi Fitur Model")
            st.plotly_chart(fig_imp, width="stretch")

    st.markdown(
        '<div class="ss-note"><strong>Catatan keadilan &amp; keterbatasan:</strong> '
        'Variabel <code>arrest</code> mencerminkan apakah ada penangkapan yang dilaporkan, '
        'bukan ukuran kesalahan atau kepastian hukum. Model dipengaruhi bias pelaporan, '
        'perbedaan praktik penegakan hukum antarwilayah, serta sifat data kepolisian yang '
        'preliminer dan dapat berubah pasca-fakta.</div>',
        unsafe_allow_html=True,
    )
    return roc_auc, f1


def _render_insights(insights: list[tuple[str, str]]) -> None:
    for index, (title, body) in enumerate(insights, 1):
        st.markdown(
            f'<div class="ss-insight"><span class="ss-insight-num">{index:02d}</span>'
            f'<div><h4>{html.escape(title)}</h4><p>{body}</p></div></div>',
            unsafe_allow_html=True,
        )


def main() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    source, source_label = _source_info()
    marts, status, note = load_marts(source, _secret("HF_TOKEN"))
    if note:
        st.warning(note)

    tm = _normalize(marts["temporal_monthly"])
    tam = _normalize(marts["temporal_area_monthly"])
    asum = _normalize(marts["area_summary"])
    hourly = _normalize(marts["hourly_pattern"])
    grid = _normalize(marts["map_grid"])

    st.sidebar.markdown(
        f'<div class="ss-note" style="margin-top:14px;"><strong>STATUS: {status}</strong><br>'
        f'Marts dibaca via DuckDB &amp; di-cache (@st.cache_data). '
        f'Tidak ada baris insiden individual yang dimuat.</div>',
        unsafe_allow_html=True,
    )
    filters = _render_sidebar(tm, tam, asum)
    if not filters:
        st.error("Mart temporal tidak memiliki data.")
        return

    start_month = filters["start_month"]
    end_month = filters["end_month"]
    selected_types = filters["types"]
    selected_areas = filters["areas"]
    selected_districts = filters["districts"]
    measure = filters["measure"]
    label = MEASURE_LABEL[measure]

    tm_f = tm.filter(
        (pl.col("month_str") >= start_month) & (pl.col("month_str") <= end_month)
        & pl.col("primary_type").is_in(selected_types)
    )
    tam_f = tam.filter(
        (pl.col("month_str") >= start_month) & (pl.col("month_str") <= end_month)
        & pl.col("community_area").is_in(selected_areas)
        & pl.col("district").is_in(selected_districts)
    )
    asum_f = asum.filter(
        pl.col("community_area").is_in(selected_areas)
        & pl.col("district").is_in(selected_districts)
        & pl.col("primary_type").is_in(selected_types)
    )
    hourly_f = hourly.filter(pl.col("primary_type").is_in(selected_types))
    grid_f = grid.filter(pl.col("community_area").is_in(selected_areas))

    incidents = int(tm_f["incidents"].sum() or 0)
    arrests = int(tm_f["arrests"].sum() or 0)
    domestic = int(tm_f["domestic_incidents"].sum() or 0)
    arrest_rate = 100 * arrests / incidents if incidents else 0.0
    domestic_rate = 100 * domestic / incidents if incidents else 0.0
    by_type = tm_f.group_by("primary_type").agg(pl.col(measure).sum().alias("nilai")).sort("nilai", descending=True)
    top_type = str(by_type["primary_type"][0]) if not by_type.is_empty() else "—"
    measure_total = int(by_type["nilai"].sum() or 0)
    top_type_share = 100 * int(by_type["nilai"][0]) / measure_total if not by_type.is_empty() and measure_total else 0.0

    _render_header(status, source_label, start_month, end_month, int(tm_f[measure].sum() or 0) if not tm_f.is_empty() else 0)

    monthly_rate = (
        tm_f.group_by("month_str")
        .agg(pl.col("incidents").sum().alias("inc"), pl.col("arrests").sum().alias("arr"))
        .filter(pl.col("inc") > 0)
        .with_columns((100 * pl.col("arr") / pl.col("inc")).alias("rate"))
        .sort("month_str")
    )
    delta_pp = 0.0
    if monthly_rate.height >= 2:
        split = monthly_rate.height // 2
        delta_pp = monthly_rate["rate"][split:].mean() - monthly_rate["rate"][:split].mean()

    k1, k2, k3, k4 = st.columns(4)
    k1.metric(f"Total · {label}", _fmt(int(tm_f[measure].sum() or 0)),
              delta=f"{_fmt(incidents)} seluruh insiden" if measure != "incidents" else None)
    k2.metric("Tingkat Penangkapan", f"{arrest_rate:.1f}%", delta=f"{delta_pp:+.1f} pp vs awal periode")
    k3.metric("Insiden Domestik", f"{domestic_rate:.1f}%", delta=f"{_fmt(domestic)} insiden")
    k4.metric("Jenis Kejahatan Teratas", top_type, delta=f"{top_type_share:.1f}% dari {label}")

    if tm_f.is_empty():
        st.warning("Tidak ada data yang cocok dengan kombinasi filter terpilih. Longgarkan rentang tanggal, jenis kejahatan, atau wilayah.")
        return

    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "01 · Tren & Waktu", "02 · Distribusi", "03 · Peta & Wilayah", "04 · Model ML", "05 · Insight & Etika",
    ])

    with tab1:
        st.plotly_chart(_trend_chart(tm_f, measure, label), width="stretch")
        if hourly_f.is_empty():
            _empty("Heatmap Jam × Hari")
        else:
            st.plotly_chart(_heatmap_chart(hourly_f), width="stretch")

    with tab2:
        c1, c2 = st.columns([1.6, 1])
        with c1:
            st.plotly_chart(_top_types_chart(tm_f, measure, label), width="stretch")
        with c2:
            st.plotly_chart(_donut_chart(incidents, domestic), width="stretch")

    with tab3:
        st.toggle("Tampilkan bar per community area (tanpa peta OSM)", key="ss_map_bar")
        if st.session_state["ss_map_bar"] or grid_f.is_empty():
            st.plotly_chart(_area_bar_chart(asum_f if not asum_f.is_empty() else tam_f, measure, label), width="stretch")
        else:
            try:
                st.plotly_chart(_map_chart(grid_f, measure, label), width="stretch")
            except Exception as exc:
                st.info(f"Peta OSM tidak dapat dirender ({exc}); beralih ke bar per community area.")
                st.plotly_chart(_area_bar_chart(asum_f if not asum_f.is_empty() else tam_f, measure, label), width="stretch")
        if tam_f.is_empty():
            _empty("Tingkat Penangkapan per District")
        else:
            st.plotly_chart(_arrest_district_chart(tam_f, arrest_rate), width="stretch")

    with tab4:
        roc_auc, f1 = _model_tab(marts)
    with tab5:
        pass

    area_rank = (
        tam_f.group_by("community_area")
        .agg(pl.col("incidents").sum().alias("inc"))
        .filter(pl.col("inc") > 0)
        .sort("inc", descending=True)
    )
    peak = hourly_f.group_by(["day_of_week", "hour"]).agg(pl.col("incidents").sum().alias("inc")).sort("inc", descending=True)
    peak_day = str(peak["day_of_week"][0]) if not peak.is_empty() else "—"
    peak_hour = int(peak["hour"][0]) if not peak.is_empty() else 0
    top_area = str(area_rank["community_area"][0]) if not area_rank.is_empty() else "—"
    top_area_inc = int(area_rank["inc"][0]) if not area_rank.is_empty() else 0
    low_area = str(area_rank["community_area"][-1]) if not area_rank.is_empty() else "—"
    low_area_inc = int(area_rank["inc"][-1]) if not area_rank.is_empty() else 0
    top_type_inc = int(tm_f.filter(pl.col("primary_type") == top_type)["incidents"].sum() or 0)
    top_type_contribution = 100 * int(tm_f.filter(pl.col("primary_type") == top_type)["incidents"].sum() or 0) / incidents if incidents else 0.0

    insights = [
        ("Jenis Kejahatan Paling Dominan",
         f"<strong>{html.escape(top_type)}</strong> menjadi jenis kejahatan teratas dengan "
         f"<strong>{top_type_contribution:.1f}%</strong> kontribusi ({_fmt(top_type_inc)} dari {_fmt(incidents)} insiden) "
         f"pada rentang {start_month} – {end_month}."),
        ("Kesenjangan Beban Insiden Antarwilayah",
         f"Community Area <strong>{html.escape(top_area)}</strong> mencatat beban insiden tertinggi "
         f"(<strong>{_fmt(top_area_inc)}</strong>), sementara Area <strong>{html.escape(low_area)}</strong> "
         f"terendah (<strong>{_fmt(low_area_inc)}</strong>) — selisih "
         f"<strong>{_fmt(top_area_inc - low_area_inc)}</strong> insiden."),
        ("Arah Tren Tingkat Penangkapan",
         f"Tingkat penangkapan keseluruhan <strong>{arrest_rate:.1f}%</strong> "
         f"({_fmt(arrests)} penangkapan). Paruh kedua periode "
         f"{'naik' if delta_pp >= 0 else 'turun'} <strong>{abs(delta_pp):.1f} poin persentase</strong> "
         f"dibanding paruh pertama."),
        ("Proporsi &amp; Pola Waktu Insiden Domestik",
         f"Insiden domestik menyumbang <strong>{domestic_rate:.1f}%</strong> "
         f"(<strong>{_fmt(domestic)}</strong> insiden). Secara keseluruhan, aktivitas insiden memuncak pada "
         f"<strong>{html.escape(peak_day)} pukul {peak_hour:02d}:00</strong>."),
        ("Kinerja Model Prediksi Penangkapan",
         f"Model klasifikasi arrest mencapai <strong>ROC-AUC {roc_auc:.3f}</strong> dan "
         f"<strong>F1 {f1:.3f}</strong> pada uji temporal. Hasil ini berguna untuk ringkasan agregat, "
         f"bukan penilaian individual maupun kepastian hukum."),
        ("Konsentrasi Hotspot Spasial",
         f"Sebaran grid agregat menunjukkan konsentrasi insiden tertinggi di "
         f"<strong>{_fmt(grid_f['incidents'].max() or 0)}</strong> insiden per sel grid; "
         f"ditampilkan pada tingkat community area/grid tanpa alamat individual."),
    ]

    with tab5:
        st.markdown('<div class="ss-section-label">NARASI INSIGHT BERANGKA</div>', unsafe_allow_html=True)
        _render_insights(insights)
        st.markdown('<div class="ss-section-label">ETIKA DATA &amp; UU PDP</div>', unsafe_allow_html=True)
        st.markdown(
            '<div class="ss-card"><h4>Perlindungan Data &amp; Disclaimer</h4><p>'
            'Dashboard hanya menampilkan <strong>agregasi</strong> (bulan, jenis kejahatan, community area, '
            'district, dan grid), tidak pernah baris insiden individual atau alamat/blok spesifik. '
            'Dataset CPD tidak memuat nama/identitas pribadi; alamat dipotong ke level blok dan koordinat '
            'digeser acak. Data merupakan laporan kepolisian preliminer, bukan statistik resmi UCR/NIBRS, dan '
            'dapat berubah pasca-fakta. Tidak ada klaim endorsement dari City of Chicago. '
            'Selaras dengan UU PDP No. 27 Tahun 2022, tidak ada pengenal pribadi yang diproses atau '
            'dipublikasikan. Hindari stigmatisasi wilayah saat menginterpretasi angka.</p></div>',
            unsafe_allow_html=True,
        )

    st.markdown(
        '<div class="ss-footer">SAFESCOPE CHICAGO // TUGAS 2 ANALISIS BIG DATA · '
        'SUMBER: CHICAGO POLICE DEPARTMENT (CLEAR) VIA CHICAGO DATA PORTAL · '
        'AGREGASI DUCKDB ATAS PARQUET MARTS · TIDAK UNTUK PENILAIAN INDIVIDUAL</div>',
        unsafe_allow_html=True,
    )


main()
