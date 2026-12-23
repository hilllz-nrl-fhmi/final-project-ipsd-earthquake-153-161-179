"""Token visual dan tata letak bersama untuk Streamlit, Plotly, dan PyDeck."""

from datetime import UTC, time, timedelta
from html import escape

import streamlit as st

PRIMARY = "#2563EB"
SECONDARY = "#0D9488"
BACKGROUND = "#F5F7FA"
SURFACE = "#FFFFFF"
SIDEBAR = "#0F172A"
SIDEBAR_ACTIVE = "#1E40AF"
TEXT = "#0F172A"
MUTED = "#64748B"
BORDER = "#E2E8F0"
SUCCESS = "#10B981"
WARNING = "#F59E0B"
DANGER = "#DC2626"
FONT = 'Inter, system-ui, "Segoe UI", sans-serif'

MAGNITUDE_COLORS = {
    "Minor": SUCCESS,
    "Light": WARNING,
    "Moderate": "#F97316",
    "Strong": DANGER,
}
DEPTH_COLORS = {"Shallow": PRIMARY, "Intermediate": WARNING, "Deep": "#7C3AED"}
MONTHS = "Jan Feb Mar Apr Mei Jun Jul Agu Sep Okt Nov Des".split()
EMPTY_FILTER = "Tidak ada gempa yang sesuai. Perluas periode atau ubah filter di sidebar."


def apply_styles() -> None:
    # Gunakan kelas dari key milik aplikasi dan elemen HTML semantik.
    st.html(f"""
    <style>
    .qs-brand, .qs-header, .qs-source, .qs-label, .qs-legend {{
        font-family: {FONT};
    }}
    .qs-brand {{
        display: flex; align-items: center; gap: 12px; padding: 0 0 1.25rem;
        border-bottom: 1px solid #334155; color: {SURFACE};
    }}
    .qs-brand strong {{ font-size: 1.4rem; letter-spacing: -.04em; }}
    .qs-brand small, .qs-source {{ display: block; color: #CBD5E1; font-size: .8rem; }}
    .qs-source {{ line-height: 1.9; border-top: 1px solid #334155; padding-top: 1rem; }}
    .qs-label {{
        color: #94A3B8; font-weight: 650; font-size: .72rem;
        letter-spacing: .12em; text-transform: uppercase; margin-top: .6rem;
    }}
    .st-key-qs-menu a {{ padding: .65rem .75rem; border-radius: 12px; }}
    .st-key-qs-selected a, .st-key-qs-selected a:hover {{
        background: {SIDEBAR_ACTIVE}; color: {SURFACE};
    }}
    .qs-header {{
        display: flex; align-items: center; justify-content: space-between;
        gap: .75rem 1.25rem; flex-wrap: wrap; margin: 0 0 .35rem;
    }}
    .qs-header h1 {{
        padding: 0; font-size: clamp(1.65rem, 3vw, 2rem); line-height: 1.2;
        letter-spacing: -.035em; font-weight: 700; color: {TEXT};
    }}
    .qs-summary {{ margin-top: .35rem; font-size: .93rem; color: #475569; }}
    .qs-meta {{ color: {MUTED}; font-size: .8rem; text-align: right; }}
    .qs-period {{
        font-variant-numeric: tabular-nums; font-size: .86rem;
        font-weight: 600; color: {TEXT}; margin-bottom: .25rem;
    }}
    .qs-dot {{
        display: inline-block; width: .55rem; height: .55rem; border-radius: 50%;
        background: {SECONDARY}; margin-right: .4rem;
    }}
    [class*="st-key-qs-panel-"], .st-key-qs-kpis .stMetric {{
        background-color: {SURFACE}; border-radius: 14px;
        box-shadow: 0 2px 5px rgb(15 23 42 / 4%);
    }}
    .st-key-qs-kpis .stMetric {{
        border: 1px solid {BORDER}; padding: .85rem 1rem;
        font-variant-numeric: tabular-nums; height: 100%;
    }}
    .st-key-qs-kpis .stMetric label {{ color: #475569; }}
    .qs-legend {{
        display: flex; align-items: center; gap: .4rem 1.1rem; flex-wrap: wrap;
        color: #475569; font-size: .82rem;
    }}
    .qs-legend span {{ white-space: nowrap; }}
    .qs-breakdown {{
        display: grid; grid-template-columns: 1fr auto auto; gap: .45rem .8rem;
        align-items: center; font-size: .84rem; font-variant-numeric: tabular-nums;
        color: #475569; font-family: {FONT};
    }}
    .qs-breakdown strong {{ color: {TEXT}; text-align: right; }}
    .qs-breakdown span:nth-child(3n) {{ text-align: right; }}
    .st-key-qs-kpis [data-testid="stMetricIcon"] {{ color: {PRIMARY}; }}
    .st-key-qs-kpis [data-testid="stMetricValue"] {{
        font-size: clamp(1.25rem, 2vw, 1.65rem); letter-spacing: -.025em;
    }}
    @media (max-width: 760px) {{
        .qs-meta {{ text-align: left; }}
        .st-key-qs-kpis .stMetric {{ padding: .65rem; }}
    }}
    </style>
    """)


def magnitude_label(category: str) -> str:
    color = MAGNITUDE_COLORS[category]
    return f'<span><i class="qs-dot" style="background:{color}"></i>{escape(category)}</span>'


def format_period(filters: dict) -> str:
    """Tampilkan hari terakhir yang dicakup, dengan batas akhir eksklusif."""
    start, end = filters.get("start_utc"), filters.get("end_utc")
    if start is None or end is None:
        return "Periode belum tersedia"
    start, end = start.astimezone(UTC), end.astimezone(UTC)

    def date_text(value):
        return f"{value.day} {MONTHS[value.month - 1]} {value.year}"

    if start.time() == end.time() == time.min:
        first = date_text(start)
        last = date_text(end - timedelta(days=1))
        return (first if first == last else f"{first} – {last}") + " UTC"
    return (
        f"{date_text(start)} {start.time().isoformat()} hingga sebelum "
        f"{date_text(end)} {end.time().isoformat()} UTC"
    )


def page_header(title: str, description: str, filters: dict) -> None:
    st.html(f"""
    <div class="qs-header">
        <div><h1>{escape(title)}</h1><div class="qs-summary">{escape(description)}</div></div>
        <div class="qs-meta">
            <div class="qs-period">{escape(format_period(filters))}</div>
            <span class="qs-dot"></span>USGS · Snapshot hasil ETL
        </div>
    </div>
    """)


def panel(key: str, title: str, icon: str, help_text: str | None = None):
    return st.card(
        title, icon=f":material/{icon}:", key=f"qs-panel-{key}", border=True, help=help_text
    )
