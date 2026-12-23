"""Validasi ulang input widget sebelum membangun parameter SQL."""

from datetime import datetime, timedelta
from math import isfinite
from numbers import Real

from src.utils.constants import (
    DEPTH_CATEGORIES, LIST_FILTERS, MAGNITUDE_CATEGORIES, PAGE_SIZES, SORT_COLUMNS,
)


def validate_date_range(start_utc, end_utc) -> None:
    for stamp in (start_utc, end_utc):
        if not isinstance(stamp, datetime) or stamp.utcoffset() != timedelta(0):
            raise ValueError("Waktu awal dan akhir harus menggunakan zona waktu UTC.")
    if start_utc >= end_utc:
        raise ValueError("Waktu akhir harus lebih lambat dari waktu awal.")


def validate_filters(filters: dict) -> None:
    if not isinstance(filters, dict):
        raise ValueError("Format filter tidak valid.")
    if "start_utc" in filters or "end_utc" in filters:
        validate_date_range(filters.get("start_utc"), filters.get("end_utc"))
    for name, label in (("magnitude", "magnitudo"), ("depth", "kedalaman")):
        low, high = name + "_min", name + "_max"
        if low not in filters and high not in filters:
            continue
        bounds = (filters.get(low), filters.get(high))
        if any(isinstance(x, bool) or not isinstance(x, Real) or not isfinite(x) for x in bounds):
            raise ValueError(f"Batas {label} harus berupa angka yang valid.")
        if filters[low] > filters[high]:
            raise ValueError(f"Rentang {label} terbalik.")
    flag = filters.get("tsunami")
    if flag is not None and (type(flag) is not int or flag not in (0, 1)):
        raise ValueError("Flag tsunami harus 0, 1, atau semua status.")
    for key in LIST_FILTERS:
        values = filters.get(key, [])
        if not isinstance(values, list) or any(not isinstance(x, str) for x in values):
            raise ValueError("Pilihan filter harus berupa daftar teks.")
    if not set(filters.get("magnitude_categories", [])).issubset(MAGNITUDE_CATEGORIES):
        raise ValueError("Kategori magnitudo tidak dikenal.")
    if not set(filters.get("depth_categories", [])).issubset(DEPTH_CATEGORIES):
        raise ValueError("Kategori kedalaman tidak dikenal.")


def validate_pagination(page: int, page_size: int) -> None:
    if type(page) is not int or page < 1:
        raise ValueError("Nomor halaman dimulai dari 1.")
    if type(page_size) is not int or page_size not in PAGE_SIZES:
        raise ValueError("Ukuran halaman harus 10, 25, 50, atau 100.")


def validate_sort_column(sort_by: str, sort_direction: str = "desc") -> tuple[str, str]:
    if sort_by not in SORT_COLUMNS or not isinstance(sort_direction, str):
        raise ValueError("Kolom pengurutan tidak valid.")
    if sort_direction.lower() not in ("asc", "desc"):
        raise ValueError("Arah pengurutan tidak valid.")
    return sort_by, sort_direction.upper()
