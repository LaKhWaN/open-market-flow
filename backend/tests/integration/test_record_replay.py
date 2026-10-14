"""Phase 1 acceptance: record a synthetic session, replay it, get identical candles."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from pathlib import Path

from omf.adapters.fake import FakeAdapter
from omf.candles.aggregate import aggregate_5m
from omf.candles.backfill import Backfill, backfill_intraday
from omf.candles.builder import CandleBuilder
from omf.config.loader import EnvSettings, LoadedConfig, default_config_dir, load_config
from omf.config.schema import PathsConfig
from omf.history.store import HistoryStore
from omf.market_calendar.clock import ManualClock
from omf.models import Candle, Tick
from omf.prepare import PreparedDay, prepare_day
from omf.recorder.meta import RecordingMeta
from omf.recorder.replay import ReplaySource
from omf.recorder.writer import RecordingWriter
from omf.timeutil import at
from tests.fixtures.synthetic import SESSION_DATE

D = SESSION_DATE
END = at(D, time(10, 15))  # stream_until: one hour of session keeps the test fast


def _key(c: Candle) -> tuple[datetime, str]:
    return (c.ts, c.instrument_key)


def _config(tmp_path: Path) -> LoadedConfig:
    base = load_config(default_config_dir(), env=EnvSettings(omf_broker="fake"))
    var = tmp_path / "var"
    paths = PathsConfig(data_dir=var, recordings_dir=var / "recordings", db_path=var / "omf.duckdb")
    return replace(base, app=base.app.model_copy(update={"paths": paths}))


async def _prepare(tmp_path: Path, adapter: FakeAdapter, cfg: LoadedConfig) -> PreparedDay:
    with HistoryStore(tmp_path / "history.duckdb") as store:
        return await prepare_day(adapter, cfg, D, store=store)


async def _record_live(
    adapter: FakeAdapter,
    prepared: PreparedDay,
    cfg: LoadedConfig,
    recordings_dir: Path,
    *,
    started_at: datetime,
    backfill: Backfill | None = None,
) -> list[Candle]:
    """What Plan 04's LiveSession does, minus the engine: seed, stream, build, record."""
    meta = RecordingMeta.from_prepared(prepared, cfg, broker="fake", started_at=started_at)
    builder = CandleBuilder(prepared.session, meta.grace_seconds)
    candles: list[Candle] = []
    with RecordingWriter(recordings_dir, meta, flush_interval_seconds=60) as writer:
        if backfill is not None:
            seeded = backfill.all_candles()
            builder.seed(seeded, until=backfill.until)
            writer.update_meta(backfilled_until=backfill.until)
            candles.extend(seeded)
        async for event in adapter.stream(prepared.instrument_keys):
            if not isinstance(event, Tick):
                continue
            candles.extend(builder.advance(event.received_ts))
            accepted = builder.on_tick(event)
            writer.write_ticks([accepted])
            writer.maybe_flush(accepted.received_ts)
        candles.extend(builder.advance(END + timedelta(seconds=meta.grace_seconds)))
        writer.write_candles(candles)
    return sorted(candles, key=_key)


def _replay(recordings_dir: Path) -> list[Candle]:
    """What Plan 04's ReplaySession does, minus the engine."""
    source = ReplaySource.for_date(recordings_dir, D)
    builder = CandleBuilder(source.meta.session_window(), source.meta.grace_seconds)
    seeded = source.seed_candles()
    builder.seed(seeded, until=source.meta.backfilled_until)
    candles = list(seeded)
    for tick in source.ticks():
        candles.extend(builder.advance(tick.received_ts))
        builder.on_tick(tick)
    candles.extend(builder.advance(END + timedelta(seconds=source.meta.grace_seconds)))
    return sorted(candles, key=_key)


