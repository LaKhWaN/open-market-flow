"""Before the broker publishes yesterday's daily candle, prepare builds it from yesterday's 1-minute candles."""

from __future__ import annotations

from datetime import date, time
from pathlib import Path

from omf.adapters.fake import FakeAdapter
from omf.history.store import HistoryStore
from omf.market_calendar.clock import ManualClock
from omf.models import Candle
from omf.prepare import prepare_day
from omf.timeutil import at
from tests.unit.test_prepare import fake_config

D = date(2026, 1, 5)  # Monday
PREV = date(2026, 1, 2)  # Friday


class LateDailyAdapter(FakeAdapter):
    """Daily history has not caught up with the previous session yet (seen with Upstox around 01:00 IST)."""

    async def get_daily_history(self, instrument_key: str, start: date, end: date) -> list[Candle]:
        return [c for c in await super().get_daily_history(instrument_key, start, end) if c.ts.date() != PREV]


async def test_missing_previous_day_is_built_from_minute_candles(tmp_path: Path) -> None:
    cfg = fake_config(tmp_path)
    adapter = LateDailyAdapter(ManualClock(at(D, time(1, 0))))
    with HistoryStore(tmp_path / "history.duckdb") as store:
        prepared = await prepare_day(adapter, cfg, D, store=store)
        member = prepared.universe[0]
        minutes = await adapter.get_minute_history(member.equity.instrument_key, PREV)
        ctx = prepared.day_context[member.symbol]
        assert ctx.prev_close == minutes[-1].close
        assert ctx.prev_high == max(c.high for c in minutes)
        assert ctx.prev_low == min(c.low for c in minutes)
        assert not any(w.startswith("prev_session_missing") for w in ctx.warnings)
        assert all(c.prev_close is not None for c in prepared.day_context.values())
        assert any(w.startswith(f"prev_session_from_minutes:{PREV.isoformat()}:") for w in prepared.warnings)

        # Once the official daily candle is published, the next prepare replaces the minute-built one.
        official = FakeAdapter(ManualClock(at(D, time(8, 30))))
        later = await prepare_day(official, cfg, D, store=store)
        daily = await official.get_daily_history(member.equity.instrument_key, PREV, PREV)
        assert later.day_context[member.symbol].prev_close == daily[-1].close
        assert not any(w.startswith("prev_session_from_minutes") for w in later.warnings)
