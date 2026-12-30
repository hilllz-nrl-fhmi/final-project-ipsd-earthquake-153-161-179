"""Perhitungan periode perbandingan tanpa efek samping pada filter halaman."""

from datetime import UTC, date, datetime, timedelta
from math import isfinite

import pandas as pd


def utc_window(start: date, end: date) -> tuple[datetime, datetime]:
    if not isinstance(start, date) or not isinstance(end, date) or start > end:
        raise ValueError("Rentang tanggal tidak valid.")
    return datetime.combine(start, datetime.min.time(), UTC), datetime.combine(
        end + timedelta(days=1), datetime.min.time(), UTC
    )


def period_days(start: date, end: date) -> int:
    if start > end:
        raise ValueError("Rentang tanggal tidak valid.")
    return (end - start).days + 1


def safe_number(value):
    try:
        number = float(value)
        return number if isfinite(number) else None
    except (TypeError, ValueError):
        return None


def compare_values(value_a, value_b) -> tuple[float | None, float | None]:
    a, b = safe_number(value_a), safe_number(value_b)
    if a is None or b is None:
        return None, None
    difference = b - a
    return difference, (difference / a * 100 if a else None)


def with_period(filters: dict, start: date, end: date) -> dict:
    start_utc, end_utc = utc_window(start, end)
    result = dict(filters)
    result.update(start_utc=start_utc, end_utc=end_utc)
    return result


def daily_sequence_from(start: date, frame: pd.DataFrame, days: int) -> pd.DataFrame:
    result = pd.DataFrame({"hari": range(1, days + 1), "total_events": [0] * days})
    if frame is None or frame.empty or "event_date" not in frame or "total_events" not in frame:
        return result
    dates = pd.to_datetime(frame.event_date, errors="coerce", utc=True).dt.date
    for day, count in zip(dates, frame.total_events):
        if pd.isna(day):
            continue
        index = (day - start).days
        if 0 <= index < days:
            result.loc[index, "total_events"] = safe_number(count) or 0
    return result


def metrics(overview: dict, days: int) -> dict:
    total = safe_number(overview.get("filtered_events"))
    return {
        "total_events": total,
        "avg_events_per_day": total / days if total is not None and days else None,
        "avg_magnitude": safe_number(overview.get("avg_magnitude")),
        "max_magnitude": safe_number(overview.get("max_magnitude")),
        "avg_depth_km": safe_number(overview.get("avg_depth_km")),
        "tsunami_count": safe_number(overview.get("tsunami_count")),
        "total_regions": safe_number(overview.get("total_regions")),
    }


def comparison_table(a: dict, b: dict) -> pd.DataFrame:
    labels = {
        "total_events": "Total kejadian gempa", "avg_events_per_day": "Rata-rata kejadian per hari kalender",
        "avg_magnitude": "Rata-rata magnitudo", "max_magnitude": "Magnitudo maksimum",
        "avg_depth_km": "Rata-rata kedalaman (km)", "tsunami_count": "Event dengan tsunami flag",
        "total_regions": "Jumlah wilayah",
    }
    rows = []
    for key, label in labels.items():
        difference, percentage = compare_values(a.get(key), b.get(key))
        rows.append({"Metrik": label, "Periode A": a.get(key), "Periode B": b.get(key),
                     "Selisih": difference, "Perubahan (%)": percentage})
    return pd.DataFrame(rows)


def periods_overlap(start_a: date, end_a: date, start_b: date, end_b: date) -> bool:
    return start_a <= end_b and start_b <= end_a
