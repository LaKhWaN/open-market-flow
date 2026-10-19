"""Flow-board data: every stock's per-minute % path, day range, volume pace and, for the board
stocks, volume-at-price profiles. Built from the same finished 1-minute candles as the snapshot."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from typing import Literal

from omf.engine.snapshot import ONE_MIN, finished_1m
from omf.engine.types import FlowProfileBin, FlowSnapshot, FlowStock
from omf.models import Candle, DayContext, Direction, UniverseMember


def _path(
    candles: Sequence[Candle], session_open: datetime, minutes: int, prev_close: float | None
) -> list[float | None]:
    if not prev_close:
        return [None] * minutes
    closes = {int((c.ts - session_open) / ONE_MIN): c.close for c in candles}
    path: list[float | None] = []
    last: float | None = None
    for i in range(minutes):
        last = closes.get(i, last)
        path.append(None if last is None else round((last / prev_close - 1.0) * 100.0, 2) + 0.0)
    return path


def _pace(candles: Sequence[Candle], session_open: datetime, minutes: int, window: int) -> float | None:
    total = sum(c.volume for c in candles)
    if minutes <= window or total <= 0:
        return None
    span = min(window, minutes)
    start = session_open + (minutes - span) * ONE_MIN
    recent = sum(c.volume for c in candles if c.ts >= start)
    return (recent / span) / (total / minutes)


def _relative_volume(
    candles: Sequence[Candle], minutes: int, avg_daily: float | None, session_minutes: int
) -> float | None:
    """Today's volume so far against an average day's, pro rata by elapsed minutes of the session."""
    if not avg_daily or minutes <= 0:
        return None
    expected = avg_daily * min(1.0, minutes / session_minutes)
    return sum(c.volume for c in candles) / expected


def _profile(candles: Sequence[Candle], bins: int) -> list[FlowProfileBin]:
    lo = min(c.low for c in candles)
    hi = max(c.high for c in candles)
    width = (hi - lo) / bins if hi > lo else 0.0
    up = [0] * bins
    down = [0] * bins
    for c in candles:
        i = 0 if width == 0 else min(bins - 1, max(0, int((c.close - lo) / width)))
        if c.close >= c.open:
            up[i] += c.volume
        else:
            down[i] += c.volume
    return [
        FlowProfileBin(
            price_low=lo + i * width, price_high=lo + (i + 1) * width, up_volume=up[i], down_volume=down[i]
        )
        for i in range(bins)
    ]


def build_flow(
    *,
    t: datetime,
    mode: Literal["live", "replay"],
    session_open: datetime,
    members: Iterable[UniverseMember],
    contexts: Mapping[str, DayContext],
    candles_1m: Mapping[str, Sequence[Candle]],
    profile_symbols: Iterable[str],
    profile_bins: int = 24,
    pace_minutes: int = 15,
    directions: Mapping[str, tuple[Direction, float | None]] | None = None,
    session_minutes: int,
) -> FlowSnapshot:
    minutes = max(0, int((t - session_open) / ONE_MIN))
    wanted = set(profile_symbols)
    stocks: list[FlowStock] = []
    profiles: dict[str, list[FlowProfileBin]] = {}
    for m in sorted(members, key=lambda x: x.symbol):
        candles = finished_1m(candles_1m.get(m.equity.instrument_key, ()), t)
        ctx = contexts.get(m.symbol)
        path = _path(candles, session_open, minutes, ctx.prev_close if ctx else None)
        direction, signed = (directions or {}).get(m.symbol, (None, None))
        stocks.append(
            FlowStock(
                symbol=m.symbol,
                sector=m.sector,
                direction=direction,
                signed_strength=signed,
                banned=m.banned,
                pct_change=path[-1] if path else None,
                path=path,
                open=candles[0].open if candles else None,
                high=max(c.high for c in candles) if candles else None,
                low=min(c.low for c in candles) if candles else None,
                last=candles[-1].close if candles else None,
                volume=sum(c.volume for c in candles),
                vol_pace=_pace(candles, session_open, minutes, pace_minutes),
                rel_volume=_relative_volume(
                    candles, minutes, ctx.avg_daily_volume if ctx else None, session_minutes
                ),
            )
        )
        if m.symbol in wanted and candles:
            profiles[m.symbol] = _profile(candles, profile_bins)
    return FlowSnapshot(
        as_of=t, mode=mode, session_open=session_open, minutes=minutes, stocks=stocks, profiles=profiles
    )
