from __future__ import annotations

import html
import json
import os
import sys
from datetime import date
from pathlib import Path

import plotly.express as px
import plotly.graph_objects as go
import polars as pl
import streamlit as st

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src import queries as q

st.set_page_config(
    page_title="SafeScope Chicago — Analitik Kriminalitas",
    page_icon="🚓",
    layout="wide",
    initial_sidebar_state="expanded",
)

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


def _to_month(value: date) -> str:
    return f"{value.year:04d}-{value.month:02d}"


def _secret(key: str) -> str:
    try:
        return str(st.secrets.get(key, "") or "")
    except Exception:
        return os.getenv(key, "")


def _source_info() -> tuple[str | None, str, str]:
    hf_dataset = (
        _secret("HF_DATASET_BASE")
        or _secret("HF_DATASET")
        or os.getenv("HF_DATASET_BASE")
        or os.getenv("SAFESCOPE_HF_DATASET")
        or ""
    ).strip()
    if hf_dataset:
        basis = (
            hf_dataset
            if hf_dataset.startswith("hf://")
            else f"hf://datasets/{hf_dataset.strip('/')}"
        )
        return basis, "HuggingFace Datasets", "HF"
    local_dir = ROOT / "data" / "processed"
    if (local_dir / "incidents_fact.parquet").exists():
        return str(local_dir), "Parquet Lokal", "LOKAL"
    if q.DEFAULT_DATASET_BASE:
        return q.DEFAULT_DATASET_BASE, "HuggingFace Datasets", "HF"
    return None, "Belum dikonfigurasi", "NONE"


@st.cache_resource(show_spinner=False)
def _koneksi(source: str, token: str):
    return q.buat_koneksi(source, token or None)


def _filter_key(filter_dict: dict) -> str:
    return json.dumps(filter_dict, sort_keys=True, default=str)


@st.cache_data(ttl=3600, show_spinner=False)
def _query(
    nama: str,
    source: str,
    filter_key: str,
    token: str,
    n: int | None = None,
) -> pl.DataFrame:
    con = _koneksi(source, token)
    if nama == "query_pilihan_filter":
        return q.query_pilihan_filter(con)
    if nama in (
        "query_metrik_model",
        "query_prediksi_bulanan",
        "query_feature_importance",
    ):
        return getattr(q, nama)(con)
    filter_ = json.loads(filter_key)
    fn = getattr(q, nama)
    if nama == "query_top_jenis":
        return fn(con, filter_, n=n or 10)
    if nama in ("query_sebaran_area", "query_sebaran_district"):
        return fn(con, filter_, n=n)
    return fn(con, filter_)


def _model_query(nama: str, source: str, token: str) -> pl.DataFrame:
    try:
        return _normalize(_query(nama, source, "{}", token))
    except Exception:
        return pl.DataFrame()


def _normalize(mart: pl.DataFrame) -> pl.DataFrame:
    if mart is None:
        return pl.DataFrame()
    df = mart.clone()
    if "month" in df.columns:
        df = df.with_columns(
            pl.col("month").cast(pl.String).str.slice(0, 7).alias("month_str")
        )
    for col in ("community_area", "district", "primary_type", "feature", "model", "metric"):
        if col in df.columns:
            df = df.with_columns(pl.col(col).cast(pl.String))
    for col in ("incidents", "arrests", "domestic_incidents", "actual", "hour"):
        if col in df.columns:
            df = df.with_columns(pl.col(col).cast(pl.Int64).fill_null(0))
    for col in ("predicted", "importance", "value", "tingkat_penangkapan_persen"):
        if col in df.columns:
            df = df.with_columns(pl.col(col).cast(pl.Float64))
    if "day_of_week" in df.columns:
        day_map = {
            "1": "Senin", "2": "Selasa", "3": "Rabu", "4": "Kamis",
            "5": "Jumat", "6": "Sabtu", "7": "Minggu",
        }
        df = df.with_columns(
            pl.col("day_of_week").cast(pl.String).replace(day_map)
        )
    return df


