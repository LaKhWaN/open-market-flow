from datetime import timedelta
from pathlib import Path

import pytest

from omf.config.schema import ScoringConfig
from omf.recorder.replay import ReplaySource
from omf.runtime.engine_host import EngineHost
from omf.runtime.events import SnapshotEvent
from omf.runtime.replay_session import (
    NoActiveReplay,
    ReplayError,
    ReplayManager,
    ReplayNotFound,
    ReplaySession,
    first_eval_minute,
)
from tests.fixtures.synthetic import SESSION_DATE, ts
from tests.unit.runtime.helpers import SESSION, market, write_recording


class FakeSleep:
    def __init__(self) -> None:
        self.calls: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


def open_session(tmp_path: Path, sleep: FakeSleep | None = None) -> ReplaySession:
    write_recording(tmp_path, market(30))
    return ReplaySession.from_source(
        ReplaySource.for_date(tmp_path, SESSION_DATE), sleep=sleep or FakeSleep()
    )


def test_first_eval_minute_rule() -> None:
    assert first_eval_minute(SESSION, None) == ts("09:16")
    assert first_eval_minute(SESSION, ts("09:15")) == ts("09:16")
    assert first_eval_minute(SESSION, ts("10:30")) == ts("10:30")


async def test_open_shows_first_minute_in_replay_mode(tmp_path: Path) -> None:
    session = open_session(tmp_path)
    await session.open()
    state = session.replay_state()
    assert (state.minute, state.first_minute, state.last_minute, state.playing) == (
        "09:16",
        "09:16",
        "09:45",
        False,
    )
    assert session.state.latest is not None and session.state.latest.mode == "replay"


async def test_seek_equals_live_engine_output_except_mode(tmp_path: Path) -> None:
    session = open_session(tmp_path)
    await session.open()
    await session.seek(ts("09:40"))
    m = market(30)
    host = EngineHost(m.universe, m.contexts, mode="live", session=m.session)
    host.add_candles(m.candles)
    live = host.snapshot_at(ts("09:40"), ScoringConfig())
    replayed = session.state.latest
    assert replayed is not None
    assert replayed.model_dump(exclude={"mode"}) == live.model_dump(exclude={"mode"})


async def test_seek_backwards_moves_latest_back(tmp_path: Path) -> None:
    session = open_session(tmp_path)
    await session.open()
    await session.seek(ts("09:40"))
    await session.seek(ts("09:20"))
    assert session.state.latest is not None and session.state.latest.as_of == ts("09:20")
    assert session.replay_state().minute == "09:20"


async def test_seek_outside_range_rejected(tmp_path: Path) -> None:
    session = open_session(tmp_path)
    await session.open()
    with pytest.raises(ReplayError):
        await session.seek(ts("09:15"))
    with pytest.raises(ReplayError):
        await session.seek(ts("09:46"))


async def test_step_and_end_of_day(tmp_path: Path) -> None:
    session = open_session(tmp_path)
    await session.open()
    await session.step()
    assert session.replay_state().minute == "09:17"
    await session.seek(ts("09:45"))
    await session.step()  # at the end: stays
    assert session.replay_state().minute == "09:45"


async def test_play_runs_to_end_with_speed_interval(tmp_path: Path) -> None:
    sleep = FakeSleep()
    session = open_session(tmp_path, sleep)
    await session.open()
    sub = session.subscribe()
    session.set_speed(60)
    session.play()
    assert session._task is not None
    await session._task
    assert session.replay_state().minute == "09:45"
    assert session.replay_state().playing is False
    assert set(sleep.calls) == {1.0} and len(sleep.calls) == 29
    seen = []
    while not sub.queue.empty():
        event = sub.queue.get_nowait()
        if isinstance(event, SnapshotEvent):
            seen.append(event.snapshot.as_of)
    assert seen[-1] == ts("09:45")


def test_speed_limits(tmp_path: Path) -> None:
    session = open_session(tmp_path)
    for bad in (0.1, 0.49, 61, float("nan")):
        with pytest.raises(ReplayError):
            session.set_speed(bad)
    session.set_speed(0.5)
    session.set_speed(60)


async def test_manager_lifecycle(tmp_path: Path) -> None:
    write_recording(tmp_path, market(30))
    manager = ReplayManager(tmp_path, sleep=FakeSleep())
    assert [s.date for s in manager.sessions()] == [SESSION_DATE]
    with pytest.raises(NoActiveReplay):
        await manager.control("play")
    with pytest.raises(ReplayNotFound):
        await manager.start(SESSION_DATE - timedelta(days=1))
    state = await manager.start(SESSION_DATE, speed=2)
    assert state.speed == 2 and state.minute == "09:16"
    state = await manager.control("seek", minute="09:30")
    assert state.minute == "09:30"
    state = await manager.control("speed", speed=10)
    assert state.speed == 10
    with pytest.raises(ReplayError):
        await manager.control("seek")  # minute required
    with pytest.raises(ReplayError):
        await manager.control("seek", minute="9h30")
    final = await manager.control("stop")
    assert final.playing is False and manager.current is None
