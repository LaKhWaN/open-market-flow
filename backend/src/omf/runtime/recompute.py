"""Rebuild a recorded live session from its ticks and compare with what live published.

This is the spec's determinism guarantee: live and replay of the same recording give identical snapshots.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from omf.candles.builder import CandleBuilder
from omf.engine.types import MarketSnapshot
from omf.market_calendar.clock import ManualClock
from omf.models import Candle, Tick
from omf.recorder.replay import ReplaySource
from omf.runtime.engine_host import EngineHost
from omf.runtime.replay_session import first_eval_minute
from omf.runtime.runner import SessionRunner
from omf.runtime.scoring_switch import ScoringTimeline


class RecomputeError(RuntimeError):
    pass


class _SnapshotCollector:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def write_ticks(self, ticks: Iterable[Tick]) -> None:
        return None

    def write_candles(self, candles: Iterable[Candle]) -> None:
        return None

    def maybe_flush(self, now: datetime) -> bool:
        return False

    def flush(self) -> None:
        return None

    def append_snapshot(self, snapshot_json: str) -> None:
        self.lines.append(snapshot_json)


@dataclass(frozen=True)
class VerifyResult:
    recorded: int
    recomputed: int
    first_mismatch: datetime | None

    @property
    def ok(self) -> bool:
        return self.first_mismatch is None and self.recorded == self.recomputed


def _default_until(source: ReplaySource, grace_seconds: float) -> datetime | None:
    last: str | None = None
    for line in source.snapshots():
        last = line
    if last is None:
        return None
    return MarketSnapshot.model_validate_json(last).as_of + timedelta(seconds=grace_seconds)


async def arecompute_recording(day_dir: Path, *, until: datetime | None = None) -> list[str]:
    source = ReplaySource(day_dir)
    meta = source.meta
    if not source.has_ticks():
        raise RecomputeError(f"{day_dir} has no ticks recorded; it can only be replayed from candles")
    session = meta.session_window()
    collector = _SnapshotCollector()
    runner = SessionRunner(
        "live",
        EngineHost(meta.members(), meta.contexts(), mode="live", session=session),
        session,
        scoring=ScoringTimeline.load(source.paths.day_dir) or meta.scoring_config(),
        grace_seconds=meta.grace_seconds,
        first_eval=first_eval_minute(session, meta.backfilled_until),
        clock=ManualClock(session.open),
        builder=CandleBuilder(session, meta.grace_seconds),
        recorder=collector,
    )
    runner.seed(list(source.seed_candles()), meta.backfilled_until, record=False)
    for tick in source.ticks():
        await runner.process_event(tick)
    end = until or _default_until(source, meta.grace_seconds) or (session.close + runner.grace)
    await runner.finish(end)
    return collector.lines


def recompute_recording(day_dir: Path, *, until: datetime | None = None) -> list[str]:
    return asyncio.run(arecompute_recording(day_dir, until=until))


def verify_recording(day_dir: Path) -> VerifyResult:
    source = ReplaySource(day_dir)
    if source.meta.source == "history":
        raise RecomputeError(
            f"{source.meta.session_date} was rebuilt from 1-minute history (omf backfill-day): "
            "there are no recorded ticks to verify it against"
        )
    first_eval = first_eval_minute(source.meta.session_window(), source.meta.backfilled_until)
    # A same-day restart keeps the earlier run's lines; only minutes from this run's first evaluation are rebuilt.
    recorded = [
        line for line in source.snapshots() if MarketSnapshot.model_validate_json(line).as_of >= first_eval
    ]
    recomputed = recompute_recording(day_dir)
    first: datetime | None = None
    for a, b in zip(recorded, recomputed, strict=False):
        if a != b:
            first = MarketSnapshot.model_validate_json(b).as_of
            break
    if first is None and len(recorded) != len(recomputed):
        shorter = recorded if len(recorded) < len(recomputed) else recomputed
        longer = recomputed if shorter is recorded else recorded
        first = MarketSnapshot.model_validate_json(longer[len(shorter)]).as_of
    return VerifyResult(len(recorded), len(recomputed), first)
