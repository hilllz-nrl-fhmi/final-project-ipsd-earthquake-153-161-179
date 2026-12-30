"""Titik masuk dan navigasi QuakeScope."""

from importlib import import_module

import streamlit as st

from src.components.sidebar import render_menu, render_sidebar_footer, render_sidebar_header
from src.components.styles import apply_styles

_PAGES = (
    ("overview", "Overview", "dashboard"),
    ("analytics", "Earthquake Analytics", "query_stats"),
    ("geographic", "Geographic Map", "map"),
    ("explorer", "Data Explorer", "table_view"),
    ("monitoring", "Pipeline Monitoring", "monitor_heart"),
    ("comparison", "Earthquake Comparison", "compare_arrows"),
)


def _global_filters() -> dict:
    from src.components.filters import render_filters

    # Widget dibuat di entry point agar identitasnya tidak berubah antarhalaman.
    previous = set(st.session_state)
    filters = render_filters()
    keys = set(st.session_state) - previous
    st.session_state.setdefault("_qs_filter_keys", set()).update(keys)
    if not isinstance(filters, dict):
        raise ValueError("Filter belum lengkap.")
    return filters


def _keep_filter_state() -> None:
    # Streamlit membersihkan state widget yang tidak dirender di halaman ini.
    for key in st.session_state.get("_qs_filter_keys", set()):
        if key in st.session_state:
            st.session_state[key] = st.session_state[key]


def _page(name: str, title: str, icon: str, filters: dict):
    def show():
        view = import_module(f"src.views.{name}")
        view.render(filters)

    return st.Page(
        show, title=title, icon=f":material/{icon}:", url_path=name, default=name == "overview"
    )


def main() -> None:
    st.set_page_config(
        page_title="QuakeScope", layout="wide", initial_sidebar_state="expanded"
    )
    apply_styles()
    filters = {}
    pages = [_page(*spec, filters) for spec in _PAGES]
    selected = st.navigation(pages, position="hidden")
    with st.sidebar:
        render_sidebar_header()
        render_menu(pages, selected)
        st.divider()

    try:
        if selected.url_path == "monitoring":
            _keep_filter_state()
            st.sidebar.caption("Filter eksekusi pipeline dikelola di halaman ini.")
        else:
            with st.sidebar:
                st.html('<div class="qs-label">Filter global</div>')
                filters.update(_global_filters())
    except ImportError:
        st.title(selected.title)
        st.warning(
            "Filter global belum tersedia. Pastikan modul src.components.filters, "
            "src.database.queries, dan dependensinya sudah terpasang."
        )
        return
    except Exception:
        st.title(selected.title)
        st.error(
            "Filter gagal dimuat. Periksa koneksi database dan konfigurasi aplikasi, "
            "lalu muat ulang halaman."
        )
        return
    finally:
        with st.sidebar:
            render_sidebar_footer()

    try:
        selected.run()
    except ImportError:
        st.title(selected.title)
        st.warning(
            f"Halaman {selected.title} belum dapat dimuat. Periksa ketersediaan "
            f"src.views.{selected.url_path or 'overview'}, src.database.queries, dan dependensinya."
        )
    except Exception:
        # Detail pesan dari driver bisa memuat kredensial atau alamat database.
        st.error(
            f"Data {selected.title} gagal dimuat. Coba muat ulang halaman. "
            "Jika masalah berlanjut, periksa koneksi database dan hasil query."
        )


if __name__ == "__main__":
    main()
