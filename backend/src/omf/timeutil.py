"""Time helpers. Every datetime in Open Market Flow is timezone-aware market time (IST for NSE, FX for forex)."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta, tzinfo
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
_market_tz: tzinfo = IST
ONE_MINUTE = timedelta(minutes=1)
FIVE_MINUTES = timedelta(minutes=5)


class FxTime(tzinfo):
    """Forex market time: New York + 7 h, so the 17:00 New York rollover is 00:00."""

    _NY = ZoneInfo("America/New_York")
    _SHIFT = timedelta(hours=7)

    def utcoffset(self, dt: datetime | None) -> timedelta | None:
        if dt is None:
            return None
        ny_wall = (dt.replace(tzinfo=None) - self._SHIFT).replace(fold=dt.fold)
        return self._NY.utcoffset(ny_wall) + self._SHIFT  # type: ignore[operator]

    def dst(self, dt: datetime | None) -> timedelta | None:
        return (
            None
            if dt is None
            else self._NY.dst((dt.replace(tzinfo=None) - self._SHIFT).replace(fold=dt.fold))
        )

    def tzname(self, dt: datetime | None) -> str:
        return "FX"

    def fromutc(self, dt: datetime) -> datetime:
        ny = dt.replace(tzinfo=UTC).astimezone(self._NY)
        return (ny.replace(tzinfo=None) + self._SHIFT).replace(tzinfo=self, fold=ny.fold)


FX = FxTime()


def market_tz() -> tzinfo:
    return _market_tz


def set_market_tz(tz: tzinfo) -> None:
    global _market_tz
    _market_tz = tz


def now_ist() -> datetime:
    return datetime.now(_market_tz)


def ensure_ist(dt: datetime) -> datetime:
    """Return `dt` converted to market time. Naive datetimes are a bug and are rejected."""
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"naive datetime not allowed: {dt!r}")
    return dt.astimezone(_market_tz)


def at(d: date, t: time) -> datetime:
    return datetime.combine(d, t, tzinfo=_market_tz)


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
    return datetime.fromtimestamp(ms / 1000, tz=_market_tz)
