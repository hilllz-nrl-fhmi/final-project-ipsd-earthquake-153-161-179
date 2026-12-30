"""Halaman perbandingan aktivitas gempa pada dua periode UTC."""

from datetime import timedelta

import pandas as pd
import streamlit as st

from src.components import comparison_charts
from src.components.metrics import format_number
from src.components.styles import page_header, panel
from src.database import queries
from src.utils.comparison import (
    comparison_table, daily_sequence_from, metrics, period_days, periods_overlap, with_period,
)
from src.utils.formatters import format_decimal

_A = "qs_compare_a"
_B = "qs_compare_b"
_DRAFT = "qs_compare_draft"
_APPLIED = "qs_compare_applied"
_WIDGETS = {
    "start_a": "qs_compare_widget_start_a",
    "end_a": "qs_compare_widget_end_a",
    "start_b": "qs_compare_widget_start_b",
    "end_b": "qs_compare_widget_end_b",
}


def _defaults(first, last):
    span = (last - first).days + 1
    length = max(1, span // 2)
    if span < 2:
        return (first, last, first, last)
    end_a = first + timedelta(days=length - 1)
    start_b = end_a + timedelta(days=1)
    end_b = min(last, start_b + timedelta(days=length - 1))
    return first, end_a, start_b, end_b


def _period_filters(filters, start, end):
    return with_period(filters, start, end)


def _query_set(filters):
    return {
        "overview": queries.get_overview_metrics(filters),
        "daily": queries.get_daily_trend(filters),
        "magnitude": queries.get_magnitude_distribution(filters),
        "depth": queries.get_depth_distribution(filters),
        "regions": queries.get_top_regions(filters, limit=10),
        "hourly": queries.get_hourly_distribution(filters),
    }


def _fmt(value, decimals=2, unit=""):
    return format_decimal(value, decimals) + unit if pd.notna(value) and value == value else "-"


def _summary(a, b, dates_a, dates_b):
    lines = []
    total_a, total_b = a["total_events"], b["total_events"]
    if total_a is not None and total_b is not None:
        delta = total_b - total_a
        if delta == 0:
            lines.append(
                f"Periode A dan Periode B mencatat jumlah kejadian yang sama, yaitu **{format_number(total_a)}** kejadian."
            )
        else:
            direction = "lebih banyak" if delta > 0 else "lebih sedikit"
            lines.append(f"Periode B mencatat **{format_number(abs(delta))}** kejadian {direction} dibanding Periode A.")
    rate_a, rate_b = a["avg_events_per_day"], b["avg_events_per_day"]
    if rate_a is not None and rate_b is not None:
        lines.append(f"Rata-rata kejadian per hari kalender: **{_fmt(rate_a)}** pada A dan **{_fmt(rate_b)}** pada B.")
    for key, label, unit in (("avg_magnitude", "Rata-rata magnitudo", ""), ("avg_depth_km", "Rata-rata kedalaman", " km")):
        va, vb = a[key], b[key]
        if va is not None and vb is not None:
            lines.append(f"{label}: **{_fmt(va, 3, unit)}** pada A dan **{_fmt(vb, 3, unit)}** pada B.")
    lines.append(f"Periode A: {dates_a[0]:%d/%m/%Y}–{dates_a[1]:%d/%m/%Y} UTC; Periode B: {dates_b[0]:%d/%m/%Y}–{dates_b[1]:%d/%m/%Y} UTC.")
    return " ".join(lines)


def render(filters: dict) -> None:
    options = queries.get_filter_options()
    first, last = options["min_date"], options["max_date"]
    page_header("Earthquake Comparison", "Bandingkan aktivitas gempa pada dua periode UTC dengan filter global yang sama.", filters)
    if pd.isna(first) or pd.isna(last):
        st.info("Dataset belum memiliki rentang tanggal yang dapat dibandingkan.")
        return
    st.info("Tanggal pada halaman ini menggantikan tanggal global khusus untuk perbandingan. Filter global lainnya tetap digunakan.")
    defaults = _defaults(first, last)
    st.caption(f"Rentang data tersedia: {first:%d/%m/%Y} sampai {last:%d/%m/%Y} UTC. Periode satu hari didukung.")
    default_period = dict(zip(_WIDGETS, defaults))
    st.session_state.setdefault(_DRAFT, default_period.copy())
    for name, key in _WIDGETS.items():
        if key not in st.session_state:
            st.session_state[key] = st.session_state[_DRAFT].get(name, default_period[name])
    with st.container():
        cols = st.columns(2)
        with cols[0], panel("compare-a", "Periode A", "looks_one"):
            start_a = st.date_input("Tanggal awal A (UTC)", min_value=first, max_value=last, format="DD/MM/YYYY", key=_WIDGETS["start_a"])
            end_a = st.date_input("Tanggal akhir A (UTC)", min_value=first, max_value=last, format="DD/MM/YYYY", key=_WIDGETS["end_a"])
        with cols[1], panel("compare-b", "Periode B", "looks_two"):
            start_b = st.date_input("Tanggal awal B (UTC)", min_value=first, max_value=last, format="DD/MM/YYYY", key=_WIDGETS["start_b"])
            end_b = st.date_input("Tanggal akhir B (UTC)", min_value=first, max_value=last, format="DD/MM/YYYY", key=_WIDGETS["end_b"])
    st.session_state[_DRAFT] = {
        "start_a": start_a, "end_a": end_a, "start_b": start_b, "end_b": end_b,
    }
    run, reset = st.columns(2)
    if reset.button("Reset Perbandingan", key="qs_compare_reset"):
        for key in (*_WIDGETS.values(), _DRAFT, _APPLIED, "qs_compare_ready"):
            st.session_state.pop(key, None)
        st.rerun()
    if run.button("Bandingkan Periode", type="primary", key="qs_compare_run"):
        if start_a > end_a or start_b > end_b:
            st.error("Tanggal awal harus sama dengan atau sebelum tanggal akhir.")
            return
        st.session_state[_APPLIED] = {
            "start_a": start_a, "end_a": end_a, "start_b": start_b, "end_b": end_b,
        }
        st.session_state["qs_compare_ready"] = True
    if not st.session_state.get("qs_compare_ready"):
        st.caption("Pilih rentang lalu tekan Bandingkan Periode untuk memuat agregat.")
        return
    applied = st.session_state.get(_APPLIED)
    if not applied:
        st.caption("Pilih rentang lalu tekan Bandingkan Periode untuk memuat agregat.")
        return
    start_a, end_a = applied["start_a"], applied["end_a"]
    start_b, end_b = applied["start_b"], applied["end_b"]
    if start_a > end_a or start_b > end_b:
        st.error("Tanggal awal harus sama dengan atau sebelum tanggal akhir.")
        return
    if periods_overlap(start_a, end_a, start_b, end_b):
        st.warning("Periode A dan B saling bertumpang tindih; sebagian kejadian akan muncul pada kedua periode.")
    days_a, days_b = period_days(start_a, end_a), period_days(start_b, end_b)
    if days_a != days_b:
        st.info("Durasi periode berbeda. Utamakan rata-rata kejadian per hari kalender.")
    query_a = _query_set(_period_filters(filters, start_a, end_a))
    query_b = _query_set(_period_filters(filters, start_b, end_b))
    data_a, data_b = metrics(query_a["overview"], days_a), metrics(query_b["overview"], days_b)
    if not data_a["total_events"] and not data_b["total_events"]:
        st.info("Tidak ditemukan kejadian pada kedua periode dengan filter aktif.")
        return
    table = comparison_table(data_a, data_b)
    st.dataframe(table, hide_index=True, width="stretch", column_config={
        "Periode A": st.column_config.NumberColumn(format="%.3f"),
        "Periode B": st.column_config.NumberColumn(format="%.3f"),
        "Selisih": st.column_config.NumberColumn(format="%.3f"),
        "Perubahan (%)": st.column_config.NumberColumn(format="%.2f%%"),
    })
    st.download_button("Unduh tabel CSV", table.to_csv(index=False).encode("utf-8-sig"), "earthquake_comparison.csv", "text/csv", key="qs_compare_download")
    with panel("compare-summary", "Ringkasan otomatis", "summarize"):
        st.markdown(_summary(data_a, data_b, (start_a, end_a), (start_b, end_b)))
    daily_a = daily_sequence_from(start_a, query_a["daily"], days_a)
    daily_b = daily_sequence_from(start_b, query_b["daily"], days_b)
    comparison_charts.show(comparison_charts.daily_chart(daily_a, daily_b), "qs-compare-daily", "Aktivitas harian berdasarkan urutan hari periode")
    comparison_charts.show(comparison_charts.category_chart(query_a["magnitude"], query_b["magnitude"], "magnitude"), "qs-compare-magnitude", "Kategori magnitudo")
    comparison_charts.show(comparison_charts.category_chart(query_a["depth"], query_b["depth"], "depth"), "qs-compare-depth", "Kategori kedalaman")
    comparison_charts.show(comparison_charts.region_chart(query_a["regions"], query_b["regions"]), "qs-compare-regions", "Top wilayah")
    comparison_charts.show(comparison_charts.hourly_chart(query_a["hourly"], query_b["hourly"]), "qs-compare-hourly", "Jam kejadian dalam UTC")
