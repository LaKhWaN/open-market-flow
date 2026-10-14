"""Order blocks on finished 5-min candles (spec §5.7, contracts §9 rules 7–9)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Literal

from omf.engine.types import OrderBlock, Side, SwingPoint
from omf.models import Candle

FIVE_MIN = timedelta(minutes=5)
ZoneMode = Literal["full_range", "body"]


def _latest_confirmed(points: Sequence[SwingPoint], ts: datetime) -> SwingPoint | None:
    confirmed = [s for s in points if s.confirmed_at <= ts]
    return max(confirmed, key=lambda s: s.ts) if confirmed else None


def _zone(c: Candle, mode: ZoneMode) -> tuple[float, float]:
    if mode == "body":
        return min(c.open, c.close), max(c.open, c.close)
    return c.low, c.high


def _avg_range(cs: Sequence[Candle], j: int, lookback: int) -> float:
    window = cs[max(0, j - lookback + 1) : j + 1]
    return sum(c.high - c.low for c in window) / len(window)


def _make(
    symbol: str,
    direction: Side,
    ob_c: Candle,
    bos: Candle,
    broken: float,
    zone: tuple[float, float],
    disp: str,
) -> OrderBlock:
    return OrderBlock(
        id=f"{symbol}-{direction}-{ob_c.ts:%H%M}",
        direction=direction,
        candle_ts=ob_c.ts,
        bos_ts=bos.ts,
        formed_at=bos.ts + FIVE_MIN,
        broken_swing_price=broken,
        zone_low=zone[0],
        zone_high=zone[1],
        displacement=disp,
        state="untested",
        tested_at=None,
        invalidated_at=None,
    )


def _bullish(
    symbol: str, cs: Sequence[Candle], s_idx: int, j: int, broken: float, mode: ZoneMode, lookback: int
) -> OrderBlock | None:
    leg = min(range(s_idx + 1, j + 1), key=lambda i: (cs[i].low, -i))  # lowest low, ties → latest
    ob_idx = next((k for k in range(j - 1, leg - 1, -1) if cs[k].close < cs[k].open), None)
    if ob_idx is None:
        return None
    ob_c = cs[ob_idx]
    if any(cs[i - 1].high < cs[i + 1].low for i in range(leg + 1, j)):
        disp = "fvg"
    elif cs[j].close - ob_c.high >= _avg_range(cs, j, lookback):
        disp = "range"
    else:
        return None
    return _make(symbol, "bullish", ob_c, cs[j], broken, _zone(ob_c, mode), disp)


def _bearish(
    symbol: str, cs: Sequence[Candle], s_idx: int, j: int, broken: float, mode: ZoneMode, lookback: int
) -> OrderBlock | None:
    leg = max(range(s_idx + 1, j + 1), key=lambda i: (cs[i].high, i))  # highest high, ties → latest
    ob_idx = next((k for k in range(j - 1, leg - 1, -1) if cs[k].close > cs[k].open), None)
    if ob_idx is None:
        return None
    ob_c = cs[ob_idx]
    if any(cs[i - 1].low > cs[i + 1].high for i in range(leg + 1, j)):
        disp = "fvg"
    elif ob_c.low - cs[j].close >= _avg_range(cs, j, lookback):
        disp = "range"
    else:
        return None
    return _make(symbol, "bearish", ob_c, cs[j], broken, _zone(ob_c, mode), disp)


def _apply_states(block: OrderBlock, cs: Sequence[Candle]) -> OrderBlock:
    """Evaluate tested/invalid on finished candles strictly after the BOS candle."""
    tested_at: datetime | None = None
    invalidated_at: datetime | None = None
    for c in cs:
        if c.ts <= block.bos_ts:
            continue
        end = c.ts + FIVE_MIN
        if block.direction == "bullish":
            touched, broke = c.low <= block.zone_high, c.close < block.zone_low
        else:
            touched, broke = c.high >= block.zone_low, c.close > block.zone_high
        if touched and tested_at is None:
            tested_at = end
        if broke:
            invalidated_at = end
            tested_at = tested_at or end
            break
    state = "invalid" if invalidated_at else "tested" if tested_at else "untested"
    return block.model_copy(update={"state": state, "tested_at": tested_at, "invalidated_at": invalidated_at})


def select_active_zone(blocks: Sequence[OrderBlock], direction: Side | None) -> OrderBlock | None:
    """Most recent non-invalid block in the board direction (contracts §9 rule 9)."""
    if direction is None:
        return None
    live = [b for b in blocks if b.direction == direction and b.state != "invalid"]
    return max(live, key=lambda b: (b.formed_at, b.candle_ts)) if live else None


def detect_order_blocks(
    symbol: str,
    candles_5m: Sequence[Candle],
    swings: Sequence[SwingPoint],
    zone_mode: ZoneMode,
    avg_range_lookback: int,
) -> list[OrderBlock]:
    cs = list(candles_5m)
    index_of = {c.ts: i for i, c in enumerate(cs)}
    highs = [s for s in swings if s.kind == "high"]
    lows = [s for s in swings if s.kind == "low"]
    broken: set[tuple[str, datetime]] = set()
    blocks: dict[str, OrderBlock] = {}
    for j, bos in enumerate(cs):
        sh = _latest_confirmed(highs, bos.ts)
        if sh is not None and ("high", sh.ts) not in broken and bos.close > sh.price:
            broken.add(("high", sh.ts))
            found = _bullish(symbol, cs, index_of[sh.ts], j, sh.price, zone_mode, avg_range_lookback)
            if found is not None and found.id not in blocks:
                blocks[found.id] = found
        sl = _latest_confirmed(lows, bos.ts)
        if sl is not None and ("low", sl.ts) not in broken and bos.close < sl.price:
            broken.add(("low", sl.ts))
            found = _bearish(symbol, cs, index_of[sl.ts], j, sl.price, zone_mode, avg_range_lookback)
            if found is not None and found.id not in blocks:
                blocks[found.id] = found
    return sorted((_apply_states(b, cs) for b in blocks.values()), key=lambda b: (b.formed_at, b.direction))
