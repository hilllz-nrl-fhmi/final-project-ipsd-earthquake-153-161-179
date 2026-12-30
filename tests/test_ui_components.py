"""Uji komponen dan integrasi Streamlit tanpa koneksi jaringan atau Neon."""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from unittest.mock import Mock, call

import pandas as pd
import plotly.graph_objects as go
import pydeck as pdk
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
# Proyek uv ini tidak memasang src sebagai paket terpisah.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.components import charts
from src.components.maps import MAP_LIMIT, create_earthquake_map
from src.components.metrics import format_number
from src.components.styles import DEPTH_COLORS, MAGNITUDE_COLORS, format_period

PERIOD = dict(
    start_utc=datetime(2025, 12, 13, tzinfo=UTC),
    end_utc=datetime(2026, 12, 13, tzinfo=UTC),
)


def annual(name):
    return pd.read_csv(ROOT / "results" / "analysis" / f"annual_{name}.csv")


def matrix_data():
    return annual("magnitude_depth").melt(
        id_vars="magnitude_category", var_name="depth_category", value_name="total_events"
    )


def correlation_data():
    frame = annual("correlation_matrix").set_index("Unnamed: 0")
    return pd.DataFrame([dict(
        magnitude_depth=frame.loc["Magnitude", "Depth"],
        magnitude_significance=frame.loc["Magnitude", "Significance"],
        depth_significance=frame.loc["Depth", "Significance"],
    )])


def event():
    return dict(
        event_id="us-test", event_time_utc="2026-07-02T12:00:00+07:00",
        place=None, region="Indonesia", latitude=-7.5, longitude=114.25,
        magnitude=0.0, depth_km=0.0, magnitude_category="Minor", depth_category="Shallow",
        significance=None, tsunami=0, alert=None,
        event_url="https://earthquake.usgs.gov/earthquakes/eventpage/us-test",
    )


@pytest.mark.parametrize(("raw", "expected"), [
    (None, "-"), (float("nan"), "-"), (pd.NA, "-"),
    (0, "0,000 km"), (1234.56, "1.234,560 km"),
])
def test_number_format(raw, expected):
    assert format_number(raw, 3, " km") == expected


def test_exclusive_period():
    assert format_period(PERIOD) == "13 Des 2025 – 12 Des 2026 UTC"
    assert format_period({**PERIOD, "end_utc": datetime(2025, 12, 14, tzinfo=UTC)}) == "13 Des 2025 UTC"


@pytest.mark.parametrize("factory", [
    charts.create_daily_chart, charts.create_monthly_chart, charts.create_magnitude_chart,
    charts.create_depth_chart, charts.create_region_chart, charts.create_hourly_chart,
    charts.create_scatter_chart, charts.create_heatmap_chart, charts.create_correlation_chart,
    charts.create_tsunami_chart, charts.create_significance_chart,
    lambda data: charts.create_histogram_chart(data, "depth_km"),
])
def test_empty_chart(factory):
    figure = factory(pd.DataFrame())
    assert isinstance(figure, go.Figure)
    assert not figure.data and figure.layout.annotations
    assert figure.to_json()


def test_consistent_colors_and_order():
    magnitude = annual("magnitude_analysis").iloc[::-1]
    pie = charts.create_magnitude_chart(magnitude).data[0]
    assert list(pie.labels) == list(MAGNITUDE_COLORS)
    assert list(pie.marker.colors) == list(MAGNITUDE_COLORS.values())
    assert sum(pie.values) == annual("dataset_overview").total_events.iloc[0]
    bars = charts.create_depth_chart(annual("depth_analysis").iloc[::-1]).data[0]
    assert list(bars.x) == list(DEPTH_COLORS)
    assert list(bars.marker.color) == list(DEPTH_COLORS.values())
    points = pd.DataFrame([{**event(), "magnitude_category": cat} for cat in reversed(MAGNITUDE_COLORS)])
    scatter = charts.create_scatter_chart(points)
    assert [(t.name, t.marker.color) for t in scatter.data] == list(MAGNITUDE_COLORS.items())


