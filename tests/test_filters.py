"""Uji formulir dalam entry point anggota 153, memakai query terisolasi."""

import sys
from datetime import UTC, date, datetime, time
from pathlib import Path
from unittest.mock import Mock

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.components.filters import default_filters, utc_window
from src.database import queries
from src.database.connection import DatabaseError
from src.utils.constants import DEPTH_CATEGORIES, EVENT_COLUMNS, MAGNITUDE_CATEGORIES

OPTIONS = {
    "min_date": date(2025, 12, 13), "max_date": date(2026, 12, 12),
    "min_magnitude": 0.0, "max_magnitude": 7.8, "min_depth": 0.0, "max_depth": 683.578,
    "regions": ["Indonesia", "Alaska"], "magnitude_categories": list(MAGNITUDE_CATEGORIES),
    "depth_categories": list(DEPTH_CATEGORIES), "alert_levels": ["__NULL__", "green"],
    "event_types": ["earthquake"],
}


def test_end_day_included_and_custom_clock_exclusive():
    first, last = date(2026, 12, 1), date(2026, 12, 12)
    start, end = utc_window(first, last)
    assert start == datetime(2026, 12, 1, tzinfo=UTC)
    assert end == datetime(2026, 12, 13, tzinfo=UTC)
    assert datetime(2026, 12, 12, 23, 59, 59, 999999, UTC) < end
    assert utc_window(first, last, False, time(9), time(11, 30))[1] == datetime(
        2026, 12, 12, 11, 30, tzinfo=UTC,
    )


@pytest.fixture
def dashboard(monkeypatch):
    monkeypatch.setattr(queries, "get_filter_options", lambda: OPTIONS)
    monkeypatch.setattr(queries, "get_overview_metrics", lambda filters: {"filtered_events": 0})
    monkeypatch.setattr(queries, "get_pipeline_summary", lambda: {
        "total_runs": 0, "successful_runs": 0, "failed_runs": 0, "running_runs": 0,
    })
    monkeypatch.setattr(queries, "get_pipeline_history", pd.DataFrame)
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()


def _navigate(at, path):
    # AppTest.switch_page memerlukan path file, sedangkan halaman memakai callable.
    at._page_hash = next(
        key for key, item in at._registered_pages.items() if item["url_pathname"] == path
    )
    return at.run()


def _ok(at):
    assert not at.exception
    assert not at.error, [e.value for e in at.error]
    assert not at.warning, [e.value for e in at.warning]


def test_form_apply_reset_and_monitoring_roundtrip(dashboard):
    at = dashboard
    _ok(at)
    assert at.session_state["qs_applied_filters"] == default_filters(OPTIONS)
    assert at.slider[1].value[1] == 683.578
    at.multiselect[0].select("Indonesia").select("Alaska")
    at.multiselect[3].select("__NULL__")
    at.selectbox[0].select(0)
    at.button[0].click().run()
    _ok(at)
    active = at.session_state["qs_applied_filters"]
    assert active["regions"] == ["Indonesia", "Alaska"]
    assert active["tsunami"] == 0 and active["alert_levels"] == ["__NULL__"]
    assert active["depth_max"] == 683.578
    _navigate(at, "monitoring")
    _ok(at)
    assert not at.sidebar.multiselect
    _navigate(at, "")
    _ok(at)
    assert at.session_state["qs_applied_filters"] == active
    assert at.multiselect[0].value == ["Indonesia", "Alaska"]
    at.button[1].click().run()
    _ok(at)
    assert at.session_state["qs_applied_filters"] == default_filters(OPTIONS)
    assert not at.multiselect[0].value and at.selectbox[0].value is None


def test_invalid_range_does_not_override_applied(dashboard):
    at = dashboard
    at.date_input[0].set_value(OPTIONS["max_date"])
    at.checkbox[0].uncheck()
    at.time_input[0].set_value(time(18))
    at.time_input[1].set_value(time(16))
    at.button[0].click().run()
    assert not at.exception and "lebih lambat" in at.error[0].value
    assert at.session_state["qs_applied_filters"] == default_filters(OPTIONS)


