"""A scoring edit made while a live session runs applies from the next minute, is recorded in
config_changes.jsonl, and recompute + replay reproduce every recorded snapshot (Plan 07 Review Focus 4)."""

import asyncio
from datetime import time, timedelta
from pathlib import Path

from omf.config.loader import EnvSettings
from omf.config.schema import BoardConfig
from omf.engine.types import MarketSnapshot
from omf.market_calendar.calendar import TradingCalendar
from omf.market_calendar.clock import ManualClock
from omf.recorder.config_changes import read_scoring_changes
from omf.recorder.layout import RecordingPaths
from omf.recorder.replay import ReplaySource
from omf.runtime.live import LiveSession
from omf.runtime.recompute import arecompute_recording
from omf.runtime.replay_session import ReplaySession
from tests.fixtures.synthetic import SESSION_DATE, ts
from tests.unit.runtime.helpers import ClockedFakeAdapter, ClockSleep, cfg_in


async def test_mid_session_edit_is_recorded_and_replays_identically(tmp_path: Path) -> None:
    cfg = cfg_in(tmp_path)
    clock = ManualClock(ts("10:00"))
    adapter = ClockedFakeAdapter(clock, stream_until=time(10, 30))
    live = LiveSession(
        cfg,
        EnvSettings(),
        adapter,
        clock,
        calendar=TradingCalendar(cfg.calendar, cfg.app.session),
        sleep=ClockSleep(clock),
        timer_interval=0.01,
    )

    async def edit_at_10_15() -> None:
        while clock.now() < ts("10:15"):
            await asyncio.sleep(0)
        current, _ = live.scoring_store.current()
        live.scoring_store.replace(
            current.model_copy(update={"board": BoardConfig(size=2, highlight_top_n=2)})
        )

    editor = asyncio.create_task(edit_at_10_15())
    await live.run(stop_at=ts("10:30") + timedelta(seconds=2))
    await editor

    day_dir = RecordingPaths.for_date(live.recordings_dir, SESSION_DATE).day_dir
    recorded = list(ReplaySource(day_dir).snapshots())
    snaps = [MarketSnapshot.model_validate_json(x) for x in recorded]
    before = [s for s in snaps if s.as_of <= ts("10:15")]
    after = [s for s in snaps if s.as_of > ts("10:16")]
    assert max(len(s.bullish) for s in before) > 2  # default board size shows more rows
    assert all(len(s.bullish) <= 2 and len(s.bearish) <= 2 for s in after)  # edit applied

    changes = read_scoring_changes(day_dir)
    assert len(changes) == 2  # the initial config, then the edit
    assert changes[1].scoring.board.size == 2 and changes[1].effective_from > changes[0].effective_from

    assert await arecompute_recording(day_dir) == recorded
    replay = ReplaySession.from_source(ReplaySource(day_dir), sleep=ClockSleep(ManualClock(ts("00:00"))))
    await replay.open()
    for line in recorded:
        expected = MarketSnapshot.model_validate_json(line)
        await replay.seek(expected.as_of)
        got = replay.state.latest
        assert got is not None
        assert got.model_dump(exclude={"mode"}) == expected.model_dump(exclude={"mode"})