def test_matrix_missing_categories_and_annual_percentages():
    matrix = matrix_data()
    trace = charts.create_heatmap_chart(matrix.iloc[[0]]).data[0]
    assert list(trace.x) == list(DEPTH_COLORS) and list(trace.y) == list(MAGNITUDE_COLORS)
    assert trace.z[0][0] == matrix.total_events.iloc[0] and trace.z[-1][-1] == 0
    one = charts.create_heatmap_chart(matrix.iloc[[0]], percentage=True).data[0]
    assert list(one.z[0]) == [100, 0, 0]
    annual_trace = charts.create_heatmap_chart(matrix, percentage=True).data[0]
    assert annual_trace.text[0][0] == "90,18%"  # annual_magnitude_depth_heatmap.png
    assert annual_trace.text[-1][-1] == "1,04%"


def test_correlations_null_and_symmetric():
    rows = correlation_data()
    trace = charts.create_correlation_chart(rows).data[0]
    assert (trace.zmin, trace.zmax) == (-1, 1)
    assert trace.z[0][1] == trace.z[1][0] == rows.magnitude_depth.iloc[0]
    partial = charts.create_correlation_chart(rows.assign(depth_significance=None)).data[0]
    assert partial.z[2][1] is None and partial.text[2][1] == "-"
    assert not charts.create_correlation_chart(pd.DataFrame([{k: None for k in rows}])).data


def test_monthly_hourly_and_single_record():
    months = annual("monthly_analysis")
    trace = charts.create_monthly_chart(months.iloc[::-1], per_day=True).data[0]
    assert trace.y[0] == months.avg_events_per_day.iloc[0]
    assert str(months.active_days.iloc[0]) in trace.hovertext[0]
    assert not charts.create_monthly_chart(months.assign(active_days=0), per_day=True).data
    one = pd.DataFrame([{"event_date": "2026-01-01", "total_events": 1}])
    assert "markers" in charts.create_daily_chart(one).data[0].mode
    hours = charts.create_hourly_chart(annual("hourly_analysis").tail(1)).data[0]
    assert list(hours.x) == list(range(24)) and hours.y[0] == 0 and hours.y[23] > 0


def test_histogram_bounds_and_invalid_field():
    bins = pd.DataFrame([dict(bin_start=0, bin_end=1, total_events=3)])
    for field in ("depth_km", "magnitude"):
        bar = charts.create_histogram_chart(bins, field).data[0]
        assert bar.x[0] == 0.5 and bar.y[0] == 3
    with pytest.raises(ValueError):
        charts.create_histogram_chart(bins, "region")


def test_tsunami_known_status_and_zero():
    rows = annual("depth_analysis")
    assert list(charts.create_tsunami_chart(rows).data[0].y) == list(rows.tsunami_count)
    share = charts.create_tsunami_chart(rows, percentage=True).data[0]
    assert list(share.y) == list(rows.tsunami_percentage)
    zero = rows.assign(tsunami_count=0, tsunami_percentage=0.0)
    assert charts.create_tsunami_chart(zero, percentage=True).data[0].text[0] == "0,0000%"
    unknown = zero.assign(known_tsunami_status=0)
    assert not charts.create_tsunami_chart(unknown, percentage=True).data


def test_map_safe_tooltip_coordinates_colors_and_camera():
    rows = pd.DataFrame([
        event(), {**event(), "latitude": 99},
        {**event(), "magnitude": 7.0, "magnitude_category": "Strong", "tsunami": None},
    ])
    deck = create_earthquake_map(rows, focus="indonesia", opacity=0.4, size=1.5)
    assert isinstance(deck, pdk.Deck)
    payload = json.loads(deck.to_json())
    assert payload["initialViewState"]["longitude"] == 118
    layer = payload["layers"][0]
    assert layer["getPosition"] == "@@=[longitude, latitude]"
    assert layer["opacity"] == 0.4 and layer["radiusScale"] == 1.5
    first, last = layer["data"]
    assert first["longitude"] == 114.25 and first["latitude"] == -7.5
    assert first["place"] == "-" and first["flag"] == "0" and last["flag"] == "-"
    assert first["mag"] == "0,00" and first["depth"] == "0,000 km"
    assert first["timestamp"] == "02/07/2026 05:00:00 UTC"
    assert 0 < first["radius"] < last["radius"]
    assert first["color"] == [16, 185, 129] and last["color"] == [220, 38, 38]
    assert "event_url" not in first
    assert create_earthquake_map(pd.DataFrame()).layers[0].data == []


