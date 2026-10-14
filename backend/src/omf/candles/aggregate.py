"""1-minute → 5-minute aggregation (contracts §6.2). Pure; finished buckets only."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timedelta

from omf.models import Candle

FIVE_MIN = timedelta(minutes=5)


def bucket_start_5m(ts: datetime) -> datetime:
    return ts.replace(minute=ts.minute - ts.minute % 5, second=0, microsecond=0)


def aggregate_5m(candles_1m: Sequence[Candle], t: datetime) -> list[Candle]:
    """Emit a 5-min bucket only when bucket_end <= t. Buckets with no 1-min candles are omitted."""
    buckets: dict[datetime, list[Candle]] = {}
    for c in sorted(candles_1m, key=lambda c: c.ts):
        buckets.setdefault(bucket_start_5m(c.ts), []).append(c)
    out: list[Candle] = []
    for start in sorted(buckets):
        if start + FIVE_MIN > t:
            continue
        members = buckets[start]
        ois = [c.oi for c in members if c.oi is not None]
        out.append(
            Candle(
                instrument_key=members[0].instrument_key,
                interval="5m",
                ts=start,
                open=members[0].open,
                high=max(c.high for c in members),
                low=min(c.low for c in members),
                close=members[-1].close,
                volume=sum(c.volume for c in members),
                oi=ois[-1] if ois else None,
            )
        )
    return out