def _style(
    fig: go.Figure,
    *,
    height: int = 360,
    x_title: str | None = None,
    y_title: str | None = None,
    legend: bool = False,
    title: str | None = None,
) -> go.Figure:
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor=PLOT_BG,
        font=dict(family="Segoe UI, Arial, sans-serif", size=12, color=TEXT),
        margin=dict(l=58, r=22, t=54, b=56),
        height=height,
        title=dict(
            text=title or "",
            x=0.0,
            xanchor="left",
            font=dict(size=16, color="#f2f4f7"),
        ),
        hoverlabel=dict(
            bgcolor="#171b22", bordercolor=GRID_COLOR, font=dict(color=TEXT)
        ),
        legend=(
            dict(orientation="h", y=1.02, x=0.0, xanchor="left", bgcolor="rgba(0,0,0,0)")
            if legend
            else dict()
        ),
    )
    if x_title is not None:
        fig.update_xaxes(
            title=dict(text=x_title, font=dict(size=11, color="#9aa3b2")),
            gridcolor=GRID_COLOR,
            zeroline=False,
        )
    if y_title is not None:
        fig.update_yaxes(
            title=dict(text=y_title, font=dict(size=11, color="#9aa3b2")),
            gridcolor=GRID_COLOR,
            zeroline=False,
        )
    return fig


def _empty(title: str) -> None:
    st.info(f"{title}: tidak ada data yang cocok dengan kombinasi filter terpilih.")


def _render_header(
    status: str,
    source_label: str,
    start_month: str,
    end_month: str,
    total: int,
) -> None:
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
        f'<span class="ss-badge">MART: <b>{len(q.MART_FILES)}</b></span>'
        f'</div></div></div>',
        unsafe_allow_html=True,
    )


def _render_sidebar(pilihan: dict) -> dict:
    def _label_area(value: str) -> str:
        if value == "UNKNOWN":
            return "Tidak diketahui"
        if value == "0":
            return "Tidak diketahui (kode 0)"
        return f"Area {value}"

    def _label_district(value: str) -> str:
        return "Tidak diketahui" if value == "UNKNOWN" else f"District {value}"

    st.sidebar.markdown(
        '<div class="ss-side-title">CONTROL PANEL</div>', unsafe_allow_html=True
    )
    st.sidebar.markdown(
        '<div class="ss-side-sub">SAFESCOPE // FILTER PARAMETERS</div>',
        unsafe_allow_html=True,
    )

    min_date = date.fromisoformat(str(pilihan["tanggal_min"])[:10])
    max_date = date.fromisoformat(str(pilihan["tanggal_max"])[:10])

    st.sidebar.markdown(
        '<div class="ss-section-label">01 // WAKTU</div>', unsafe_allow_html=True
    )
    date_range = st.sidebar.date_input(
        "Rentang Tanggal",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
        format="YYYY-MM-DD",
        key="ss_dates",
    )
    if isinstance(date_range, tuple) and len(date_range) == 2:
        start_date, end_date = date_range
    elif isinstance(date_range, tuple) and date_range:
        start_date = end_date = date_range[0]
    else:
        start_date, end_date = min_date, max_date
    if start_date > end_date:
        start_date, end_date = end_date, start_date

    type_options = pilihan["primary_types"]
    st.sidebar.markdown(
        '<div class="ss-section-label">02 // JENIS KEJAHATAN</div>',
        unsafe_allow_html=True,
    )
    selected_types = st.sidebar.multiselect(
        "Pilih Primary Type",
        options=type_options,
        default=type_options,
        key="ss_types",
    )

    area_options = pilihan["community_areas"]
    district_options = pilihan["districts"]
    st.sidebar.markdown(
        '<div class="ss-section-label">03 // WILAYAH</div>', unsafe_allow_html=True
    )
    selected_areas = st.sidebar.multiselect(
        "Community Area",
        options=area_options,
        default=area_options,
        format_func=_label_area,
        key="ss_areas",
    )
    selected_districts = st.sidebar.multiselect(
        "District",
        options=district_options,
        default=district_options,
        format_func=_label_district,
        key="ss_districts",
    )

    st.sidebar.markdown(
        '<div class="ss-section-label">04 // FLAG INSIDEN</div>', unsafe_allow_html=True
    )
    only_arrest = st.sidebar.checkbox("Hanya Penangkapan (arrest)", key="ss_arrest")
    only_domestic = st.sidebar.checkbox("Hanya Insiden Domestik", key="ss_domestic")
    if only_arrest and only_domestic:
        st.sidebar.caption(
            "Irisan filter aktif: hanya insiden yang arrest=True dan domestic=True."
        )

    st.sidebar.markdown("---")
    if st.sidebar.button("Reset Filter", use_container_width=True):
        for key in (
            "ss_dates", "ss_types", "ss_areas", "ss_districts", "ss_arrest", "ss_domestic",
        ):
            st.session_state.pop(key, None)
        st.rerun()

    filter_ = {
        "tanggal_mulai": str(start_date),
        "tanggal_selesai": str(end_date),
        "primary_types": selected_types,
        "community_areas": selected_areas,
        "districts": selected_districts,
    }
    if only_arrest:
        filter_["arrest"] = True
    if only_domestic:
        filter_["domestic"] = True

    measure = (
        "domestic_incidents"
        if only_domestic
        else ("arrests" if only_arrest else "incidents")
    )
    return {
        "filter": filter_,
        "start_month": _to_month(start_date),
        "end_month": _to_month(end_date),
        "measure": measure,
    }


