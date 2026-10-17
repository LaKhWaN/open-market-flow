"""Rebuild a finished session from the broker's 1-minute history into a normal recording.

Used by `omf backfill-day` to look at a day the app was not running for. The result replays and
serves the closing board like any recording, but it has no ticks: candles come from the broker's
history instead of being built live, so `verify-recording` has nothing to check it against.
"""

from __future__ import annotations

import asyncio
import shutil
from collections.abc import Callable, Mapping
from concurrent.futures import Executor
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from omf import __version__
from omf.adapters.base import AdapterError, MarketDataAdapter, MinuteHistory
from omf.adapters.factory import build_adapter
from omf.adapters.fake import FakeAdapter
from omf.config.loader import EnvSettings, LoadedConfig
from omf.history.store import HistoryStore
from omf.market_calendar.calendar import SessionWindow, TradingCalendar
from omf.market_calendar.clock import Clock, WallClock
from omf.models import Candle
from omf.prepare import PreparedDay, load_prepared, prepare_day, prepared_path, save_prepared
from omf.recorder.layout import RecordingPaths
from omf.recorder.meta import RecordingMeta, read_meta
from omf.recorder.writer import RecordingWriter
from omf.reference.ban_list import BanList
from omf.runtime.engine_host import EngineHost
from omf.runtime.fake_clock import fake_config
from omf.runtime.runner import SessionRunner
from omf.timeutil import ONE_MINUTE

HISTORY_WARNING = "rebuilt from 1-minute history after the session (omf backfill-day): no ticks recorded"


class BackfillDayError(Exception):
    """The day cannot be backfilled; the message says why and what to do."""


@dataclass(frozen=True)
class BackfillDayResult:
    day_dir: Path
    minutes: int
    stocks: int
    warnings: list[str] = field(default_factory=list)


async def _prepare(
    cfg: LoadedConfig,
    adapter: MarketDataAdapter,
    d: date,
    clock: Clock,
    sectors: Mapping[str, str] | None,
    ban_list: BanList | None,
) -> PreparedDay:
    path = prepared_path(cfg, d)
    if path.is_file():
        return load_prepared(path)
    status = await adapter.ensure_auth()
    if not status.ok:
        raise BackfillDayError(f"broker login needed: {status.message}")
    if ban_list is None and isinstance(adapter, FakeAdapter):
        ban_list = BanList(d, frozenset(), "disabled", None)
    store = HistoryStore(cfg.resolve_path(cfg.app.paths.db_path))
    try:
        prepared = await prepare_day(adapter, cfg, d, store=store, sectors=sectors, ban_list=ban_list)
    finally:
        store.close()
    save_prepared(path, prepared, clock.now())
    return prepared


async def _fetch(
    adapter: MinuteHistory, keys: list[str], d: date, concurrency: int
) -> tuple[list[Candle], list[str]]:
    semaphore = asyncio.Semaphore(concurrency)

    async def one(key: str) -> list[Candle] | str:
        async with semaphore:
            try:
                return await adapter.get_minute_history(key, d)
            except AdapterError as exc:
                return f"{key}: {exc}"

    results = await asyncio.gather(*(one(k) for k in dict.fromkeys(keys)))
    candles = [c for r in results if not isinstance(r, str) for c in r]
    failed = [r for r in results if isinstance(r, str)]
    candles.sort(key=lambda c: (c.ts, c.instrument_key))
    return candles, failed


