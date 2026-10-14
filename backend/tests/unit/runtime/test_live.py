from datetime import date, time, timedelta
from pathlib import Path

from omf.config.loader import EnvSettings
from omf.config.schema import CalendarConfig, Holiday, ScoringConfig, YearCalendar
from omf.engine.types import MarketSnapshot
from omf.market_calendar.calendar import TradingCalendar
from omf.market_calendar.clock import ManualClock
from omf.recorder.replay import ReplaySource
from omf.runtime.engine_host import EngineHost
from omf.runtime.events import SnapshotEvent
from omf.runtime.fake_clock import FAKE_SESSION_DATE
from omf.runtime.freshness import compute_freshness
from omf.runtime.live import LiveSession, build_live_session
from omf.timeutil import at
from tests.fixtures.synthetic import SESSION_DATE, ts
from tests.unit.runtime.helpers import ClockedFakeAdapter, ClockSleep, cfg_in, market, write_recording


def live_at(
    tmp_path: Path,
    start: str,
    *,
    d: date = SESSION_DATE,
    stream_until: time | None = None,
    calendar_cfg: CalendarConfig | None = None,
) -> tuple[LiveSession, ManualClock]:
    cfg = cfg_in(tmp_path)
    clock = ManualClock(ts(start, d))
    adapter = ClockedFakeAdapter(clock, stream_until=stream_until)
    calendar = TradingCalendar(calendar_cfg or cfg.calendar, cfg.app.session)
    live = LiveSession(
        cfg,
        EnvSettings(),
        adapter,
        clock,
        calendar=calendar,
        sleep=ClockSleep(clock),
        fake=False,
        timer_interval=0.01,
    )
    return live, clock


def freshness(live: LiveSession, clock: ManualClock) -> str:
    st = live.state
    return compute_freshness(
        now=clock.now(),
        replay=False,
        session=st.session,
        is_holiday=st.is_holiday,
        last_tick_at=st.last_tick_at,
        stale_after_seconds=15,
    )


async def test_start_before_open_waits_then_records(tmp_path: Path) -> None:
    live, clock = live_at(tmp_path, "09:10", stream_until=time(9, 30))
    await live.run(stop_at=ts("09:30") + timedelta(seconds=2))
    source = ReplaySource.for_date(live.recordings_dir, SESSION_DATE)
    lines = list(source.snapshots())
    assert [MarketSnapshot.model_validate_json(x).as_of for x in lines] == [
        ts("09:16") + timedelta(minutes=i) for i in range(15)
    ]
    assert source.has_ticks()
    assert live.closing is not None and live.closing.snapshot.as_of == ts("09:30")
    assert live.runner is None


async def test_mid_session_start_first_snapshot_has_rank_changes(tmp_path: Path) -> None:
    live, clock = live_at(tmp_path, "10:00", stream_until=time(10, 3))
    clock.advance(20)  # start mid-minute: 10:00:20
    sub = live.events.subscribe()
    await live.run(stop_at=ts("10:03") + timedelta(seconds=2))
    snaps: list[MarketSnapshot] = []
    while not sub.queue.empty():
        event = sub.queue.get_nowait()
        if isinstance(event, SnapshotEvent):
            snaps.append(event.snapshot)
    assert [s.as_of for s in snaps] == [ts("10:00"), ts("10:01"), ts("10:02"), ts("10:03")]
    first = snaps[0]
    rows = first.bullish + first.bearish
    assert rows, "fake trend names must be on the boards by 10:00"
    assert any(r.rank_change is not None for r in rows)
    meta = ReplaySource.for_date(live.recordings_dir, SESSION_DATE).meta
    assert meta.backfilled_until == ts("10:00")


async def test_closed_day_serves_last_recorded_session(tmp_path: Path) -> None:
    live, _ = live_at(tmp_path, "11:00", d=date(2026, 1, 10))  # Saturday
    m = market(30)
    host = EngineHost(m.universe, m.contexts, mode="live", session=m.session)
    host.add_candles(m.candles)
    lines = tuple(
        host.snapshot_at(ts("09:16") + timedelta(minutes=i), ScoringConfig()).model_dump_json()
        for i in range(30)
    )
    write_recording(live.recordings_dir, m, snapshots=lines)
    await live.run(stop_at=at(date(2026, 1, 10), time(11, 0)))
    snap = live.latest_snapshot()
    assert snap is not None and snap.as_of == ts("09:45")
    assert live.state.session is None and live.state.is_holiday is False
    detail = await live.detail("UPP")
    assert detail.symbol == "UPP" and detail.as_of == ts("09:45")


async def test_holiday_label(tmp_path: Path) -> None:
    holiday = date(2026, 1, 6)
    cal = CalendarConfig(years={2026: YearCalendar(holidays=[Holiday(date=holiday, name="Test holiday")])})
    live, clock = live_at(tmp_path, "11:00", d=holiday, calendar_cfg=cal)
    await live.run(stop_at=clock.now())
    assert live.state.is_holiday is True
    assert freshness(live, clock) == "HOLIDAY"


async def test_runner_detail_requires_existing_minute(tmp_path: Path) -> None:
    live, _ = live_at(tmp_path, "09:10", stream_until=time(9, 20))
    await live.run(stop_at=ts("09:20") + timedelta(seconds=2))
    assert live.closing is not None and live.runner is None
    detail = await live.detail(live.members()[0].symbol)
    assert detail.as_of == ts("09:20")


def test_build_live_session_fake_mode(tmp_path: Path) -> None:
    cfg = cfg_in(tmp_path, broker="fake")
    live = build_live_session(cfg, EnvSettings())
    now = live.clock.now()
    assert now.date() == FAKE_SESSION_DATE and time(10, 15) <= now.time() < time(10, 16)
    assert live.recordings_dir == tmp_path / "var" / "fake" / "recordings"
    assert live.adapter.name == "fake"