def _five_minute(candles: Sequence[Candle]) -> dict[str, list[Candle]]:
    by_key: dict[str, list[Candle]] = defaultdict(list)
    for candle in candles:
        by_key[candle.instrument_key].append(candle)
    return {key: aggregate_5m(series, END) for key, series in sorted(by_key.items())}


def _ohlcv(candles: Sequence[Candle]) -> list[tuple[datetime, float, float, float, float, int]]:
    return [(c.ts, c.open, c.high, c.low, c.close, c.volume) for c in candles]


async def test_recorded_session_replays_to_identical_candles(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    clock = ManualClock(at(D, time(9, 15)))
    adapter = FakeAdapter(clock, stream_until=time(10, 15))
    prepared = await _prepare(tmp_path, adapter, cfg)
    recordings = tmp_path / "recordings"

    live = await _record_live(adapter, prepared, cfg, recordings, started_at=clock.now())
    assert len(live) == 60 * len(prepared.instrument_keys)  # every key, every minute 09:15..10:14

    replayed = _replay(recordings)
    assert replayed == live
    assert ReplaySource.for_date(recordings, D).recorded_candles() == live
    assert _five_minute(replayed) == _five_minute(live)
    assert all(len(series) == 12 for series in _five_minute(live).values())  # 09:15..10:10 buckets

    clock.set(END)  # the broker's own 1m candles for the same hour
    for key in prepared.instrument_keys[:4]:  # two equities and their futures
        ours = [c for c in live if c.instrument_key == key]
        broker = [c for c in await adapter.get_intraday_history(key) if c.ts < END]
        assert _ohlcv(ours) == _ohlcv(broker)


async def test_mid_session_start_matches_full_day(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    full_clock = ManualClock(at(D, time(9, 15)))
    full_adapter = FakeAdapter(full_clock, stream_until=time(10, 15))
    prepared = await _prepare(tmp_path, full_adapter, cfg)
    full = await _record_live(full_adapter, prepared, cfg, tmp_path / "full", started_at=full_clock.now())

    mid_clock = ManualClock(at(D, time(9, 47, 30)))
    mid_adapter = FakeAdapter(mid_clock, stream_until=time(10, 15))
    backfill = await backfill_intraday(
        mid_adapter, prepared.instrument_keys, mid_clock.now(), prepared.session
    )
    assert backfill.until == at(D, time(9, 47))
    assert backfill.failed == {}
    mid = await _record_live(
        mid_adapter, prepared, cfg, tmp_path / "mid", started_at=mid_clock.now(), backfill=backfill
    )

    assert len({_key(c) for c in mid}) == len(mid)  # no duplicate (key, minute)
    assert mid == full  # includes volume of 09:47, the first streamed minute

    source = ReplaySource.for_date(tmp_path / "mid", D)
    assert source.meta.backfilled_until == at(D, time(9, 47))
    assert len(source.seed_candles()) == 32 * len(prepared.instrument_keys)  # 09:15..09:46
    assert _replay(tmp_path / "mid") == full


async def test_replay_without_ticks_falls_back_to_recorded_candles(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    cfg = replace(
        cfg,
        app=cfg.app.model_copy(update={"recording": cfg.app.recording.model_copy(update={"ticks": False})}),
    )
    clock = ManualClock(at(D, time(9, 15)))
    adapter = FakeAdapter(clock, stream_until=time(9, 30))
    prepared = await _prepare(tmp_path, adapter, cfg)
    recordings = tmp_path / "recordings"
    live = await _record_live(adapter, prepared, cfg, recordings, started_at=clock.now())
    live = [c for c in live if c.ts < at(D, time(9, 30))]

    source = ReplaySource.for_date(recordings, D)
    assert source.has_ticks() is False
    assert list(source.ticks()) == []
    assert source.recorded_candles() == live
    assert source.minutes() == 15


def test_session_date_is_a_fake_trading_day() -> None:
    assert D == date(2026, 1, 5) and D.weekday() == 0  # guards the fixture assumption used above
