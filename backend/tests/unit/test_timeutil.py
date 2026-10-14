from datetime import UTC, date, datetime, time, timedelta

import pytest

from omf.timeutil import (
    FIVE_MINUTES,
    IST,
    ONE_MINUTE,
    at,
    ensure_ist,
    floor_5m,
    floor_minute,
    from_epoch_ms,
    parse_hhmm,
)

D = date(2026, 1, 5)


def test_constants() -> None:
    assert timedelta(minutes=1) == ONE_MINUTE
    assert timedelta(minutes=5) == FIVE_MINUTES


def test_ensure_ist_rejects_naive() -> None:
    with pytest.raises(ValueError, match="naive"):
        ensure_ist(datetime(2026, 1, 5, 9, 15))  # noqa: DTZ001


def test_ensure_ist_converts_utc() -> None:
    converted = ensure_ist(datetime(2026, 1, 5, 3, 45, tzinfo=UTC))
    assert converted == at(D, time(9, 15))
    assert converted.utcoffset() == timedelta(hours=5, minutes=30)
    assert converted.hour == 9 and converted.minute == 15


def test_at_builds_ist_datetime() -> None:
    value = at(D, time(9, 15))
    assert value.tzinfo is not None
    assert value.utcoffset() == timedelta(hours=5, minutes=30)


@pytest.mark.parametrize("raw", ["9:15", "25:00", "09-15", "0915", "", "09:60", "ab:cd"])
def test_parse_hhmm_rejects(raw: str) -> None:
    with pytest.raises(ValueError):
        parse_hhmm(raw)


def test_parse_hhmm_accepts() -> None:
    assert parse_hhmm("09:15") == time(9, 15)
    assert parse_hhmm("15:30") == time(15, 30)


def test_floor_minute() -> None:
    assert floor_minute(at(D, time(10, 5, 42, 123))) == at(D, time(10, 5))


def test_floor_5m() -> None:
    assert floor_5m(at(D, time(9, 19, 59))) == at(D, time(9, 15))
    assert floor_5m(at(D, time(9, 20))) == at(D, time(9, 20))


def test_from_epoch_ms() -> None:
    assert from_epoch_ms(0) == datetime(1970, 1, 1, 5, 30, tzinfo=IST)
