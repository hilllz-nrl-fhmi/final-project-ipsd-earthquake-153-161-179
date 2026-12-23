"""Kartu ringkasan dan format angka Indonesia tanpa mengubah locale proses."""

from math import isfinite

import pandas as pd
import streamlit as st

_TRANSLATION = str.maketrans(",.", ".,")
_METRICS = (
    ("total_events", "Total Earthquakes", 0, "public", "Seluruh kejadian sebelum filter."),
    ("filtered_events", "Filtered Events", 0, "filter_alt", "Kejadian yang sesuai dengan filter."),
    ("avg_magnitude", "Average Magnitude", 3, "show_chart", "Rata-rata magnitudo."),
    ("max_magnitude", "Maximum Magnitude", 2, "monitoring", "Magnitudo tertinggi."),
    ("avg_depth_km", "Average Depth", 3, "vertical_align_bottom", "Rata-rata kedalaman dalam km."),
    ("total_regions", "Total Regions", 0, "location_on", "Jumlah wilayah yang berbeda."),
    ("tsunami_count", "Tsunami Flag Events", 0, "waves", "Kejadian dengan flag tsunami USGS bernilai 1. Flag ini tidak memastikan terjadinya tsunami."),
    ("active_days", "Active Days", 0, "calendar_today", "Hari UTC dengan setidaknya satu kejadian."),
)


def format_number(value, decimals: int = 0, suffix: str = "") -> str:
    if pd.isna(value) or not isfinite(value):
        return "-"
    return f"{value:,.{decimals}f}".translate(_TRANSLATION) + suffix


def render_metrics(data: dict) -> None:
    with st.grid(4, min_column_width=174, key="qs-kpis"):
        for field, label, decimals, icon, help_text in _METRICS:
            unit = " km" if field == "avg_depth_km" else ""
            st.metric(
                label, format_number(data.get(field), decimals, unit),
                icon=f":material/{icon}:", help=help_text,
            )
