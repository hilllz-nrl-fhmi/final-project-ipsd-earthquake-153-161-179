from datetime import date, UTC, datetime

import pandas as pd
import pytest

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.utils.comparison import (
    compare_values, comparison_table, daily_sequence_from, metrics, periods_overlap,
    period_days, utc_window, with_period,
)


def test_difference_increase_decrease_and_zero_denominator():
    assert compare_values(10, 15) == (5, 50)
    assert compare_values(10, 5) == (-5, -50)
    assert compare_values(0, 5) == (5, None)


@pytest.mark.parametrize("value", [None, float("nan")])
def test_missing_values(value):
    assert compare_values(value, 2) == (None, None)


def test_single_day_and_calendar_average():
    assert period_days(date(2024, 2, 29), date(2024, 2, 29)) == 1
    assert metrics({"filtered_events": 9}, 3)["avg_events_per_day"] == 3


def test_year_boundary_and_leap_year():
    assert utc_window(date(2024, 12, 31), date(2025, 1, 1)) == (
        datetime(2024, 12, 31, tzinfo=UTC), datetime(2025, 1, 2, tzinfo=UTC))
    assert period_days(date(2024, 2, 28), date(2024, 3, 1)) == 3


def test_invalid_range_empty_and_missing_categories():
    with pytest.raises(ValueError):
        utc_window(date(2026, 2, 2), date(2026, 2, 1))
    assert daily_sequence_from(date(2026, 1, 1), pd.DataFrame(), 2).total_events.tolist() == [0, 0]
    table = comparison_table({"total_events": 1}, {"total_events": 2})
    assert table.loc[0, "Selisih"] == 1
    assert pd.isna(table.loc[1, "Periode A"])


def test_missing_days_are_zero_and_filters_are_copied():
    source = {"regions": ["Alaska"], "start_utc": datetime(2025, 1, 1, tzinfo=UTC)}
    copied = with_period(source, date(2026, 1, 1), date(2026, 1, 3))
    assert source["start_utc"] == datetime(2025, 1, 1, tzinfo=UTC)
    assert copied["regions"] is source["regions"] and copied["start_utc"] == datetime(2026, 1, 1, tzinfo=UTC)
    frame = pd.DataFrame({"event_date": [date(2026, 1, 1), date(2026, 1, 3)], "total_events": [4, 2]})
    assert daily_sequence_from(date(2026, 1, 1), frame, 3).total_events.tolist() == [4, 0, 2]


def test_tsunami_count_and_overlapping_periods():
    result = metrics({"filtered_events": 4, "tsunami_count": 1}, 1)
    assert result["tsunami_count"] == 1
    assert periods_overlap(date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 2), date(2026, 1, 3))
    assert not periods_overlap(date(2026, 1, 1), date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 2))


def test_different_duration():
    assert period_days(date(2026, 1, 1), date(2026, 1, 2)) != period_days(date(2026, 1, 3), date(2026, 1, 5))
