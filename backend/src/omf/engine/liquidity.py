"""Liquidity levels (spec §5.8, contracts §9 rule 10). Chronological simulation over finished 5-min candles."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from omf.engine.types import LiquidityLevel, SwingPoint
from omf.models import Candle

FIVE_MIN = timedelta(minutes=5)


@dataclass
class _Level:
    id: str
    kind: str
    side: str
    price: float
    created_at: datetime
    swept_at: datetime | None = None
    member_ts: list[datetime] = field(default_factory=list)


def _add_swing(symbol: str, levels: list[_Level], s: SwingPoint, tol: float) -> None:
    high = s.kind == "high"
    side = "above" if high else "below"
    mergeable = ("swing_high", "equal_highs") if high else ("swing_low", "equal_lows")
    candidates = [
        lv
        for lv in levels
        if lv.side == side and lv.kind in mergeable and lv.swept_at is None and abs(lv.price - s.price) <= tol
    ]
    if candidates:
        target = min(candidates, key=lambda lv: (abs(lv.price - s.price), lv.created_at))
        target.kind = "equal_highs" if high else "equal_lows"
        target.price = max(target.price, s.price) if high else min(target.price, s.price)
        target.member_ts.append(s.ts)
        return
    prefix = "sh" if high else "sl"
    levels.append(
        _Level(
            id=f"{symbol}-{prefix}-{s.ts:%H%M}",
            kind="swing_high" if high else "swing_low",
            side=side,
            price=s.price,
            created_at=s.confirmed_at,
            member_ts=[s.ts],
        )
    )


def compute_liquidity(
    symbol: str,
    candles_5m: Sequence[Candle],
    swings: Sequence[SwingPoint],
    adr: float | None,
    tolerance_adr: float,
    prev_high: float | None,
    prev_low: float | None,
    session_open: datetime,
) -> list[LiquidityLevel]:
    tol = tolerance_adr * adr if adr is not None and adr > 0 else 0.0
    levels: list[_Level] = []
    if prev_high is not None:
        levels.append(_Level(f"{symbol}-pdh", "prev_day_high", "above", prev_high, session_open))
    if prev_low is not None:
        levels.append(_Level(f"{symbol}-pdl", "prev_day_low", "below", prev_low, session_open))
    pending = sorted(swings, key=lambda s: (s.confirmed_at, s.ts, s.kind))
    p = 0
    for c in candles_5m:
        while p < len(pending) and pending[p].confirmed_at <= c.ts:
            _add_swing(symbol, levels, pending[p], tol)
            p += 1
        for lv in levels:
            if lv.swept_at is not None or lv.created_at > c.ts:
                continue
            if (lv.side == "above" and c.close > lv.price) or (lv.side == "below" and c.close < lv.price):
                lv.swept_at = c.ts + FIVE_MIN
    for s in pending[p:]:
        _add_swing(symbol, levels, s, tol)
    out = [
        LiquidityLevel(
            id=lv.id,
            kind=lv.kind,
            side=lv.side,
            price=lv.price,
            created_at=lv.created_at,
            swept_at=lv.swept_at,
            member_ts=list(lv.member_ts),
        )
        for lv in levels
    ]
    return sorted(out, key=lambda lv: (lv.created_at, lv.id))
