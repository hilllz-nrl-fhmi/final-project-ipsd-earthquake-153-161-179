"""SQL terisolasi dan kelompok uji Neon opsional khusus baca."""

import sys
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import MagicMock, Mock

import pandas as pd
import pytest
import streamlit as st
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.components.filters import default_filters
from src.database import connection, queries as q
from src.utils.constants import EVENT_COLUMNS, LIST_FILTERS, MAX_MAP_POINTS

START = datetime(2026, 12, 1, tzinfo=UTC)
END = datetime(2026, 12, 13, tzinfo=UTC)


@pytest.fixture
def sql(monkeypatch):
    st.cache_data.clear()
    calls = Mock(return_value=pd.DataFrame())
    monkeypatch.setattr(q, "run_query", calls)
    yield calls
    st.cache_data.clear()


def test_empty_lists_do_not_remove_nulls():
    choices = dict.fromkeys(LIST_FILTERS, [])
    assert q.build_where_clause({**choices, "tsunami": None}) == ("TRUE", {})


@pytest.mark.parametrize("flag", [0, 1])
def test_full_predicate_and_parameter_binding(flag):
    filters = dict(
        start_utc=START, end_utc=END, regions=["Indonesia", "O'Brien"],
        magnitude_min=0.0, magnitude_max=7.8, depth_min=0.0, depth_max=683.578,
        magnitude_categories=["Minor", "Light"], depth_categories=["Deep"],
        event_types=["earthquake"], tsunami=flag,
    )
    sql, values = q.build_where_clause(filters)
    assert "event_time_utc >= :start_utc" in sql and "event_time_utc < :end_utc" in sql
    assert "magnitude BETWEEN :magnitude_min AND :magnitude_max" in sql
    assert "depth_km BETWEEN :depth_min AND :depth_max" in sql
    assert "tsunami = :tsunami" in sql and "O'Brien" not in sql
    assert "region = ANY(:regions)" in sql
    assert values == filters


@pytest.mark.parametrize("levels, expected, params", [
    (["__NULL__"], "(alert IS NULL)", {}),
    (["green"], "(alert = ANY(:alert_levels))", {"alert_levels": ["green"]}),
    (["green", "__NULL__"], "(alert = ANY(:alert_levels) OR alert IS NULL)",
     {"alert_levels": ["green"]}),
])
def test_null_alert(levels, expected, params):
    assert q.build_where_clause({"alert_levels": levels}) == (expected, params)


def test_readonly_transaction_and_context(monkeypatch):
    engine = MagicMock()
    conn = engine.connect.return_value.__enter__.return_value
    monkeypatch.setattr(connection, "get_engine", lambda: engine)
    read = Mock(return_value=pd.DataFrame({"ok": [1]}))
    monkeypatch.setattr(pd, "read_sql_query", read)
    result = connection.run_query("SELECT :value AS ok", {"value": 1})
    assert result.iloc[0]["ok"] == 1
    assert [str(c.args[0]) for c in conn.execute.call_args_list] == [
        "SET TRANSACTION READ ONLY", "SET LOCAL TIME ZONE 'UTC'",
    ]
    assert read.call_args.kwargs["params"] == {"value": 1}
    conn.begin.return_value.__exit__.assert_called_once()
    engine.connect.return_value.__exit__.assert_called_once()
    read.side_effect = RuntimeError("SENSITIVE_DETAILS")
    with pytest.raises(connection.DatabaseError) as exc:
        connection.run_query("SELECT 1")
    assert "SENSITIVE_DETAILS" not in str(exc.value)
    assert not connection.check_connection()


