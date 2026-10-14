"""Fetch today's finished 1-minute candles when the app starts mid-session."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime

from omf.adapters.base import AdapterError, MarketDataAdapter
from omf.market_calendar.calendar import SessionWindow
from omf.models import Candle
from omf.timeutil import ONE_MINUTE, ensure_ist, floor_minute


@dataclass(frozen=True, slots=True)
class Backfill:
    until: datetime
    candles: dict[str, list[Candle]] = field(default_factory=dict)
    failed: dict[str, str] = field(default_factory=dict)
    incomplete: list[str] = field(default_factory=list)

    def all_candles(self) -> list[Candle]:
        out = [c for candles in self.candles.values() for c in candles]
        out.sort(key=lambda c: (c.ts, c.instrument_key))
        return out


async def backfill_intraday(
    adapter: MarketDataAdapter,
    instrument_keys: Sequence[str],
    now: datetime,
    session: SessionWindow,
    *,
    concurrency: int = 5,
) -> Backfill:
    until = min(floor_minute(ensure_ist(now)), session.close)
    if until <= session.open:
        return Backfill(until=session.open)
    semaphore = asyncio.Semaphore(concurrency)

    async def fetch(key: str) -> tuple[str, list[Candle] | str]:
        async with semaphore:
            try:
                candles = await adapter.get_intraday_history(key)
            except AdapterError as exc:
                return key, str(exc)
        kept = [c for c in candles if session.open <= c.ts and c.ts + ONE_MINUTE <= until]
        kept.sort(key=lambda c: c.ts)
        return key, kept

    results = await asyncio.gather(*(fetch(key) for key in dict.fromkeys(instrument_keys)))
    candles: dict[str, list[Candle]] = {}
    failed: dict[str, str] = {}
    incomplete: list[str] = []
    for key, outcome in results:
        if isinstance(outcome, str):
            failed[key] = outcome
            continue
        candles[key] = outcome
        if not outcome or outcome[-1].ts + ONE_MINUTE < until:
            incomplete.append(key)
    return Backfill(until=until, candles=candles, failed=failed, incomplete=sorted(incomplete))
