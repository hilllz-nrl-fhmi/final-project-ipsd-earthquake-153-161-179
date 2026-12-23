"""Grafik interaktif berbasis hasil agregasi dari src.database.queries."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.components.metrics import format_number
from src.components.styles import (
    BORDER, DANGER, DEPTH_COLORS, FONT, MAGNITUDE_COLORS, MONTHS,
    MUTED, PRIMARY, SECONDARY, SURFACE, TEXT,
)

_MAGNITUDES = list(MAGNITUDE_COLORS)
_DEPTHS = list(DEPTH_COLORS)
_NO_DATA = "Tidak ada data untuk grafik ini."


def _figure(height=310):
    fig = go.Figure()
    fig.update_layout(
        template="plotly_white", height=height, separators=",.",
        paper_bgcolor=SURFACE, plot_bgcolor=SURFACE, showlegend=False,
        font=dict(family=FONT, color=TEXT, size=12),
        margin=dict(l=8, r=16, t=16, b=8),
        hoverlabel=dict(bgcolor=SURFACE, font_color=TEXT, bordercolor=BORDER),
        legend=dict(orientation="h", yanchor="top", y=-0.22, x=0, title_text=""),
        modebar_color=MUTED, modebar_activecolor=PRIMARY,
    )
    fig.update_xaxes(automargin=True, showgrid=False, zeroline=False, color=MUTED)
    fig.update_yaxes(
        automargin=True, gridcolor=BORDER, zeroline=False, color=MUTED,
        rangemode="tozero", separatethousands=True,
    )
    return fig


def _empty(message=_NO_DATA):
    fig = _figure()
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False)
    return fig.add_annotation(
        text=message, x=0.5, y=0.5, xref="paper", yref="paper",
        showarrow=False, font_color=MUTED,
    )


def show_chart(fig: go.Figure, key: str, description: str) -> None:
    if not fig.data:
        st.info(fig.layout.annotations[0].text)
        return
    st.plotly_chart(
        fig, theme=None, width="stretch", key=key, alt=description,
        config={"displaylogo": False, "responsive": True, "scrollZoom": False,
                "modeBarButtonsToRemove": ["lasso2d", "select2d"]},
    )


def _trend(data, monthly=False, per_day=False):
    if data.empty:
        return _empty()
    column = "period" if monthly else "event_date"
    dates = pd.to_datetime(data[column].astype(str), errors="coerce", utc=True)
    ordered = data.assign(date=dates).dropna(subset=["date"]).sort_values("date")
    if ordered.empty:
        return _empty()
    if per_day:
        values = ordered["avg_events_per_day"].where(ordered["active_days"] > 0)
        label = "Gempa per hari aktif"
    else:
        values = ordered["total_events"]
        label = "Jumlah gempa"
    if values.isna().all():
        return _empty()
    hover = []
    for row, value in zip(ordered.itertuples(), values):
        date = row.date
        period = f"{MONTHS[date.month - 1]} {date.year}"
        if not monthly:
            period = f"{date.day} {period}"
        detail = f"<b>{period} UTC</b><br>{label} · {format_number(value, 2 if per_day else 0)}"
        if monthly:
            detail += f"<br>Hari aktif · {format_number(row.active_days)}"
        hover.append(detail)
    fig = _figure()
    fig.add_trace(go.Scatter(
        x=ordered.date, y=values, name=label,
        mode="lines+markers" if len(ordered) <= 32 else "lines",
        line=dict(width=2.3, color=PRIMARY), marker_size=6,
        fill="tozeroy", fillcolor="rgba(37,99,235,0.09)",
        hovertext=hover, hovertemplate="%{hovertext}<extra></extra>",
    ))
    fig.update_xaxes(type="date", tickformat="%m/%Y" if monthly else "%d/%m/%y", nticks=8)
    fig.update_yaxes(title_text=label)
    return fig.update_layout(hovermode="x")


def create_daily_chart(data):
    return _trend(data)


def create_monthly_chart(data, *, per_day=False):
    return _trend(data, monthly=True, per_day=per_day)


def create_magnitude_chart(data):
    if data.empty:
        return _empty()
    rows = data.set_index("magnitude_category").reindex(_MAGNITUDES, fill_value=0)
    counts = rows.total_events
    total = counts.sum()
    if total <= 0:
        return _empty()
    fig = _figure(258)
    fig.add_trace(go.Pie(
        labels=_MAGNITUDES, values=counts.tolist(), hole=0.72,
        sort=False, direction="clockwise", textinfo="none",
        marker=dict(colors=list(MAGNITUDE_COLORS.values()), line_color=SURFACE, line_width=2),
        customdata=[format_number(x, 3, "%") for x in rows.percentage],
        hovertemplate="<b>%{label}</b><br>%{value:,.0f} gempa · %{customdata}<extra></extra>",
    ))
    fig.add_annotation(
        x=0.5, y=0.5, text=f"<b>{format_number(total)}</b><br>gempa",
        font_size=17, showarrow=False, xref="paper", yref="paper",
    )
    return fig.update_layout(margin=dict(l=8, r=8, t=6, b=6))


def _depth_bars(data, field, label, decimals=0, unit=""):
    if data.empty:
        return _empty()
    rows = data.set_index("depth_category").reindex(_DEPTHS)
    values = pd.to_numeric(rows[field], errors="coerce")
    if field == "tsunami_percentage" and "known_tsunami_status" in rows:
        values = values.where(rows.known_tsunami_status > 0)
    if values.isna().all():
        return _empty("Statistik belum tersedia untuk filter ini.")
    labels = [format_number(v, decimals, unit) for v in values]
    fig = _figure(345 if field == "total_events" else 285)
    fig.add_trace(go.Bar(
        x=_DEPTHS, y=values.tolist(), width=0.58, marker_color=list(DEPTH_COLORS.values()),
        text=labels, textposition="outside", cliponaxis=False,
        hovertemplate="<b>%{x}</b><br>" + label + " · %{text}<extra></extra>",
    ))
    peak = values.max()
    fig.update_yaxes(range=[0, peak * 1.22 if peak else 1], ticksuffix=unit)
    if peak == 0:
        fig.update_yaxes(tickvals=[0])
    return fig.update_layout(barcornerradius=5)


def create_depth_chart(data):
    return _depth_bars(data, "total_events", "Jumlah gempa")


def create_tsunami_chart(data, *, percentage=False):
    if percentage:
        return _depth_bars(data, "tsunami_percentage", "Persentase flag", 4, "%")
    return _depth_bars(data, "tsunami_count", "Tsunami Flag Events")


def create_significance_chart(data):
    return _depth_bars(data, "avg_significance", "Rata-rata signifikansi", 2)


def create_region_chart(data):
    if data.empty:
        return _empty()
    rows = data.sort_values("total_events", ascending=False).head(10)
    fig = _figure(345)
    fig.add_trace(go.Bar(
        x=rows.total_events, y=rows.region, orientation="h", marker_color=PRIMARY,
        text=[format_number(x) for x in rows.total_events], textposition="outside",
        cliponaxis=False, hovertemplate="<b>%{y}</b><br>%{text} gempa<extra></extra>",
    ))
    fig.update_yaxes(autorange="reversed", type="category", showgrid=False)
    fig.update_xaxes(range=[0, max(1, rows.total_events.max() * 1.3)], showticklabels=False)
    return fig.update_layout(barcornerradius=4, bargap=0.34)


def create_hourly_chart(data):
    if data.empty:
        return _empty()
    counts = data.set_index("event_hour").total_events.reindex(range(24), fill_value=0)
    fig = _figure()
    fig.add_trace(go.Bar(
        x=list(range(24)), y=counts.tolist(), marker_color=SECONDARY,
        hovertemplate="<b>%{x:02d}.00 UTC</b><br>%{y:,.0f} gempa<extra></extra>",
    ))
    fig.update_xaxes(title_text="Jam (UTC)", range=[-0.5, 23.5], tickformat="02d", dtick=2)
    fig.update_yaxes(title_text="Jumlah gempa")
    return fig.update_layout(barcornerradius=4)


def create_histogram_chart(data, field):
    if field not in ("magnitude", "depth_km"):
        raise ValueError("Kolom histogram harus magnitude atau depth_km.")
    if data.empty:
        return _empty()
    rows = data.sort_values("bin_start")
    start = rows.bin_start.astype(float)
    end = rows.bin_end.astype(float)
    widths = end - start
    depth = field == "depth_km"
    label = "Kedalaman (km)" if depth else "Magnitudo"
    fig = _figure()
    fig.add_trace(go.Bar(
        x=(start + end) / 2, y=rows.total_events,
        width=widths * 0.96 if (widths > 0).all() else None,
        marker_color=SECONDARY if depth else PRIMARY,
        customdata=[[format_number(a, 3), format_number(b, 3)] for a, b in zip(start, end)],
        hovertemplate=label + " · %{customdata[0]} – %{customdata[1]}"
                      "<br>%{y:,.0f} gempa<extra></extra>",
    ))
    fig.update_xaxes(title_text=label)
    fig.update_yaxes(title_text="Jumlah gempa")
    return fig


def create_scatter_chart(data):
    if data.empty:
        return _empty()
    fig = _figure(362)
    for category, color in MAGNITUDE_COLORS.items():
        rows = data.loc[data.magnitude_category == category]
        if rows.empty:
            continue
        fig.add_trace(go.Scattergl(
            x=rows.magnitude, y=rows.depth_km, name=category, mode="markers",
            marker=dict(size=6, opacity=0.64, color=color),
            customdata=list(zip(rows.region.fillna("-"), rows.significance.map(format_number))),
            hovertemplate="<b>%{customdata[0]}</b> · " + category +
                          "<br>Magnitudo · %{x:.2f}<br>Kedalaman · %{y:.3f} km"
                          "<br>Signifikansi · %{customdata[1]}<extra></extra>",
        ))
    if not fig.data:
        return _empty()
    fig.update_xaxes(title_text="Magnitudo", showgrid=True, gridcolor=BORDER)
    fig.update_yaxes(title_text="Kedalaman (km)", autorange="reversed")
    return fig.update_layout(showlegend=True)


def _heatmap(x, y, values, labels, colors, lower, upper, tooltip):
    fig = _figure(320)
    fig.add_trace(go.Heatmap(
        x=x, y=y, z=values, text=labels, texttemplate="%{text}",
        colorscale=colors, zmin=lower, zmax=upper, xgap=3, ygap=3,
        hovertemplate=tooltip + "<extra></extra>", hoverongaps=False,
        colorbar=dict(orientation="h", thickness=9, len=0.85, y=-0.12, yanchor="top"),
    ))
    fig.update_yaxes(autorange="reversed", showgrid=False)
    return fig


def create_heatmap_chart(data, *, percentage=False):
    if data.empty:
        return _empty()
    matrix = data.pivot_table(
        index="magnitude_category", columns="depth_category", values="total_events",
        aggfunc="sum", observed=True,
    ).reindex(index=_MAGNITUDES, columns=_DEPTHS).fillna(0)
    if percentage:
        totals = matrix.sum(axis=0)
        matrix = matrix.div(totals.where(totals > 0), axis=1).fillna(0) * 100
    values = matrix.to_numpy().tolist()
    labels = [
        [format_number(v, 2, "%") if percentage else format_number(v) for v in row]
        for row in values
    ]
    return _heatmap(
        _DEPTHS, _MAGNITUDES, values, labels, ["#EFF6FF", PRIMARY, "#172554"],
        0, 100 if percentage else max(1, np.max(values)),
        "%{y} · %{x}<br>%{text}" + ("" if percentage else " gempa"),
    )


def create_correlation_chart(data):
    if data.empty:
        return _empty()
    row = data.iloc[0]
    axes = ["Magnitudo", "Kedalaman", "Signifikansi"]
    values = [[None] * 3 for _ in axes]
    for i, j, field in [(0, 1, "magnitude_depth"), (0, 2, "magnitude_significance"),
                        (1, 2, "depth_significance")]:
        value = row[field]
        if pd.notna(value) and np.isfinite(float(value)):
            values[i][j] = values[j][i] = float(value)
            values[i][i] = values[j][j] = 1.0
    if all(values[i][i] is None for i in range(3)):
        return _empty("Korelasi memerlukan lebih banyak observasi atau variasi nilai.")
    labels = [[format_number(v, 3) for v in row] for row in values]
    return _heatmap(
        axes, axes, values, labels, [DANGER, "#F8FAFC", PRIMARY], -1, 1,
        "%{y} × %{x}<br>Korelasi · %{text}",
    )
