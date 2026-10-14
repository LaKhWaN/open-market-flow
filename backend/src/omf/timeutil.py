"""Time helpers. Every datetime in Open Market Flow is timezone-aware IST."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
ONE_MINUTE = timedelta(minutes=1)
FIVE_MINUTES = timedelta(minutes=5)


def now_ist() -> datetime:
    return datetime.now(IST)


def ensure_ist(dt: datetime) -> datetime:
    """Return `dt` converted to IST. Naive datetimes are a bug and are rejected."""
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"naive datetime not allowed: {dt!r}")
    return dt.astimezone(IST)


def at(d: date, t: time) -> datetime:
    return datetime.combine(d, t, tzinfo=IST)


def parse_hhmm(value: str) -> time:
    hh, sep, mm = value.partition(":")
    if sep != ":" or len(hh) != 2 or len(mm) != 2 or not (hh.isdigit() and mm.isdigit()):
        raise ValueError(f"expected HH:MM, got {value!r}")
    return time(int(hh), int(mm))


def floor_minute(dt: datetime) -> datetime:
    return ensure_ist(dt).replace(second=0, microsecond=0)


def floor_5m(dt: datetime) -> datetime:
    minute = floor_minute(dt)
    return minute.replace(minute=minute.minute - minute.minute % 5)


def from_epoch_ms(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, tz=IST)
