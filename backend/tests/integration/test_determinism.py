"""Live run and replay of the same recording produce identical snapshots (spec §8 Phase 2).

1. ticks → CandleBuilder → engine (recompute) must equal snapshots.jsonl byte for byte;
2. the UI replay (recorded candles) must equal it in every field except `mode`.
Both with a clean feed and with a mid-session feed failure + reconnect (duplicate ticks on resubscribe).
"""

from datetime import time, timedelta
from pathlib import Path

import pytest

from omf.config.loader import EnvSettings
from omf.engine.types import MarketSnapshot
from omf.market_calendar.calendar import TradingCalendar
from omf.market_calendar.clock import ManualClock
from omf.recorder.layout import RecordingPaths
from omf.recorder.replay import ReplaySource
from omf.runtime.live import LiveSession
from omf.runtime.recompute import arecompute_recording
from omf.runtime.replay_session import ReplaySession
from tests.fixtures.synthetic import SESSION_DATE, ts
from tests.unit.runtime.helpers import ClockedFakeAdapter, ClockSleep, cfg_in


@pytest.mark.parametrize("fail_after", [(), (400,)], ids=["clean-feed", "reconnect"])
async def test_live_recording_replays_identically(tmp_path: Path, fail_after: tuple[int, ...]) -> None:
    cfg = cfg_in(tmp_path)
    clock = ManualClock(ts("10:00"))
    clock.advance(20)  # start mid-session → backfill path exercised
    adapter = ClockedFakeAdapter(clock, fail_after=fail_after, stream_until=time(10, 30))
    live = LiveSession(
        cfg,
        EnvSettings(),
        adapter,
        clock,
        calendar=TradingCalendar(cfg.calendar, cfg.app.session),
        sleep=ClockSleep(clock),
        timer_interval=0.01,
        reconnect_delays=(3.0,),
    )
    await live.run(stop_at=ts("10:30") + timedelta(seconds=2))

    day_dir = RecordingPaths.for_date(live.recordings_dir, SESSION_DATE).day_dir
    recorded = list(ReplaySource(day_dir).snapshots())
    assert [MarketSnapshot.model_validate_json(x).as_of for x in recorded] == [
        ts("10:00") + timedelta(minutes=i) for i in range(31)
    ]
    assert any(MarketSnapshot.model_validate_json(x).bullish for x in recorded)

    assert await arecompute_recording(day_dir) == recorded

    replay = ReplaySession.from_source(ReplaySource(day_dir), sleep=ClockSleep(ManualClock(ts("00:00"))))
    await replay.open()
    for line in recorded:
        expected = MarketSnapshot.model_validate_json(line)
        await replay.seek(expected.as_of)
        got = replay.state.latest
        assert got is not None and got.mode == "replay"
        assert got.model_dump(exclude={"mode"}) == expected.model_dump(exclude={"mode"})
