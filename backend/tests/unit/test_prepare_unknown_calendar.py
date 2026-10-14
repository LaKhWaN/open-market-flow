"""Review finding 3: with no calendar entry for the year, weekdays count as trading days, so the 'expected
previous session' can be a holiday and every stock's prev_close would be blanked. Unknown year => accept the
latest daily candle instead (expected_prev_date=None)."""

import dataclasses
from datetime import date

from omf.config.loader import default_config_dir, load_config
from omf.config.schema import CalendarConfig, Holiday, YearCalendar
from omf.market_calendar.calendar import TradingCalendar
from omf.prepare import expected_previous_session

TUESDAY_AFTER_HOLIDAY = date(2026, 1, 27)  # invented: Monday 26th is a (made-up) holiday


def _cfg(years: dict[int, YearCalendar]):  # type: ignore[no-untyped-def]
    cfg = load_config(default_config_dir())
    cal = CalendarConfig(years=years)
    return dataclasses.replace(cfg, calendar=cal)


def test_unknown_year_does_not_guess_the_previous_session() -> None:
    cfg = _cfg({})
    calendar = TradingCalendar(cfg.calendar, cfg.app.session)
    assert expected_previous_session(cfg, calendar.session_for, TUESDAY_AFTER_HOLIDAY, fake=False) is None


def test_known_year_skips_listed_holidays() -> None:
    cfg = _cfg({2026: YearCalendar(holidays=(Holiday(date=date(2026, 1, 26), name="Invented Day"),))})
    calendar = TradingCalendar(cfg.calendar, cfg.app.session)
    got = expected_previous_session(cfg, calendar.session_for, TUESDAY_AFTER_HOLIDAY, fake=False)
    assert got == date(2026, 1, 23)  # Friday


def test_fake_broker_keeps_the_fake_calendar() -> None:
    cfg = _cfg({})
    calendar = TradingCalendar(cfg.calendar, cfg.app.session)
    assert expected_previous_session(cfg, calendar.session_for, TUESDAY_AFTER_HOLIDAY, fake=True) == date(
        2026, 1, 26
    )
