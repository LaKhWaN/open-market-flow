"""A mid-session scoring edit applies from the next minute, and a replay using the recorded
config_changes.jsonl reproduces every live snapshot (spec: point-in-time correct, nothing repaints)."""

from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path

from omf.adapters.fake import FakeAdapter
from omf.config.live import ScoringConfigStore
from omf.config.schema import BoardConfig, ScoringConfig
from omf.engine.snapshot import EngineInput, build_snapshot
from omf.engine.types import MarketSnapshot
from omf.market_calendar.clock import ManualClock
from omf.models import Candle, DayContext, UniverseMember
from omf.recorder.config_changes import CONFIG_CHANGES_FILE, append_scoring_changes
from omf.runtime.scoring_switch import ScoringSwitch, ScoringTimeline
from tests.fixtures.synthetic import make_day_context, make_member, ts

D = date(2026, 1, 6)
EDIT_AFTER = ts("10:30", D)
NEW = ScoringConfig(board=BoardConfig(size=1, highlight_top_n=1))
Day = tuple[list[UniverseMember], dict[str, DayContext], dict[str, list[Candle]]]


async def _fake_day() -> Day:
    adapter = FakeAdapter(ManualClock(ts("15:31", D)))
    universe: list[UniverseMember] = []
    contexts: dict[str, DayContext] = {}
    candles: dict[str, list[Candle]] = {}
    for stock in adapter.stocks:
        key = f"NSE_EQ|{stock.symbol}"
        daily = await adapter.get_daily_history(key, D - timedelta(days=50), D)
        adr = sum(c.high - c.low for c in daily) / len(daily)
        universe.append(make_member(stock.symbol, sector=stock.sector, with_future=False))
        contexts[stock.symbol] = make_day_context(
            stock.symbol,
            adr=adr,
            prev_close=daily[-1].close,
            prev_high=daily[-1].high,
            prev_low=daily[-1].low,
            session_date=D,
        )
        candles[key] = await adapter.get_intraday_history(key)
    return universe, contexts, candles


def _run(
    day: Day, config_for: Callable[[datetime], tuple[ScoringConfig, str]]
) -> tuple[list[str], list[str], list[MarketSnapshot]]:
    universe, contexts, candles = day
    previous: MarketSnapshot | None = None
    jsons: list[str] = []
    hashes: list[str] = []
    snaps: list[MarketSnapshot] = []
    for i in range(105):  # 09:16 … 11:00
        t = ts("09:16", D) + timedelta(minutes=i)
        config, config_hash = config_for(t)
        snap = build_snapshot(
            EngineInput(
                t=t,
                universe=universe,
                day_context=contexts,
                candles_1m=candles,
                futures_1m={},
                previous=previous,
                config=config,
                mode="live",  # same mode both runs: we compare config handling
            )
        )
        jsons.append(snap.model_dump_json())
        hashes.append(config_hash)
        snaps.append(snap)
        previous = snap
    return jsons, hashes, snaps


async def test_mid_session_edit_replays_identically(tmp_path: Path) -> None:
    day = await _fake_day()
    store = ScoringConfigStore(ScoringConfig())
    switch = ScoringSwitch(*store.current())
    store.add_listener(switch.schedule)
    old_hash = store.current()[1]
    edited = False

    def live_config(t: datetime) -> tuple[ScoringConfig, str]:
        nonlocal edited
        if t > EDIT_AFTER and not edited:  # the user saved during minute 10:30
            store.replace(NEW)
            edited = True
        result = switch.for_minute(t)
        append_scoring_changes(tmp_path, switch.drain_changes())
        return result

    live_json, live_hashes, live_snaps = _run(day, live_config)

    split = 75  # index of 10:31
    assert set(live_hashes[:split]) == {old_hash}
    assert set(live_hashes[split:]) == {store.current()[1]} != {old_hash}
    assert all(len(s.bullish) <= 1 and len(s.bearish) <= 1 for s in live_snaps[split:])
    assert len((tmp_path / CONFIG_CHANGES_FILE).read_text(encoding="utf-8").splitlines()) == 2

    timeline = ScoringTimeline.load(tmp_path)
    assert timeline is not None
    replay_json, replay_hashes, _ = _run(day, timeline.for_minute)
    assert replay_hashes == live_hashes
    assert replay_json == live_json
