"""Formulir global. Hanya pilihan yang berhasil diterapkan dipakai oleh query."""

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR

import pandas as pd
import streamlit as st

from src.database import queries
from src.database.connection import DatabaseError
from src.utils.constants import LIST_FILTERS, NULL_ALERT
from src.utils.formatters import format_decimal
from src.utils.validators import validate_filters

_ACTIVE = "qs_applied_filters"
_PREFIX = "qs_input_"


def utc_window(start_date: date, end_date: date, all_day=True,
               start_time=time.min, end_time=time.min) -> tuple[datetime, datetime]:
    if start_date is None or end_date is None:
        raise ValueError("Pilih tanggal awal dan akhir.")
    if all_day:
        start_time = end_time = time.min
        end_date += timedelta(days=1)
    if start_time is None or end_time is None:
        raise ValueError("Lengkapi waktu awal dan akhir UTC.")
    return (datetime.combine(start_date, start_time, UTC),
            datetime.combine(end_date, end_time, UTC))


def default_filters(options: dict) -> dict:
    start, end = utc_window(options["min_date"], options["max_date"])
    return {
        "start_utc": start, "end_utc": end,
        "magnitude_min": float(options["min_magnitude"]),
        "magnitude_max": float(options["max_magnitude"]),
        "depth_min": float(options["min_depth"]), "depth_max": float(options["max_depth"]),
        "tsunami": None, **{key: [] for key in LIST_FILTERS},
    }


def _reset():
    for key in list(st.session_state):
        if key.startswith(_PREFIX) or key == _ACTIVE:
            del st.session_state[key]


def _range(name, label, options):
    low, high = float(options["min_" + name]), float(options["max_" + name])
    if low == high:
        st.caption(f"{label} · {format_decimal(low, 3)}")
        return low, high
    # Bulatkan batas ke luar. Kembalikan nilai database asli pada ujung slider.
    step = Decimal("0.001")
    left = float(Decimal(str(low)).quantize(step, rounding=ROUND_FLOOR))
    right = float(Decimal(str(high)).quantize(step, rounding=ROUND_CEILING))
    lower, upper = st.slider(
        label, left, right, (left, right), step=float(step), format="%.3f", key=_PREFIX + name,
    )
    return max(low, lower), min(high, upper)


def render_filters() -> dict:
    try:
        options = queries.get_filter_options()
    except DatabaseError as exc:
        st.sidebar.error(str(exc))
        raise
    if pd.isna(options["min_date"]):
        st.sidebar.info("Belum ada kejadian di database.")
        st.stop()

    initial = default_filters(options)
    st.session_state.setdefault(_ACTIVE, initial)
    first, last = options["min_date"], options["max_date"]
    with st.sidebar.form("qs_global_filters", border=False):
        start_date = st.date_input(
            "Tanggal awal UTC", first, min_value=first, max_value=last,
            format="DD/MM/YYYY", key=_PREFIX + "start_date",
        )
        end_date = st.date_input(
            "Tanggal akhir UTC", last, min_value=first, max_value=last,
            format="DD/MM/YYYY", key=_PREFIX + "end_date",
        )
        all_day = st.checkbox("Seluruh hari", value=True, key=_PREFIX + "all_day")
        st.caption(
            "Seluruh hari mencakup tanggal akhir sampai sebelum pukul 00.00 esoknya. "
            "Hapus centang untuk memakai jam di bawah. Waktu akhir tidak disertakan."
        )
        with st.grid(2, min_column_width=100):
            start_time = st.time_input("Awal UTC", time.min, step=60, key=_PREFIX + "start_time")
            end_time = st.time_input("Akhir UTC", time(23, 59), step=60, key=_PREFIX + "end_time")
        regions = st.multiselect(
            "Wilayah", options["regions"], placeholder="Semua wilayah", key=_PREFIX + "regions",
        )
        mag = _range("magnitude", "Magnitudo", options)
        depth = _range("depth", "Kedalaman (km)", options)
        magnitudes = st.multiselect(
            "Kategori magnitudo", options["magnitude_categories"],
            placeholder="Semua magnitudo", key=_PREFIX + "magnitudes",
        )
        depths = st.multiselect(
            "Kategori kedalaman", options["depth_categories"],
            placeholder="Semua kedalaman", key=_PREFIX + "depths",
        )
        flag = st.selectbox(
            "Flag tsunami", [None, 1, 0], key=_PREFIX + "flag",
            format_func={None: "Semua status", 1: "Aktif (1)", 0: "Tidak aktif (0)"}.__getitem__,
            help="Flag aktif tidak memastikan terjadinya tsunami.",
        )
        alerts = st.multiselect(
            "Tingkat peringatan", options["alert_levels"],
            format_func=lambda item: "Tidak tersedia" if item == NULL_ALERT else item,
            placeholder="Semua peringatan", key=_PREFIX + "alerts",
        )
        types = st.multiselect(
            "Jenis kejadian", options["event_types"], placeholder="Semua jenis", key=_PREFIX + "types",
        )
        apply = st.form_submit_button("Terapkan filter", type="primary", width="stretch")
        st.form_submit_button("Atur ulang filter", on_click=_reset, width="stretch")
    if apply:
        try:
            start, end = utc_window(start_date, end_date, all_day, start_time, end_time)
            candidate = {
                "start_utc": start, "end_utc": end, "regions": regions,
                "magnitude_min": mag[0], "magnitude_max": mag[1],
                "depth_min": depth[0], "depth_max": depth[1],
                "magnitude_categories": magnitudes, "depth_categories": depths,
                "tsunami": flag, "alert_levels": alerts, "event_types": types,
            }
            validate_filters(candidate)
        except ValueError as exc:
            st.sidebar.error(f"{exc} Filter sebelumnya tetap aktif.")
        else:
            st.session_state[_ACTIVE] = candidate
    return st.session_state[_ACTIVE]