def _trend_chart(df: pl.DataFrame, measure: str, label: str) -> go.Figure:
    trend = df.sort("month_str")
    trend = q.hitung_moving_average_polars(
        trend, col_name=measure, window_size=3, alias="ma3"
    )
    fig = go.Figure()
    if measure != "incidents":
        fig.add_bar(
            x=trend["month_str"].to_list(),
            y=trend["incidents"].to_list(),
            name="Semua Insiden",
            marker=dict(color="#2a3340"),
            opacity=0.7,
        )
    fig.add_scatter(
        x=trend["month_str"].to_list(),
        y=trend[measure].to_list(),
        mode="lines+markers",
        name=label,
        line=dict(color=AMBER, width=2.4),
        marker=dict(size=4, color=AMBER),
    )
    fig.add_scatter(
        x=trend["month_str"].to_list(),
        y=trend["ma3"].to_list(),
        mode="lines",
        name="Moving Average 3 Bulan",
        line=dict(color=BLUE, width=2, dash="dash"),
    )
    return _style(
        fig,
        height=400,
        x_title="Bulan",
        y_title="Jumlah Insiden",
        legend=True,
        title=f"Tren Bulanan — {label} + Moving Average",
    )


def _top_types_chart(df: pl.DataFrame, measure: str, label: str) -> go.Figure:
    top = df.sort(measure, descending=True).head(10).sort(measure, descending=False)
    values = top[measure].to_list()
    fig = go.Figure(
        go.Bar(
            x=values,
            y=top["primary_type"].to_list(),
            orientation="h",
            marker=dict(
                color=values,
                colorscale=[[0, "#7a5b12"], [0.6, AMBER], [1, "#ff6b4a"]],
            ),
            text=[_fmt(value) for value in values],
            textposition="outside",
            hovertemplate="%{y}: %{x:,}<extra></extra>",
        )
    )
    return _style(
        fig,
        height=420,
        x_title=label,
        y_title="Jenis Kejahatan",
        title="Top 10 Jenis Kejahatan",
    )


def _heatmap_chart(df: pl.DataFrame) -> go.Figure:
    pasangan = {
        (baris["day_of_week"], int(baris["hour"])): int(baris["incidents"])
        for baris in df.iter_rows(named=True)
    }
    days_present = [day for day in DAYS if any(key[0] == day for key in pasangan)]
    hours = list(range(24))
    matrix = [
        [pasangan.get((day, hour), 0) for hour in hours]
        for day in days_present
    ]
    fig = go.Figure(
        go.Heatmap(
            z=matrix,
            x=[f"{hour:02d}" for hour in hours],
            y=days_present,
            colorscale=[[0, "#14181f"], [0.35, "#6d4b0e"], [0.7, AMBER], [1, "#ff4d4d"]],
            colorbar=dict(title="Insiden", thickness=12),
            hovertemplate="%{y} · %{x}:00 — %{z:,} insiden<extra></extra>",
        )
    )
    fig = _style(
        fig,
        height=340,
        x_title="Jam (00–23)",
        y_title="Hari",
        title="Heatmap Jam × Hari — Pola Waktu Insiden",
    )
    fig.update_xaxes(dtick=2, showgrid=False)
    fig.update_yaxes(showgrid=False, autorange="reversed")
    return fig


