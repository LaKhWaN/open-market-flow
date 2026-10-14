"""Small deterministic market for runtime and API tests (synthetic; no real instruments)."""

from __future__ import annotations

from dataclasses import dataclass

from omf.market_calendar.calendar import REGULAR, SessionWindow
from omf.models import Candle, DayContext, UniverseMember
from tests.fixtures.synthetic import SESSION_DATE, make_1m_series, make_day_context, make_member, ts

SESSION = SessionWindow(SESSION_DATE, ts("09:15"), ts("15:30"), ts("09:00"), REGULAR)
OHLC = tuple[float, float, float, float]

# symbol → (start price, step per minute): rising, falling, flat-ish
PROFILES: dict[str, tuple[float, float]] = {"UPP": (100.0, 0.2), "DWN": (200.0, -0.3), "FLT": (50.0, 0.0)}


def trend_bars(start: float, step: float, n: int) -> list[OHLC]:
    bars: list[OHLC] = []
    price = start
    for i in range(n):
        o = price
        c = round(price + step if step else price + (0.05 if i % 2 else -0.05), 2)
        bars.append((o, round(max(o, c) + 0.05, 2), round(min(o, c) - 0.05, 2), c))
        price = c
    return bars


@dataclass(frozen=True)
class Market:
    universe: list[UniverseMember]
    contexts: dict[str, DayContext]
    candles: list[Candle]
    session: SessionWindow


def market(n_minutes: int = 30, *, symbols: tuple[str, ...] = ("UPP", "DWN", "FLT")) -> Market:
    universe: list[UniverseMember] = []
    contexts: dict[str, DayContext] = {}
    candles: list[Candle] = []
    for symbol in symbols:
        start, step = PROFILES[symbol]
        member = make_member(symbol, sector=f"Sector {symbol[0]}", with_future=False)
        universe.append(member)
        contexts[symbol] = make_day_context(symbol, adr=10.0, prev_close=start)
        candles.extend(make_1m_series(trend_bars(start, step, n_minutes), key=member.equity.instrument_key))
    candles.sort(key=lambda c: (c.ts, c.instrument_key))
    return Market(universe, contexts, candles, SESSION)
