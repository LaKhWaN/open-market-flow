"""Strength score (spec §5.3, contracts §9 rules 1–2)."""

from __future__ import annotations

from collections.abc import Sequence

from omf.engine.types import StrengthResult
from omf.models import Candle, Direction


def compute_strength(candles_1m: Sequence[Candle], adr: float | None, k: float) -> StrengthResult | None:
    """candles_1m: finished 1-min candles of the session so far, ascending."""
    if not candles_1m:
        return None
    o = candles_1m[0].open
    h = max(c.high for c in candles_1m)
    lo = min(c.low for c in candles_1m)
    p = candles_1m[-1].close
    up = h - o
    down = o - lo
    direction: Direction
    if up > k * down and p > o:
        direction, move = "bullish", p - o
    elif down > k * up and p < o:
        direction, move = "bearish", o - p
    else:
        direction, move = "choppy", 0.0
    strength = move / adr if adr is not None and adr > 0 else 0.0
    return StrengthResult(
        direction=direction,
        strength=strength,
        move=move,
        up_excursion=up,
        down_excursion=down,
        open=o,
        high=h,
        low=lo,
        last=p,
    )
