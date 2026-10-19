"""YahooAdapter: unofficial, delayed forex and gold prices from Yahoo Finance's public chart endpoint.

DEV / PERSONAL USE ONLY: Yahoo's terms do not allow redistributing its data or commercial use, so this exists
to view the forex dashboard locally without a broker account. Production data stays cTrader. No API key.
Prices are polled (one request per symbol per poll, a few at a time); there is no push feed.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from datetime import date, datetime, time, timedelta
from typing import Any, Literal

import httpx

from omf.adapters.base import AdapterError, AuthStatus, ConnectionEvent, FeedEvent
from omf.config.loader import EnvSettings, LoadedConfig
from omf.market_calendar.clock import Clock
from omf.models import Candle, Instrument, Interval, Tick
from omf.timeutil import FX, at, from_epoch_ms

log = logging.getLogger(__name__)

CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; open-market-flow-dev)"}
# Yahoo has no spot gold pair; gold futures are the closest free series.
TICKERS = {"XAUUSD": "GC=F"}
CONCURRENCY = 5
RETRIES = 3  # after the first try: waits of 1, 2, 4 s on HTTP 429 / 5xx
MIDNIGHT = time(0)
SATURDAY = 5
ONE_MINUTE = timedelta(minutes=1)
Bar = tuple[datetime, float, float, float, float]


def yahoo_ticker(symbol: str) -> str:
    return TICKERS.get(symbol, f"{symbol}=X")


def _digits(symbol: str) -> int:
    return 2 if symbol.startswith("XAU") else 3 if symbol.endswith("JPY") else 5


class NoYahooData(AdapterError):
    """Yahoo does not know the ticker."""


def _bars(result: dict[str, Any]) -> list[Bar]:
    """(open time, o, h, l, c) per bar; bars with a missing value are skipped."""
    quote = ((result.get("indicators") or {}).get("quote") or [{}])[0]
    columns = [quote.get(k) or [] for k in ("open", "high", "low", "close")]
    bars: list[Bar] = []
    for stamp, o, h, low, c in zip(result.get("timestamp") or [], *columns, strict=False):
        if None in (stamp, o, h, low, c):
            continue
        bars.append((from_epoch_ms(int(stamp) * 1000), o, h, low, c))
    return bars


class YahooAdapter:
    name = "yahoo"

    def __init__(
        self,
        *,
        symbols: Sequence[str],
        clock: Clock,
        http: httpx.AsyncClient | None = None,
        poll_seconds: float = 15.0,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._symbols = list(symbols)
        self._clock = clock
        self._http = http or httpx.AsyncClient(timeout=15.0)
        self._owns_http = http is None
        self._poll = poll_seconds
        self._sleep = sleep
        self._slots = asyncio.Semaphore(CONCURRENCY)

    @classmethod
    def from_config(cls, cfg: LoadedConfig, env: EnvSettings, clock: Clock) -> YahooAdapter:
        return cls(symbols=cfg.app.market.symbols, clock=clock)

    async def ensure_auth(self) -> AuthStatus:
        return AuthStatus(True, "none", None, "Yahoo Finance (unofficial, delayed, dev only)")

    # -- requests ---------------------------------------------------------------------------------

    async def _fetch(self, symbol: str, interval: str, span: str) -> dict[str, Any]:
        """The chart `result` for one symbol. Short errors only: a status code or an exception type."""
        url = CHART_URL + yahoo_ticker(symbol)
        params = {"interval": interval, "range": span}
        for attempt in range(RETRIES + 1):
            try:
                async with self._slots:
                    response = await self._http.get(url, params=params, headers=HEADERS)
            except httpx.HTTPError as exc:
                raise AdapterError(f"Yahoo request failed ({type(exc).__name__})") from None
            status = response.status_code
            if status == httpx.codes.NOT_FOUND:
                raise NoYahooData(f"no Yahoo data for {symbol}")
            if status == httpx.codes.TOO_MANY_REQUESTS or status >= httpx.codes.INTERNAL_SERVER_ERROR:
                if attempt < RETRIES:
                    await self._sleep(float(2**attempt))
                    continue
            if status != httpx.codes.OK:
                raise AdapterError(f"Yahoo returned HTTP {status}")
            return _result(response, symbol)
        raise AssertionError("unreachable")  # pragma: no cover

    def _symbol(self, key: str) -> str:
        symbol = key.removeprefix("FX|")
        if not key.startswith("FX|") or symbol not in self._symbols:
            raise AdapterError(f"unknown Yahoo instrument {key}")
        return symbol

    # -- instruments ------------------------------------------------------------------------------

    async def get_instruments(self) -> list[Instrument]:
        async def probe(symbol: str) -> Instrument | None:
            try:
                result = await self._fetch(symbol, "1d", "5d")
            except NoYahooData:
                log.warning("Yahoo has no data for %s", symbol)
                return None
            name = (result.get("meta") or {}).get("longName") or symbol
            return Instrument(
                f"FX|{symbol}", symbol, symbol, str(name), "FX", "SPOT", 1, 10 ** -_digits(symbol), None, None
            )

        found = await asyncio.gather(*(probe(s) for s in self._symbols))
        return [i for i in found if i is not None]

    # -- history ----------------------------------------------------------------------------------

    @staticmethod
    def _candle(key: str, interval: Interval, bar: Bar, ts: datetime, digits: int) -> Candle:
        o, h, low, c = (round(v, digits) for v in bar[1:])
        # Yahoo's high/low can miss the open or close by a rounding hair: keep the candle consistent.
        return Candle(key, interval, ts, o, max(o, h, low, c), min(o, h, low, c), c, 0, None)

    async def get_daily_history(self, instrument_key: str, start: date, end: date) -> list[Candle]:
        symbol = self._symbol(instrument_key)
        if start > end:
            return []
        today = self._clock.now().date()
        days = (today - start).days
        span = "60d" if days <= 55 else "1y" if days <= 360 else "5y"
        found: dict[date, Candle] = {}
        for bar in _bars(await self._fetch(symbol, "1d", span)):
            # Yahoo stamps a daily bar at London midnight, which is early hours of the next FX date's session.
            fx_day = bar[0].astimezone(FX).date()
            if fx_day.weekday() >= SATURDAY or not start <= fx_day <= end or fx_day >= today:
                continue  # the engine is weekday-based and a daily history only holds completed days
            found[fx_day] = self._candle(instrument_key, "1d", bar, at(fx_day, MIDNIGHT), _digits(symbol))
        return [found[d] for d in sorted(found)]

    async def _minutes(self, instrument_key: str, span: str) -> list[Candle]:
        symbol = self._symbol(instrument_key)
        candles = {
            bar[0]: self._candle(instrument_key, "1m", bar, bar[0], _digits(symbol))
            for bar in _bars(await self._fetch(symbol, "1m", span))
        }
        return [candles[ts] for ts in sorted(candles)]

    async def get_intraday_history(self, instrument_key: str) -> list[Candle]:
        now = self._clock.now()
        candles = await self._minutes(
            instrument_key, "2d"
        )  # a "1d" range starts at London midnight, after FX 00:00
        return [c for c in candles if c.ts.date() == now.date() and c.ts + ONE_MINUTE <= now]

    async def get_minute_history(self, instrument_key: str, day: date) -> list[Candle]:
        return [c for c in await self._minutes(instrument_key, "7d") if c.ts.date() == day]

    # -- stream -----------------------------------------------------------------------------------

    def _event(self, state: Literal["connected", "disconnected"], detail: str) -> ConnectionEvent:
        return ConnectionEvent(self._clock.now(), state, detail)

    async def _quote(self, symbol: str) -> tuple[float, int] | None:
        """(last price, quote time) or None when Yahoo has no quote for the symbol."""
        try:
            meta = (await self._fetch(symbol, "1m", "1d")).get("meta") or {}
        except NoYahooData:
            return None
        price, stamp = meta.get("regularMarketPrice"), meta.get("regularMarketTime")
        if price is None or stamp is None:
            return None
        return round(float(price), _digits(symbol)), int(stamp)

    async def stream(self, instrument_keys: Sequence[str]) -> AsyncIterator[FeedEvent]:
        keys = {self._symbol(k): k for k in instrument_keys}
        yield self._event("connected", "Yahoo Finance (polling)")
        last: dict[str, tuple[float, int]] = {}
        while True:
            try:
                quotes = await asyncio.gather(*(self._quote(s) for s in keys))
            except AdapterError as exc:
                yield self._event("disconnected", str(exc))  # the runtime restarts the stream with backoff
                return
            for symbol, quote in zip(keys, quotes, strict=True):
                if quote is None or last.get(symbol) == quote:
                    continue  # nothing new (e.g. the market is closed)
                last[symbol] = quote
                yield Tick(
                    keys[symbol],
                    from_epoch_ms(quote[1] * 1000),
                    self._clock.now(),
                    quote[0],
                    1,
                    None,
                    None,
                    None,
                )
            await self._sleep(self._poll)

    async def aclose(self) -> None:
        if self._owns_http:
            await self._http.aclose()


def _result(response: httpx.Response, symbol: str) -> dict[str, Any]:
    try:
        chart = response.json()["chart"]
        error, results = chart.get("error"), chart.get("result")
    except (ValueError, KeyError, AttributeError, TypeError):
        raise AdapterError("unexpected Yahoo response") from None
    if error:
        code = error.get("code") if isinstance(error, dict) else None
        if code == "Not Found":
            raise NoYahooData(f"no Yahoo data for {symbol}")
        raise AdapterError(f"Yahoo error: {code}")
    if not results or not isinstance(results[0], dict):
        raise NoYahooData(f"no Yahoo data for {symbol}")
    return results[0]
