"""Review finding 4: minutes lost during a feed outage are re-fetched after the reconnect, so strength,
VWAP, swings and order blocks do not silently skip the move."""

from datetime import time, timedelta
from itertools import pairwise
from pathlib import Path

from omf.config.loader import EnvSettings
from omf.market_calendar.calendar import TradingCalendar
from omf.market_calendar.clock import ManualClock
from omf.recorder.replay import ReplaySource
from omf.runtime.live import LiveSession
from tests.fixtures.synthetic import SESSION_DATE, ts
from tests.unit.runtime.helpers import ClockedFakeAdapter, ClockSleep, cfg_in


async def test_outage_minutes_are_backfilled_after_reconnect(tmp_path: Path) -> None:
    cfg = cfg_in(tmp_path)
    clock = ManualClock(ts("10:00"))
    clock.advance(20)  # mid-session start, so the normal startup backfill also ran
    adapter = ClockedFakeAdapter(clock, fail_after=(150,), stream_until=time(10, 20))
    live = LiveSession(
        cfg,
        EnvSettings(),
        adapter,
        clock,
        calendar=TradingCalendar(cfg.calendar, cfg.app.session),
        sleep=ClockSleep(clock),
        timer_interval=0.01,
        reconnect_delays=(180.0,),  # a 3-minute outage
    )
    await live.run(stop_at=ts("10:20") + timedelta(seconds=2))
    assert live.reconnects >= 1

    candles = ReplaySource.for_date(live.recordings_dir, SESSION_DATE).recorded_candles()
    by_key: dict[str, list[object]] = {}
    for c in candles:
        by_key.setdefault(c.instrument_key, []).append(c.ts)
    assert by_key
    for key, stamps in by_key.items():
        ordered = sorted(stamps)  # type: ignore[type-var]
        holes = [b for a, b in pairwise(ordered) if b - a > timedelta(minutes=1)]  # type: ignore[operator]
        assert not holes, f"{key} has gaps after the outage: {holes}"