def _donut_chart(incidents: int, domestic: int) -> go.Figure:
    non_domestic = max(0, incidents - domestic)
    fig = go.Figure(
        go.Pie(
            labels=["Insiden Domestik", "Non-Domestik"],
            values=[domestic, non_domestic],
            hole=0.66,
            marker=dict(colors=[RED, "#39424f"], line=dict(color=PLOT_BG, width=2)),
            textinfo="percent+label",
            hovertemplate="%{label}: %{value:,} (%{percent})<extra></extra>",
        )
    )
    fig = _style(
        fig, height=360, title="Komposisi Insiden Domestik vs Non-Domestik"
    )
    fig.update_layout(
        showlegend=True,
        legend=dict(orientation="h", y=-0.05, x=0.5, xanchor="center"),
    )
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig


def _arrest_district_chart(df: pl.DataFrame, overall_rate: float) -> go.Figure:
    agg = df.filter(pl.col("incidents") >= 100).sort(
        "tingkat_penangkapan_persen", descending=True
    )
    values = agg["tingkat_penangkapan_persen"].to_list()
    fig = go.Figure(
        go.Bar(
            x=agg["district"].to_list(),
            y=values,
            marker=dict(
                color=values,
                colorscale=[[0, "#39424f"], [0.55, BLUE], [1, AMBER]],
            ),
            text=[f"{value:.1f}%" for value in values],
            textposition="outside",
            hovertemplate="District %{x}: %{y:.1f}%<extra></extra>",
        )
    )
    fig.add_hline(
        y=overall_rate,
        line=dict(color=RED, width=1.6, dash="dash"),
        annotation_text=f"Rata-rata {overall_rate:.1f}%",
        annotation_position="top right",
    )
    return _style(
        fig,
        height=380,
        x_title="District",
        y_title="Tingkat Penangkapan (%)",
        title="Tingkat Penangkapan per District",
    )


def _area_bar_chart(df: pl.DataFrame, measure: str, label: str) -> go.Figure:
    agg = df.sort(measure, descending=True).head(15).sort(measure, descending=False)
    values = agg[measure].to_list()
    fig = go.Figure(
        go.Bar(
            x=values,
            y=[f"Area {area}" for area in agg["community_area"].to_list()],
            orientation="h",
            marker=dict(color=AMBER),
            text=[_fmt(value) for value in values],
            textposition="outside",
        )
    )
    return _style(
        fig,
        height=460,
        x_title=label,
        y_title="Community Area",
        title="Sebaran Insiden per Community Area (Fallback Peta)",
    )


def _map_chart(grid: pl.DataFrame, measure: str, label: str) -> go.Figure:
    plot_df = grid.with_columns(
        pl.col(measure).cast(pl.Float64).alias("bobot")
    ).to_pandas()
    fig = px.scatter_map(
        plot_df,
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
        title=dict(
            text=f"Peta Sebaran Agregat (Grid) — {label}",
            x=0.0,
            y=0.97,
            font=dict(size=16, color="#f2f4f7"),
        ),
    )
    return fig


def _norm_metric_name(text: str) -> str:
    return "".join(ch for ch in str(text).lower() if ch.isalnum())


