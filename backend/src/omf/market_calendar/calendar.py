"""Which days trade, and the session window for each trading day.

Rules, in order: a special session (e.g. Muhurat) makes the day a trading day with its own times,
even on a weekend or listed holiday; otherwise weekends and listed holidays do not trade; otherwise
the default session applies. A year missing from calendar.yaml is treated as "no holidays known"
and produces a warning.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from omf.config.schema import CalendarConfig, Holiday, SessionConfig, SpecialSession
from omf.timeutil import FIVE_MINUTES, ONE_MINUTE, at

REGULAR = "regular"
_MAX_SEARCH_DAYS = 31


@dataclass(frozen=True, slots=True)
class SessionWindow:
    session_date: date
    open: datetime
    close: datetime
    pre_open_start: datetime | None
    name: str = REGULAR

    @property
    def is_special(self) -> bool:
        return self.name != REGULAR

    def contains(self, ts: datetime) -> bool:
        return self.open <= ts < self.close

    def minute_starts(self) -> list[datetime]:
        return _steps(self.open, self.close, ONE_MINUTE)

    def five_minute_starts(self) -> list[datetime]:
        return _steps(self.open, self.close, FIVE_MINUTES)

    def evaluation_minutes(self) -> list[datetime]:
        return [start + ONE_MINUTE for start in self.minute_starts()]


def _steps(start: datetime, end: datetime, step: timedelta) -> list[datetime]:
    out: list[datetime] = []
    current = start
    while current < end:
        out.append(current)
        current += step
    return out


class TradingCalendar:
    def __init__(self, calendar: CalendarConfig, session: SessionConfig) -> None:
        self._cfg = calendar
        self._session = session
        self._holidays: dict[date, Holiday] = {
            h.date: h for year in calendar.years.values() for h in year.holidays
        }
        self._specials: dict[date, SpecialSession] = {
            s.date: s for year in calendar.years.values() for s in year.special_sessions
        }

    def has_year(self, year: int) -> bool:
        return year in self._cfg.years

    def holidays(self, year: int) -> tuple[Holiday, ...]:
        entry = self._cfg.years.get(year)
        return entry.holidays if entry is not None else ()

    def holiday(self, d: date) -> Holiday | None:
        return self._holidays.get(d)

    def special_session(self, d: date) -> SpecialSession | None:
        return self._specials.get(d)

    def is_trading_day(self, d: date) -> bool:
        return self.session_for(d) is not None

    def session_for(self, d: date) -> SessionWindow | None:
        special = self._specials.get(d)
        if special is not None:
            return SessionWindow(d, at(d, special.open), at(d, special.close), None, special.name)
        if d.weekday() >= 5 or d in self._holidays:
            return None
        default = self._cfg.default_session
        return SessionWindow(
            d, at(d, default.open), at(d, default.close), at(d, self._session.pre_open_start), REGULAR
        )

    def next_trading_day(self, d: date) -> date:
        return self._search(d, 1)

    def previous_trading_day(self, d: date) -> date:
        return self._search(d, -1)

    def warnings_for(self, d: date) -> list[str]:
        if self.has_year(d.year):
            return []
        return [
            f"calendar.yaml has no entry for {d.year}: holidays are unknown and every weekday is "
            f"treated as a trading day. Run scripts/sync_calendar.py --year {d.year}."
        ]

    def _search(self, d: date, step: int) -> date:
        for offset in range(1, _MAX_SEARCH_DAYS + 1):
            candidate = d + timedelta(days=step * offset)
            if self.is_trading_day(candidate):
                return candidate
        raise ValueError(f"no trading day within {_MAX_SEARCH_DAYS} days of {d}")
