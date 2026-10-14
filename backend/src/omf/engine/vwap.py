"""Session VWAP from 1-min candles (spec §5.10, contracts §9 rule 12)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from omf.engine.types import VwapInfo
from omf.models import Candle


def compute_vwap(
    candles_1m: Sequence[Candle], last: float | None, adr: float | None, tick_size: float
) -> tuple[VwapInfo, list[tuple[datetime, float]]]:
    pv = 0.0
    vol = 0
    series: list[tuple[datetime, float]] = []
    for c in candles_1m:
        pv += (c.high + c.low + c.close) / 3 * c.volume
        vol += c.volume
        if vol > 0:
            series.append((c.ts, pv / vol))
    if vol == 0:
        return VwapInfo(vwap=None, relation="unknown", distance_pct=None, distance_adr=None), series
    vwap = pv / vol
    if last is None:
        return VwapInfo(vwap=vwap, relation="unknown", distance_pct=None, distance_adr=None), series
    diff = last - vwap
    relation = "at" if abs(diff) < tick_size else "above" if diff > 0 else "below"
    return (
        VwapInfo(
            vwap=vwap,
            relation=relation,
            distance_pct=diff / vwap * 100,
            distance_adr=diff / adr if adr is not None and adr > 0 else None,
        ),
        series,
    )
