"""Format Indonesia tanpa mengubah locale proses Streamlit."""

from math import isfinite

import pandas as pd


def format_decimal(value, decimals=2) -> str:
    if pd.isna(value) or not isfinite(value):
        return "-"
    return f"{value:,.{decimals}f}".translate(str.maketrans(",.", ".,"))


def format_number(value) -> str:
    return format_decimal(value, 0)


def format_percentage(value, decimals=2) -> str:
    """Nilai masukan sudah berskala 0 sampai 100."""
    text = format_decimal(value, decimals)
    return text + "%" if text != "-" else text


def format_datetime_utc(value) -> str:
    stamp = pd.to_datetime(value, utc=True, errors="coerce")
    return "-" if pd.isna(stamp) else stamp.strftime("%d/%m/%Y %H:%M:%S UTC")


def format_duration(seconds) -> str:
    text = format_decimal(seconds, 3)
    return text + " detik" if text != "-" else text
