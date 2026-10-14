from datetime import time, timedelta
from pathlib import Path

from omf.config.loader import EnvSettings
from omf.market_calendar.calendar import TradingCalendar
from omf.market_calendar.clock import ManualClock
from omf.runtime.freshness import compute_freshness
from omf.runtime.live import LiveSession
from tests.fixtures.synthetic import ts
from tests.unit.runtime.helpers import ClockedFakeAdapter, ClockSleep, cfg_in


class ObservingSleep(ClockSleep):
    """Advances the clock like ClockSleep and records the freshness badge right after each sleep."""

    def __init__(self, clock: ManualClock) -> None:
        super().__init__(clock)
        self.live: LiveSession | None = None
        self.badges: list[str] = []

    async def __call__(self, seconds: float) -> None:
        await super().__call__(seconds)
        assert self.live is not None
        st = self.live.state
        self.badges.append(
            compute_freshness(
                now=self.clock.now(),
                replay=False,
                session=st.session,
                is_holiday=st.is_holiday,
                last_tick_at=st.last_tick_at,
                stale_after_seconds=15,
            )
        )


def make_live(
    tmp_path: Path,
    clock: ManualClock,
    adapter: ClockedFakeAdapter,
    sleep: ClockSleep,
    delays: tuple[float, ...],
) -> LiveSession:
    cfg = cfg_in(tmp_path)
    return LiveSession(
        cfg,
        EnvSettings(),
        adapter,
        clock,
        calendar=TradingCalendar(cfg.calendar, cfg.app.session),
        sleep=sleep,
        timer_interval=0.01,
        reconnect_delays=delays,
    )


async def test_stream_error_reconnects_and_status_recovers(tmp_path: Path) -> None:
    """Review Focus 3."""
    clock = ManualClock(ts("10:00"))
    adapter = ClockedFakeAdapter(clock, fail_after=(150,), stream_until=time(10, 6))
    sleep = ObservingSleep(clock)
    live = make_live(tmp_path, clock, adapter, sleep, (20.0,))
    sleep.live = live
    await live.run(stop_at=ts("10:06") + timedelta(seconds=2))
    assert adapter.stream_calls == 2 and live.reconnects == 1
    assert sleep.badges == ["STALE"]  # 20 s without ticks during the reconnect wait
    assert live.closing is not None and live.closing.snapshot.as_of == ts("10:06")
    st = live.state
    badge = compute_freshness(
        now=clock.now(),
        replay=False,
        session=st.session,
        is_holiday=False,
        last_tick_at=st.last_tick_at,
        stale_after_seconds=15,
    )
    assert badge == "LIVE"


async def test_backoff_grows_until_ticks_flow(tmp_path: Path) -> None:
    clock = ManualClock(ts("10:00"))
    adapter = ClockedFakeAdapter(clock, fail_after=(0, 0, 0), stream_until=time(10, 2))
    sleep = ClockSleep(clock)
    live = make_live(tmp_path, clock, adapter, sleep, (1.0, 2.0, 5.0, 10.0))
    await live.run(stop_at=ts("10:02") + timedelta(seconds=2))
    assert sleep.calls == [1.0, 2.0, 5.0]
    assert adapter.stream_calls == 4


async def test_feed_errors_never_crash_the_session(tmp_path: Path) -> None:
    clock = ManualClock(ts("10:00"))
    adapter = ClockedFakeAdapter(clock, fail_after=(10, 10, 10, 10), stream_until=time(10, 3))
    live = make_live(tmp_path, clock, adapter, ClockSleep(clock), (1.0,))
    await live.run(stop_at=ts("10:03") + timedelta(seconds=2))
    assert live.reconnects == 4
    assert live.closing is not None
