"""Live trading-day orchestration: prepare → backfill → stream → record (spec §6, §7)."""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import logging
from collections.abc import Awaitable, Callable, Sequence
from concurrent.futures import Executor
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from omf import __version__
from omf.adapters.base import AdapterError, ConnectionEvent, FeedEvent, MarketDataAdapter, QuoteSource
from omf.adapters.factory import build_adapter
from omf.adapters.fake import FakeAdapter
from omf.candles.backfill import Backfill, backfill_intraday
from omf.candles.builder import CandleBuilder
from omf.config.live import ScoringConfigStore
from omf.config.loader import EnvSettings, LoadedConfig
from omf.config.schema import ScoringConfig
from omf.engine.types import FlowSnapshot, MarketSnapshot, StockDetail
from omf.history.store import HistoryStore
from omf.market_calendar.calendar import SessionWindow, TradingCalendar
from omf.market_calendar.clock import Clock, WallClock
from omf.models import Tick, UniverseMember
from omf.prepare import PreparedDay, load_prepared, prepare_day, prepared_path, save_prepared
from omf.recorder.layout import RecordingPaths, list_recordings
from omf.recorder.meta import RecordingMeta, read_meta
from omf.recorder.replay import ReplaySource
from omf.recorder.writer import RecordingWriter
from omf.reference.ban_list import BanList
from omf.runtime.engine_host import EngineHost
from omf.runtime.events import Broadcaster, QuotesEvent, RunnerEvent, StatusEvent
from omf.runtime.fake_clock import FAKE_SESSION_DATE, FAKE_START, FakeSessionClock, fake_config
from omf.runtime.quotes import QuoteBoard
from omf.runtime.replay_session import first_eval_minute
from omf.runtime.runner import SessionRunner
from omf.runtime.scoring_switch import ScoringSwitch
from omf.runtime.state import RunnerState
from omf.timeutil import ONE_MINUTE, at

log = logging.getLogger(__name__)

Sleep = Callable[[float], Awaitable[None]]


class _FeedEnd:
    pass


_FEED_END = _FeedEnd()


class _Refill:
    """Candles re-fetched after a feed outage, delivered through the queue so the single consumer applies them."""

    def __init__(self, backfill: Backfill) -> None:
        self.backfill = backfill


@dataclass(frozen=True)
class ClosingView:
    host: EngineHost
    snapshot: MarketSnapshot
    session_date: date
    scoring: ScoringConfig


def load_closing_view(recordings_dir: Path, *, before: date) -> ClosingView | None:
    """Latest recorded session on or before `before` that has at least one snapshot."""
    if not recordings_dir.is_dir():
        return None
    for d in sorted((x for x in list_recordings(recordings_dir) if x <= before), reverse=True):
        source = ReplaySource.for_date(recordings_dir, d)
        if source.minutes() == 0:  # a session recorded with no candles carries no board worth showing
            continue
        last: str | None = None
        for line in source.snapshots():
            last = line
        if last is None:
            continue
        meta = source.meta
        session = meta.session_window()
        host = EngineHost(meta.members(), meta.contexts(), mode="live", session=session)
        host.add_candles(list(source.recorded_candles()))
        return ClosingView(host, MarketSnapshot.model_validate_json(last), d, meta.scoring_config())
    return None