@pytest.fixture
def backend(monkeypatch):
    """Mock hanya di proses pengujian. Tidak perlu modul milik anggota 179."""
    filters = ModuleType("src.components.filters")
    queries = Mock()
    database = ModuleType("src.database")
    database.queries = queries
    monkeypatch.setitem(sys.modules, "src.database", database)
    monkeypatch.setitem(sys.modules, "src.database.queries", queries)
    monkeypatch.setitem(sys.modules, "src.components.filters", filters)

    def choose():
        selected = st.multiselect("Wilayah", ["Indonesia", "Alaska"], key="region_choice")
        return dict(
            **PERIOD, regions=selected, magnitude_min=0, magnitude_max=8,
            depth_min=0, depth_max=700, magnitude_categories=[], depth_categories=[],
            tsunami=0, alert_levels=["__NULL__"], event_types=[],
        )

    filters.render_filters = Mock(side_effect=choose)
    summary = annual("dataset_overview").iloc[0].to_dict()
    queries.get_overview_metrics.return_value = dict(
        **summary, filtered_events=summary["total_events"], active_days=summary["total_days"],
        tsunami_count=summary["tsunami_flag_events"], alert_count=summary["events_with_alert"],
    )
    queries.get_daily_trend.return_value = pd.DataFrame([dict(event_date="2026-02-01", total_events=1)])
    queries.get_monthly_trend.return_value = annual("monthly_analysis")
    queries.get_hourly_distribution.return_value = annual("hourly_analysis")
    queries.get_magnitude_distribution.return_value = annual("magnitude_analysis")
    queries.get_depth_distribution.return_value = annual("depth_analysis")
    queries.get_top_regions.return_value = annual("region_analysis").head(10)
    queries.get_map_data.return_value = pd.DataFrame([event()])
    queries.get_latest_events.return_value = pd.DataFrame([event()])
    queries.get_scatter_data.return_value = pd.DataFrame([event()])
    queries.get_correlation_data.return_value = correlation_data()
    queries.get_magnitude_depth_matrix.return_value = matrix_data()
    queries.get_histogram_data.return_value = pd.DataFrame([dict(bin_start=0, bin_end=0, total_events=1)])
    return queries, filters.render_filters


def app():
    return AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()


def navigate(at, route):
    # AppTest.switch_page() hanya menerima halaman berbasis file, bukan callable.
    at._page_hash = next(
        key for key, item in at._registered_pages.items() if item["url_pathname"] == route
    )
    return at.run()


def assert_ok(at):
    assert not at.exception
    assert not at.error, [e.value for e in at.error]
    assert not at.warning, [e.value for e in at.warning]


def test_overview_and_monthly_switch(backend):
    queries, render_filters = backend
    at = app()
    assert_ok(at)
    assert [link.label for link in at.page_link] == [
        "Overview", "Earthquake Analytics", "Geographic Map", "Data Explorer",
        "Pipeline Monitoring", "Earthquake Comparison",
    ]
    assert len(at.metric) == 8 and at.metric[4].value.endswith(" km")
    assert len(at.get("plotly_chart")) == 4 and len(at.get("deck_gl_json_chart")) == 1
    assert len(at.dataframe) == 1
    row = at.dataframe[0].value.iloc[0]
    assert row["Lokasi"] == row["Peringatan"] == "-" and row["USGS"] == event()["event_url"]
    render_filters.assert_called_once_with()
    active = queries.get_overview_metrics.call_args.args[0]
    assert active["tsunami"] == 0 and active["alert_levels"] == ["__NULL__"]
    queries.get_map_data.assert_called_once_with(active, limit=MAP_LIMIT)
    queries.get_top_regions.assert_called_once_with(active, limit=10)
    queries.get_latest_events.assert_called_once_with(active, limit=10)
    queries.get_daily_trend.assert_called_once_with(active)
    at.segmented_control[0].set_value("Bulanan").run()
    assert_ok(at)
    queries.get_monthly_trend.assert_called_once_with(active)
    assert render_filters.call_count == 2


