"""Deterministic synthetic market data for tests and `OMF_BROKER=fake` dev mode.

Every price, volume and open-interest value here is invented. Symbols are made up. Fake expiries
are the last Tuesday of each month, which is a convenience rule, not NSE's calendar. Holidays are
ignored: every weekday is a session. The same seed always produces the same data.
"""

from __future__ import annotations

import asyncio
import calendar as std_calendar
import math
import random
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Literal

from omf.adapters.base import (
    AdapterError,
    AuthStatus,
    ConnectionEvent,
    FeedEvent,
    MarketDataAdapter,
    MarketStatusEvent,
)
from omf.market_calendar.calendar import REGULAR, SessionWindow
from omf.market_calendar.clock import Clock
from omf.models import Candle, Instrument, InstrumentType, Tick
from omf.timeutil import ONE_MINUTE, at, floor_minute

Profile = Literal["trend_up", "trend_down", "mild_up", "mild_down", "chop", "flat"]


@dataclass(frozen=True, slots=True)
class FakeStock:
    symbol: str
    name: str
    sector: str
    profile: Profile


DEFAULT_STOCKS: tuple[FakeStock, ...] = (
    FakeStock("FAKEBANK", "Fake Bank Ltd", "Financial Services", "trend_up"),
    FakeStock("FAKEFIN", "Fake Finance Ltd", "Financial Services", "mild_up"),
    FakeStock("FAKEIT", "Fake Infotech Ltd", "Information Technology", "trend_down"),
    FakeStock("FAKESOFT", "Fake Software Ltd", "Information Technology", "mild_down"),
    FakeStock("FAKEAUTO", "Fake Auto Ltd", "Automobile and Auto Components", "chop"),
    FakeStock("FAKEMOTO", "Fake Motors Ltd", "Automobile and Auto Components", "trend_up"),
    FakeStock("FAKEPHARMA", "Fake Pharma Ltd", "Healthcare", "trend_down"),
    FakeStock("FAKEMED", "Fake Medicare Ltd", "Healthcare", "flat"),
    FakeStock("FAKESTEEL", "Fake Steel Ltd", "Metals & Mining", "mild_up"),
    FakeStock("FAKEMETAL", "Fake Metals Ltd", "Metals & Mining", "chop"),
    FakeStock("FAKEPOWER", "Fake Power Ltd", "Power", "trend_up"),
    FakeStock("FAKEOIL", "Fake Oil Ltd", "Oil Gas & Consumable Fuels", "mild_down"),
)

# Fraction of the open the day drifts by its close, per profile.
_TREND: dict[Profile, float] = {
    "trend_up": 0.03,
    "trend_down": -0.03,
    "mild_up": 0.012,
    "mild_down": -0.012,
    "chop": 0.0,
    "flat": 0.0,
}
# Per-minute noise of a mean-reverting deviation around the trend line.
_NOISE: dict[Profile, float] = {
    "trend_up": 0.0004,
    "trend_down": 0.0004,
    "mild_up": 0.0004,
    "mild_down": 0.0004,
    "chop": 0.0012,
    "flat": 0.0002,
}
# Fractional change of futures OI over the day versus the previous day's close.
_OI_DRIFT: dict[Profile, float] = {
    "trend_up": 0.06,
    "trend_down": 0.06,
    "mild_up": -0.04,
    "mild_down": -0.04,
    "chop": 0.004,
    "flat": -0.002,
}

TICK_SIZE = 0.05
FUTURES_BASIS = 1.004
FUTURES_LOT = 500
ANCHOR_DATE = date(2024, 1, 1)
_TICK_SECONDS = (5, 20, 35, 50)
_LATENCY = timedelta(milliseconds=150)


def _is_index(key: str) -> bool:
    return key.startswith(("NSE_INDEX|", "BSE_INDEX|"))


def round_to_tick(price: float) -> float:
    return round(round(price / TICK_SIZE) * TICK_SIZE, 2)


def fake_expiry(year: int, month: int) -> date:
    """Fake monthly expiry: the last Tuesday of the month (not an NSE rule)."""
    day = date(year, month, std_calendar.monthrange(year, month)[1])
    while day.weekday() != 1:
        day -= timedelta(days=1)
    return day


def _next_month(year: int, month: int) -> tuple[int, int]:
    return (year + 1, 1) if month == 12 else (year, month + 1)


def _is_business_day(d: date) -> bool:
    return d.weekday() < 5


def _previous_business_day(d: date) -> date:
    d -= timedelta(days=1)
    while not _is_business_day(d):
        d -= timedelta(days=1)
    return d


@dataclass(frozen=True, slots=True)
class _Bar:
    open: float
    high: float
    low: float
    close: float
    volume: int
    oi: float | None


