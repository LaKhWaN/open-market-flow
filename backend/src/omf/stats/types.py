"""Types for zone statistics. Statistics describe recorded past sessions only."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from omf.models import Candle

TimeBucket = Literal["09:15-10:15", "10:15-12:00", "12:00-14:00", "14:00-15:30"]
Outcome = Literal["held", "invalidated", "untested"]
Dimension = Literal["all", "direction", "sector", "time_bucket", "displacement", "on_board"]
ZoneDirection = Literal["bullish", "bearish"]
Displacement = Literal["fvg", "range"]


@dataclass(frozen=True, slots=True)
class RecordedMember:
    symbol: str
    sector: str
    equity_key: str


@dataclass(frozen=True, slots=True)
class BoardSides:
    bullish: frozenset[str]
    bearish: frozenset[str]


@dataclass(frozen=True, slots=True)
class RecordedDay:
    session_date: date
    members: tuple[RecordedMember, ...]
    candles_1m: Mapping[str, Sequence[Candle]]  # by equity instrument_key
    boards: Mapping[datetime, BoardSides]  # by snapshot as_of; empty when snapshots.jsonl is missing


@dataclass(frozen=True, slots=True)
class ZoneOutcome:
    session_date: date
    symbol: str
    sector: str
    direction: ZoneDirection
    displacement: Displacement
    formed_at: datetime
    time_bucket: TimeBucket
    outcome: Outcome
    minutes_to_invalidation: int | None
    on_board: bool | None


class _Out(BaseModel):
    model_config = ConfigDict(frozen=True)


class ZoneStatsRow(_Out):
    dimension: Dimension
    key: str
    zones: int
    held: int
    invalidated: int
    untested: int
    resolved: int  # held + invalidated
    sufficient: bool  # resolved >= min_sample
    hold_rate: float | None  # held / resolved, 3 dp; None when insufficient
    ci_low: float | None
    ci_high: float | None
    median_minutes_to_invalidation: float | None


class SkippedDayOut(_Out):
    session_date: date
    reason: str


class ZoneStatsOut(_Out):
    from_date: date
    to_date: date
    sessions: int
    zones: int
    config_hash: str
    min_sample: int
    rows: list[ZoneStatsRow]
    skipped: list[SkippedDayOut]
    note: str