def test_analytics_and_geographic_controls(backend):
    queries, render_filters = backend
    at = app()
    at.multiselect[0].select("Indonesia").run()
    navigate(at, "analytics")
    assert_ok(at)
    assert render_filters.call_count == 3
    active = queries.get_overview_metrics.call_args.args[0]
    assert active["regions"] == ["Indonesia"]
    assert len(at.get("plotly_chart")) == 11
    assert queries.get_histogram_data.call_args_list == [
        call(active, "magnitude", bins=30), call(active, "depth_km", bins=30)
    ]
    queries.get_scatter_data.assert_called_once_with(active, limit=5000)
    at.toggle[0].set_value(True).run()
    at.toggle[1].set_value(True).run()
    assert_ok(at)
    navigate(at, "geographic")
    assert_ok(at)
    assert any("Menampilkan 1 dari" in c.value for c in at.caption)
    at.button[0].click().run()
    assert_ok(at)
    assert at.session_state["qs_focus"] == "indonesia"
    first = json.loads(at.get("deck_gl_json_chart")[0].proto.json)
    assert first["initialViewState"]["longitude"] == 118
    at.button[0].click().run()
    second = json.loads(at.get("deck_gl_json_chart")[0].proto.json)
    assert first["views"][0]["id"] != second["views"][0]["id"]
    at.slider[0].set_value(150).run()
    scaled = json.loads(at.get("deck_gl_json_chart")[0].proto.json)
    assert scaled["layers"][0]["radiusScale"] == 1.5
    assert scaled["views"] == second["views"]
    at.button[1].click().run()
    assert_ok(at)
    assert at.session_state["qs_focus"] == "global"
    reset = json.loads(at.get("deck_gl_json_chart")[0].proto.json)
    assert reset["initialViewState"]["longitude"] == 0


def test_external_views_and_filter_persistence(backend, monkeypatch):
    _, render_filters = backend
    explorer, monitoring = Mock(), Mock()
    monkeypatch.setitem(sys.modules, "src.views.explorer", explorer)
    monkeypatch.setitem(sys.modules, "src.views.monitoring", monitoring)
    at = app()
    at.multiselect[0].select("Alaska").run()
    navigate(at, "monitoring")
    assert_ok(at)
    monitoring.render.assert_called_once_with({})
    assert render_filters.call_count == 2 and not at.multiselect
    navigate(at, "explorer")
    assert_ok(at)
    assert render_filters.call_count == 3
    assert explorer.render.call_args.args[0]["regions"] == ["Alaska"]


def test_zero_results_skip_heavy_queries(backend):
    queries, _ = backend
    queries.get_overview_metrics.return_value = dict(
        total_events=5, filtered_events=0, avg_magnitude=None, avg_depth_km=None, tsunami_count=0,
    )
    at = app()
    assert [item.value for item in at.metric][:5] == ["5", "0", "-", "-", "-"]
    for route in ["", "analytics", "geographic"]:
        navigate(at, route)
        assert_ok(at)
        assert at.info and not at.get("plotly_chart") and not at.get("deck_gl_json_chart")
    queries.get_map_data.assert_not_called()
    queries.get_histogram_data.assert_not_called()


def test_errors_do_not_disclose_details(backend):
    queries, render_filters = backend
    queries.get_overview_metrics.side_effect = RuntimeError("SENSITIVE_DETAIL")
    at = app()
    assert at.error and not at.exception and "SENSITIVE_DETAIL" not in at.error[0].value
    render_filters.side_effect = RuntimeError("SENSITIVE_DETAIL")
    at.run()
    assert at.error and not at.exception and "SENSITIVE_DETAIL" not in at.error[0].value


def test_empty_frames_and_no_valid_coordinates(backend):
    queries, _ = backend
    queries.get_map_data.return_value = pd.DataFrame([{**event(), "latitude": None}])
    queries.get_latest_events.return_value = pd.DataFrame()
    queries.get_magnitude_distribution.return_value = pd.DataFrame()
    at = app()
    assert_ok(at)
    assert len(at.info) == 3 and not at.get("deck_gl_json_chart") and not at.dataframe
    assert len(at.get("plotly_chart")) == 3


def test_latest_events_only_link_to_usgs(backend):
    queries, _ = backend
    queries.get_latest_events.return_value = pd.DataFrame([
        {**event(), "event_url": "https://usgs.gov.example.org/path"},
        {**event(), "event_url": None},
        *([event()] * 10),
    ])
    at = app()
    assert_ok(at)
    rows = at.dataframe[0].value
    assert len(rows) == 10
    assert rows.USGS.dropna().eq(event()["event_url"]).all()
    assert rows.USGS.isna().sum() == 2


def test_missing_modules(monkeypatch):
    monkeypatch.setitem(sys.modules, "src.components.filters", None)
    monkeypatch.setitem(sys.modules, "src.views.monitoring", None)
    at = app()
    assert at.warning and "src.components.filters" in at.warning[0].value
    navigate(at, "monitoring")
    assert at.warning and "src.views.monitoring" in at.warning[0].value
    assert not at.exception and not at.metric
