"""Kueri QuakeScope. Semua agregasi dan pembatasan baris dijalankan PostgreSQL."""

from datetime import time, timedelta

import pandas as pd
import streamlit as st

from src.database.connection import run_query
from src.utils.constants import (
    ANALYTICS_TTL, DEFAULT_PAGE_SIZE, DEPTH_CATEGORIES, EVENT_COLUMNS, LIST_FILTERS,
    MAGNITUDE_CATEGORIES, MAX_MAP_POINTS, MAX_SCATTER_POINTS, MONITORING_TTL, NULL_ALERT,
)
from src.utils.validators import validate_filters, validate_pagination, validate_sort_column

_analytics = st.cache_data(ttl=ANALYTICS_TTL, max_entries=32, show_spinner=False)
_monitoring = st.cache_data(ttl=MONITORING_TTL, max_entries=16, show_spinner=False)
_COLUMNS = ", ".join(EVENT_COLUMNS)


def _limit(value: int, maximum: int) -> int:
    if type(value) is not int or value < 1:
        raise ValueError("Batas jumlah baris atau kelas harus positif.")
    return min(value, maximum)


def build_where_clause(filters: dict) -> tuple[str, dict]:
    """Kembalikan predikat tanpa kata WHERE dan parameter terpisah."""
    validate_filters(filters)
    clauses, params = [], {}
    if "start_utc" in filters:
        clauses.extend(["event_time_utc >= :start_utc", "event_time_utc < :end_utc"])
        params.update(start_utc=filters["start_utc"], end_utc=filters["end_utc"])
    for key, column in (("magnitude", "magnitude"), ("depth", "depth_km")):
        low, high = key + "_min", key + "_max"
        if low in filters:
            clauses.append(f"{column} BETWEEN :{low} AND :{high}")
            params[low], params[high] = filters[low], filters[high]
    for key, column in (
        ("regions", "region"), ("magnitude_categories", "magnitude_category"),
        ("depth_categories", "depth_category"), ("event_types", "event_type"),
    ):
        if filters.get(key):
            clauses.append(f"{column} = ANY(:{key})")
            params[key] = filters[key]
    if filters.get("tsunami") is not None:
        clauses.append("tsunami = :tsunami")
        params["tsunami"] = filters["tsunami"]
    alerts = filters.get("alert_levels", [])
    if alerts:
        alternatives = []
        available = [item for item in alerts if item != NULL_ALERT]
        if available:
            alternatives.append("alert = ANY(:alert_levels)")
            params["alert_levels"] = available
        if NULL_ALERT in alerts:
            alternatives.append("alert IS NULL")
        clauses.append("(" + " OR ".join(alternatives) + ")")
    return " AND ".join(clauses) or "TRUE", params


def _fact(filters, sql, **extra):
    condition, params = build_where_clause(filters)
    return run_query(sql.replace("{filter}", condition), {**params, **extra})


@_analytics
def get_filter_options() -> dict:
    frame = run_query("""
        SELECT MIN(event_date) AS min_date, MAX(event_date) AS max_date,
               MIN(magnitude) AS min_magnitude, MAX(magnitude) AS max_magnitude,
               MIN(depth_km) AS min_depth, MAX(depth_km) AS max_depth,
               array_agg(DISTINCT region ORDER BY region) AS regions,
               array_agg(DISTINCT magnitude_category) AS magnitude_categories,
               array_agg(DISTINCT depth_category) AS depth_categories,
               array_agg(DISTINCT COALESCE(alert, :missing)
                         ORDER BY COALESCE(alert, :missing)) AS alert_levels,
               array_agg(DISTINCT event_type ORDER BY event_type)
                   FILTER (WHERE event_type IS NOT NULL) AS event_types
        FROM public.fact_earthquakes
    """, {"missing": NULL_ALERT})
    row = frame.iloc[0].to_dict()
    for key in LIST_FILTERS:
        row[key] = list(row[key]) if row[key] is not None else []
    for key, order in (("magnitude_categories", MAGNITUDE_CATEGORIES),
                       ("depth_categories", DEPTH_CATEGORIES)):
        row[key] = [value for value in order if value in row[key]]
    return row