def _model_tab(
    metrics: pl.DataFrame,
    preds: pl.DataFrame,
    importance: pl.DataFrame,
) -> tuple[float, float]:
    st.markdown(
        '<div class="ss-section-label">EVALUASI MODEL KLASIFIKASI PENANGKAPAN</div>',
        unsafe_allow_html=True,
    )
    metrics = _normalize(metrics) if metrics is not None else pl.DataFrame()
    metric_map: dict[str, float] = {}
    if not metrics.is_empty():
        for row in metrics.iter_rows(named=True):
            metric_map[_norm_metric_name(row["metric"])] = float(row["value"] or 0.0)
        model_name = str(metrics["model"][0]) if "model" in metrics.columns else "Model Arrest"
        st.caption(
            f"Model: {model_name} · split berbasis waktu "
            "(latih data lama, uji periode terbaru)"
        )
        cols = st.columns(4)
        label_metric = [
            ("rocauc", "ROC-AUC"),
            ("f1", "F1"),
            ("precision", "Precision"),
            ("recall", "Recall"),
        ]
        for index, (key, label) in enumerate(label_metric):
            value = metric_map.get(key)
            cols[index].metric(label, f"{value:.3f}" if value is not None else "—")
    else:
        st.info("Metrik model belum tersedia pada marts.")
    roc_auc = metric_map.get("rocauc", 0.0) or 0.0
    f1 = metric_map.get("f1", 0.0) or 0.0

    st.divider()
    preds = _normalize(preds) if preds is not None else pl.DataFrame()
    col_left, col_right = st.columns([1.4, 1])
    with col_left:
        if preds.is_empty():
            _empty("Grafik Aktual vs Prediksi")
        else:
            preds = preds.sort("month_str")
            fig = go.Figure()
            fig.add_scatter(
                x=preds["month_str"].to_list(),
                y=preds["actual"].to_list(),
                mode="lines",
                name="Aktual",
                line=dict(color=AMBER, width=2.4),
            )
            fig.add_scatter(
                x=preds["month_str"].to_list(),
                y=preds["predicted"].to_list(),
                mode="lines",
                name="Prediksi",
                line=dict(color=BLUE, width=2.2, dash="dash"),
            )
            _style(
                fig,
                height=350,
                x_title="Bulan",
                y_title="Jumlah Penangkapan",
                legend=True,
                title="Aktual vs Prediksi Penangkapan Bulanan",
            )
            st.plotly_chart(fig, width="stretch")
    with col_right:
        importance = _normalize(importance) if importance is not None else pl.DataFrame()
        if importance.is_empty():
            _empty("Feature Importance")
        else:
            importance = importance.sort("importance", descending=True).reverse()
            values = importance["importance"].to_list()
            fig_imp = go.Figure(
                go.Bar(
                    x=values,
                    y=importance["feature"].to_list(),
                    orientation="h",
                    marker=dict(color=BLUE),
                    text=[f"{value:.3f}" for value in values],
                    textposition="outside",
                )
            )
            _style(
                fig_imp,
                height=350,
                x_title="Kontribusi (Importance)",
                y_title="Fitur",
                title="Kontribusi Fitur Model",
            )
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
    source, source_label, status = _source_info()
    if not source:
        st.error(
            "Dataset belum dikonfigurasi. Set `HF_DATASET_BASE` (mis. `username/dataset`) "
            "di Streamlit Secrets / environment, atau sediakan marts lokal di "
            "`data/processed/`. Dashboard tidak menampilkan data contoh sintetis."
        )
        return

    token = _secret("HF_TOKEN")
    try:
        pilihan = _query("query_pilihan_filter", source, "{}", token)
    except Exception as exc:
        st.error(f"Gagal memuat Parquet marts dari {source_label} ({source}): {exc}")
        return

    st.sidebar.markdown(
        f'<div class="ss-note" style="margin-top:14px;"><strong>STATUS: {status}</strong><br>'
        f'Sumber: {html.escape(source_label)}<br>'
        f'Marts dibaca via DuckDB berparameter (`?`) di `src/queries.py` &amp; di-cache '
        f'(@st.cache_data). Tidak ada baris insiden individual yang dimuat.</div>',
        unsafe_allow_html=True,
    )

    filters = _render_sidebar(pilihan)
    filter_key = _filter_key(filters["filter"])
    measure = filters["measure"]
    label = MEASURE_LABEL[measure]

    try:
        kpi_df = _normalize(_query("query_kpi", source, filter_key, token))
        tren_df = _normalize(_query("query_tren_bulanan", source, filter_key, token))
        top_df = _normalize(_query("query_top_jenis", source, filter_key, token, n=100))
        area_df = _normalize(_query("query_sebaran_area", source, filter_key, token))
        district_df = _normalize(
            _query("query_sebaran_district", source, filter_key, token)
        )
        hourly_df = _normalize(_query("query_pola_jam", source, filter_key, token))
        grid_df = _normalize(_query("query_peta_grid", source, filter_key, token))
    except Exception as exc:
        st.error(f"Gagal menjalankan kueri DuckDB berparameter: {exc}")
        return

    kpi = kpi_df.to_dicts()[0] if not kpi_df.is_empty() else {}
    incidents = int(kpi.get("total_insiden") or 0)
    arrests = int(kpi.get("total_penangkapan") or 0)
    domestic = int(kpi.get("insiden_domestik") or 0)
    arrest_rate = float(kpi.get("tingkat_penangkapan_persen") or 0.0)
    domestic_rate = float(kpi.get("persen_domestik") or 0.0)
    total_measure = {
        "incidents": incidents,
        "arrests": arrests,
        "domestic_incidents": domestic,
    }[measure]

    top_type = "—"
    top_type_inc = 0
    top_type_share = 0.0
    if not top_df.is_empty():
        by_incidents = top_df.sort("incidents", descending=True)
        top_type = str(by_incidents["primary_type"][0])
        top_type_inc = int(by_incidents["incidents"][0])
        top_type_share = float(by_incidents["persentase_insiden"][0] or 0.0)

    delta_pp = 0.0
    if not tren_df.is_empty() and tren_df.height >= 2:
        rates = [
            float(value or 0.0)
            for value in tren_df.sort("month_str")["tingkat_penangkapan_persen"].to_list()
        ]
        split = len(rates) // 2
        awal = rates[:split]
        akhir = rates[split:]
        if awal and akhir:
            delta_pp = (sum(akhir) / len(akhir)) - (sum(awal) / len(awal))

    _render_header(
        status,
        source_label,
        filters["start_month"],
        filters["end_month"],
        total_measure,
    )

    k1, k2, k3, k4 = st.columns(4)
    k1.metric(
        f"Total · {label}",
        _fmt(total_measure),
        delta=f"{_fmt(incidents)} seluruh insiden" if measure != "incidents" else None,
    )
    k2.metric(
        "Tingkat Penangkapan",
        f"{arrest_rate:.1f}%",
        delta=f"{delta_pp:+.1f} pp vs awal periode",
    )
    k3.metric(
        "Insiden Domestik",
        f"{domestic_rate:.1f}%",
        delta=f"{_fmt(domestic)} insiden",
    )
    k4.metric(
        "Jenis Kejahatan Teratas",
        top_type,
        delta=f"{top_type_share:.1f}% dari insiden",
    )

    if incidents == 0:
        st.warning(
            "Tidak ada data yang cocok dengan kombinasi filter terpilih. "
            "Longgarkan rentang tanggal, jenis kejahatan, atau wilayah."
        )
        return

    tab1, tab2, tab3, tab4, tab5 = st.tabs(
        [
            "01 · Tren & Waktu",
            "02 · Distribusi",
            "03 · Peta & Wilayah",
            "04 · Model ML",
            "05 · Insight & Etika",
        ]
    )

    with tab1:
        if tren_df.is_empty():
            _empty("Tren Bulanan")
        else:
            st.plotly_chart(_trend_chart(tren_df, measure, label), width="stretch")
        if hourly_df.is_empty():
            _empty("Heatmap Jam × Hari")
        else:
            st.caption(
                "Heatmap memakai filter jenis kejahatan, wilayah, dan flag; "
                "filter rentang tanggal tidak diterapkan pada mart pola jam."
            )
            st.plotly_chart(_heatmap_chart(hourly_df), width="stretch")

    with tab2:
        c1, c2 = st.columns([1.6, 1])
        with c1:
            if top_df.is_empty():
                _empty("Top 10 Jenis Kejahatan")
            else:
                st.plotly_chart(
                    _top_types_chart(top_df, measure, label), width="stretch"
                )
        with c2:
            st.plotly_chart(_donut_chart(incidents, domestic), width="stretch")

    with tab3:
        st.toggle(
            "Tampilkan bar per community area (tanpa peta OSM)", key="ss_map_bar"
        )
        if st.session_state["ss_map_bar"] or grid_df.is_empty():
            if area_df.is_empty():
                _empty("Sebaran per Community Area")
            else:
                st.plotly_chart(
                    _area_bar_chart(area_df, measure, label), width="stretch"
                )
        else:
            st.caption(
                "Peta memakai filter jenis kejahatan, wilayah, dan flag; "
                "filter rentang tanggal tidak diterapkan pada mart grid peta."
            )
            try:
                st.plotly_chart(
                    _map_chart(grid_df, measure, label), width="stretch"
                )
            except Exception as exc:
                st.info(
                    f"Peta OSM tidak dapat dirender ({exc}); "
                    "beralih ke bar per community area."
                )
                if not area_df.is_empty():
                    st.plotly_chart(
                        _area_bar_chart(area_df, measure, label), width="stretch"
                    )
        if district_df.is_empty():
            _empty("Tingkat Penangkapan per District")
        else:
            st.plotly_chart(
                _arrest_district_chart(district_df, arrest_rate), width="stretch"
            )

    metrics = _model_query("query_metrik_model", source, token)
    preds = _model_query("query_prediksi_bulanan", source, token)
    importance = _model_query("query_feature_importance", source, token)
    roc_auc, f1 = 0.0, 0.0
    with tab4:
        roc_auc, f1 = _model_tab(metrics, preds, importance)

    area_rank = area_df.filter(pl.col("incidents") > 0).sort(
        "incidents", descending=True
    )
    top_area = str(area_rank["community_area"][0]) if not area_rank.is_empty() else "—"
    top_area_inc = int(area_rank["incidents"][0]) if not area_rank.is_empty() else 0
    low_area = str(area_rank["community_area"][-1]) if not area_rank.is_empty() else "—"
    low_area_inc = int(area_rank["incidents"][-1]) if not area_rank.is_empty() else 0

    peak = (
        hourly_df.sort("incidents", descending=True)
        if not hourly_df.is_empty()
        else pl.DataFrame()
    )
    peak_day = str(peak["day_of_week"][0]) if not peak.is_empty() else "—"
    peak_hour = int(peak["hour"][0]) if not peak.is_empty() else 0
    max_grid = int(grid_df["incidents"].max() or 0) if not grid_df.is_empty() else 0

    insights = [
        (
            "Jenis Kejahatan Paling Dominan",
            f"<strong>{html.escape(top_type)}</strong> menjadi jenis kejahatan teratas dengan "
            f"<strong>{top_type_share:.1f}%</strong> kontribusi ({_fmt(top_type_inc)} dari {_fmt(incidents)} insiden) "
            f"pada rentang {filters['start_month']} – {filters['end_month']}.",
        ),
        (
            "Kesenjangan Beban Insiden Antarwilayah",
            f"Community Area <strong>{html.escape(top_area)}</strong> mencatat beban insiden tertinggi "
            f"(<strong>{_fmt(top_area_inc)}</strong>), sementara Area <strong>{html.escape(low_area)}</strong> "
            f"terendah (<strong>{_fmt(low_area_inc)}</strong>) — selisih "
            f"<strong>{_fmt(top_area_inc - low_area_inc)}</strong> insiden.",
        ),
        (
            "Arah Tren Tingkat Penangkapan",
            f"Tingkat penangkapan keseluruhan <strong>{arrest_rate:.1f}%</strong> "
            f"({_fmt(arrests)} penangkapan). Paruh kedua periode "
            f"{'naik' if delta_pp >= 0 else 'turun'} <strong>{abs(delta_pp):.1f} poin persentase</strong> "
            f"dibanding paruh pertama.",
        ),
        (
            "Proporsi &amp; Pola Waktu Insiden Domestik",
            f"Insiden domestik menyumbang <strong>{domestic_rate:.1f}%</strong> "
            f"(<strong>{_fmt(domestic)}</strong> insiden). Secara keseluruhan, aktivitas insiden memuncak pada "
            f"<strong>{html.escape(peak_day)} pukul {peak_hour:02d}:00</strong>.",
        ),
        (
            "Kinerja Model Prediksi Penangkapan",
            f"Model klasifikasi arrest mencapai <strong>ROC-AUC {roc_auc:.3f}</strong> dan "
            f"<strong>F1 {f1:.3f}</strong> pada uji temporal. Hasil ini berguna untuk ringkasan agregat, "
            f"bukan penilaian individual maupun kepastian hukum.",
        ),
        (
            "Konsentrasi Hotspot Spasial",
            f"Sebaran grid agregat menunjukkan konsentrasi insiden tertinggi di "
            f"<strong>{_fmt(max_grid)}</strong> insiden per sel grid; "
            f"ditampilkan pada tingkat community area/grid tanpa alamat individual.",
        ),
    ]

    with tab5:
        st.markdown(
            '<div class="ss-section-label">NARASI INSIGHT BERANGKA</div>',
            unsafe_allow_html=True,
        )
        _render_insights(insights)
        st.markdown(
            '<div class="ss-section-label">ETIKA DATA &amp; UU PDP</div>',
            unsafe_allow_html=True,
        )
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
        'AGREGASI DUCKDB BERPARAMETER ATAS PARQUET MARTS HUGGINGFACE · '
        'TIDAK UNTUK PENILAIAN INDIVIDUAL</div>',
        unsafe_allow_html=True,
    )


main()
