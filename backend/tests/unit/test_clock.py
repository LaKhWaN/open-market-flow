from datetime import UTC, date, datetime, time, timedelta

import pytest

from omf.market_calendar.clock import ManualClock, WallClock
from omf.timeutil import at

START = at(date(2026, 1, 5), time(9, 15))


def test_manual_clock_advance_and_set() -> None:
    clock = ManualClock(START)
    assert clock.now() == START
    assert clock.advance(30) == START + timedelta(seconds=30)
    clock.set(START + timedelta(minutes=1))
    assert clock.now() == START + timedelta(minutes=1)


def test_manual_clock_rejects_going_backwards() -> None:
    clock = ManualClock(START)
    with pytest.raises(ValueError, match="backwards"):
        clock.set(START - timedelta(seconds=1))


def test_manual_clock_rejects_naive() -> None:
    with pytest.raises(ValueError, match="naive"):
        ManualClock(datetime(2026, 1, 5, 9, 15))  # noqa: DTZ001


def test_wall_clock_is_ist_now() -> None:
    now = WallClock().now()
    assert now.utcoffset() == timedelta(hours=5, minutes=30)
    assert abs((now - datetime.now(UTC)).total_seconds()) < 5
