"""Analisis temporal, distribusi, dan hubungan antarvariabel gempa."""

import pandas as pd
import streamlit as st

from src.components import charts
from src.components.metrics import format_number
from src.components.styles import EMPTY_FILTER, page_header, panel

_SCATTER_LIMIT = 5_000


def render(filters: dict) -> None:
    from src.database import queries

    page_header(
        "Earthquake Analytics",
        "Bandingkan distribusi, pola waktu, dan hubungan antarvariabel gempa.",
        filters,
    )
    total = queries.get_overview_metrics(filters).get("filtered_events")
    if pd.notna(total) and total == 0:
        st.info(EMPTY_FILTER)
        return

    with st.grid(2, min_column_width=365):
        for field, label in [("magnitude", "magnitudo"), ("depth_km", "kedalaman")]:
            title = f"Histogram {label}"
            with panel(field, title, "bar_chart"):
                bins = queries.get_histogram_data(filters, field, bins=30)
                charts.show_chart(charts.create_histogram_chart(bins, field), field, title)

        with panel("daily", "Aktivitas harian", "timeline"):
            fig = charts.create_daily_chart(queries.get_daily_trend(filters))
            charts.show_chart(fig, "daily", "Jumlah kejadian per hari UTC")

        with panel(
            "monthly", "Aktivitas bulanan", "calendar_month",
            "Jumlah kejadian per bulan UTC atau rata-rata per hari dengan minimal satu gempa. "
            "Hari tanpa kejadian tidak masuk dalam penyebut rata-rata.",
        ):
            per_day = st.toggle(
                "Rata-rata per hari aktif",
                help="Jumlah gempa pada bulan tersebut dibagi jumlah hari aktif. "
                     "Gunakan untuk membandingkan bulan dengan durasi berbeda.",
            )
            fig = charts.create_monthly_chart(queries.get_monthly_trend(filters), per_day=per_day)
            charts.show_chart(fig, "monthly", "Tren bulanan pada periode terpilih")
            st.caption("Batas periode dapat membuat bulan pertama atau terakhir hanya tercakup sebagian.")

        with panel("hourly", "Distribusi per jam UTC", "schedule"):
            fig = charts.create_hourly_chart(queries.get_hourly_distribution(filters))
            charts.show_chart(fig, "hourly", "Jumlah kejadian untuk setiap jam UTC, dari 0 hingga 23")

        with panel("scatter", "Magnitudo dan kedalaman", "scatter_plot"):
            points = queries.get_scatter_data(filters, limit=_SCATTER_LIMIT)
            fig = charts.create_scatter_chart(points)
            charts.show_chart(fig, "scatter", "Hubungan magnitudo dengan kedalaman dalam km")
            if not points.empty:
                st.caption(
                    f"Menampilkan {format_number(len(points))} dari {format_number(total)} kejadian "
                    f"terfilter. Batas grafik sebar {format_number(_SCATTER_LIMIT)} titik."
                )

        with panel("matrix", "Magnitudo menurut kedalaman", "grid_on"):
            percentage = st.toggle(
                "Persentase per kategori kedalaman",
                help="Setiap kolom dibandingkan dengan total kejadian pada kedalaman tersebut. "
                     "Kolom tanpa kejadian ditampilkan sebagai nol.",
            )
            matrix = queries.get_magnitude_depth_matrix(filters)
            fig = charts.create_heatmap_chart(matrix, percentage=percentage)
            charts.show_chart(fig, "matrix", "Komposisi kategori magnitudo menurut kedalaman")

        with panel("correlation", "Korelasi antarvariabel", "hub"):
            fig = charts.create_correlation_chart(queries.get_correlation_data(filters))
            charts.show_chart(fig, "correlation", "Korelasi magnitudo, kedalaman, dan signifikansi")
            st.caption(
                "Skala −1 hingga +1. Korelasi dapat kosong jika data terlalu sedikit "
                "atau nilai suatu variabel konstan."
            )

    st.subheader("Tsunami Flag Events", anchor=False)
    st.caption(
        "Flag tsunami bernilai 1 pada data USGS tidak memastikan terjadinya tsunami. "
        "Persentase hanya mencakup kejadian dengan status flag yang diketahui."
    )
    depths = queries.get_depth_distribution(filters)
    with st.grid(3, min_column_width=305):
        with panel("flags", "Jumlah per kedalaman", "waves"):
            charts.show_chart(
                charts.create_tsunami_chart(depths), "flags", "Jumlah kejadian dengan flag tsunami"
            )
        with panel("shares", "Persentase per kedalaman", "percent"):
            charts.show_chart(
                charts.create_tsunami_chart(depths, percentage=True),
                "shares", "Persentase kejadian dengan flag tsunami",
            )
        with panel(
            "significance", "Rata-rata signifikansi", "equalizer",
            "Skor signifikansi USGS untuk semua kejadian terfilter per kategori kedalaman.",
        ):
            charts.show_chart(
                charts.create_significance_chart(depths), "significance",
                "Rata-rata skor signifikansi USGS per kedalaman",
            )
