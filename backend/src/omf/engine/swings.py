"""Swing points on finished 5-min candles (spec §5.6, contracts §4 and §9 rule 6)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import timedelta

from omf.engine.types import SwingPoint
from omf.models import Candle

FIVE_MIN = timedelta(minutes=5)


def find_swings(candles_5m: Sequence[Candle], n: int) -> list[SwingPoint]:
    """Strict comparison with n candles each side. Confirmed when candle i+n finishes."""
    out: list[SwingPoint] = []
    for i in range(n, len(candles_5m) - n):
        c = candles_5m[i]
        neighbours = (*candles_5m[i - n : i], *candles_5m[i + 1 : i + n + 1])
        confirmed_at = candles_5m[i + n].ts + FIVE_MIN
        if all(c.high > o.high for o in neighbours):
            out.append(SwingPoint(kind="high", ts=c.ts, price=c.high, confirmed_at=confirmed_at))
        if all(c.low < o.low for o in neighbours):
            out.append(SwingPoint(kind="low", ts=c.ts, price=c.low, confirmed_at=confirmed_at))
    out.sort(key=lambda s: (s.confirmed_at, s.ts, s.kind))
    return out