class LiveSession:
    def __init__(
        self,
        cfg: LoadedConfig,
        env: EnvSettings,
        adapter: MarketDataAdapter,
        clock: Clock,
        *,
        calendar: TradingCalendar,
        executor: Executor | None = None,
        sleep: Sleep = asyncio.sleep,
        fake: bool = False,
        timer_interval: float = 0.5,
        reconnect_delays: Sequence[float] = (1.0, 2.0, 5.0, 10.0, 30.0),
    ) -> None:
        self.cfg = cfg
        self.env = env
        self.adapter = adapter
        self.clock = clock
        self.calendar = calendar
        self.executor = executor
        self.fake = fake
        self._sleep = sleep
        self._timer_interval = timer_interval
        self._reconnect_delays = tuple(reconnect_delays) or (1.0,)
        self._stop = asyncio.Event()
        self.events: Broadcaster[RunnerEvent] = Broadcaster()
        self.idle_state = RunnerState(source="live")
        self.runner: SessionRunner | None = None
        self.closing: ClosingView | None = None
        self.recordings_dir = cfg.resolve_path(cfg.app.paths.recordings_dir)
        self.scoring_store = ScoringConfigStore(cfg.scoring)  # one per app: routes, methodology and runners
        self.reconnects = 0
        self.last_error: str | None = None  # last day-level failure; cleared when a day completes
        self._retry_seconds = 30.0
        self._grace = timedelta(seconds=cfg.app.session.engine_delay_seconds)
        self.quotes = QuoteBoard(cfg.app.market.indices)
        self._quotes_interval = timedelta(seconds=cfg.app.market.quotes_interval_seconds)
        self._quotes_published: datetime | None = None

    # ------------------------------------------------------------ queries

    @property
    def state(self) -> RunnerState:
        return self.runner.state if self.runner is not None else self.idle_state

    def session_for(self, d: date) -> SessionWindow | None:
        if isinstance(self.adapter, FakeAdapter) and self.fake:
            return self.adapter.session_for(d)
        return self.calendar.session_for(d)

    def latest_snapshot(self) -> MarketSnapshot | None:
        if self.runner is not None and self.runner.state.latest is not None:
            return self.runner.state.latest
        return self.closing.snapshot if self.closing is not None else None

    async def detail(self, symbol: str, as_of: datetime | None = None) -> StockDetail:
        runner = self.runner
        if runner is not None and runner.state.latest is not None:
            if as_of is None or as_of in runner.state.snapshots:
                return await runner.detail(symbol, as_of)
        closing = self.closing
        if closing is not None and (as_of is None or as_of == closing.snapshot.as_of):
            return await closing.host.adetail_at(closing.snapshot.as_of, symbol, closing.scoring)
        raise LookupError("no snapshot for that minute")

    async def flow(self, as_of: datetime | None = None) -> FlowSnapshot:
        runner = self.runner
        if runner is not None and runner.state.latest is not None:
            if as_of is None or as_of in runner.state.snapshots:
                return await runner.flow(as_of)
        closing = self.closing
        if closing is not None and (as_of is None or as_of == closing.snapshot.as_of):
            return await closing.host.aflow_at(closing.snapshot)
        raise LookupError("no snapshot for that minute")

    def members(self) -> list[UniverseMember]:
        if self.runner is not None:
            return self.runner.host.members
        if self.closing is not None:
            return self.closing.host.members
        return []

    def stop(self) -> None:
        self._stop.set()

    # --------------------------------------------------------------- loop

    async def _seed_quotes(self) -> None:
        """Index levels over REST so the strip has values before the first tick and after hours."""
        if not isinstance(self.adapter, QuoteSource) or not self.quotes.index_keys:
            return
        try:
            quotes = await self.adapter.get_quotes(self.quotes.index_keys)
        except Exception as exc:  # cosmetic: never let the index strip stop the session
            log.warning("index quotes unavailable (%s)", type(exc).__name__)
            return
        for key, (ltp, prev_close) in quotes.items():
            self.quotes.seed(key, ltp=ltp, prev_close=prev_close)
        self._publish_quotes(force=True)

    def _publish_quotes(self, *, force: bool = False) -> None:
        now = self.clock.now()
        if (
            not force
            and self._quotes_published is not None
            and now - self._quotes_published < self._quotes_interval
        ):
            return
        if self.quotes.take_dirty() or force:
            self._quotes_published = now
            self.events.publish(QuotesEvent(self.quotes.snapshot()))

    async def run(self, *, stop_at: datetime | None = None) -> None:
        await self._seed_quotes()
        while not self._stop.is_set():
            now = self.clock.now()
            today = now.date()
            session = self.session_for(today)
            self.idle_state.session_date = today
            self.idle_state.session = session
            self.idle_state.is_holiday = session is None and self.calendar.holiday(today) is not None
            if session is None or now >= session.close + self._grace:
                self._show_closing(before=today)
                self.events.publish(StatusEvent("day_closed"))
                if stop_at is not None:
                    return
                # the regular open, so special sessions (e.g. Muhurat) still prepare in the morning
                session_cfg = self.cfg.app.session
                wake = at(self._next_trading_day(today), session_cfg.open)
                await self._sleep_until(wake - timedelta(minutes=session_cfg.prepare_lead_minutes))
                continue
            if stop_at is not None and now >= stop_at:
                return
            self._show_closing(before=today - timedelta(days=1))
            try:
                await self._run_day(session, stop_at)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # setup/prepare/feed failures must not end the live task for good
                self.last_error = f"{type(exc).__name__}: {exc}"
                log.exception("live day failed; retrying in %.0f s", self._retry_seconds)
                self.events.publish(StatusEvent("day_error"))
                await self._sleep(self._retry_seconds)
                continue
            self.last_error = None
            if stop_at is not None:  # a bounded run ends with its day (rule 5); never re-run the same day
                return

    def _next_trading_day(self, d: date) -> date:
        if self.fake:
            nxt = d + timedelta(days=1)
            while self.session_for(nxt) is None:
                nxt += timedelta(days=1)
            return nxt
        return self.calendar.next_trading_day(d)

    def _show_closing(self, *, before: date) -> None:
        if self.closing is not None and self.closing.session_date == before:
            return
        view = load_closing_view(self.recordings_dir, before=before)
        if view is not None or self.closing is None:
            self.closing = view
        self.idle_state.latest = self.closing.snapshot if self.closing is not None else None

    async def _sleep_until(self, target: datetime) -> None:
        while not self._stop.is_set():
            remaining = (target - self.clock.now()).total_seconds()
            if remaining <= 0:
                return
            await self._sleep(min(remaining, 30.0))

    async def _prepare(self, d: date) -> PreparedDay:
        path = prepared_path(self.cfg, d)
        if path.is_file():
            return load_prepared(path)
        # ADR window, rollover and similar settings only act here, so prepare reads the live (edited) config.
        prep_cfg = dataclasses.replace(self.cfg, scoring=self.scoring_store.current()[0])
        status = await self.adapter.ensure_auth()
        if not status.ok:  # without a token every history fetch fails and the empty day would be cached
            raise AdapterError(f"broker login needed: {status.message}")
        store = HistoryStore(self.cfg.resolve_path(self.cfg.app.paths.db_path))
        try:
            if isinstance(self.adapter, FakeAdapter):  # synthetic sectors, no network ban list
                prepared = await prepare_day(
                    self.adapter,
                    prep_cfg,
                    d,
                    store=store,
                    sectors=self.adapter.sector_map(),
                    ban_list=BanList(d, frozenset(), "disabled", None),
                )
            else:
                prepared = await prepare_day(self.adapter, prep_cfg, d, store=store)
        finally:
            store.close()
        if not prepared.universe and self.cfg.app.market.kind == "forex":
            # every configured pair is missing at the broker (wrong names?): never cache an empty day
            detail = "; ".join(w for w in prepared.warnings if w.startswith("symbols not offered"))
            raise AdapterError(f"no forex pairs available: {detail or 'no configured symbol matched'}")
        failed = sum(1 for w in prepared.warnings if w.startswith("history_fetch_failed:"))
        if prepared.universe and failed * 2 > len(prepared.instrument_keys):
            raise AdapterError(
                f"history unavailable for {failed} of {len(prepared.instrument_keys)} instruments; not caching"
            )
        no_prev = sum(1 for ctx in prepared.day_context.values() if ctx.prev_close is None)
        if prepared.universe and no_prev * 2 > len(prepared.universe):
            # The broker has not published the previous session yet: retry rather than cache empty boards.
            raise AdapterError(
                f"previous close unavailable for {no_prev} of {len(prepared.universe)} stocks; not caching"
            )
        save_prepared(path, prepared, self.clock.now())
        return prepared

    def _existing_meta(self, d: date) -> RecordingMeta | None:
        path = RecordingPaths.for_date(self.recordings_dir, d).meta
        if not path.is_file():
            return None
        try:
            meta = read_meta(path)
        except Exception:  # unreadable meta from a crashed run: start the day's meta afresh
            log.warning("ignoring unreadable %s", path)
            return None
        return meta if meta.session_date == d else None

    async def _run_day(self, session: SessionWindow, stop_at: datetime | None) -> None:
        d = session.session_date
        prepared = await self._prepare(d)
        await self._sleep_until(session.open - ONE_MINUTE)
        if self._stop.is_set():
            return
        backfill = await backfill_intraday(
            self.adapter,
            prepared.instrument_keys,
            self.clock.now(),
            session,
            concurrency=self.cfg.app.history.fetch_concurrency,
        )
        self.quotes.set_symbols({m.equity.instrument_key: m.symbol for m in prepared.universe})
        meta = RecordingMeta.from_prepared(
            prepared, self.cfg, broker=self.adapter.name, app_version=__version__, started_at=self.clock.now()
        )
        update: dict[str, object] = {
            "backfilled_until": backfill.until,
            "warnings": [*meta.warnings, *_backfill_warnings(backfill)],
        }
        previous_meta = self._existing_meta(d)
        if previous_meta is not None:
            # A restart on the same day must not shrink the replayable range: keep the original
            # start and backfill point, and keep what the earlier run(s) already warned about.
            update["started_at"] = previous_meta.started_at
            update["backfilled_until"] = previous_meta.backfilled_until
            update["warnings"] = list(dict.fromkeys([*previous_meta.warnings, *update["warnings"]]))  # type: ignore[misc]
        meta = meta.model_copy(update=update)
        recording = self.cfg.app.recording
        writer = (
            RecordingWriter(
                self.recordings_dir, meta, flush_interval_seconds=recording.flush_interval_seconds
            )
            if recording.enabled
            else None
        )
        grace = self.cfg.app.session.engine_delay_seconds
        host = EngineHost(
            prepared.universe, prepared.day_context, mode="live", session=session, executor=self.executor
        )
        switch = ScoringSwitch(*self.scoring_store.current())
        unsubscribe = self.scoring_store.add_listener(switch.schedule)
        runner = SessionRunner(
            "live",
            host,
            session,
            scoring=switch,
            grace_seconds=grace,
            first_eval=first_eval_minute(session, backfill.until),
            clock=self.clock,
            builder=CandleBuilder(session, grace),
            recorder=writer,
        )
        runner.events = self.events
        runner.seed(backfill.all_candles(), backfill.until, record=True)
        self.runner = runner
        self.events.publish(StatusEvent("day_started"))
        try:
            await runner.evaluate_due(self.clock.now())
            await self._stream(runner, prepared.instrument_keys, session, stop_at)
        finally:
            now = self.clock.now()
            if stop_at is not None:
                end = stop_at
            elif now >= session.close:
                end = session.close + self._grace
            else:
                end = now
            unsubscribe()
            await runner.finish(end)
            if writer is not None:
                writer.close()
            if runner.state.latest is not None:
                self.closing = ClosingView(host, runner.state.latest, d, self.scoring_store.current()[0])
                self.idle_state.latest = runner.state.latest
            self.idle_state.last_tick_at = runner.state.last_tick_at
            self.runner = None
            self.events.publish(StatusEvent("day_closed"))

    async def _stream(
        self, runner: SessionRunner, keys: Sequence[str], session: SessionWindow, stop_at: datetime | None
    ) -> None:
        queue: asyncio.Queue[FeedEvent | _FeedEnd | _Refill] = asyncio.Queue()
        reader = asyncio.create_task(self._read_feed(keys, queue, session))
        feed_done = False
        try:
            while not self._stop.is_set():
                now = self.clock.now()
                if stop_at is not None and now >= stop_at:
                    break
                if now >= session.close + runner.grace:
                    break
                item: FeedEvent | _FeedEnd | _Refill | None
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=self._timer_interval)
                except TimeoutError:
                    item = None
                while item is not None:
                    if isinstance(item, _FeedEnd):
                        feed_done = True
                    elif isinstance(item, _Refill):  # seed between events: no race with the runner
                        runner.add_gap_candles(item.backfill.all_candles(), record=True)
                    elif isinstance(item, Tick):
                        self.quotes.on_tick(item)
                        if not self.quotes.is_index(item.instrument_key):  # indices: price strip only
                            await runner.process_event(item)
                    else:
                        await runner.process_event(item)
                    item = queue.get_nowait() if not queue.empty() else None
                await runner.evaluate_due(self.clock.now())
                self._publish_quotes()
                if feed_done and stop_at is not None:
                    break
        finally:
            reader.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await reader

    async def _read_feed(
        self,
        keys: Sequence[str],
        queue: asyncio.Queue[FeedEvent | _FeedEnd | _Refill],
        session: SessionWindow,
    ) -> None:
        attempt = 0
        while not self._stop.is_set():
            try:
                async for event in self.adapter.stream([*keys, *self.quotes.index_keys]):
                    queue.put_nowait(event)
                    if isinstance(event, Tick):
                        attempt = 0
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # any feed failure: never crash the session
                name = type(exc).__name__
                log.warning("market data feed failed (%s); reconnecting", name)
                queue.put_nowait(
                    ConnectionEvent(received_ts=self.clock.now(), state="disconnected", detail=name)
                )
            else:
                if isinstance(self.adapter, FakeAdapter):
                    queue.put_nowait(_FEED_END)  # the synthetic feed ends on purpose
                    return
                queue.put_nowait(
                    ConnectionEvent(received_ts=self.clock.now(), state="disconnected", detail="feed ended")
                )
            if self.clock.now() >= session.close:
                queue.put_nowait(_FEED_END)
                return
            delay = self._reconnect_delays[min(attempt, len(self._reconnect_delays) - 1)]
            attempt += 1
            self.reconnects += 1
            queue.put_nowait(
                ConnectionEvent(
                    received_ts=self.clock.now(), state="reconnecting", detail=f"retry in {delay:g} s"
                )
            )
            await self._sleep(delay)
            await self._refill_gap(keys, queue, session)

    async def _refill_gap(
        self,
        keys: Sequence[str],
        queue: asyncio.Queue[FeedEvent | _FeedEnd | _Refill],
        session: SessionWindow,
    ) -> None:
        """After an outage re-fetch today's finished 1-minute candles so the lost minutes are not skipped."""
        if self.clock.now() >= session.close:
            return
        try:
            backfill = await backfill_intraday(
                self.adapter,
                keys,
                self.clock.now(),
                session,
                concurrency=self.cfg.app.history.fetch_concurrency,
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # a failed refill must not stop the reconnect
            log.warning("gap refill after reconnect failed (%s)", type(exc).__name__)
            return
        queue.put_nowait(_Refill(backfill))


def _backfill_warnings(backfill: Backfill) -> list[str]:
    out: list[str] = []
    if backfill.failed:
        out.append(f"backfill failed for {len(backfill.failed)} instrument(s)")
    if backfill.incomplete:
        out.append(f"backfill incomplete for {len(backfill.incomplete)} instrument(s)")
    return out


def build_live_session(
    cfg: LoadedConfig,
    env: EnvSettings,
    *,
    clock: Clock | None = None,
    adapter: MarketDataAdapter | None = None,
    executor: Executor | None = None,
) -> LiveSession:
    fake = cfg.app.broker.name == "fake"
    if fake:
        cfg = fake_config(cfg)
        if clock is None:
            clock = FakeSessionClock(WallClock(), start=at(FAKE_SESSION_DATE, FAKE_START))
    clock = clock or WallClock()
    adapter = adapter or build_adapter(cfg, env, clock, fake_realtime=fake)
    calendar = TradingCalendar(cfg.calendar, cfg.app.session)
    return LiveSession(cfg, env, adapter, clock, calendar=calendar, executor=executor, fake=fake)
