"""Grafik untuk membandingkan agregat dua periode UTC."""

import pandas as pd
import plotly.graph_objects as go

from src.components.metrics import format_number
from src.components.styles import DEPTH_COLORS, MAGNITUDE_COLORS, PRIMARY, SECONDARY

COLOR_A, COLOR_B = PRIMARY, SECONDARY


def _grouped(a, b, column, labels, title):
    fig = go.Figure()
    for name, frame, color in (("Periode A", a, COLOR_A), ("Periode B", b, COLOR_B)):
        values = frame.set_index(column).total_events if frame is not None and not frame.empty and column in frame else pd.Series(dtype=float)
        values = values.reindex(labels, fill_value=0)
        fig.add_bar(name=name, x=list(labels), y=values.tolist(), marker_color=color,
                    hovertemplate="%{x}<br>%{y:,.0f} kejadian<extra>%{fullData.name}</extra>")
    fig.update_layout(title=title, barmode="group", template="plotly_white", separators=",.",
                      legend_title_text="", height=330, margin=dict(l=12, r=12, t=48, b=12),
                      xaxis_title="Kategori", yaxis_title="Jumlah gempa")
    return fig


def category_chart(a, b, kind):
    labels = list(MAGNITUDE_COLORS if kind == "magnitude" else DEPTH_COLORS)
    colors = MAGNITUDE_COLORS if kind == "magnitude" else DEPTH_COLORS
    fig = _grouped(a, b, "magnitude_category" if kind == "magnitude" else "depth_category",
                   labels, "Kategori magnitudo" if kind == "magnitude" else "Kategori kedalaman")
    for trace in fig.data:
        trace.marker.color = COLOR_A if trace.name == "Periode A" else COLOR_B
    return fig


def daily_chart(a, b):
    fig = go.Figure()
    for name, frame, color in (("Periode A", a, COLOR_A), ("Periode B", b, COLOR_B)):
        if frame is None or frame.empty:
            continue
        fig.add_scatter(x=frame.hari, y=frame.total_events, name=name, mode="lines+markers",
                        line=dict(color=color, width=2), marker=dict(color=color),
                        hovertemplate="Hari ke-%{x}<br>%{y:,.0f} kejadian<extra>%{fullData.name}</extra>")
    fig.update_layout(title="Aktivitas gempa harian", template="plotly_white", separators=",.",
                      legend_title_text="", height=330, margin=dict(l=12, r=12, t=48, b=12),
                      xaxis_title="Hari dalam periode", yaxis_title="Jumlah gempa")
    return fig


def region_chart(a, b):
    frames = [x for x in (a, b) if x is not None and not x.empty and "region" in x]
    labels = sorted(set().union(*(set(x.region.dropna()) for x in frames)))
    # Top-N saja yang tersedia; kategori yang tidak ada dibiarkan kosong, bukan diasumsikan nol.
    fig = go.Figure()
    for name, frame, color in (("Periode A", a, COLOR_A), ("Periode B", b, COLOR_B)):
        if frame is None or frame.empty:
            continue
        rows = frame.set_index("region").reindex(labels)
        fig.add_bar(name=name, x=rows.index.tolist(), y=rows.total_events.tolist(), marker_color=color,
                    customdata=["Teramati" if pd.notna(v) else "Tidak ada dalam top-N" for v in rows.total_events],
                    hovertemplate="%{x}<br>%{y:,.0f} kejadian<br>%{customdata}<extra>%{fullData.name}</extra>")
    fig.update_layout(title="Wilayah dengan gempa terbanyak", barmode="group", template="plotly_white",
                      separators=",.", legend_title_text="", height=360,
                      xaxis_title="Wilayah (top-N hasil query)", yaxis_title="Jumlah gempa")
    return fig


def hourly_chart(a, b):
    fig = go.Figure()
    for name, frame, color in (("Periode A", a, COLOR_A), ("Periode B", b, COLOR_B)):
        values = (frame.set_index("event_hour").total_events.reindex(range(24), fill_value=0)
                  if frame is not None and not frame.empty and "event_hour" in frame
                  else pd.Series(0, index=range(24)))
        fig.add_bar(name=name, x=list(range(24)), y=values.tolist(), marker_color=color,
                    hovertemplate="%{x:02d}.00 UTC<br>%{y:,.0f} kejadian<extra>%{fullData.name}</extra>")
    fig.update_layout(title="Distribusi kejadian per jam UTC", barmode="group", template="plotly_white",
                      separators=",.", legend_title_text="", height=330,
                      xaxis_title="Jam (UTC)", yaxis_title="Jumlah gempa")
    return fig


def show(fig, key, description):
    import streamlit as st
    st.plotly_chart(fig, width="stretch", theme=None, key=key, alt=description,
                    config={"responsive": True, "displaylogo": False})
