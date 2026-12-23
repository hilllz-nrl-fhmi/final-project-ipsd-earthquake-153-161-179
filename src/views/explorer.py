"""Pencarian, pengurutan, dan paginasi di PostgreSQL."""

from functools import partial
from math import ceil

import pandas as pd
import streamlit as st

from src.components.styles import page_header, panel
from src.database import queries
from src.utils.constants import DEFAULT_PAGE_SIZE, PAGE_SIZES, SORT_COLUMNS
from src.utils.formatters import format_datetime_utc, format_decimal, format_number

_LABELS = {
    "event_id": "ID kejadian", "event_time_utc": "Waktu UTC", "region": "Wilayah",
    "place": "Lokasi", "magnitude": "Magnitudo", "magnitude_category": "Kategori magnitudo",
    "depth_km": "Kedalaman (km)", "depth_category": "Kategori kedalaman",
    "latitude": "Lintang", "longitude": "Bujur", "tsunami": "Flag tsunami",
    "alert": "Peringatan", "significance": "Signifikansi", "event_type": "Jenis",
    "event_url": "USGS",
}


def _table(rows: pd.DataFrame) -> None:
    table = rows.copy()
    links = table.event_url.astype("string")
    table["event_url"] = links.where(links.str.fullmatch(
        r"https://(?:[\w-]+\.)*usgs\.gov/[^\s]+", case=False, na=False,
    ))
    table["event_time_utc"] = table.event_time_utc.map(format_datetime_utc)
    table["alert"] = table.alert.fillna("Tidak tersedia")
    for field, precision in (("magnitude", 2), ("depth_km", 3), ("latitude", 5), ("longitude", 5)):
        table[field] = table[field].map(lambda x: format_decimal(x, precision))
    table["significance"] = table.significance.map(format_number)
    st.dataframe(
        table, hide_index=True, placeholder="-", width="stretch", height="auto",
        column_config={
            **_LABELS, "event_id": st.column_config.TextColumn("ID kejadian", pinned=True),
            "event_url": st.column_config.LinkColumn("USGS", display_text="Detail"),
        },
        alt="Kejadian pada halaman terpilih, beserta waktu UTC, lokasi, magnitudo dan tautan USGS.",
    )


def render(filters: dict) -> None:
    page_header("Data Explorer", "Telusuri kejadian individual dan unduh hasil pencarian.", filters)
    with panel("explorer", "Pencarian kejadian", "search"):
        search = st.text_input(
            "ID kejadian, lokasi, atau wilayah", placeholder="Ketik untuk mencari, lalu tekan Enter",
            key="qs_search", max_chars=256,
        ).strip()
        with st.grid(3, min_column_width=180):
            column = st.selectbox(
                "Urutkan berdasarkan", SORT_COLUMNS, index=SORT_COLUMNS.index("event_time_utc"),
                format_func=_LABELS.__getitem__, key="qs_sort",
            )
            direction = st.selectbox(
                "Urutan", ["desc", "asc"], key="qs_direction",
                format_func={"desc": "Menurun", "asc": "Menaik"}.__getitem__,
            )
            size = st.selectbox(
                "Baris per halaman", PAGE_SIZES, index=PAGE_SIZES.index(DEFAULT_PAGE_SIZE),
                key="qs_page_size",
            )
        total = queries.get_earthquake_count(filters, search)
        selection = (filters, search, column, direction, size, total)
        if st.session_state.get("qs_explorer_selection") != selection:
            st.session_state.qs_explorer_selection = selection
            # Lepas pilihan lama agar pagination memakai nilai awalnya sendiri.
            st.session_state.pop("qs_explorer_page", None)
        if not total:
            st.info("0 kejadian ditemukan. Ubah kata pencarian atau perluas filter global.")
            return
        with st.container(horizontal=True, vertical_alignment="center"):
            st.metric("Hasil pencarian", format_number(total), width="stretch")
            st.download_button(
                "Unduh semua hasil (CSV)", data=partial(queries.export_earthquakes_csv, filters, search),
                file_name="quakescope.csv", mime="text/csv", icon=":material/download:",
                on_click="ignore", key="qs_csv",
            )
        page = st.pagination(ceil(total / size), key="qs_explorer_page", max_visible_pages=5)
        rows = queries.get_earthquake_data(filters, page, size, search, column, direction)
        offset = (page - 1) * size
        st.caption(
            f"Baris {format_number(offset + 1)}–{format_number(offset + len(rows))} "
            f"dari {format_number(total)} · Seluruh waktu dalam UTC."
        )
        _table(rows)
