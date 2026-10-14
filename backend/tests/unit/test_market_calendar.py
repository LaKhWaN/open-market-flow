from datetime import date, time
from typing import Any

from omf.config.schema import CalendarConfig, SessionConfig
from omf.market_calendar.calendar import TradingCalendar
from omf.timeutil import at

# Invented dates for tests only. They are NOT real NSE holidays.
YEARS: dict[int, Any] = {
    2026: {
        "holidays": [{"date": "2026-01-07", "name": "Test Holiday"}],
        "special_sessions": [
            {"date": "2026-01-10", "name": "Muhurat (test)", "open": "18:00", "close": "19:00"},
            {"date": "2026-01-09", "name": "Short day (test)", "open": "09:15", "close": "13:00"},
        ],
    }
}


def _calendar(years: dict[int, Any]) -> TradingCalendar:
    cfg = CalendarConfig.model_validate(
        {"timezone": "Asia/Kolkata", "default_session": {"open": "09:15", "close": "15:30"}, "years": years}
    )
    return TradingCalendar(cfg, SessionConfig())


def test_regular_weekday_session() -> None:
    session = _calendar(YEARS).session_for(date(2026, 1, 5))
    assert session is not None
    assert session.open == at(date(2026, 1, 5), time(9, 15))
    assert session.close == at(date(2026, 1, 5), time(15, 30))
    assert session.pre_open_start == at(date(2026, 1, 5), time(9, 0))
    assert not session.is_special
    assert len(session.minute_starts()) == 375
    assert len(session.five_minute_starts()) == 75
    assert session.five_minute_starts()[-1] == at(date(2026, 1, 5), time(15, 25))
    evaluation = session.evaluation_minutes()
    assert evaluation[0] == at(date(2026, 1, 5), time(9, 16))
    assert evaluation[-1] == at(date(2026, 1, 5), time(15, 30))


def test_contains_is_open_inclusive_close_exclusive() -> None:
    session = _calendar(YEARS).session_for(date(2026, 1, 5))
    assert session is not None
    assert session.contains(at(date(2026, 1, 5), time(9, 15)))
    assert not session.contains(at(date(2026, 1, 5), time(15, 30)))
    assert not session.contains(at(date(2026, 1, 5), time(9, 14, 59)))


def test_weekend_is_not_trading() -> None:
    assert not _calendar(YEARS).is_trading_day(date(2026, 1, 4))  # Sunday


def test_holiday_is_not_trading() -> None:
    cal = _calendar(YEARS)
    assert not cal.is_trading_day(date(2026, 1, 7))
    holiday = cal.holiday(date(2026, 1, 7))
    assert holiday is not None and holiday.name == "Test Holiday"
    assert cal.holidays(2026)[0].date == date(2026, 1, 7)


def test_muhurat_on_saturday_is_trading_with_special_times() -> None:
    cal = _calendar(YEARS)
    session = cal.session_for(date(2026, 1, 10))
    assert session is not None
    assert session.is_special and session.name == "Muhurat (test)"
    assert session.open == at(date(2026, 1, 10), time(18, 0))
    assert session.close == at(date(2026, 1, 10), time(19, 0))
    assert session.pre_open_start is None
    assert len(session.minute_starts()) == 60


def test_special_session_overrides_holiday_same_day() -> None:
    cal = _calendar(
        {
            2026: {
                "holidays": [{"date": "2026-01-08", "name": "Festival (test)"}],
                "special_sessions": [
                    {"date": "2026-01-08", "name": "Muhurat (test)", "open": "18:15", "close": "19:15"}
                ],
            }
        }
    )
    session = cal.session_for(date(2026, 1, 8))
    assert session is not None and session.open == at(date(2026, 1, 8), time(18, 15))


def test_half_day_special_session() -> None:
    session = _calendar(YEARS).session_for(date(2026, 1, 9))
    assert session is not None
    assert len(session.minute_starts()) == 225


def test_missing_year_treats_weekdays_as_trading_and_warns() -> None:
    cal = _calendar({})
    assert cal.is_trading_day(date(2027, 3, 2))  # a Tuesday
    assert not cal.has_year(2027)
    warnings = cal.warnings_for(date(2027, 3, 2))
    assert warnings and "2027" in warnings[0] and "sync_calendar.py" in warnings[0]
    assert _calendar(YEARS).warnings_for(date(2026, 3, 3)) == []


def test_next_and_previous_trading_day() -> None:
    cal = _calendar(YEARS)
    assert cal.next_trading_day(date(2026, 1, 6)) == date(2026, 1, 8)  # skips holiday 7th
    assert cal.previous_trading_day(date(2026, 1, 12)) == date(2026, 1, 10)  # Muhurat Saturday counts
    assert cal.previous_trading_day(date(2026, 1, 5)) == date(2026, 1, 2)  # skips weekend
