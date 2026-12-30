import sys
from datetime import date
from pathlib import Path
from unittest.mock import Mock

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.database import queries
from src.views.comparison import _summary

OPTIONS = {"min_date": date(2025, 1, 1), "max_date": date(2025, 1, 10),
           "min_magnitude": 0., "max_magnitude": 8., "min_depth": 0., "max_depth": 700.,
           "regions": [], "magnitude_categories": ["Minor", "Light", "Moderate", "Strong"],
           "depth_categories": ["Shallow", "Intermediate", "Deep"], "alert_levels": [], "event_types": []}


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(queries, "get_filter_options", lambda: OPTIONS)
    monkeypatch.setattr(queries, "get_overview_metrics", lambda f: {
        "filtered_events": 8 if f["start_utc"].day < 6 else 12, "avg_magnitude": 2.5,
        "max_magnitude": 4., "avg_depth_km": 12., "tsunami_count": 1, "total_regions": 2,
    })
    monkeypatch.setattr(queries, "get_daily_trend", lambda f: pd.DataFrame([
        {"event_date": f["start_utc"].date(), "total_events": 8}]))
    monkeypatch.setattr(queries, "get_magnitude_distribution", lambda f: pd.DataFrame([
        {"magnitude_category": "Minor", "total_events": 8}]))
    monkeypatch.setattr(queries, "get_depth_distribution", lambda f: pd.DataFrame([
        {"depth_category": "Shallow", "total_events": 8}]))
    monkeypatch.setattr(queries, "get_top_regions", lambda f, limit=10: pd.DataFrame([
        {"region": "Alaska", "total_events": 8}]))
    monkeypatch.setattr(queries, "get_hourly_distribution", lambda f: pd.DataFrame([
        {"event_hour": 1, "total_events": 8}]))
    monkeypatch.setattr(queries, "get_pipeline_summary", lambda: {"total_runs": 0, "successful_runs": 0, "failed_runs": 0, "running_runs": 0})
    monkeypatch.setattr(queries, "get_pipeline_history", pd.DataFrame)
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()


def navigate(at, route):
    at._page_hash = next(key for key, item in at._registered_pages.items() if item["url_pathname"] == route)
    return at.run()


def test_page_and_old_navigation_remain_registered(app):
    assert not app.exception
    assert [x.label for x in app.page_link] == ["Overview", "Earthquake Analytics", "Geographic Map", "Data Explorer", "Pipeline Monitoring", "Earthquake Comparison"]
    navigate(app, "comparison")
    assert not app.exception and any("tanggal global" in x.value for x in app.info)


def test_comparison_navigation_returns_to_overview(app, monkeypatch):
    active = dict(app.session_state["qs_applied_filters"])
    navigate(app, "comparison")
    assert not app.exception and not app.error
    assert app.session_state["qs_applied_filters"] == active
    monkeypatch.setattr(queries, "get_overview_metrics", lambda filters: {"filtered_events": 0})
    navigate(app, "")
    assert not app.exception and not app.error
    assert app.session_state["qs_applied_filters"] == active


def test_compare_reset_and_csv(app):
    navigate(app, "comparison")
    next(x for x in app.button if x.label == "Bandingkan Periode").click().run()
    assert not app.exception
    assert len(app.dataframe) == 1
    assert app.dataframe[0].value.columns.tolist() == ["Metrik", "Periode A", "Periode B", "Selisih", "Perubahan (%)"]
    assert any(x.label == "Unduh tabel CSV" for x in app.get("download_button"))
    next(x for x in app.button if x.label == "Reset Perbandingan").click().run()
    assert not app.exception


def test_comparison_draft_dates_survive_navigation(app, monkeypatch):
    navigate(app, "comparison")
    start_a = next(x for x in app.date_input if x.label == "Tanggal awal A (UTC)")
    start_a.set_value(date(2025, 1, 2)).run()
    assert app.session_state["qs_compare_draft"]["start_a"] == date(2025, 1, 2)
    monkeypatch.setattr(queries, "get_overview_metrics", lambda filters: {"filtered_events": 0})
    navigate(app, "")
    assert not app.exception and not app.error
    navigate(app, "comparison")
    assert not app.exception and not app.error
    assert next(x for x in app.date_input if x.label == "Tanggal awal A (UTC)").value == date(2025, 1, 2)


