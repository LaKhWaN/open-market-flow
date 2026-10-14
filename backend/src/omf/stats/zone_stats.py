"""Per-zone outcomes for recorded sessions and their aggregation (Plan 07).

Every recorded day is re-evaluated with the scoring parameters passed in. The engine's own pure
functions are used, so a zone here is exactly a zone the app would draw with those parameters.
"""

from __future__ import annotations

import math
from datetime import datetime, time, timedelta

from omf.candles.aggregate import aggregate_5m
from omf.config.schema import ScoringConfig
from omf.engine.order_blocks import detect_order_blocks
from omf.engine.swings import find_swings
from omf.engine.types import OrderBlock
from omf.stats.types import BoardSides, Outcome, RecordedDay, TimeBucket, ZoneDirection, ZoneOutcome
from omf.timeutil import IST

ONE_MINUTE = timedelta(minutes=1)
Z_95 = 1.959963984540054

_BUCKET_UPPER_BOUNDS: tuple[tuple[time, TimeBucket], ...] = (
    (time(10, 15), "09:15-10:15"),
    (time(12, 0), "10:15-12:00"),
    (time(14, 0), "12:00-14:00"),
)


def time_bucket(formed_at: datetime) -> TimeBucket:
    """Formation clock time (IST) → bucket. Upper bounds are exclusive; 14:00 onwards is the last bucket."""
    clock = formed_at.astimezone(IST).time()
    for upper, name in _BUCKET_UPPER_BOUNDS:
        if clock < upper:
            return name
    return "14:00-15:30"


def classify(block: OrderBlock) -> tuple[Outcome, int | None]:
    """Final state at session end → (outcome, minutes from formation to invalidation)."""
    if block.state == "invalid":
        if block.invalidated_at is None:
            raise ValueError(f"{block.id}: invalid block without invalidated_at")
        return "invalidated", (block.invalidated_at - block.formed_at) // ONE_MINUTE
    if block.state == "tested":
        return "held", None
    return "untested", None


def _on_board(
    boards: dict[datetime, BoardSides], symbol: str, direction: ZoneDirection, at: datetime
) -> bool | None:
    sides = boards.get(at)
    if sides is None:
        return None
    return symbol in (sides.bullish if direction == "bullish" else sides.bearish)


def zone_outcomes(day: RecordedDay, scoring: ScoringConfig) -> list[ZoneOutcome]:
    """Every order block of every member over the whole recorded day, classified at session end."""
    boards = dict(day.boards)
    outcomes: list[ZoneOutcome] = []
    for member in day.members:
        candles_1m = sorted(day.candles_1m.get(member.equity_key, ()), key=lambda c: c.ts)
        if not candles_1m:
            continue
        end = candles_1m[-1].ts + ONE_MINUTE
        candles_5m = aggregate_5m(candles_1m, end)
        swings = find_swings(candles_5m, n=scoring.swings.n)
        blocks = detect_order_blocks(
            member.symbol,
            candles_5m,
            swings,
            scoring.order_blocks.zone,
            scoring.order_blocks.avg_range_lookback,
        )
        for block in blocks:
            outcome, minutes = classify(block)
            outcomes.append(
                ZoneOutcome(
                    session_date=day.session_date,
                    symbol=member.symbol,
                    sector=member.sector,
                    direction=block.direction,
                    displacement=block.displacement,
                    formed_at=block.formed_at,
                    time_bucket=time_bucket(block.formed_at),
                    outcome=outcome,
                    minutes_to_invalidation=minutes,
                    on_board=_on_board(boards, member.symbol, block.direction, block.formed_at),
                )
            )
    return sorted(outcomes, key=lambda z: (z.formed_at, z.symbol, z.direction))


def wilson_interval(successes: int, n: int, z: float = Z_95) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion, clipped to [0, 1]."""
    if n <= 0 or not 0 <= successes <= n:
        raise ValueError(f"need 0 <= successes <= n and n > 0, got successes={successes}, n={n}")
    p = successes / n
    z2 = z * z
    denom = 1 + z2 / n
    center = (p + z2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denom
    return max(0.0, center - half), min(1.0, center + half)