def test_explorer_search_paging_and_deferred_csv(dashboard, monkeypatch):
    count = Mock(return_value=75)
    data = Mock(return_value=pd.DataFrame([
        dict.fromkeys(EVENT_COLUMNS, None) | {"event_id": "id1", "event_time_utc": "2026-01-01"}
    ]))
    export = Mock()
    monkeypatch.setattr(queries, "get_earthquake_count", count)
    monkeypatch.setattr(queries, "get_earthquake_data", data)
    monkeypatch.setattr(queries, "export_earthquakes_csv", export)
    at = _navigate(dashboard, "explorer")
    _ok(at)
    assert len(at.dataframe) == 1
    at.pagination[0].set_value(2).run()
    _ok(at)
    assert data.call_args.args[1] == 2
    at.text_input[0].set_value("Alaska").run()
    _ok(at)
    assert data.call_args.args[1:4] == (1, 25, "Alaska")
    assert count.call_args.args[1] == "Alaska"
    at.pagination[0].set_value(2).run()
    at.multiselect[0].select("Indonesia")
    at.sidebar.button[0].click().run()
    _ok(at)
    assert data.call_args.args[1] == 1
    count.return_value = 0
    at.text_input[0].set_value("kosong").run()
    assert at.info and not at.dataframe and not at.pagination
    export.assert_not_called()


def test_audit_and_benchmarks(dashboard, monkeypatch):
    now = datetime(2026, 12, 13, tzinfo=UTC)
    row = dict(
        run_id="run-success", window_start_utc=now, window_end_utc=now,
        window_days=0.0, started_at=now, finished_at=now, execution_duration_sec=1.1,
        raw_count=3, clean_count=2, rejected_count=1, duplicate_count=0, status="SUCCESS",
        clean_rate=200 / 3, rejection_rate=100 / 3, quarantine_count=1,
    )
    history = pd.DataFrame([{**row, "status": "FAILED", "run_id": "run-failed"}, row])
    monkeypatch.setattr(queries, "get_pipeline_history", lambda: history)
    monkeypatch.setattr(queries, "get_pipeline_summary", lambda: dict(
        total_runs=2, successful_runs=1, failed_runs=1, running_runs=0, quarantine_total=4,
    ))
    detail = Mock(return_value=pd.DataFrame([row]))
    monkeypatch.setattr(queries, "get_pipeline_run_detail", detail)
    monkeypatch.setattr(queries, "get_quarantine_summary", lambda run: pd.DataFrame({
        "reason": ["NEGATIVE_DEPTH", "INVALID_MAGNITUDE"], "violations": [1, 1],
    }))
    sample = Mock(return_value=pd.DataFrame([dict(
        quarantine_id=1, event_id="x", rejection_reason="A|B", rejected_at=now,
    )]))
    monkeypatch.setattr(queries, "get_quarantine_sample", sample)
    at = _navigate(dashboard, "monitoring")
    _ok(at)
    detail.assert_called_once_with("run-success")
    assert len(at.get("plotly_chart")) == 9
    assert [m.value for m in at.metric[10:13]] == ["1", "2", "4"]
    sample.assert_not_called()
    at.session_state["qs_sample"] = True
    at.run()
    _ok(at)
    sample.assert_called_once_with("run-success", limit=20)
    at.selectbox[0].select("run-failed").run()
    _ok(at)
    assert detail.call_args.args[0] == "run-failed"


def test_missing_benchmark_does_not_hide_database_error(dashboard, monkeypatch):
    from src.views import monitoring

    monkeypatch.setattr(monitoring, "_BENCHMARK_DIR", ROOT / "missing_benchmarks")
    monkeypatch.setattr(queries, "get_pipeline_summary", Mock(side_effect=DatabaseError("Koneksi gagal")))
    at = _navigate(dashboard, "monitoring")
    assert not at.exception and "Koneksi gagal" in at.error[0].value
    assert "benchmark" in at.info[0].value
