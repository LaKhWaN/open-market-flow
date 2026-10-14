"""Turn Upstox's market-holidays payload into a calendar.yaml year block.

Payload shape per contracts section 1 (verify against the official docs before syncing).
Rules for the chosen exchange (default NSE):
- exchange listed in closed_exchanges and not open -> holiday
- exchange listed in open_exchanges with times that differ from the default session, or on a
  weekend -> special session (e.g. Muhurat)
- anything else (e.g. settlement-only holidays with normal hours) is ignored
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from typing import Any

import yaml

from omf.config.schema import CalendarConfig, DefaultSession, Holiday, SpecialSession, YearCalendar
from omf.timeutil import from_epoch_ms, parse_hhmm

UPSTOX_HOLIDAYS_URL = "https://api.upstox.com/v2/market/holidays"

HEADER = (
    "# NSE trading calendar: authoritative for holidays and session times.\n"
    "# Generated/refreshed by scripts/sync_calendar.py from the Upstox market-holidays API.\n"
    "# Cross-check against NSE's official holiday circular before trusting a new year.\n"
)


class CalendarSyncError(Exception):
    pass


def _to_time(value: object) -> dt.time:
    if isinstance(value, bool):
        raise CalendarSyncError(f"unexpected session time value {value!r}")
    if isinstance(value, int | float):
        return from_epoch_ms(int(value)).time().replace(second=0, microsecond=0)
    if isinstance(value, str):
        return parse_hhmm(value)
    raise CalendarSyncError(f"unexpected session time value {value!r}")


def parse_upstox_holidays(
    payload: Mapping[str, Any], year: int, default_session: DefaultSession, exchange: str = "NSE"
) -> YearCalendar:
    data = payload.get("data")
    if payload.get("status") != "success" or not isinstance(data, list):
        raise CalendarSyncError(f"unexpected holidays payload: status={payload.get('status')!r}")
    holidays: list[Holiday] = []
    specials: list[SpecialSession] = []
    for item in data:
        day = dt.date.fromisoformat(str(item["date"]))
        if day.year != year:
            continue
        name = str(item.get("description") or "Holiday")
        closed = item.get("closed_exchanges") or []
        opened = [o for o in (item.get("open_exchanges") or []) if o.get("exchange") == exchange]
        if opened:
            start, end = _to_time(opened[0]["start_time"]), _to_time(opened[0]["end_time"])
            normal_hours = (start, end) == (default_session.open, default_session.close)
            if day.weekday() >= 5 or not normal_hours:
                specials.append(SpecialSession(date=day, name=name, open=start, close=end))
        elif exchange in closed:
            holidays.append(Holiday(date=day, name=name))
    holidays.sort(key=lambda h: h.date)
    specials.sort(key=lambda s: s.date)
    return YearCalendar(holidays=tuple(holidays), special_sessions=tuple(specials))


def _hhmm(value: dt.time) -> str:
    return value.strftime("%H:%M")


def render_calendar_yaml(existing: CalendarConfig, year: int, year_calendar: YearCalendar) -> str:
    years = dict(existing.years)
    years[year] = year_calendar
    plain: dict[str, Any] = {
        "timezone": existing.timezone,
        "default_session": {
            "open": _hhmm(existing.default_session.open),
            "close": _hhmm(existing.default_session.close),
        },
        "years": {
            y: {
                "holidays": [{"date": h.date.isoformat(), "name": h.name} for h in years[y].holidays],
                "special_sessions": [
                    {
                        "date": s.date.isoformat(),
                        "name": s.name,
                        "open": _hhmm(s.open),
                        "close": _hhmm(s.close),
                    }
                    for s in years[y].special_sessions
                ],
            }
            for y in sorted(years)
        },
    }
    return HEADER + yaml.safe_dump(plain, sort_keys=False, allow_unicode=True)