def _summary_range(filters, *, global_only=False):
    """None jika perlu fakta. Ringkasan harian hanya valid untuk hari UTC utuh."""
    validate_filters(filters)
    if any(filters.get(key) for key in LIST_FILTERS) or filters.get("tsunami") is not None:
        return None
    for key in ("magnitude", "depth"):
        if key + "_min" in filters:
            options = get_filter_options()
            if (options["min_" + key] is None or
                    filters[key + "_min"] > options["min_" + key] or
                    filters[key + "_max"] < options["max_" + key]):
                return None
    if "start_utc" not in filters:
        return {}
    start, end = filters["start_utc"], filters["end_utc"]
    if start.time() != time.min or end.time() != time.min:
        return None
    if global_only:
        options = get_filter_options()
        if (options["min_date"] is None or start.date() > options["min_date"] or
                end.date() < options["max_date"] + timedelta(days=1)):
            return None
        return {}
    return {"first_day": start.date(), "after_last_day": end.date()}


@_analytics
def get_overview_metrics(filters) -> dict:
    frame = _fact(filters, """
        SELECT (SELECT COUNT(*) FROM public.fact_earthquakes) AS total_events,
               COUNT(*) AS filtered_events, AVG(magnitude) AS avg_magnitude,
               MAX(magnitude) AS max_magnitude, AVG(depth_km) AS avg_depth_km,
               MAX(depth_km) AS max_depth_km, COUNT(DISTINCT region) AS total_regions,
               COUNT(DISTINCT event_date) AS active_days,
               COUNT(*) FILTER (WHERE tsunami = 1) AS tsunami_count,
               COUNT(alert) AS alert_count
        FROM public.fact_earthquakes WHERE {filter}
    """)
    row = frame.to_dict(orient="records")[0]
    return {key: None if pd.isna(value) else value for key, value in row.items()}


def _temporal(filters, summary_sql, fact_sql):
    params = _summary_range(filters)
    if params is None:
        return _fact(filters, fact_sql)
    days = "event_date >= :first_day AND event_date < :after_last_day" if params else "TRUE"
    return run_query(summary_sql.replace("{days}", days), params)


@_analytics
def get_daily_trend(filters) -> pd.DataFrame:
    return _temporal(filters, """
        SELECT event_date, total_events, avg_magnitude, max_magnitude, avg_depth_km, tsunami_count
        FROM public.summary_daily WHERE {days} ORDER BY event_date
    """, """
        SELECT event_date, COUNT(*) AS total_events, AVG(magnitude) AS avg_magnitude,
               MAX(magnitude) AS max_magnitude, AVG(depth_km) AS avg_depth_km,
               COUNT(*) FILTER (WHERE tsunami = 1) AS tsunami_count
        FROM public.fact_earthquakes WHERE {filter} GROUP BY event_date ORDER BY event_date
    """)


@_analytics
def get_monthly_trend(filters) -> pd.DataFrame:
    return _temporal(filters, """
        SELECT to_char(event_date, 'YYYY-MM') AS period,
               CAST(SUM(total_events) AS bigint) AS total_events, COUNT(*) AS active_days,
               AVG(total_events) AS avg_events_per_day,
               SUM(avg_magnitude * total_events) / NULLIF(SUM(total_events), 0) AS avg_magnitude,
               MAX(max_magnitude) AS max_magnitude,
               SUM(avg_depth_km * total_events) / NULLIF(SUM(total_events), 0) AS avg_depth_km,
               CAST(SUM(tsunami_count) AS bigint) AS tsunami_count
        FROM public.summary_daily WHERE {days} GROUP BY 1 ORDER BY 1
    """, """
        SELECT to_char(event_date, 'YYYY-MM') AS period, COUNT(*) AS total_events,
               COUNT(DISTINCT event_date) AS active_days,
               1.0 * COUNT(*) / NULLIF(COUNT(DISTINCT event_date), 0) AS avg_events_per_day,
               AVG(magnitude) AS avg_magnitude, MAX(magnitude) AS max_magnitude,
               AVG(depth_km) AS avg_depth_km, COUNT(*) FILTER (WHERE tsunami = 1) AS tsunami_count
        FROM public.fact_earthquakes WHERE {filter} GROUP BY 1 ORDER BY 1
    """)