def _bar(open_: float, high: float, low: float, close: float, volume: int, oi: float | None) -> _Bar:
    o, c = round_to_tick(open_), round_to_tick(close)
    return _Bar(o, max(round_to_tick(high), o, c), min(round_to_tick(low), o, c), c, volume, oi)


class FakeAdapter:
    name = "fake"

    def __init__(
        self,
        clock: Clock,
        *,
        seed: int = 7,
        stocks: Sequence[FakeStock] = DEFAULT_STOCKS,
        session_open: time = time(9, 15),
        session_close: time = time(15, 30),
        realtime: bool = False,
        stream_until: time | None = None,
    ) -> None:
        self._clock = clock
        self._seed = seed
        self._stocks = {stock.symbol: stock for stock in stocks}
        self._open = session_open
        self._close = session_close
        self._realtime = realtime
        self._stream_until = stream_until
        self._daily: dict[str, dict[date, _Bar]] = {}
        self._paths: dict[tuple[str, InstrumentType, date], list[_Bar]] = {}

    # ------------------------------------------------------------------ public

    @property
    def stocks(self) -> tuple[FakeStock, ...]:
        return tuple(self._stocks.values())

    def sector_map(self) -> dict[str, str]:
        return {stock.symbol: stock.sector for stock in self._stocks.values()}

    def session_for(self, d: date) -> SessionWindow | None:
        if not _is_business_day(d):
            return None
        return SessionWindow(d, at(d, self._open), at(d, self._close), None, REGULAR)

    async def ensure_auth(self) -> AuthStatus:
        return AuthStatus(ok=True, method="none", expires_at=None, message="fake adapter: no broker login")

    async def get_instruments(self) -> list[Instrument]:
        out: list[Instrument] = []
        for stock in self._stocks.values():
            out.append(self._equity(stock))
            out.extend(self._future(stock, expiry) for expiry in self._expiries(self._clock.now().date()))
        return out

    async def get_daily_history(self, instrument_key: str, start: date, end: date) -> list[Candle]:
        stock, kind = self._resolve(instrument_key)
        today = self._clock.now().date()
        out: list[Candle] = []
        day = max(start, ANCHOR_DATE)
        while day <= end and day < today:
            if _is_business_day(day):
                bar = self._daily_bar(stock, day)
                if kind == "FUT":
                    bar = self._as_future(bar, self._future_daily_oi(stock, day), max(1, bar.volume // 3))
                out.append(self._candle(instrument_key, "1d", at(day, time(0, 0)), bar))
            day += timedelta(days=1)
        return out

    async def get_intraday_history(self, instrument_key: str) -> list[Candle]:
        stock, kind = self._resolve(instrument_key)
        now = self._clock.now()
        session = self.session_for(now.date())
        if session is None:
            return []
        out: list[Candle] = []
        for start, bar in zip(session.minute_starts(), self._path(stock, kind, now.date()), strict=True):
            if start + ONE_MINUTE > now:
                break
            out.append(self._candle(instrument_key, "1m", start, bar))
        return out

    async def get_minute_history(self, instrument_key: str, day: date) -> list[Candle]:
        stock, kind = self._resolve(instrument_key)
        session = self.session_for(day)
        if session is None:
            return []
        now = self._clock.now()
        out: list[Candle] = []
        for start, bar in zip(session.minute_starts(), self._path(stock, kind, day), strict=True):
            if start + ONE_MINUTE > now:
                break
            out.append(self._candle(instrument_key, "1m", start, bar))
        return out

    async def stream(self, instrument_keys: Sequence[str]) -> AsyncIterator[FeedEvent]:
        now = self._clock.now()
        yield ConnectionEvent(received_ts=now, state="connected", detail="fake feed")
        session = self.session_for(now.date())
        status = "open" if session is not None and session.contains(now) else "closed"
        yield MarketStatusEvent(received_ts=now, segment_status={"NSE_EQ": status, "NSE_FO": status})
        if session is None:
            return
        first = floor_minute(now)
        stop = session.close
        if self._stream_until is not None:
            stop = min(stop, at(now.date(), self._stream_until))
        ticks: list[Tick] = []
        for key in instrument_keys:
            if _is_index(key):
                ticks.extend(self._index_ticks(key, now.date(), first, stop))
                continue
            stock, kind = self._resolve(key)
            prev_close = self._prev_close(stock, kind, now.date())
            volume = 0
            for start, bar in zip(session.minute_starts(), self._path(stock, kind, now.date()), strict=True):
                if start >= stop:
                    break
                if start >= first:
                    ticks.extend(self._minute_ticks(key, start, bar, volume, prev_close))
                volume += bar.volume
        ticks.sort(key=lambda t: (t.received_ts, t.instrument_key))
        for tick in ticks:
            if self._realtime:
                delay = (tick.received_ts - self._clock.now()).total_seconds()
                if delay > 0:
                    await asyncio.sleep(delay)
            else:
                await asyncio.sleep(0)
            yield tick

    async def get_quotes(
        self, instrument_keys: Sequence[str]
    ) -> dict[str, tuple[float | None, float | None]]:
        """Synthetic index quotes: the level at the clock's minute (or the close after hours) and its base."""
        now = self._clock.now()
        session = self.session_for(now.date())
        out: dict[str, tuple[float | None, float | None]] = {}
        for key in instrument_keys:
            if not _is_index(key):
                continue
            base = self._index_base(key)
            if session is None or now < session.open:
                out[key] = (base, base)
                continue
            levels = self._index_levels(key, now.date())
            minute = min(len(levels) - 1, max(0, int((now - session.open).total_seconds() // 60)))
            out[key] = (levels[minute], base)
        return out

    # ----------------------------------------------------------------- helpers

    def _index_base(self, key: str) -> float:
        if "VIX" in key.upper():
            return 14.0
        return round(18_000 + self._rng("index", key).random() * 50_000, 2)

    def _index_levels(self, key: str, d: date) -> list[float]:
        """Index level at each minute's close: its base moved by the average % move of the fake stocks
        (VIX moves the other way, three times as much)."""
        base = self._index_base(key)
        paths = [(self._path(s, "EQ", d), self._prev_close(s, "EQ", d)) for s in self._stocks.values()]
        n = min(len(p) for p, _ in paths)
        out = []
        for i in range(n):
            mean = sum(p[i].close / prev - 1 for p, prev in paths) / len(paths)
            factor = 1 - 3 * mean if "VIX" in key.upper() else 1 + mean
            out.append(round(base * factor, 2))
        return out

    def _index_ticks(self, key: str, d: date, first: datetime, stop: datetime) -> list[Tick]:
        session = self.session_for(d)
        if session is None:
            return []
        base = self._index_base(key)
        out = []
        for start, level in zip(session.minute_starts(), self._index_levels(key, d), strict=False):
            if start >= stop:
                break
            if start >= first:
                stamp = start + timedelta(seconds=30)
                out.append(Tick(key, stamp, stamp, level, None, None, None, base))
        return out

    def _rng(self, *parts: object) -> random.Random:
        return random.Random(":".join([str(self._seed), *(str(p) for p in parts)]))

    def _equity(self, stock: FakeStock) -> Instrument:
        return Instrument(
            instrument_key=f"NSE_EQ|{stock.symbol}",
            symbol=stock.symbol,
            trading_symbol=stock.symbol,
            name=stock.name,
            segment="NSE_EQ",
            instrument_type="EQ",
            lot_size=1,
            tick_size=TICK_SIZE,
            expiry=None,
            underlying_key=None,
        )

    def _future(self, stock: FakeStock, expiry: date) -> Instrument:
        return Instrument(
            instrument_key=f"NSE_FO|{stock.symbol}-{expiry:%Y%m%d}",
            symbol=stock.symbol,
            trading_symbol=f"{stock.symbol} FUT {expiry:%d %b %y}".upper(),
            name=stock.name,
            segment="NSE_FO",
            instrument_type="FUT",
            lot_size=FUTURES_LOT,
            tick_size=TICK_SIZE,
            expiry=expiry,
            underlying_key=f"NSE_EQ|{stock.symbol}",
        )

    @staticmethod
    def _expiries(today: date) -> tuple[date, date]:
        current = fake_expiry(today.year, today.month)
        if today > current:
            current = fake_expiry(*_next_month(today.year, today.month))
        return current, fake_expiry(*_next_month(current.year, current.month))

    def _resolve(self, key: str) -> tuple[FakeStock, InstrumentType]:
        segment, _, rest = key.partition("|")
        if segment == "NSE_EQ" and rest in self._stocks:
            return self._stocks[rest], "EQ"
        if segment == "NSE_FO":
            symbol, _, expiry = rest.rpartition("-")
            if symbol in self._stocks and len(expiry) == 8 and expiry.isdigit():
                return self._stocks[symbol], "FUT"
        raise AdapterError(f"unknown instrument key {key!r}")

    @staticmethod
    def _candle(key: str, interval: Literal["1m", "1d"], start: datetime, bar: _Bar) -> Candle:
        return Candle(key, interval, start, bar.open, bar.high, bar.low, bar.close, bar.volume, bar.oi)

    def _base_price(self, stock: FakeStock) -> float:
        return self._rng(stock.symbol, "base").uniform(100.0, 3000.0)

    def _daily_bar(self, stock: FakeStock, d: date) -> _Bar:
        if d < ANCHOR_DATE:
            raise AdapterError(f"fake history starts at {ANCHOR_DATE}")
        cache = self._daily.setdefault(stock.symbol, {})
        if d in cache:
            return cache[d]
        latest = max((k for k in cache if k < d), default=None)
        prev_close = cache[latest].close if latest is not None else self._base_price(stock)
        day = latest + timedelta(days=1) if latest is not None else ANCHOR_DATE
        while day <= d:
            if _is_business_day(day):
                rng = self._rng(stock.symbol, "daily", day)
                open_ = prev_close * (1 + rng.gauss(0, 0.004))
                close = open_ * (1 + rng.gauss(0, 0.012))
                high = max(open_, close) * (1 + abs(rng.gauss(0, 0.006)))
                low = min(open_, close) * (1 - abs(rng.gauss(0, 0.006)))
                cache[day] = _bar(open_, high, low, close, rng.randint(200_000, 2_000_000), None)
                prev_close = cache[day].close
            day += timedelta(days=1)
        return cache[d]

    def _future_daily_oi(self, stock: FakeStock, d: date) -> float:
        base = self._rng(stock.symbol, "oi_base").randint(1_000_000, 20_000_000)
        return float(round(base * (1 + 0.05 * math.sin(d.toordinal() / 7))))

    @staticmethod
    def _as_future(bar: _Bar, oi: float, volume: int) -> _Bar:
        b = FUTURES_BASIS
        return _bar(bar.open * b, bar.high * b, bar.low * b, bar.close * b, volume, oi)

    def _prev_close(self, stock: FakeStock, kind: InstrumentType, d: date) -> float:
        close = self._daily_bar(stock, _previous_business_day(d)).close
        return round_to_tick(close * FUTURES_BASIS) if kind == "FUT" else close

    def _path(self, stock: FakeStock, kind: InstrumentType, d: date) -> list[_Bar]:
        key = (stock.symbol, kind, d)
        if key in self._paths:
            return self._paths[key]
        session = self.session_for(d)
        if session is None:
            return []
        if kind == "FUT":
            equity = self._path(stock, "EQ", d)
            prev_oi = self._future_daily_oi(stock, _previous_business_day(d))
            drift = _OI_DRIFT[stock.profile]
            n = len(equity)
            bars = [
                self._as_future(
                    bar, float(round(prev_oi * (1 + drift * (i + 1) / n))), max(1, bar.volume // 3)
                )
                for i, bar in enumerate(equity)
            ]
        else:
            bars = self._equity_path(stock, d, len(session.minute_starts()))
        self._paths[key] = bars
        return bars

    def _equity_path(self, stock: FakeStock, d: date, n: int) -> list[_Bar]:
        rng = self._rng(stock.symbol, "intraday", d)
        prev_close = self._daily_bar(stock, _previous_business_day(d)).close
        day_open = round_to_tick(prev_close * (1 + rng.gauss(0, 0.003)))
        trend, noise = _TREND[stock.profile], _NOISE[stock.profile]
        deviation = 0.0
        previous = day_open
        bars: list[_Bar] = []
        for i in range(n):
            deviation = 0.9 * deviation + rng.gauss(0, noise)
            close = day_open * (1 + trend * (i + 1) / n + deviation)
            wick_up = abs(rng.gauss(0, noise * 0.5)) * day_open
            wick_down = abs(rng.gauss(0, noise * 0.5)) * day_open
            bar = _bar(
                previous,
                max(previous, close) + wick_up,
                min(previous, close) - wick_down,
                close,
                rng.randint(2_000, 20_000),
                None,
            )
            bars.append(bar)
            previous = bar.close
        return bars

    @staticmethod
    def _minute_ticks(
        key: str, start: datetime, bar: _Bar, volume_before: int, prev_close: float
    ) -> list[Tick]:
        rising = bar.close >= bar.open
        prices = (
            (bar.open, bar.low, bar.high, bar.close) if rising else (bar.open, bar.high, bar.low, bar.close)
        )
        part = bar.volume // 4
        sizes = (part, part, part, bar.volume - 3 * part)
        ticks: list[Tick] = []
        cumulative = volume_before
        for second, price, size in zip(_TICK_SECONDS, prices, sizes, strict=True):
            cumulative += size
            exchange_ts = start + timedelta(seconds=second)
            ticks.append(
                Tick(key, exchange_ts, exchange_ts + _LATENCY, price, size, cumulative, bar.oi, prev_close)
            )
        return ticks


def _conforms(adapter: FakeAdapter) -> MarketDataAdapter:
    return adapter
