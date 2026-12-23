"""Validasi kontrak masukan dan format lokal QuakeScope."""

import sys
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.utils import formatters as fmt
from src.utils.validators import (
    validate_date_range, validate_filters, validate_pagination, validate_sort_column,
)


@pytest.mark.parametrize("value", [
    {"tsunami": True}, {"tsunami": 2}, {"regions": "California"},
    {"magnitude_min": 6, "magnitude_max": 1}, {"depth_min": 0, "depth_max": float("nan")},
    {"magnitude_categories": ["Invalid"]}, {"depth_categories": ["Small"]},
    {"start_utc": datetime.now(UTC)}, {"depth_max": 1},
])
def test_reject_invalid_filters(value):
    with pytest.raises(ValueError):
        validate_filters(value)


def test_dates_require_utc_and_nonempty_interval():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    end = start + timedelta(days=1)
    validate_date_range(start, end)
    for invalid in [start, start - timedelta(days=1), end.replace(tzinfo=None),
                    end.astimezone(timezone(timedelta(hours=7)))]:
        with pytest.raises(ValueError):
            validate_date_range(start, invalid)


@pytest.mark.parametrize("size", [10, 25, 50, 100])
def test_pagination_valid(size):
    validate_pagination(2, size)


@pytest.mark.parametrize("page,size", [(0, 25), (-1, 10), (1, 11), (1.2, 25), (True, 25)])
def test_pagination_invalid(page, size):
    with pytest.raises(ValueError):
        validate_pagination(page, size)


def test_sort_whitelist():
    assert validate_sort_column("magnitude", "asc") == ("magnitude", "ASC")
    for key, direction in [("x", "asc"), ("alert", "desc, region"), ("raw_data", "asc")]:
        with pytest.raises(ValueError):
            validate_sort_column(key, direction)


def test_formatters():
    assert fmt.format_number(12345) == "12.345"
    assert fmt.format_decimal(683.578, 3) == "683,578"
    assert fmt.format_percentage(0) == "0,00%"
    assert fmt.format_datetime_utc("2026-12-02T05:00:00+07:00") == "01/12/2026 22:00:00 UTC"
    assert fmt.format_duration(1.125) == "1,125 detik"
    assert all(fn(None) == "-" for fn in (
        fmt.format_number, fmt.format_decimal, fmt.format_percentage, fmt.format_datetime_utc,
        fmt.format_duration,
    ))