def test_engine_keeps_url_and_safe_configuration(monkeypatch):
    create = Mock()
    connection.get_engine.clear()
    try:
        monkeypatch.setattr(connection, "create_engine", create)
        monkeypatch.setattr(st, "secrets", {})
        with pytest.raises(connection.DatabaseError, match="NEON_DATABASE_URL"):
            connection.get_engine()
        monkeypatch.setattr(st, "secrets", {
            "NEON_DATABASE_URL": "postgresql://example.invalid/db?sslmode=require&application_name=qs",
        })
        connection.get_engine()
        connection.get_engine()
        create.assert_called_once()
        url = create.call_args.args[0]
        assert url.drivername == "postgresql+psycopg2"
        assert url.query == {"sslmode": "require", "application_name": "qs"}
        assert create.call_args.kwargs["connect_args"] == {"connect_timeout": 15}
    finally:
        connection.get_engine.clear()


def test_single_read_only_statement():
    for statement in ["", "SELECT 1; SELECT 2", "BEGIN"]:
        with pytest.raises(ValueError):
            connection.run_query(statement)


def test_filter_options_order_and_cache(sql):
    sql.return_value = pd.DataFrame([dict(
        magnitude_categories=["Strong", "Minor"], depth_categories=["Deep", "Shallow"],
        regions=["Indonesia"], alert_levels=["__NULL__"], event_types=None,
    )])
    assert q.get_filter_options()["magnitude_categories"] == ["Minor", "Strong"]
    assert q.get_filter_options()["depth_categories"] == ["Shallow", "Deep"]
    assert q.get_filter_options()["event_types"] == []
    sql.assert_called_once()


def test_no_results_keep_null_statistics(sql):
    sql.return_value = pd.DataFrame([dict(
        total_events=3, filtered_events=0, avg_depth_km=None, avg_magnitude=float("nan"),
        max_magnitude=None, max_depth_km=None, active_days=0, total_regions=0,
        tsunami_count=0, alert_count=0,
    )])
    data = q.get_overview_metrics({"tsunami": 0})
    assert data["filtered_events"] == 0 and data["total_events"] == 3
    assert data["avg_depth_km"] is None and data["avg_magnitude"] is None


def test_weighted_daily_rollups_and_filters(sql):
    days = {"start_utc": START, "end_utc": END}
    q.get_monthly_trend(days)
    query, params = sql.call_args.args
    assert "summary_daily" in query and "SUM(avg_magnitude * total_events)" in query
    assert params["after_last_day"] == END.date()
    q.get_daily_trend({**days, "start_utc": START.replace(hour=10)})
    assert "fact_earthquakes" in sql.call_args.args[0]
    q.get_hourly_distribution({**days, "tsunami": 0})
    assert "fact_earthquakes" in sql.call_args.args[0]
    q.get_top_regions({})
    query = sql.call_args.args[0]
    assert query.index("SUM(total_events) OVER") < query.index("region <> 'Unknown'") < query.index("LIMIT")


def test_zero_division_and_multiple_quarantine_reasons(sql):
    q.get_depth_distribution({})
    query = sql.call_args.args[0]
    assert "NULLIF(COUNT(tsunami), 0)" in query
    q.get_pipeline_history()
    assert "NULLIF(raw_count, 0)" in sql.call_args.args[0]
    q.get_quarantine_summary("run-1")
    query, params = sql.call_args.args
    assert "unnest(string_to_array(q.rejection_reason, '|'))" in query
    assert "GROUP BY btrim(r.reason)" in query
    assert params == {"run_id": "run-1"}
    q.get_quarantine_sample("run-1")
    assert "raw_data" not in sql.call_args.args[0]


def test_histogram_and_sample_limits(sql):
    with pytest.raises(ValueError):
        q.get_histogram_data({}, "region")
    with pytest.raises(ValueError):
        q.get_histogram_data({}, "depth_km", 0)
    q.get_histogram_data({}, "magnitude")
    query, params = sql.call_args.args
    assert "lo = hi" in query and "LEAST(:bins, width_bucket" in query and params["bins"] == 30
    q.get_map_data({}, limit=MAX_MAP_POINTS + 1)
    query, params = sql.call_args.args
    assert params["limit"] == MAX_MAP_POINTS
    assert "PARTITION BY date_trunc" in query and "ORDER BY md5(event_id), event_id" in query


