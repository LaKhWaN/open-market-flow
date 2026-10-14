from datetime import timedelta

import pytest

import omf.runtime.engine_host as engine_host_module
from omf.adapters.base import ConnectionEvent, MarketStatusEvent
from omf.candles.builder import CandleBuilder
from omf.config.schema import ScoringConfig
from omf.engine.snapshot import EngineInput
from omf.engine.types import MarketSnapshot
from omf.market_calendar.calendar import REGULAR, SessionWindow
from omf.market_calendar.clock import ManualClock
from omf.models import Tick
from omf.runtime.engine_host import EngineHost
from omf.runtime.events import SnapshotEvent, StatusEvent
from omf.runtime.runner import SessionRunner
from tests.fixtures.synthetic import SESSION_DATE, make_tick, ts
from tests.unit.runtime.helpers import SESSION, MemoryRecorder, market, tick_stream

GRACE = 2.0
SHORT = SessionWindow(SESSION_DATE, ts("09:15"), ts("09:25"), None, REGULAR)


def make_runner(session: SessionWindow = SESSION, recorder: MemoryRecorder | None = None) -> SessionRunner:
    m = market(1)
    host = EngineHost(m.universe, m.contexts, mode="live", session=session)
    return SessionRunner(
        "live",
        host,
        session,
        scoring=ScoringConfig(),
        grace_seconds=GRACE,
        first_eval=session.open + timedelta(minutes=1),
        clock=ManualClock(ts("09:00")),
        builder=CandleBuilder(session, GRACE),
        recorder=recorder,
    )


async def feed(runner: SessionRunner, ticks: list[Tick]) -> None:
    for t in ticks:
        await runner.process_event(t)


async def test_minute_is_evaluated_only_after_grace() -> None:
    runner = make_runner()
    await feed(runner, [t for t in tick_stream(minutes=1)])
    assert await runner.evaluate_due(ts("09:16") + timedelta(seconds=1.9)) == []
    snaps = await runner.evaluate_due(ts("09:16") + timedelta(seconds=2))
    assert [s.as_of for s in snaps] == [ts("09:16")]
    assert runner.state.latest is not None and runner.state.latest.as_of == ts("09:16")


async def test_ticks_drive_evaluation_and_boards() -> None:
    runner = make_runner()
    await feed(runner, tick_stream(minutes=10))
    await runner.evaluate_due(ts("09:25") + timedelta(seconds=2))
    assert sorted(runner.state.snapshots) == [ts("09:16") + timedelta(minutes=i) for i in range(10)]
    latest = runner.state.latest
    assert latest is not None
    assert [r.symbol for r in latest.bullish] == ["UPP"]
    assert [r.symbol for r in latest.bearish] == ["DWN"]


async def test_last_evaluation_is_session_close() -> None:
    runner = make_runner(SHORT)
    await feed(runner, tick_stream(minutes=10))
    await runner.finish(ts("09:40"))
    assert max(runner.state.snapshots) == ts("09:25")
    assert runner.next_eval is None


async def test_recorder_gets_effective_ticks_candles_and_snapshots() -> None:
    rec = MemoryRecorder()
    runner = make_runner(recorder=rec)
    await feed(runner, tick_stream(minutes=3))
    await runner.finish(ts("09:18") + timedelta(seconds=2))
    assert len(rec.ticks) == 27
    assert {c.ts for c in rec.candles} == {ts("09:15"), ts("09:16"), ts("09:17")}
    assert len(rec.snapshots) == 3
    assert MarketSnapshot.model_validate_json(rec.snapshots[-1]).as_of == ts("09:18")
    assert rec.flushes == 1


async def test_queued_tick_during_evaluation_matches_replay_order() -> None:
    """Review Focus 1: a tick received before t+grace but processed after the timer evaluated t."""
    rec = MemoryRecorder()
    live = make_runner(recorder=rec)
    ticks = tick_stream(minutes=1)
    straggler = make_tick(
        ts("09:15") + timedelta(seconds=59.9), 100.9, key="NSE_EQ|UPP", volume_today=99_999, delay_ms=1800
    )  # received 09:16:01.7 (< 09:16:02)
    await feed(live, ticks)
    await live.evaluate_due(ts("09:16") + timedelta(seconds=2))  # timer fires first
    await live.process_event(straggler)  # dequeued after the evaluation
    await live.finish(ts("09:17") + timedelta(seconds=2))
    assert live._builder is not None and live._builder.late_ticks == 1

    replay = make_runner()
    for t in sorted(rec.ticks, key=lambda x: x.received_ts):  # recorded effective ticks, replay order
        await replay.process_event(t)
    await replay.finish(ts("09:17") + timedelta(seconds=2))
    assert replay._builder is not None and replay._builder.late_ticks == 1
    live_json = [live.state.snapshots[k].model_dump_json() for k in sorted(live.state.snapshots)]
    replay_json = [replay.state.snapshots[k].model_dump_json() for k in sorted(replay.state.snapshots)]
    assert live_json == replay_json


async def test_subscribers_get_snapshots_and_status() -> None:
    runner = make_runner()
    sub = runner.subscribe()
    await runner.process_event(ConnectionEvent(received_ts=ts("09:14"), state="connected", detail="x"))
    await runner.process_event(MarketStatusEvent(received_ts=ts("09:14"), segment_status={"NSE_EQ": "open"}))
    await feed(runner, tick_stream(minutes=1))
    await runner.evaluate_due(ts("09:16") + timedelta(seconds=2))
    events = [await sub.__anext__() for _ in range(3)]
    assert isinstance(events[0], StatusEvent) and events[0].reason == "connection"
    assert isinstance(events[1], StatusEvent) and events[1].reason == "market_status"
    assert isinstance(events[2], SnapshotEvent) and events[2].snapshot.as_of == ts("09:16")
    assert runner.state.connection == "connected"
    assert runner.state.market_message == "NSE_EQ: open"
    assert runner.state.last_tick_at is not None


async def test_unattributable_engine_failure_skips_minute(monkeypatch: pytest.MonkeyPatch) -> None:
    real = engine_host_module.build_snapshot
    calls = {"n": 0}

    def sometimes(inp: EngineInput) -> MarketSnapshot:
        if inp.t == ts("09:17") and inp.previous is not None:
            calls["n"] += 1
            raise RuntimeError("transient")
        return real(inp)

    monkeypatch.setattr(engine_host_module, "build_snapshot", sometimes)
    runner = make_runner()
    await feed(runner, tick_stream(minutes=4))
    await runner.finish(ts("09:19") + timedelta(seconds=2))
    assert ts("09:17") not in runner.state.snapshots
    assert {ts("09:16"), ts("09:18"), ts("09:19")} <= set(runner.state.snapshots)
