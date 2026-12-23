"""Identitas aplikasi dan navigasi dalam sidebar."""

import streamlit as st

from src.components.styles import PRIMARY


def render_sidebar_header() -> None:
    st.html(f"""
    <div class="qs-brand">
        <svg width="44" height="44" viewBox="0 0 44 44" aria-hidden="true">
            <rect width="44" height="44" rx="13" fill="{PRIMARY}"/>
            <circle cx="22" cy="22" r="14" fill="none" stroke="#93C5FD" stroke-width="1.5"/>
            <path d="M4 23h9l4-7 5 15 5-20 3 12h10" fill="none"
                stroke="white" stroke-width="2.4" stroke-linejoin="round"/>
        </svg>
        <div><strong>QuakeScope</strong><small>Global Earthquake Analytics</small></div>
    </div>
    """)


def render_menu(pages, selected) -> None:
    st.html('<div class="qs-label">Navigasi</div>')
    with st.container(key="qs-menu", gap="xxsmall"):
        for page in pages:
            if page.url_path == selected.url_path:
                with st.container(key="qs-selected"):
                    st.page_link(page, width="stretch")
            else:
                st.page_link(page, width="stretch")


def render_sidebar_footer() -> None:
    st.html("""
    <div class="qs-source">
        <strong>USGS Earthquake Catalog</strong><br>
        Snapshot hasil ETL · Waktu UTC<br>
        <strong>by:</strong><br>
        Imam Ahmad Fauzi (153)<br>
        Irfan Yudhistira (161)<br>
        Hilal Nurul Fahmi (179)
    </div>
    """)
