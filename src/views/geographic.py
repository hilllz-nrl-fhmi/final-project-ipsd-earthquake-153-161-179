"""Peta terperinci dengan kontrol kamera dan simbol gempa."""

import pandas as pd
import streamlit as st

from src.components.maps import MAP_LIMIT, render_map
from src.components.styles import EMPTY_FILTER, page_header, panel


@st.fragment
def _interactive_map(data, filtered_events) -> None:
    # Interaksi lokal menggunakan hasil query terakhir, tanpa memuat ulang data.
    with st.container(horizontal=True, vertical_alignment="bottom", gap="small"):
        indonesia = st.button("Fokus Indonesia", icon=":material/my_location:", type="primary")
        global_view = st.button("Tampilan global", icon=":material/public:")
        size = st.slider("Ukuran titik (%)", 50, 200, 100, 10, width=185)
        opacity = st.slider("Opasitas (%)", 10, 100, 70, 5, width=185)

    if indonesia or global_view:
        st.session_state.qs_focus = "indonesia" if indonesia else "global"
        # Pasang ulang kamera juga saat pengguna menekan tombol yang sama setelah pan.
        st.session_state.qs_camera = st.session_state.get("qs_camera", 0) + 1

    render_map(
        data, filtered_events, key=f"geographic-{st.session_state.get('qs_camera', 0)}",
        height=565, focus=st.session_state.get("qs_focus", "global"),
        size=size / 100, opacity=opacity / 100,
    )


def render(filters: dict) -> None:
    from src.database import queries

    page_header(
        "Geographic Map",
        "Geser atau perbesar peta dan arahkan penunjuk ke titik untuk melihat detail gempa.",
        filters,
    )
    total = queries.get_overview_metrics(filters).get("filtered_events")
    if pd.notna(total) and total == 0:
        st.info(EMPTY_FILTER)
        return
    with panel("geographic", "Sebaran gempa", "map"):
        data = queries.get_map_data(filters, limit=MAP_LIMIT)
        _interactive_map(data, total)
        st.caption(
            "Titik lebih besar menunjukkan magnitudo lebih tinggi. "
            "Fokus peta hanya mengubah tampilan. Flag tsunami USGS tidak memastikan terjadinya tsunami."
        )
