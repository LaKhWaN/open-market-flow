"""A fake Yahoo chart API (synthetic prices, response shape as the real one) behind an httpx.MockTransport."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any
from urllib.parse import unquote

import httpx

from omf.market_calendar.clock import ManualClock
from omf.timeutil import FX

NOW = datetime(2026, 10, 19, 10, 0, 30, tzinfo=FX)  # a Monday; 07:00:30 UTC, FX is UTC+3 in northern summer
TODAY = date(2026, 10, 19)
Bar = tuple[int, float | None, float | None, float | None, float | None]  # epoch seconds, o, h, l, c


def epoch(moment: datetime) -> int:
    return int(moment.timestamp())


def london_midnight(day: date) -> int:
    """How Yahoo stamps a forex daily bar: 00:00 London, i.e. 23:00 UTC the evening before in summer (BST)."""
    return epoch(datetime(day.year, day.month, day.day, tzinfo=UTC) - timedelta(hours=1))


def ticker_of(request: httpx.Request) -> str:
    return unquote(request.url.path.rsplit("/", 1)[-1])


def chart(meta: dict[str, Any], bars: list[Bar]) -> dict[str, Any]:
    return {
        "chart": {
            "result": [
                {
                    "meta": meta,
                    "timestamp": [b[0] for b in bars],
                    "indicators": {
                        "quote": [
                            {
                                "open": [b[1] for b in bars],
                                "high": [b[2] for b in bars],
                                "low": [b[3] for b in bars],
                                "close": [b[4] for b in bars],
                                "volume": [0 for _ in bars],
                            }
                        ]
                    },
                }
            ],
            "error": None,
        }
    }


def not_found(ticker: str) -> httpx.Response:
    body = {
        "chart": {
            "result": None,
            "error": {"code": "Not Found", "description": f"No data found, symbol {ticker}"},
        }
    }
    return httpx.Response(404, json=body)


class FakeYahoo:
    """Serves daily bars, 1-minute bars and a live quote per Yahoo ticker; records every request."""

    def __init__(self, tickers: list[str]) -> None:
        self.tickers = {t: {"price": 1.1, "time": epoch(NOW) - 5, "daily": [], "minute": []} for t in tickers}
        self.requests: list[httpx.Request] = []
        self.failures: list[httpx.Response | Exception] = []  # served first, one per request
        self.on_request: Callable[[httpx.Request], None] | None = None

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self._handle))

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.on_request is not None:
            self.on_request(request)
        if self.failures:
            failure = self.failures.pop(0)
            if isinstance(failure, Exception):
                raise failure
            return failure
        ticker = ticker_of(request)
        data = self.tickers.get(ticker)
        if data is None:
            return not_found(ticker)
        meta = {
            "symbol": ticker,
            "longName": ticker,
            "regularMarketPrice": data["price"],
            "regularMarketTime": data["time"],
            "chartPreviousClose": 1.09,
            "priceHint": 4,
        }
        interval = request.url.params["interval"]
        return httpx.Response(200, json=chart(meta, data["daily" if interval == "1d" else "minute"]))


def seed_eurusd(fake: FakeYahoo, ticker: str = "EURUSD=X") -> None:
    """Daily bars for every calendar day Oct 5-19 (weekends included, as Yahoo has some), the current
    partial day last; 1-minute bars FX 09:00-09:59 plus the unfinished 10:00 minute, a null bar and yesterday's."""
    data = fake.tickers[ticker]
    daily: list[Bar] = []
    day = date(2026, 10, 5)
    while day < TODAY:
        base = 1.10 + (day - date(2026, 10, 5)).days / 1000
        daily.append((london_midnight(day), base, base + 0.002, base - 0.001, base + 0.001))
        day += timedelta(days=1)
    daily.append(
        (epoch(NOW) - 5, 1.2, 1.21, 1.19, 1.2)
    )  # today: Yahoo stamps the live bar with its last update
    data["daily"] = daily
    minutes: list[Bar] = [
        (epoch(NOW.replace(hour=0, minute=0, second=0) - timedelta(minutes=1)), 1.0, 1.0, 1.0, 1.0)
    ]
    for minute in range(60):
        opened = epoch(NOW.replace(hour=9, minute=minute, second=0))
        base = 1.10 + (minute % 7) / 10000
        minutes.append((opened, base, base + 0.0002, base - 0.0001, base + 0.0001))
    minutes.insert(5, (epoch(NOW.replace(hour=2, minute=5, second=0)), None, None, None, None))
    minutes.append((epoch(NOW.replace(hour=10, minute=0, second=0)), 1.1, 1.1, 1.1, 1.1))  # still forming
    data["minute"] = minutes


def clock() -> ManualClock:
    return ManualClock(NOW)
