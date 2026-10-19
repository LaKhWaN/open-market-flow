import shutil
from collections.abc import Iterator
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from omf.config.loader import ConfigError, EnvSettings, default_config_dir, load_config
from omf.config.schema import QualityWeights
from omf.engine.types import price_digits
from omf.market_calendar.calendar import TradingCalendar
from omf.runtime.freshness import compute_freshness
from omf.timeutil import FX, IST, at, market_tz, set_market_tz

FOREX = default_config_dir() / "forex"


@pytest.fixture(autouse=True)
def _restore_market_tz() -> Iterator[None]:
    yield
    set_market_tz(IST)


def test_forex_config_loads_and_switches_market_time() -> None:
    cfg = load_config(FOREX, env=EnvSettings())
    assert cfg.app.market.kind == "forex" and cfg.app.broker.name == "ctrader"
    assert cfg.app.market.price_digits == 5 and len(cfg.app.market.symbols) == 29
    assert cfg.scoring.quality.weights.oi_confirmation == 0
    assert market_tz() is FX and price_digits() == 5
    load_config(default_config_dir(), env=EnvSettings())
    assert market_tz() is IST and price_digits() == 2


def test_forex_sessions_are_weekdays_midnight_to_midnight() -> None:
    cfg = load_config(FOREX, env=EnvSettings())
    cal = TradingCalendar(cfg.calendar, cfg.app.session)
    monday = cal.session_for(date(2026, 10, 19))
    assert monday is not None and monday.open == at(date(2026, 10, 19), monday.open.timetz())
    assert (monday.open.hour, monday.open.minute, monday.close.hour, monday.close.minute) == (0, 0, 23, 59)
    assert cal.session_for(date(2026, 10, 24)) is None  # Saturday
    assert cal.session_for(date(2026, 12, 25)) is None  # Christmas


def test_forex_weekend_is_closed_not_stale() -> None:
    cfg = load_config(FOREX, env=EnvSettings())
    cal = TradingCalendar(cfg.calendar, cfg.app.session)
    saturday_noon = datetime(2026, 10, 24, 12, 0, tzinfo=FX)
    assert cal.session_for(saturday_noon.date()) is None
    assert (
        compute_freshness(
            now=saturday_noon,
            replay=False,
            session=None,
            is_holiday=False,
            last_tick_at=saturday_noon - timedelta(hours=19),
            stale_after_seconds=15.0,
        )
        == "MARKET_CLOSED"
    )


def test_zero_quality_weights_are_allowed_but_must_sum_to_one() -> None:
    QualityWeights(
        strength=0.4,
        market_alignment=0.2,
        sector_alignment=0.0,
        zone_proximity=0.2,
        room_to_risk=0.2,
        oi_confirmation=0.0,
    )
    with pytest.raises(ValueError, match="sum to 1.0"):
        QualityWeights(
            strength=0.4,
            market_alignment=0.2,
            sector_alignment=0.0,
            zone_proximity=0.2,
            room_to_risk=0.2,
            oi_confirmation=0.1,
        )


def test_session_and_calendar_time_zones_must_match(tmp_path: Path) -> None:
    shutil.copytree(FOREX, tmp_path / "forex")
    calendar = tmp_path / "forex" / "calendar.yaml"
    calendar.write_text(calendar.read_text().replace("timezone: FX", "timezone: Asia/Kolkata"))
    with pytest.raises(ConfigError, match="timezone"):
        load_config(tmp_path / "forex", env=EnvSettings())
