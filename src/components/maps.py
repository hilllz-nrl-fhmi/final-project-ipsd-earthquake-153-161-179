"""Peta kejadian. Hanya data untuk layer dan tooltip yang dikirim ke browser."""

import pandas as pd
import pydeck as pdk
import streamlit as st

from src.components.metrics import format_number
from src.components.styles import MAGNITUDE_COLORS, MUTED, magnitude_label

MAP_LIMIT = 20_000
_TOOLTIP = {
    "text": (
        "ID kejadian · {event_id}\nWilayah · {region}\nLokasi · {place}\n"
        "Magnitudo · {mag} ({magnitude_category})\n"
        "Kedalaman · {depth} ({depth_category})\n"
        "Waktu · {timestamp}\nSignifikansi · {sig}\nFlag tsunami · {flag}"
    )
}


def _points(data: pd.DataFrame) -> list[dict]:
    if data.empty:
        return []
    lat = pd.to_numeric(data.latitude, errors="coerce")
    lon = pd.to_numeric(data.longitude, errors="coerce")
    valid = lat.between(-90, 90) & lon.between(-180, 180)
    rows = data.loc[valid].head(MAP_LIMIT)
    points = rows[[
        "event_id", "region", "place", "magnitude_category", "depth_category",
    ]].astype("string").fillna("-")
    points["longitude"] = lon.loc[valid].head(MAP_LIMIT).astype(float)
    points["latitude"] = lat.loc[valid].head(MAP_LIMIT).astype(float)
    time = pd.to_datetime(rows.event_time_utc, utc=True, errors="coerce")
    points["timestamp"] = time.dt.strftime("%d/%m/%Y %H:%M:%S UTC").fillna("-")
    points["mag"] = rows.magnitude.map(lambda value: format_number(value, 2))
    points["depth"] = rows.depth_km.map(lambda value: format_number(value, 3, " km"))
    points["sig"] = rows.significance.map(format_number)
    points["flag"] = rows.tsunami.map(format_number)
    points["radius"] = 1.6 + 0.28 * rows.magnitude.astype(float).clip(lower=0).fillna(0) ** 2
    colors = {name: list(bytes.fromhex(code[1:])) for name, code in MAGNITUDE_COLORS.items()}
    neutral = list(bytes.fromhex(MUTED[1:]))
    points["color"] = [colors.get(name, neutral) for name in points.magnitude_category]
    # Titik gempa besar tetap terlihat di area padat.
    return points.sort_values("radius").to_dict(orient="records")


def create_earthquake_map(data, **options) -> pdk.Deck:
    indonesia = options.get("focus") == "indonesia"
    view = pdk.ViewState(
        longitude=118 if indonesia else 0,
        latitude=-2 if indonesia else 14,
        zoom=3.15 if indonesia else options.get("zoom", 0.55),
        min_zoom=-1, max_zoom=16,
    )
    layer = pdk.Layer(
        "ScatterplotLayer", id="earthquakes", data=_points(data),
        get_position=["longitude", "latitude"], get_fill_color="color",
        get_radius="radius", radius_units='"pixels"',
        radius_scale=options.get("size", 1.0), radius_min_pixels=1, radius_max_pixels=42,
        opacity=options.get("opacity", 0.72),
        pickable=True, auto_highlight=True, highlight_color=[15, 23, 42, 210],
    )
    return pdk.Deck(
        layers=[layer], initial_view_state=view, map_provider="carto",
        map_style=pdk.map_styles.LIGHT, tooltip=_TOOLTIP,
        views=[pdk.View(
            type="MapView", id=options.get("view_id", "map"), controller=True, repeat=False,
        )],
    )


def render_map(data, filtered_events, *, key: str, height: int, **options) -> None:
    # Streamlit membandingkan konfigurasi view untuk menerapkan ulang kamera.
    deck = create_earthquake_map(data, view_id=key, **options)
    shown = len(deck.layers[0].data)
    total = format_number(filtered_events)
    if not shown:
        st.info(f"Tidak ada titik yang dapat dipetakan. Jumlah kejadian terfilter · {total}.")
        return
    st.pydeck_chart(
        deck, height=height, width="stretch", key=key,
        alt="Sebaran pusat gempa. Warna menunjukkan kategori dan ukuran menunjukkan magnitudo.",
    )
    items = "".join(magnitude_label(label) for label in MAGNITUDE_COLORS)
    st.html(f'<div class="qs-legend"><strong>Magnitudo</strong>{items}</div>')
    caption = f"Menampilkan {format_number(shown)} dari {total} kejadian terfilter."
    if pd.notna(filtered_events) and shown < filtered_events:
        caption += f" Peta dibatasi hingga {format_number(MAP_LIMIT)} titik dengan koordinat valid."
    st.caption(caption)
