"""Review finding 5: restarting the app mid-session must not shrink the replayable range of the day."""

from datetime import time, timedelta
from pathlib import Path

from omf.recorder.replay import ReplaySource
from omf.runtime.replay_session import ReplaySession, first_eval_minute
from tests.fixtures.synthetic import SESSION_DATE, ts
from tests.unit.runtime.test_live import live_at


async def test_second_run_of_the_day_keeps_the_original_replay_range(tmp_path: Path) -> None:
    first, _ = live_at(tmp_path, "10:00", stream_until=time(10, 10))
    await first.run(stop_at=ts("10:10") + timedelta(seconds=2))
    meta_1 = ReplaySource.for_date(first.recordings_dir, SESSION_DATE).meta

    second, _ = live_at(tmp_path, "10:20", stream_until=time(10, 30))  # the "restart"
    await second.run(stop_at=ts("10:30") + timedelta(seconds=2))
    source = ReplaySource.for_date(second.recordings_dir, SESSION_DATE)

    assert source.meta.started_at == meta_1.started_at
    assert source.meta.backfilled_until == meta_1.backfilled_until
    replay = ReplaySession.from_source(source)
    assert replay.first_minute == first_eval_minute(source.meta.session_window(), meta_1.backfilled_until)
    assert replay.first_minute <= ts("10:01")  # not pushed forward to the restart time (10:20)