@_analytics
def get_hourly_distribution(filters) -> pd.DataFrame:
    grid = """
        WITH hourly AS ({hourly})
        SELECT h.event_hour, COALESCE(total_events, 0) AS total_events, avg_magnitude, max_magnitude
        FROM generate_series(0, 23) AS h(event_hour)
        LEFT JOIN hourly USING (event_hour) ORDER BY h.event_hour
    """
    return _temporal(filters, grid.replace("{hourly}", """
        SELECT event_hour, CAST(SUM(total_events) AS bigint) AS total_events,
               SUM(avg_magnitude * total_events) / NULLIF(SUM(total_events), 0) AS avg_magnitude,
               MAX(max_magnitude) AS max_magnitude
        FROM public.summary_hourly WHERE {days} GROUP BY event_hour
    """), grid.replace("{hourly}", """
        SELECT event_hour, COUNT(*) AS total_events, AVG(magnitude) AS avg_magnitude,
               MAX(magnitude) AS max_magnitude
        FROM public.fact_earthquakes WHERE {filter} GROUP BY event_hour
    """))


def _distribution(filters, dimension, limit=None):
    tables = {"magnitude_category": "summary_magnitude", "region": "summary_region"}
    table = tables[dimension]
    if _summary_range(filters, global_only=True) is not None:
        source = f"SELECT * FROM public.{table}"
        params = {}
    else:
        predicate, params = build_where_clause(filters)
        source = f"""
            SELECT {dimension}, COUNT(*) AS total_events, AVG(magnitude) AS avg_magnitude,
                   MAX(magnitude) AS max_magnitude, AVG(depth_km) AS avg_depth_km,
                   COUNT(*) FILTER (WHERE tsunami = 1) AS tsunami_count
            FROM public.fact_earthquakes WHERE {{filter}} GROUP BY {dimension}
        """.replace("{filter}", predicate)
    sql = f"""
        WITH groups AS ({{source}}), shares AS (
            SELECT {dimension}, total_events,
                   100.0 * total_events / NULLIF(SUM(total_events) OVER (), 0) AS percentage,
                   avg_magnitude, max_magnitude, avg_depth_km, tsunami_count FROM groups
        ) SELECT * FROM shares
    """.replace("{source}", source)
    if dimension == "region":
        # Unknown tetap masuk penyebut persentase meski tidak muncul di peringkat.
        sql += " WHERE region <> 'Unknown' ORDER BY total_events DESC, region ASC LIMIT :limit"
        params["limit"] = limit
    else:
        sql += " ORDER BY array_position(CAST(:categories AS text[]), CAST(magnitude_category AS text))"
        params["categories"] = list(MAGNITUDE_CATEGORIES)
    return run_query(sql, params)


@_analytics
def get_magnitude_distribution(filters) -> pd.DataFrame:
    return _distribution(filters, "magnitude_category")


@_analytics
def get_top_regions(filters, limit=10) -> pd.DataFrame:
    return _distribution(filters, "region", _limit(limit, 1_000))


@_analytics
def get_depth_distribution(filters) -> pd.DataFrame:
    # summary_depth tidak menyimpan signifikansi atau jumlah status tsunami yang diketahui.
    return _fact(filters, """
        SELECT depth_category, COUNT(*) AS total_events,
               100.0 * COUNT(*) / NULLIF(SUM(COUNT(*)) OVER (), 0) AS percentage,
               AVG(depth_km) AS avg_depth_km, AVG(magnitude) AS avg_magnitude,
               MAX(magnitude) AS max_magnitude, AVG(significance) AS avg_significance,
               COUNT(tsunami) AS known_tsunami_status,
               COUNT(*) FILTER (WHERE tsunami = 1) AS tsunami_count,
               100.0 * COUNT(*) FILTER (WHERE tsunami = 1) / NULLIF(COUNT(tsunami), 0)
                   AS tsunami_percentage
        FROM public.fact_earthquakes WHERE {filter} GROUP BY depth_category
        ORDER BY array_position(CAST(:categories AS text[]), CAST(depth_category AS text))
    """, categories=list(DEPTH_CATEGORIES))


@_analytics
def get_magnitude_depth_matrix(filters) -> pd.DataFrame:
    return _fact(filters, """
        SELECT magnitude_category, depth_category, COUNT(*) AS total_events
        FROM public.fact_earthquakes WHERE {filter}
        GROUP BY magnitude_category, depth_category
        ORDER BY array_position(CAST(:magnitudes AS text[]), CAST(magnitude_category AS text)),
                 array_position(CAST(:depths AS text[]), CAST(depth_category AS text))
    """, magnitudes=list(MAGNITUDE_CATEGORIES), depths=list(DEPTH_CATEGORIES))


