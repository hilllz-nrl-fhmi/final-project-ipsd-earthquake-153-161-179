"""Engine bersama, transaksi singkat khusus baca, tanpa kredensial pada pesan error."""

import pandas as pd
import streamlit as st
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url


class DatabaseError(RuntimeError):
    """Pesan aman untuk ditampilkan ke pengguna."""


@st.cache_resource(show_spinner=False)
def get_engine() -> Engine:
    try:
        url = make_url(st.secrets["NEON_DATABASE_URL"])
        if url.get_backend_name() not in ("postgres", "postgresql"):
            raise ValueError
        return create_engine(
            url.set(drivername="postgresql+psycopg2"),
            pool_pre_ping=True, pool_size=3, max_overflow=2, pool_recycle=300,
            connect_args={"connect_timeout": 15}, echo=False, hide_parameters=True,
        )
    except Exception:
        raise DatabaseError(
            "Konfigurasi Neon belum tersedia atau tidak valid. "
            "Atur NEON_DATABASE_URL di Streamlit Secrets lalu mulai ulang aplikasi."
        ) from None


def run_query(query: str, params: dict | None = None) -> pd.DataFrame:
    """Jalankan satu SELECT internal. Nilai pengguna hanya dikirim melalui params."""
    sql = query.strip().removesuffix(";")
    if not sql or sql.split(maxsplit=1)[0].upper() not in ("SELECT", "WITH") or ";" in sql:
        raise ValueError("Hanya satu kueri baca yang diizinkan.")
    engine = get_engine()
    try:
        with engine.connect() as connection, connection.begin():
            connection.execute(text("SET TRANSACTION READ ONLY"))
            connection.execute(text("SET LOCAL TIME ZONE 'UTC'"))
            return pd.read_sql_query(text(sql), connection, params=params or {})
    except Exception:
        raise DatabaseError(
            "Data Neon gagal dibaca. Periksa koneksi, hak baca, dan skema database."
        ) from None


def check_connection() -> bool:
    try:
        return bool(run_query("SELECT 1 AS ok").iloc[0]["ok"] == 1)
    except DatabaseError:
        return False
