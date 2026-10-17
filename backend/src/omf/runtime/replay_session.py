"""Replay a recorded session through the same engine path, minute by minute (spec §4.3)."""

from __future__ import annotations

import asyncio
import contextlib
import math
from collections.abc import Awaitable, Callable
from concurrent.futures import Executor
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from omf.market_calendar.calendar import SessionWindow
from omf.market_calendar.clock import Clock, WallClock
from omf.models import Candle
from omf.recorder.meta import RecordingMeta
from omf.recorder.replay import RecordingSummary, ReplaySource, list_sessions
from omf.runtime.engine_host import EngineHost
from omf.runtime.events import SnapshotEvent, StatusEvent
from omf.runtime.runner import SessionRunner
from omf.runtime.scoring_switch import ScoringSource, ScoringTimeline
from omf.runtime.state import ReplayState
from omf.timeutil import ONE_MINUTE, at, parse_hhmm

REPLAY_SPEED_MIN = 0.5
REPLAY_SPEED_MAX = 60.0
Sleep = Callable[[float], Awaitable[None]]
ReplayAction = Literal["play", "pause", "step", "seek", "speed", "stop"]


class ReplayError(ValueError):
    pass


class ReplayNotFound(LookupError):
    pass


class NoActiveReplay(RuntimeError):
    pass


def first_eval_minute(session: SessionWindow, backfilled_until: datetime | None) -> datetime:
    start = backfilled_until if backfilled_until is not None else session.open
    return max(start, session.open + ONE_MINUTE)


def replay_start(meta: RecordingMeta) -> datetime:
    """First replayable minute. A history-built recording has every minute's candles, so all of them."""
    session = meta.session_window()
    if meta.source == "history":
        return session.open + ONE_MINUTE
    return first_eval_minute(session, meta.backfilled_until)


class ReplaySession(SessionRunner):
    def __init__(
        self,
        meta: RecordingMeta,
        candles: list[Candle],
        *,
        executor: Executor | None = None,
        clock: Clock | None = None,
        sleep: Sleep = asyncio.sleep,
        scoring_source: ScoringSource | None = None,
    ) -> None:
        session = meta.session_window()
        host = EngineHost(meta.members(), meta.contexts(), mode="replay", session=session, executor=executor)
        host.add_candles(candles)
        first = replay_start(meta)
        last_end = max((c.ts + ONE_MINUTE for c in candles), default=first)
        super().__init__(
            "replay",
            host,
            session,
            scoring=scoring_source if scoring_source is not None else meta.scoring_config(),
            grace_seconds=meta.grace_seconds,
            first_eval=first,
            clock=clock or WallClock(),
        )
        self.meta = meta
        self.first_minute = first
        self.last_minute = min(max(last_end, first), session.close)
        self.minute = first
        self.speed = 1.0
        self.playing = False
        self._sleep = sleep
        self._task: asyncio.Task[None] | None = None
        self.next_eval = None  # replay never auto-evaluates from ticks

    @classmethod
    def from_source(cls, source: ReplaySource, **kw: object) -> ReplaySession:
        kw.setdefault("scoring_source", ScoringTimeline.load(source.paths.day_dir))
        return cls(source.meta, list(source.recorded_candles()), **kw)  # type: ignore[arg-type]

    # ------------------------------------------------------------ state

    def replay_state(self) -> ReplayState:
        return ReplayState(
            date=self.meta.session_date,
            minute=f"{self.minute:%H:%M}",
            playing=self.playing,
            speed=self.speed,
            first_minute=f"{self.first_minute:%H:%M}",
            last_minute=f"{self.last_minute:%H:%M}",
        )

    def _publish_state(self) -> None:
        self.state.replay = self.replay_state()
        self.events.publish(StatusEvent("replay"))

    async def _show(self, t: datetime) -> None:
        snap = self.state.snapshot_at(t)
        if snap is None:
            snap = await self.evaluate_minute(t)  # records + publishes
        else:
            self.events.publish(SnapshotEvent(snap))
        if snap is not None:
            self.state.latest = snap
        self.minute = t
        self._publish_state()

    # ---------------------------------------------------------- controls

    async def open(self) -> None:
        await self._show(self.first_minute)

    def set_speed(self, speed: float) -> None:
        if not (math.isfinite(speed) and REPLAY_SPEED_MIN <= speed <= REPLAY_SPEED_MAX):
            raise ReplayError(f"speed must be between {REPLAY_SPEED_MIN} and {REPLAY_SPEED_MAX}")
        self.speed = speed
        self.state.replay = self.replay_state()

    def play(self) -> None:
        if self.playing or self.minute >= self.last_minute:
            return
        self.playing = True
        self._publish_state()
        self._task = asyncio.create_task(self._play_loop())

    async def _play_loop(self) -> None:
        try:
            while self.playing and self.minute < self.last_minute:
                await self._sleep(60.0 / self.speed)
                if not self.playing:
                    break
                await self._show(self.minute + ONE_MINUTE)
        finally:
            self.playing = False
            self._publish_state()

    def pause(self) -> None:
        self.playing = False
        task, self._task = self._task, None
        if task is not None and task is not asyncio.current_task() and not task.done():
            task.cancel()
        self._publish_state()

    async def step(self) -> None:
        self.pause()
        if self.minute < self.last_minute:
            await self._show(self.minute + ONE_MINUTE)

    async def seek(self, t: datetime) -> None:
        if not (self.first_minute <= t <= self.last_minute):
            raise ReplayError(
                f"minute must be between {self.first_minute:%H:%M} and {self.last_minute:%H:%M}"
            )
        resume = self.playing
        self.pause()
        await self._show(t)
        if resume:
            self.play()

    async def stop(self) -> None:
        task = self._task
        self.pause()
        if task is not None:
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self.events.close()