@_analytics
def get_correlation_data(filters) -> pd.DataFrame:
    return _fact(filters, """
        SELECT CORR(magnitude, significance) AS magnitude_significance,
               CORR(depth_km, significance) AS depth_significance,
               CORR(magnitude, depth_km) AS magnitude_depth
        FROM public.fact_earthquakes WHERE {filter}
    """)


def _sample(filters, fields, limit):
    """Ambil satu ID per strata bulan UTC × magnitudo secara bergiliran.

    Urutan hash ID dan pemecah seri ID stabil untuk snapshot yang sama. Kategori
    langka ikut terwakili. Sampel ini hanya digunakan pada peta dan grafik sebar.
    """
    return _fact(filters, """
        WITH ranked AS (
            SELECT event_id, ROW_NUMBER() OVER (
                PARTITION BY date_trunc('month', event_date), magnitude_category
                ORDER BY md5(event_id), event_id
            ) AS turn
            FROM public.fact_earthquakes WHERE {filter}
        ), chosen AS (
            SELECT event_id, turn FROM ranked ORDER BY turn, md5(event_id), event_id LIMIT :limit
        )
        SELECT {fields} FROM chosen JOIN public.fact_earthquakes USING (event_id)
        ORDER BY turn, event_id
    """.replace("{fields}", fields), limit=limit)


@st.cache_data(ttl=ANALYTICS_TTL, max_entries=4, show_spinner=False)
def get_map_data(filters, limit=MAX_MAP_POINTS) -> pd.DataFrame:
    return _sample(filters, """
        event_id, event_time_utc, latitude, longitude, magnitude, depth_km,
        magnitude_category, depth_category, region, place, tsunami, significance, event_url
    """, _limit(limit, MAX_MAP_POINTS))


@st.cache_data(ttl=ANALYTICS_TTL, max_entries=8, show_spinner=False)
def get_scatter_data(filters, limit=MAX_SCATTER_POINTS) -> pd.DataFrame:
    return _sample(filters, "magnitude, depth_km, magnitude_category, region, significance",
                   _limit(limit, MAX_SCATTER_POINTS))


@_analytics
def get_latest_events(filters, limit=10) -> pd.DataFrame:
    return _fact(filters, """
        SELECT event_id, event_time_utc, place, region, magnitude, depth_km,
               magnitude_category, depth_category, tsunami, alert, event_url
        FROM public.fact_earthquakes WHERE {filter}
        ORDER BY event_time_utc DESC, event_id ASC LIMIT :limit
    """, limit=_limit(limit, 1_000))


@_analytics
def get_histogram_data(filters, field, bins=30) -> pd.DataFrame:
    if field not in ("magnitude", "depth_km"):
        raise ValueError("Kolom histogram tidak valid.")
    return _fact(filters, f"""
        WITH valueset AS (
            SELECT {field} AS x FROM public.fact_earthquakes WHERE {{filter}}
        ), bounds AS (
            SELECT MIN(x) AS lo, MAX(x) AS hi FROM valueset
        ), bucket_counts AS (
            SELECT CASE WHEN lo = hi THEN 1
                        ELSE LEAST(:bins, width_bucket(x, lo, hi, :bins)) END AS bucket,
                   COUNT(*) AS total_events
            FROM valueset CROSS JOIN bounds GROUP BY 1
        )
        SELECT lo + (hi - lo) * (i - 1) / :bins AS bin_start,
               CASE WHEN i = :bins THEN hi ELSE lo + (hi - lo) * i / :bins END AS bin_end,
               COALESCE(total_events, 0) AS total_events
        FROM bounds
        CROSS JOIN LATERAL generate_series(1, CASE WHEN lo = hi THEN 1 ELSE :bins END) AS g(i)
        LEFT JOIN bucket_counts ON bucket = i
        WHERE lo IS NOT NULL ORDER BY i
    """, bins=_limit(bins, 500))


def _search_clause(filters, search):
    condition, params = build_where_clause(filters)
    term = search.strip()
    if term:
        # Pencarian substring literal. Karakter % dan _ bukan wildcard.
        condition += """ AND (
            strpos(lower(event_id), lower(:search)) > 0 OR
            strpos(lower(place), lower(:search)) > 0 OR
            strpos(lower(region), lower(:search)) > 0
        )"""
        params["search"] = term
    return condition, params