def test_comparison_uses_only_applied_dates(app, monkeypatch):
    calls = []

    def overview(filters):
        calls.append((filters["start_utc"].date(), filters["end_utc"].date()))
        return {"filtered_events": 0 if filters["start_utc"].day == 1 else 8}

    monkeypatch.setattr(queries, "get_overview_metrics", overview)
    navigate(app, "comparison")
    assert not calls
    next(x for x in app.date_input if x.label == "Tanggal awal A (UTC)").set_value(date(2025, 1, 2)).run()
    assert not calls
    next(x for x in app.button if x.label == "Bandingkan Periode").click().run()
    applied_calls = calls[-2:]
    assert applied_calls == [(date(2025, 1, 2), date(2025, 1, 6)),
                             (date(2025, 1, 6), date(2025, 1, 11))]

    next(x for x in app.date_input if x.label == "Tanggal awal A (UTC)").set_value(date(2025, 1, 3)).run()
    assert calls[-2:] == applied_calls
    monkeypatch.setattr(queries, "get_overview_metrics", lambda filters: {"filtered_events": 0})
    navigate(app, "")
    assert not app.exception and not app.error
    monkeypatch.setattr(queries, "get_overview_metrics", overview)
    navigate(app, "comparison")
    assert not app.exception and not app.error
    assert calls[-2:] == applied_calls
    assert app.session_state["qs_compare_applied"]["start_a"] == date(2025, 1, 2)
    assert app.session_state["qs_compare_draft"]["start_a"] == date(2025, 1, 3)


def test_comparison_reset_restores_defaults_and_hides_results(app):
    navigate(app, "comparison")
    next(x for x in app.date_input if x.label == "Tanggal awal A (UTC)").set_value(date(2025, 1, 2)).run()
    next(x for x in app.button if x.label == "Bandingkan Periode").click().run()
    assert app.dataframe
    next(x for x in app.button if x.label == "Reset Perbandingan").click().run()
    assert not app.exception and not app.dataframe
    assert "qs_compare_applied" not in app.session_state
    assert "qs_compare_ready" not in app.session_state
    assert next(x for x in app.date_input if x.label == "Tanggal awal A (UTC)").value == date(2025, 1, 1)


def _summary_data(total):
    return {"total_events": total, "avg_events_per_day": 2.0,
            "avg_magnitude": 2.5, "avg_depth_km": 12.0}


def test_summary_equal_event_count():
    text = _summary(_summary_data(8), _summary_data(8),
                    (date(2025, 1, 1), date(2025, 1, 2)),
                    (date(2025, 1, 3), date(2025, 1, 4)))
    assert "Periode A dan Periode B mencatat jumlah kejadian yang sama, yaitu **8** kejadian." in text


def test_summary_increased_event_count():
    text = _summary(_summary_data(8), _summary_data(11),
                    (date(2025, 1, 1), date(2025, 1, 2)),
                    (date(2025, 1, 3), date(2025, 1, 4)))
    assert "Periode B mencatat **3** kejadian lebih banyak dibanding Periode A." in text


def test_summary_decreased_event_count():
    text = _summary(_summary_data(8), _summary_data(5),
                    (date(2025, 1, 1), date(2025, 1, 2)),
                    (date(2025, 1, 3), date(2025, 1, 4)))
    assert "Periode B mencatat **3** kejadian lebih sedikit dibanding Periode A." in text


def test_empty_result(app, monkeypatch):
    navigate(app, "comparison")
    monkeypatch.setattr(queries, "get_overview_metrics", lambda f: {"filtered_events": 0})
    next(x for x in app.button if x.label == "Bandingkan Periode").click().run()
    assert any("Tidak ditemukan kejadian" in x.value for x in app.info)


def test_database_error_is_sanitized(app, monkeypatch):
    navigate(app, "comparison")
    monkeypatch.setattr(queries, "get_overview_metrics", Mock(side_effect=RuntimeError("SENSITIVE_DATABASE_SECRET")))
    next(x for x in app.button if x.label == "Bandingkan Periode").click().run()
    assert app.error and "SENSITIVE_DATABASE_SECRET" not in app.error[0].value
    assert not app.exception


def test_global_filter_dictionary_is_unmodified():
    from src.utils.comparison import with_period
    from datetime import UTC, datetime
    filters = {"regions": ["Alaska"], "start_utc": datetime(2020, 1, 1, tzinfo=UTC)}
    with_period(filters, date(2025, 1, 1), date(2025, 1, 2))
    assert filters["start_utc"] == datetime(2020, 1, 1, tzinfo=UTC)