class ReplayManager:
    """At most one active replay per app (single-user, local)."""

    def __init__(
        self,
        recordings_dir: Path,
        *,
        executor: Executor | None = None,
        clock: Clock | None = None,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        self.recordings_dir = recordings_dir
        self._executor = executor
        self._clock = clock
        self._sleep = sleep
        self.current: ReplaySession | None = None

    def sessions(self) -> list[RecordingSummary]:
        if not self.recordings_dir.is_dir():
            return []
        return list_sessions(self.recordings_dir)

    async def start(self, d: date, speed: float = 1.0) -> ReplayState:
        if d not in {s.date for s in self.sessions()}:
            raise ReplayNotFound(f"no recording for {d.isoformat()}")
        await self.stop()
        source = await asyncio.to_thread(ReplaySource.for_date, self.recordings_dir, d)
        candles = await asyncio.to_thread(lambda: list(source.recorded_candles()))
        session = ReplaySession(
            source.meta, candles, executor=self._executor, clock=self._clock, sleep=self._sleep
        )
        session.set_speed(speed)
        await session.open()
        self.current = session
        return session.replay_state()

    async def control(
        self, action: ReplayAction | str, minute: str | None = None, speed: float | None = None
    ) -> ReplayState:
        session = self.current
        if session is None:
            raise NoActiveReplay("no replay is running; start one first")
        if action == "play":
            session.play()
        elif action == "pause":
            session.pause()
        elif action == "step":
            await session.step()
        elif action == "seek":
            if minute is None:
                raise ReplayError("seek needs a minute (HH:MM)")
            try:
                t = at(session.meta.session_date, parse_hhmm(minute))
            except ValueError as exc:
                raise ReplayError(f"invalid minute {minute!r}; use HH:MM") from exc
            await session.seek(t)
        elif action == "speed":
            if speed is None:
                raise ReplayError("speed action needs a speed")
            session.set_speed(speed)
        elif action == "stop":
            final = session.replay_state().model_copy(update={"playing": False})
            await self.stop()
            return final
        else:
            raise ReplayError(f"unknown action {action!r}")
        return session.replay_state()

    async def stop(self) -> None:
        session, self.current = self.current, None
        if session is not None:
            await session.stop()
