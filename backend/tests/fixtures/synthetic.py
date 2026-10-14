"""Hand-built synthetic candles, ticks and universe members for tests.

Every price and date here is invented. Never put real market data in tests.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, timedelta

from omf.models import Candle, DayContext, Instrument, Interval, Segment, Tick, UniverseMember
from omf.timeutil import FIVE_MINUTES, ONE_MINUTE, at, ensure_ist, parse_hhmm

SESSION_DATE = date(2026, 1, 5)  # invented Monday session; not checked against the NSE calendar
KEY = "NSE_EQ|TEST"
FUT_KEY = "NSE_FO|TEST-FUT"

OHLC = tuple[float, float, float, float]


def ts(hhmm: str, d: date = SESSION_DATE) -> datetime:
    return at(d, parse_hhmm(hhmm))


def _resolve(at_: str | datetime, d: date) -> datetime:
    return ts(at_, d) if isinstance(at_, str) else ensure_ist(at_)


def _candle(
    interval: Interval,
    at_: str | datetime,
    open_: float,
    high: float,
    low: float,
    close: float,
    volume: int,
    oi: float | None,
    key: str,
    d: date,
) -> Candle:
    if high < max(open_, close) or low > min(open_, close) or low > high:
        raise ValueError(f"inconsistent OHLC o={open_} h={high} l={low} c={close}")
    return Candle(key, interval, _resolve(at_, d), open_, high, low, close, volume, oi)


def make_1m(
    at_: str | datetime,
    open_: float,
    high: float,
    low: float,
    close: float,
    *,
    volume: int = 1000,
    oi: float | None = None,
    key: str = KEY,
    d: date = SESSION_DATE,
) -> Candle:
    return _candle("1m", at_, open_, high, low, close, volume, oi, key, d)


def make_5m(
    at_: str | datetime,
    open_: float,
    high: float,
    low: float,
    close: float,
    *,
    volume: int = 5000,
    oi: float | None = None,
    key: str = KEY,
    d: date = SESSION_DATE,
) -> Candle:
    return _candle("5m", at_, open_, high, low, close, volume, oi, key, d)


def _volumes(volume: int | Sequence[int], n: int) -> list[int]:
    if isinstance(volume, int):
        return [volume] * n
    if len(volume) != n:
        raise ValueError(f"expected {n} volumes, got {len(volume)}")
    return list(volume)


def make_1m_series(
    bars: Sequence[OHLC],
    *,
    start: str = "09:15",
    volume: int | Sequence[int] = 1000,
    oi: Sequence[float | None] | None = None,
    key: str = KEY,
    d: date = SESSION_DATE,
) -> list[Candle]:
    first = ts(start, d)
    volumes = _volumes(volume, len(bars))
    ois: list[float | None] = list(oi) if oi is not None else [None] * len(bars)
    if len(ois) != len(bars):
        raise ValueError(f"expected {len(bars)} oi values, got {len(ois)}")
    return [
        make_1m(first + i * ONE_MINUTE, *bar, volume=volumes[i], oi=ois[i], key=key, d=d)
        for i, bar in enumerate(bars)
    ]


def make_5m_series(
    bars: Sequence[OHLC],
    *,
    start: str = "09:15",
    volume: int | Sequence[int] = 5000,
    key: str = KEY,
    d: date = SESSION_DATE,
) -> list[Candle]:
    first = ts(start, d)
    volumes = _volumes(volume, len(bars))
    return [
        make_5m(first + i * FIVE_MINUTES, *bar, volume=volumes[i], key=key, d=d) for i, bar in enumerate(bars)
    ]


def closes_to_ohlc(
    closes: Sequence[float], *, first_open: float | None = None, wick: float = 0.1
) -> list[OHLC]:
    bars: list[OHLC] = []
    previous = first_open if first_open is not None else closes[0]
    for close in closes:
        bars.append((previous, max(previous, close) + wick, min(previous, close) - wick, close))
        previous = close
    return bars


def bullish_bar(open_: float, size: float, wick: float = 0.0) -> OHLC:
    close = open_ + size
    return (open_, close + wick, open_ - wick, close)


def bearish_bar(open_: float, size: float, wick: float = 0.0) -> OHLC:
    close = open_ - size
    return (open_, open_ + wick, close - wick, close)


def make_instrument(
    symbol: str = "TEST",
    *,
    segment: Segment = "NSE_EQ",
    key: str | None = None,
    expiry: date | None = None,
    underlying_key: str | None = None,
    tick_size: float = 0.05,
    lot_size: int = 1,
    name: str | None = None,
) -> Instrument:
    is_future = segment == "NSE_FO"
    return Instrument(
        instrument_key=key or (f"NSE_FO|{symbol}-FUT" if is_future else f"NSE_EQ|{symbol}"),
        symbol=symbol,
        trading_symbol=f"{symbol} FUT" if is_future else symbol,
        name=name or f"{symbol.title()} Ltd",
        segment=segment,
        instrument_type="FUT" if is_future else "EQ",
        lot_size=lot_size,
        tick_size=tick_size,
        expiry=expiry if expiry is not None or not is_future else SESSION_DATE + timedelta(days=22),
        underlying_key=underlying_key if underlying_key is not None or not is_future else f"NSE_EQ|{symbol}",
    )


def make_member(
    symbol: str = "TEST", *, sector: str = "Test Sector", banned: bool = False, with_future: bool = True
) -> UniverseMember:
    equity = make_instrument(symbol)
    future = make_instrument(symbol, segment="NSE_FO") if with_future else None
    return UniverseMember(symbol, equity.name, sector, equity, future, banned)


def make_day_context(
    symbol: str = "TEST",
    *,
    adr: float | None = 10.0,
    prev_close: float | None = 100.0,
    prev_high: float | None = None,
    prev_low: float | None = None,
    prev_fut_close: float | None = None,
    prev_fut_oi: float | None = None,
    session_date: date = SESSION_DATE,
    adr_sessions_used: int = 35,
    warnings: tuple[str, ...] = (),
) -> DayContext:
    if prev_close is not None and adr is not None:
        prev_high = prev_high if prev_high is not None else prev_close + adr / 2
        prev_low = prev_low if prev_low is not None else prev_close - adr / 2
    return DayContext(
        symbol,
        session_date,
        adr,
        adr_sessions_used,
        prev_close,
        prev_high,
        prev_low,
        prev_fut_close,
        prev_fut_oi,
        warnings,
    )


def make_tick(
    at_: str | datetime,
    ltp: float,
    *,
    key: str = KEY,
    volume_today: int | None = None,
    ltq: int | None = None,
    oi: float | None = None,
    prev_close: float | None = None,
    delay_ms: int = 100,
    d: date = SESSION_DATE,
) -> Tick:
    exchange_ts = _resolve(at_, d)
    return Tick(
        key,
        exchange_ts,
        exchange_ts + timedelta(milliseconds=delay_ms),
        ltp,
        ltq,
        volume_today,
        oi,
        prev_close,
    )