def _explore(filters, search, columns, suffix="", **extra):
    predicate, params = _search_clause(filters, search)
    sql = "SELECT " + columns + " FROM public.fact_earthquakes WHERE " + predicate + suffix
    return run_query(sql, {**params, **extra})


@_analytics
def get_earthquake_count(filters, search="") -> int:
    return int(_explore(filters, search, "COUNT(*) AS total").iloc[0]["total"])


@_analytics
def get_earthquake_data(filters, page=1, page_size=DEFAULT_PAGE_SIZE, search="",
                        sort_by="event_time_utc", sort_direction="desc") -> pd.DataFrame:
    validate_pagination(page, page_size)
    column, direction = validate_sort_column(sort_by, sort_direction)
    order = f" ORDER BY {column} {direction} NULLS LAST"
    if column != "event_id":
        order += ", event_id ASC"
    return _explore(filters, search, _COLUMNS, order + " LIMIT :limit OFFSET :offset",
                    limit=page_size, offset=(page - 1) * page_size)


def export_earthquakes_csv(filters, search="") -> bytes:
    """Dibuat hanya saat unduhan diminta. Jangan menyimpan seluruh ekspor di cache."""
    rows = _explore(filters, search, _COLUMNS, " ORDER BY event_time_utc DESC, event_id ASC")
    # Lindungi aplikasi spreadsheet dari teks yang dapat ditafsirkan sebagai rumus.
    for name in ("event_id", "region", "place", "event_type", "alert", "event_url"):
        values = rows[name].astype("string")
        rows[name] = values.mask(values.str.match(r"^\s*[=+@-]", na=False), "'" + values)
    return rows.to_csv(index=False).encode("utf-8-sig")


_AUDIT = """
    SELECT CAST(run_id AS text) AS run_id, window_start_utc, window_end_utc,
           EXTRACT(EPOCH FROM (window_end_utc - window_start_utc)) / 86400 AS window_days,
           raw_count, clean_count, rejected_count, duplicate_count, execution_duration_sec,
           status, started_at, finished_at,
           100.0 * clean_count / NULLIF(raw_count, 0) AS clean_rate,
           100.0 * rejected_count / NULLIF(raw_count, 0) AS rejection_rate
    FROM public.pipeline_run_audit
"""


@_monitoring
def get_pipeline_history() -> pd.DataFrame:
    return run_query(_AUDIT + " ORDER BY started_at DESC NULLS LAST, run_id DESC")


@_monitoring
def get_pipeline_summary() -> dict:
    return run_query("""
        SELECT COUNT(*) AS total_runs, COUNT(*) FILTER (WHERE status = 'SUCCESS') AS successful_runs,
               COUNT(*) FILTER (WHERE status = 'FAILED') AS failed_runs,
               COUNT(*) FILTER (WHERE status = 'RUNNING') AS running_runs,
               (SELECT COUNT(*) FROM public.quarantine_earthquakes) AS quarantine_total
        FROM public.pipeline_run_audit
    """).to_dict(orient="records")[0]


@_monitoring
def get_pipeline_run_detail(run_id) -> pd.DataFrame:
    return run_query("""
        SELECT audit.*, (SELECT COUNT(*) FROM public.quarantine_earthquakes
                         WHERE run_id = CAST(:run_id AS uuid)) AS quarantine_count
        FROM (""" + _AUDIT + """ WHERE run_id = CAST(:run_id AS uuid)) AS audit
    """, {"run_id": str(run_id)})


@_monitoring
def get_quarantine_summary(run_id) -> pd.DataFrame:
    return run_query("""
        SELECT btrim(r.reason) AS reason, COUNT(*) AS violations
        FROM public.quarantine_earthquakes q
        CROSS JOIN LATERAL unnest(string_to_array(q.rejection_reason, '|')) AS r(reason)
        WHERE q.run_id = CAST(:run_id AS uuid) AND btrim(r.reason) <> ''
        GROUP BY btrim(r.reason) ORDER BY violations DESC, reason ASC
    """, {"run_id": str(run_id)})


@_monitoring
def get_quarantine_sample(run_id, limit=20) -> pd.DataFrame:
    return run_query("""
        SELECT quarantine_id, event_id, rejection_reason, rejected_at
        FROM public.quarantine_earthquakes WHERE run_id = CAST(:run_id AS uuid)
        ORDER BY rejected_at DESC NULLS LAST, quarantine_id DESC LIMIT :limit
    """, {"run_id": str(run_id), "limit": _limit(limit, 100)})
