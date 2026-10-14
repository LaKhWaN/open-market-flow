import shutil
from datetime import date, time
from pathlib import Path
from typing import Any

import pytest

from omf.config.loader import EnvSettings, default_config_dir, load_config
from omf.config.schema import CalendarConfig, DefaultSession
from omf.market_calendar.calendar import TradingCalendar
from omf.market_calendar.sync import CalendarSyncError, parse_upstox_holidays, render_calendar_yaml
from omf.timeutil import at


def _ms(d: date, t: time) -> int:
    return int(at(d, t).timestamp() * 1000)


# Shape follows Upstox docs (contracts section 1). Dates and names are invented test data.
PAYLOAD: dict[str, Any] = {
    "status": "success",
    "data": [
        {
            "date": "2026-01-07",
            "description": "Test Holiday",
            "holiday_type": "TRADING_HOLIDAY",
            "closed_exchanges": ["NSE", "NFO", "BSE"],
            "open_exchanges": [],
        },
        {
            "date": "2026-01-10",
            "description": "Muhurat Trading (test)",
            "holiday_type": "SPECIAL_TIMING",
            "closed_exchanges": [],
            "open_exchanges": [
                {
                    "exchange": "NSE",
                    "start_time": _ms(date(2026, 1, 10), time(18, 0)),
                    "end_time": _ms(date(2026, 1, 10), time(19, 0)),
                }
            ],
        },
        {
            "date": "2026-01-14",
            "description": "Settlement Holiday (test)",
            "holiday_type": "SETTLEMENT_HOLIDAY",
            "closed_exchanges": [],
            "open_exchanges": [
                {
                    "exchange": "NSE",
                    "start_time": _ms(date(2026, 1, 14), time(9, 15)),
                    "end_time": _ms(date(2026, 1, 14), time(15, 30)),
                }
            ],
        },
        {
            "date": "2025-12-25",
            "description": "Other year (test)",
            "holiday_type": "TRADING_HOLIDAY",
            "closed_exchanges": ["NSE"],
            "open_exchanges": [],
        },
    ],
}


def test_parse_holidays_and_special_sessions() -> None:
    year = parse_upstox_holidays(PAYLOAD, 2026, DefaultSession())
    assert [(h.date, h.name) for h in year.holidays] == [(date(2026, 1, 7), "Test Holiday")]
    assert len(year.special_sessions) == 1
    special = year.special_sessions[0]
    assert special.date == date(2026, 1, 10)
    assert (special.open, special.close) == (time(18, 0), time(19, 0))


def test_settlement_holiday_with_normal_hours_is_ignored() -> None:
    year = parse_upstox_holidays(PAYLOAD, 2026, DefaultSession())
    assert date(2026, 1, 14) not in {s.date for s in year.special_sessions}
    assert date(2026, 1, 14) not in {h.date for h in year.holidays}


def test_other_years_are_skipped() -> None:
    year = parse_upstox_holidays(PAYLOAD, 2025, DefaultSession())
    assert [h.date for h in year.holidays] == [date(2025, 12, 25)]


def test_hhmm_string_times_accepted() -> None:
    payload = {
        "status": "success",
        "data": [
            {
                "date": "2026-01-10",
                "description": "Muhurat (test)",
                "closed_exchanges": [],
                "open_exchanges": [{"exchange": "NSE", "start_time": "18:00", "end_time": "19:00"}],
            }
        ],
    }
    year = parse_upstox_holidays(payload, 2026, DefaultSession())
    assert year.special_sessions[0].open == time(18, 0)


def test_error_payload_raises() -> None:
    with pytest.raises(CalendarSyncError):
        parse_upstox_holidays({"status": "error", "errors": []}, 2026, DefaultSession())


def test_render_round_trips_through_loader(tmp_path: Path) -> None:
    config_dir = tmp_path / "config"
    shutil.copytree(default_config_dir(), config_dir)
    existing = load_config(config_dir, env=EnvSettings()).calendar
    year = parse_upstox_holidays(PAYLOAD, 2026, DefaultSession())
    (config_dir / "calendar.yaml").write_text(render_calendar_yaml(existing, 2026, year), encoding="utf-8")

    cfg = load_config(config_dir, env=EnvSettings())
    cal = TradingCalendar(cfg.calendar, cfg.app.session)
    assert not cal.is_trading_day(date(2026, 1, 7))
    session = cal.session_for(date(2026, 1, 10))
    assert session is not None and session.open == at(date(2026, 1, 10), time(18, 0))


def test_render_keeps_other_years() -> None:
    existing = CalendarConfig.model_validate(
        {"years": {2025: {"holidays": [{"date": "2025-12-25", "name": "Kept (test)"}]}}}
    )
    year = parse_upstox_holidays(PAYLOAD, 2026, DefaultSession())
    text = render_calendar_yaml(existing, 2026, year)
    assert "Kept (test)" in text and "Test Holiday" in text