async def backfill_day(
    cfg: LoadedConfig,
    adapter: MarketDataAdapter,
    d: date,
    *,
    session: SessionWindow | None,
    clock: Clock,
    force: bool = False,
    sectors: Mapping[str, str] | None = None,
    ban_list: BanList | None = None,
    executor: Executor | None = None,
) -> BackfillDayResult:
    if session is None:
        raise BackfillDayError(f"{d.isoformat()} is not a trading day")
    if clock.now() < session.close:
        raise BackfillDayError(
            f"the {d.isoformat()} session is not finished yet (closes {session.close:%H:%M} IST); "
            "while the market is open the live app records it"
        )
    if not isinstance(adapter, MinuteHistory):
        raise BackfillDayError(f"the {adapter.name} adapter cannot fetch 1-minute history for past days")

    recordings_dir = cfg.resolve_path(cfg.app.paths.recordings_dir)
    paths = RecordingPaths.for_date(recordings_dir, d)
    if paths.day_dir.exists():
        existing = read_meta(paths.meta) if paths.meta.is_file() else None
        if existing is not None and existing.source == "live":
            raise BackfillDayError(
                f"{d.isoformat()} already has a live recording with ticks; it is never overwritten"
            )
        if not force:
            raise BackfillDayError(f"{d.isoformat()} is already backfilled; pass --force to rebuild it")
        shutil.rmtree(paths.day_dir)

    prepared = await _prepare(cfg, adapter, d, clock, sectors, ban_list)
    candles, failed = await _fetch(
        adapter, list(prepared.instrument_keys), d, cfg.app.history.fetch_concurrency
    )
    candles = [c for c in candles if session.open <= c.ts and c.ts + ONE_MINUTE <= session.close]
    if not candles:
        detail = f" ({len(failed)} requests failed, e.g. {failed[0]})" if failed else ""
        raise BackfillDayError(f"the broker returned no 1-minute candles for {d.isoformat()}{detail}")

    warnings = [*prepared.warnings, HISTORY_WARNING]
    if failed:
        warnings.append(f"minute_history_failed: {len(failed)} instruments, e.g. {failed[0]}")
    meta = RecordingMeta.from_prepared(
        prepared, cfg, broker=adapter.name, app_version=__version__, started_at=clock.now()
    ).model_copy(
        update={
            "backfilled_until": session.close,
            "record_ticks": False,
            "source": "history",
            "warnings": warnings,
        }
    )
    grace = cfg.app.session.engine_delay_seconds
    host = EngineHost(
        prepared.universe, prepared.day_context, mode="live", session=session, executor=executor
    )
    with RecordingWriter(recordings_dir, meta) as writer:
        runner = SessionRunner(
            "live",
            host,
            session,
            scoring=cfg.scoring,
            grace_seconds=grace,
            first_eval=session.open + ONE_MINUTE,
            clock=clock,
            recorder=writer,
        )
        runner.seed(candles, session.close, record=True)
        await runner.finish(session.close + runner.grace)
    return BackfillDayResult(paths.day_dir, len(runner.state.snapshots), len(prepared.universe), warnings)


def latest_finished_session(
    session_for: Callable[[date], SessionWindow | None], now: datetime
) -> date | None:
    """The most recent trading day whose session has closed by `now` (looks back two weeks)."""
    for back in range(15):
        d = now.date() - timedelta(days=back)
        session = session_for(d)
        if session is not None and session.close <= now:
            return d
    return None


async def run_backfill_day(
    cfg: LoadedConfig,
    env: EnvSettings,
    d: date | None,
    *,
    force: bool = False,
    clock: Clock | None = None,
) -> BackfillDayResult:
    """CLI entry: build the configured adapter, pick the day (default: latest finished session), backfill."""
    clock = clock if clock is not None else WallClock()
    adapter = build_adapter(cfg, env, clock)
    sectors: Mapping[str, str] | None = None
    session_for: Callable[[date], SessionWindow | None]
    if isinstance(adapter, FakeAdapter):  # synthetic days live under <data_dir>/fake, like the live app's
        cfg = fake_config(cfg)
        sectors = adapter.sector_map()
        session_for = adapter.session_for
    else:
        session_for = TradingCalendar(cfg.calendar, cfg.app.session).session_for
    day = d if d is not None else latest_finished_session(session_for, clock.now())
    if day is None:
        raise BackfillDayError("no finished trading session in the last two weeks")
    try:
        return await backfill_day(
            cfg, adapter, day, session=session_for(day), clock=clock, force=force, sectors=sectors
        )
    finally:
        aclose = getattr(adapter, "aclose", None)
        if aclose is not None:
            await aclose()
