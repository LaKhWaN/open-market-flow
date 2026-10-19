from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest

from omf.timeutil import FX, IST, at, ensure_ist, market_tz, set_market_tz

NEW_YORK = ZoneInfo("America/New_York")


def test_fx_day_starts_at_new_york_close_across_dst() -> None:
    # 17:00 New York = 00:00 FX on both sides of the US DST changes (EDT = UTC-4, EST = UTC-5).
    assert datetime(2026, 7, 15, 21, 0, tzinfo=UTC).astimezone(FX) == datetime(2026, 7, 16, 0, 0, tzinfo=FX)
    assert datetime(2026, 1, 15, 22, 0, tzinfo=UTC).astimezone(FX) == datetime(2026, 1, 16, 0, 0, tzinfo=FX)
    for d in (date(2026, 3, 6), date(2026, 3, 9), date(2026, 10, 30), date(2026, 11, 2)):
        ny = datetime.combine(d, time(0, 0), tzinfo=FX).astimezone(NEW_YORK)
        assert (ny.hour, ny.minute) == (17, 0)


def test_fx_round_trips_through_utc() -> None:
    dt = datetime(2026, 11, 2, 9, 30, tzinfo=FX)
    assert dt.astimezone(UTC).astimezone(FX) == dt
    assert FX.tzname(dt) == "FX"


def test_helpers_follow_the_market_time_zone() -> None:
    assert market_tz() is IST
    set_market_tz(FX)
    try:
        assert at(date(2026, 7, 16), time(0, 0)).utcoffset() == datetime(2026, 7, 16, tzinfo=FX).utcoffset()
        assert ensure_ist(datetime(2026, 7, 15, 21, 0, tzinfo=UTC)).hour == 0
    finally:
        set_market_tz(IST)


def test_naive_datetimes_are_still_rejected() -> None:
    with pytest.raises(ValueError):
        ensure_ist(datetime(2026, 1, 1))  # noqa: DTZ001 - the naive input is the point


@pytest.mark.parametrize(
    "utc",
    [
        datetime(2026, 11, 1, 5, 30, tzinfo=UTC),  # first 01:30 New York (EDT)
        datetime(2026, 11, 1, 6, 30, tzinfo=UTC),  # second 01:30 New York (EST)
        datetime(2026, 3, 8, 6, 30, tzinfo=UTC),  # 01:30 EST, before the spring gap
        datetime(2026, 3, 8, 7, 30, tzinfo=UTC),  # 03:30 EDT, after the gap
    ],
)
def test_fx_round_trips_through_utc_at_dst_transitions(utc: datetime) -> None:
    assert utc.astimezone(FX).astimezone(UTC) == utc


def test_fx_honours_fold_in_the_ambiguous_hour() -> None:
    first = datetime(2026, 11, 1, 8, 30, tzinfo=FX, fold=0)
    second = datetime(2026, 11, 1, 8, 30, tzinfo=FX, fold=1)
    assert first.utcoffset() - second.utcoffset() == timedelta(hours=1)  # type: ignore[operator]
    assert first.astimezone(UTC) == datetime(2026, 11, 1, 5, 30, tzinfo=UTC)
    assert second.astimezone(UTC) == datetime(2026, 11, 1, 6, 30, tzinfo=UTC)
