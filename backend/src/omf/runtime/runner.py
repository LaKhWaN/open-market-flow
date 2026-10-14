"""Source-agnostic session core shared by live and replay (spec §7: identical engine path)."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import Protocol

from omf.adapters.base import ConnectionEvent, FeedEvent, MarketStatusEvent
from omf.candles.builder import CandleBuilder
from omf.config.loader import config_hash
from omf.config.schema import ScoringConfig
from omf.engine.types import FlowSnapshot, MarketSnapshot, StockDetail
from omf.market_calendar.calendar import SessionWindow
from omf.market_calendar.clock import Clock
from omf.models import Candle, Tick
from omf.recorder.config_changes import append_scoring_changes
from omf.runtime.engine_host import AUTO, EngineHost, PreviousArg
from omf.runtime.events import Broadcaster, RunnerEvent, SnapshotEvent, StatusEvent, Subscription
from omf.runtime.scoring_switch import ScoringSource, ScoringSwitch
from omf.runtime.state import RunnerState, Source
from omf.timeutil import ONE_MINUTE, ensure_ist

log = logging.getLogger(__name__)


class Recorder(Protocol):
    def write_ticks(self, ticks: Iterable[Tick]) -> None: ...
    def write_candles(self, candles: Iterable[Candle]) -> None: ...
    def maybe_flush(self, now: datetime) -> object: ...
    def flush(self) -> None: ...
    def append_snapshot(self, snapshot_json: str) -> None: ...


class SessionRunner:
    def __init__(
        self,
        source: Source,
        host: EngineHost,
        session: SessionWindow,
        *,
        scoring: ScoringConfig | ScoringSource,
        grace_seconds: float,
        first_eval: datetime,
        clock: Clock,
        builder: CandleBuilder | None = None,
        recorder: Recorder | None = None,
    ) -> None:
        self.host = host
        self.session = session
        self.clock = clock
        self.grace = timedelta(seconds=grace_seconds)
        self.state = RunnerState(source=source, session_date=session.session_date, session=session)
        self.events: Broadcaster[RunnerEvent] = Broadcaster()
        # A bare ScoringConfig is a fixed source; live sessions pass a ScoringSwitch fed by the store.
        self._scoring: ScoringSource = (
            ScoringSwitch(scoring, config_hash(scoring)) if isinstance(scoring, ScoringConfig) else scoring
        )
        self._builder = builder
        self._recorder = recorder
        self._lock = asyncio.Lock()
        self.next_eval: datetime | None = first_eval if first_eval <= session.close else None

    # ------------------------------------------------------------ hooks

    def config_for_minute(self, t: datetime) -> ScoringConfig:
        """The scoring config used for minute t (called once per evaluated minute)."""
        config, _ = self._scoring.for_minute(t)
        return config

    def subscribe(self) -> Subscription[RunnerEvent]:
        return self.events.subscribe()

    # ------------------------------------------------------------ inputs

    def seed(self, candles: list[Candle], until: datetime | None, *, record: bool) -> None:
        """Backfilled 1-min candles (before any tick)."""
        if self._builder is not None:
            self._builder.seed(candles, until)
        self.host.add_candles(candles)
        if record and self._recorder is not None:
            self._recorder.write_candles(candles)

    def add_gap_candles(self, candles: list[Candle], *, record: bool) -> None:
        """Candles re-fetched after a feed outage (the builder cannot be re-seeded mid-session).

        They go straight into the engine's store and the recording; the builder's own state is untouched.
        """
        self.host.add_candles(candles)
        if record and self._recorder is not None:
            self._recorder.write_candles(candles)

    async def process_event(self, event: FeedEvent) -> None:
        async with self._lock:
            if isinstance(event, Tick):
                await self._on_tick(event)
            elif isinstance(event, ConnectionEvent):
                self.state.connection = event.state
                self.events.publish(StatusEvent("connection"))
            elif isinstance(event, MarketStatusEvent):
                self.state.market_message = ", ".join(
                    f"{k}: {v}" for k, v in sorted(event.segment_status.items())
                )
                self.events.publish(StatusEvent("market_status"))

    async def _on_tick(self, tick: Tick) -> None:
        if self._builder is None:
            raise RuntimeError("this runner has no CandleBuilder; it cannot take ticks")
        received = ensure_ist(tick.received_ts)
        await self._evaluate_due_locked(received)
        self._accept(self._builder.advance(received))
        effective = self._builder.on_tick(tick)
        self.state.last_tick_at = effective.received_ts
        if self._recorder is not None:
            self._recorder.write_ticks([effective])
            self._recorder.maybe_flush(effective.received_ts)

    def _accept(self, candles: list[Candle]) -> None:
        if not candles:
            return
        self.host.add_candles(candles)
        if self._recorder is not None:
            self._recorder.write_candles(candles)

    # -------------------------------------------------------- evaluation

    async def evaluate_due(self, now: datetime) -> list[MarketSnapshot]:
        async with self._lock:
            out = await self._evaluate_due_locked(ensure_ist(now))
            if self._recorder is not None:
                self._recorder.maybe_flush(now)
            return out

    async def _evaluate_due_locked(self, now: datetime) -> list[MarketSnapshot]:
        out: list[MarketSnapshot] = []
        while self.next_eval is not None and self.next_eval + self.grace <= now:
            t = self.next_eval
            if self._builder is not None:
                self._accept(self._builder.advance(t + self.grace))
            snap = await self.evaluate_minute(t)
            if snap is not None:
                out.append(snap)
            self.next_eval = t + ONE_MINUTE if t + ONE_MINUTE <= self.session.close else None
        return out

    async def evaluate_minute(self, t: datetime) -> MarketSnapshot | None:
        config = self.config_for_minute(t)
        before = self.state.snapshot_at(t - ONE_MINUTE)
        previous: PreviousArg = before if before is not None else AUTO
        try:
            snap = await self.host.asnapshot_at(t, config, previous)
        except Exception:
            log.exception(
                "skipping minute %s: engine failed and no single stock was responsible", t.isoformat()
            )
            return None
        self.state.record(snap, config)
        if self._recorder is not None:
            self._recorder.append_snapshot(snap.model_dump_json())
            day_dir = getattr(getattr(self._recorder, "paths", None), "day_dir", None)
            if day_dir is not None:  # recorded sessions keep their scoring timeline for replay
                append_scoring_changes(day_dir, self._scoring.drain_changes())
        self.events.publish(SnapshotEvent(snap))
        return snap

    async def finish(self, until: datetime) -> None:
        """Evaluate every minute due by `until` (end of stream / end of replay) and flush the recorder."""
        await self.evaluate_due(until)
        if self._recorder is not None:
            self._recorder.flush()

    async def flow(self, as_of: datetime | None = None) -> FlowSnapshot:
        """Flow-board data at an evaluated minute (default: the latest)."""
        snap = self.state.latest if as_of is None else self.state.snapshot_at(as_of)
        if snap is None:
            raise LookupError("no snapshot yet" if as_of is None else f"no snapshot at {as_of:%H:%M}")
        return await self.host.aflow_at(snap)

    async def detail(self, symbol: str, as_of: datetime | None = None) -> StockDetail:
        """Stock detail at an evaluated minute (default: the latest), with that minute's config."""
        if as_of is None:
            if self.state.latest is None:
                raise LookupError("no snapshot yet")
            as_of = self.state.latest.as_of
        config = self.state.config_at(as_of)
        if config is None:
            raise LookupError(f"no snapshot at {as_of:%H:%M}")
        before = self.state.snapshot_at(as_of - ONE_MINUTE)
        previous: PreviousArg = before if before is not None else AUTO
        return await self.host.adetail_at(as_of, symbol, config, previous)
