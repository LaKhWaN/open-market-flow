"""Key-first adapters over Plan 01's synthetic fixtures, plus a deterministic full-day generator.

Every price here is invented. Never put real market data in tests.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime

from omf.models import Candle, DayContext, UniverseMember
from tests.fixtures import synthetic as _s
from tests.fixtures.synthetic import SESSION_DATE

__all__ = ["SESSION_DATE", "SyntheticDay", "ist", "make_1m", "make_5m_series", "synthetic_day"]

OHLC = tuple[float, float, float, float]
SECTORS = ("Sector A", "Sector B", "Sector C", "Sector D")
SESSION_MINUTES = 375  # 09:15 .. 15:29


def ist(hhmm: str, day: date = SESSION_DATE) -> datetime:
    return _s.ts(hhmm, day)


def make_1m(
    key: str,
    start: str,
    bars: Sequence[OHLC],
    *,
    volume: int | Sequence[int] = 1000,
    oi: float | Sequence[float | None] | None = None,
    day: date = SESSION_DATE,
) -> list[Candle]:
    ois: Sequence[float | None] | None = [float(oi)] * len(bars) if isinstance(oi, (int, float)) else oi
    return _s.make_1m_series(bars, start=start, volume=volume, oi=ois, key=key, d=day)


def make_5m_series(
    key: str,
    start: str,
    bars: Sequence[OHLC],
    *,
    volume: int | Sequence[int] = 5000,
    day: date = SESSION_DATE,
) -> list[Candle]:
    return _s.make_5m_series(bars, start=start, volume=volume, key=key, d=day)


@dataclass(frozen=True)
class SyntheticDay:
    session_date: date
    universe: list[UniverseMember]
    day_context: dict[str, DayContext]
    candles_1m: dict[str, list[Candle]]
    futures_1m: dict[str, list[Candle]]


def _walk(rng: random.Random, start: float, drift: float, n: int) -> tuple[list[OHLC], list[int]]:
    """Random walk with per-minute drift (fraction of price). Prices rounded to 2 dp; OHLC always consistent."""
    bars: list[OHLC] = []
    volumes: list[int] = []
    prev = round(start, 2)
    for _ in range(n):
        o = prev
        c = round(max(1.0, o * (1 + drift + rng.gauss(0, 0.0008))), 2)
        h = round(max(o, c) + abs(rng.gauss(0, 0.0006)) * o, 2)
        lo = round(min(o, c) - abs(rng.gauss(0, 0.0006)) * o, 2)
        bars.append((o, h, lo, c))
        volumes.append(rng.randint(1_000, 5_000))
        prev = c
    return bars, volumes


def synthetic_day(n_stocks: int = 20, seed: int = 1, session_date: date = SESSION_DATE) -> SyntheticDay:
    """Deterministic full session. Stock i: i % 3 == 0 trends up, == 1 trends down, == 2 chops.

    Futures track the equity at +0.2 % with OI rising for trending names (so OI labels appear).
    """
    rng = random.Random(seed)
    universe: list[UniverseMember] = []
    contexts: dict[str, DayContext] = {}
    eq_candles: dict[str, list[Candle]] = {}
    fut_candles: dict[str, list[Candle]] = {}
    for i in range(n_stocks):
        symbol = f"SYN{i:03d}"
        member = _s.make_member(symbol, sector=SECTORS[i % len(SECTORS)])
        assert member.future is not None
        base = round(100 + rng.uniform(0, 900), 2)
        adr = round(base * rng.uniform(0.015, 0.03), 2)
        drift = {0: 0.0004, 1: -0.0004, 2: 0.0}[i % 3]
        bars, volumes = _walk(rng, base * (1 + rng.uniform(-0.003, 0.003)), drift, SESSION_MINUTES)
        eq_candles[member.equity.instrument_key] = make_1m(
            member.equity.instrument_key, "09:15", bars, volume=volumes, day=session_date
        )
        prev_oi = 1_000_000.0
        oi_step = {0: 800.0, 1: 800.0, 2: 0.0}[i % 3]
        fut_bars = [tuple(round(x * 1.002, 2) for x in bar) for bar in bars]
        ois = [prev_oi + oi_step * (k + 1) for k in range(SESSION_MINUTES)]
        fut_candles[member.future.instrument_key] = make_1m(
            member.future.instrument_key,
            "09:15",
            fut_bars,
            volume=volumes,
            oi=ois,
            day=session_date,  # type: ignore[arg-type]
        )
        contexts[symbol] = _s.make_day_context(
            symbol,
            adr=adr,
            prev_close=base,
            prev_fut_close=round(base * 1.002, 2),
            prev_fut_oi=prev_oi,
            session_date=session_date,
        )
        universe.append(member)
    return SyntheticDay(session_date, universe, contexts, eq_candles, fut_candles)