def test_count_page_export_share_predicate(sql):
    filters = {"regions": ["Alaska", "Indonesia"], "tsunami": 0}
    search = "A_%'B"
    sql.return_value = pd.DataFrame({"total": [30]})
    assert q.get_earthquake_count(filters, search) == 30
    count, params = sql.call_args.args
    assert search not in count and params["search"] == search
    q.get_earthquake_data(filters, 2, 10, search, "magnitude", "asc")
    page, page_params = sql.call_args.args
    assert page_params == {**params, "limit": 10, "offset": 10}
    assert "ORDER BY magnitude ASC NULLS LAST, event_id ASC" in page
    assert count.split(" WHERE ")[1] == page.split(" WHERE ")[1].split(" ORDER BY ")[0]
    sql.return_value = pd.DataFrame([{**dict.fromkeys(EVENT_COLUMNS), "place": "=test"}] * 30)
    csv = q.export_earthquakes_csv(filters, search).decode("utf-8-sig")
    export, export_params = sql.call_args.args
    assert "LIMIT" not in export and export_params == params
    assert count.split(" WHERE ")[1] == export.split(" WHERE ")[1].split(" ORDER BY ")[0]
    assert "raw_data" not in csv and len(csv.splitlines()) == 31 and "'=test" in csv


def test_all_query_parameters_bound(sql):
    for fn in (
        q.get_map_data, q.get_scatter_data, q.get_latest_events, q.get_magnitude_distribution,
        q.get_depth_distribution, q.get_daily_trend, q.get_monthly_trend,
        q.get_hourly_distribution, q.get_correlation_data, q.get_magnitude_depth_matrix,
    ):
        fn({"regions": ["Indonesia"], "tsunami": 1})
        query, params = sql.call_args.args
        assert set(text(query).compile().params) == set(params)
        assert "Indonesia" not in query


class TestNeonIntegration:
    """Hanya baca. Jalankan terpisah dengan -k TestNeonIntegration."""

    def test_reference_snapshot(self):
        try:
            configured = bool(st.secrets["NEON_DATABASE_URL"])
        except (KeyError, FileNotFoundError):
            configured = False
        if not configured:
            pytest.skip("NEON_DATABASE_URL belum dikonfigurasi.")
        assert connection.check_connection(), "Koneksi baca Neon gagal."
        st.cache_data.clear()
        defaults = default_filters(q.get_filter_options())
        indonesia = {"regions": ["Indonesia"]}
        cases = [
            ({}, 132582), (indonesia, 2167), ({"regions": ["Alaska"]}, 41183),
            ({"tsunami": 1}, 82), ({**indonesia, "tsunami": 1}, 0),
            ({**indonesia, "magnitude_categories": ["Strong"]}, 11),
            ({"magnitude_categories": ["Minor"], "depth_categories": ["Shallow"]}, 108591),
            ({"magnitude_categories": ["Strong"], "depth_categories": ["Deep"]}, 12),
            ({"start_utc": START, "end_utc": END}, 4511),
            ({"start_utc": datetime(2026, 1, 1, tzinfo=UTC),
              "end_utc": datetime(2026, 2, 1, tzinfo=UTC)}, 12204),
        ]
        for name, n in zip(("Minor", "Light", "Moderate", "Strong"), (116230, 14333, 1878, 141)):
            cases.append(({"magnitude_categories": [name]}, n))
        for name, n, local in (("Shallow", 120422, 1744), ("Intermediate", 11010, 371), ("Deep", 1150, 52)):
            cases.append(({"depth_categories": [name]}, n))
            cases.append(({**indonesia, "depth_categories": [name]}, local))
        for override, expected in cases:
            assert q.get_earthquake_count({**defaults, **override}) == expected, override
        assert q.get_overview_metrics(defaults)["alert_count"] == 881
