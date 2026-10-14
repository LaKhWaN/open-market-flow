"""Review finding 2: an exception while preparing/starting the day must not kill the live task for good."""

from datetime import time, timedelta
from pathlib import Path

from omf.adapters.base import AdapterError
from omf.recorder.replay import ReplaySource
from tests.fixtures.synthetic import SESSION_DATE, ts
from tests.unit.runtime.test_live import live_at


async def test_day_setup_failure_is_retried_and_the_session_still_records(tmp_path: Path) -> None:
    live, _clock = live_at(tmp_path, "08:50", stream_until=time(9, 30))
    real = live.adapter.get_instruments
    calls = {"n": 0}

    async def flaky() -> list[object]:
        calls["n"] += 1
        if calls["n"] <= 2:
            raise AdapterError("instrument download failed")
        return await real()

    live.adapter.get_instruments = flaky  # type: ignore[method-assign]
    await live.run(stop_at=ts("09:30") + timedelta(seconds=2))

    assert calls["n"] >= 3  # failed twice, then succeeded
    snapshots = list(ReplaySource.for_date(live.recordings_dir, SESSION_DATE).snapshots())
    assert snapshots, "the session recorded after the retries"
    assert live.last_error is None  # cleared once the day started


async def test_persistent_failure_is_reported_not_swallowed(tmp_path: Path) -> None:
    live, _clock = live_at(tmp_path, "08:50", stream_until=time(9, 30))

    async def broken() -> list[object]:
        raise AdapterError("instrument download failed")

    live.adapter.get_instruments = broken  # type: ignore[method-assign]
    await live.run(stop_at=ts("09:00"))
    assert live.last_error is not None and "instrument download failed" in live.last_error
