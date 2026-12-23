"""Ringkasan hasil filter dan sepuluh kejadian terbaru."""

import pandas as pd
import streamlit as st

from src.components import charts
from src.components.maps import MAP_LIMIT, render_map
from src.components.metrics import format_number, render_metrics
from src.components.styles import (
    EMPTY_FILTER, MAGNITUDE_COLORS, magnitude_label, page_header, panel,
)


def _magnitude_distribution(data: pd.DataFrame) -> None:
    fig = charts.create_magnitude_chart(data)
    charts.show_chart(fig, "overview-magnitude", "Proporsi kejadian per kategori magnitudo")
    if not fig.data:
        return
    distribution = data.set_index("magnitude_category")
    items = []
    for category in MAGNITUDE_COLORS:
        if category in distribution.index:
            row = distribution.loc[category]
            count = format_number(row.total_events)
            share = format_number(row.percentage, 3, "%")
        else:
            count, share = "0", "0,000%"
        items.append(f"{magnitude_label(category)}<strong>{count}</strong><span>{share}</span>")
    st.html(f'<div class="qs-breakdown">{"".join(items)}</div>')


def _latest_events(data: pd.DataFrame) -> None:
    if data.empty:
        st.info("Tidak ada kejadian terbaru untuk filter ini.")
        return
    dates = pd.to_datetime(data.event_time_utc, utc=True, errors="coerce")
    rows = data.assign(timestamp=dates).sort_values("timestamp", ascending=False).head(10)
    links = rows.event_url.astype("string")
    valid = links.str.fullmatch(r"https://(?:[\w-]+\.)*usgs\.gov/[^\s]+", case=False, na=False)
    table = pd.DataFrame({
        "Waktu UTC": rows.timestamp.dt.strftime("%d/%m/%Y %H:%M:%S").fillna("-"),
        "Lokasi": rows.place.fillna("-"),
        "Wilayah": rows.region,
        "Magnitudo": rows.magnitude.map(lambda x: format_number(x, 2)),
        "Kedalaman (km)": rows.depth_km.map(lambda x: format_number(x, 3)),
        "Flag tsunami": rows.tsunami.map(format_number),
        "Peringatan": rows.alert.fillna("-"),
        "USGS": links.where(valid),
    })
    st.dataframe(
        table, hide_index=True, width="stretch", height="auto", placeholder="-",
        column_config={
            "USGS": st.column_config.LinkColumn("USGS", display_text="Detail", width="small"),
            "Lokasi": st.column_config.TextColumn(width="medium"),
        },
    )


def render(filters: dict) -> None:
    from src.database import queries

    page_header(
        "Overview", "Ringkasan aktivitas gempa bumi dunia berdasarkan filter aktif.", filters
    )
    metrics = queries.get_overview_metrics(filters)
    render_metrics(metrics)
    total = metrics.get("filtered_events")
    if pd.notna(total) and total == 0:
        st.info(EMPTY_FILTER)
        return

    left, right = st.columns([0.65, 0.35])
    with left, panel("overview-map", "Peta gempa global", "public"):
        render_map(
            queries.get_map_data(filters, limit=MAP_LIMIT), total,
            key="overview-map", height=303, zoom=0.05, size=0.8,
        )
    with right, panel("magnitude", "Distribusi magnitudo", "donut_large"):
        _magnitude_distribution(queries.get_magnitude_distribution(filters))

    with panel("trend", "Tren aktivitas gempa", "timeline") as trend:
        with trend.header_extras:
            mode = st.segmented_control(
                "Interval", ["Harian", "Bulanan"], default="Harian", required=True,
                label_visibility="collapsed", key="overview-period",
            )
        if mode == "Bulanan":
            fig = charts.create_monthly_chart(queries.get_monthly_trend(filters))
            st.caption("Bulan pertama dan terakhir dapat mencakup sebagian bulan sesuai periode UTC.")
        else:
            fig = charts.create_daily_chart(queries.get_daily_trend(filters))
        charts.show_chart(fig, "overview-trend", f"Jumlah gempa · {mode.lower()}")

    with st.grid(2, min_column_width=345):
        with panel("regions", "10 wilayah dengan gempa terbanyak", "location_on"):
            fig = charts.create_region_chart(queries.get_top_regions(filters, limit=10))
            charts.show_chart(fig, "overview-regions", "Peringkat wilayah menurut jumlah kejadian")
        with panel("depth", "Distribusi kedalaman", "layers"):
            fig = charts.create_depth_chart(queries.get_depth_distribution(filters))
            charts.show_chart(fig, "overview-depth", "Jumlah kejadian per kategori kedalaman")

    with panel("latest", "Kejadian terbaru", "schedule"):
        _latest_events(queries.get_latest_events(filters, limit=10))
