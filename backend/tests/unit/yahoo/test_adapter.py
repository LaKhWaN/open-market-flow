import asyncio
import json
from datetime import date, time, timedelta

import httpx
import pytest

from omf.adapters.base import AdapterError, ConnectionEvent, FeedEvent
from omf.adapters.yahoo.adapter import YahooAdapter, yahoo_ticker
from omf.models import Tick
from omf.timeutil import FX, at, set_market_tz
from tests.adapters.yahoo.fake import (
    NOW,
    TODAY,
    FakeYahoo,
    chart,
    clock,
    epoch,
    london_midnight,
    seed_eurusd,
    ticker_of,
)

EUR = "FX|EURUSD"


@pytest.fixture(autouse=True)
def _fx() -> None:
    set_market_tz(FX)  # conftest resets it after the test


class Sleeps:
    def __init__(self) -> None:
        self.delays: list[float] = []

    async def __call__(self, delay: float) -> None:
        self.delays.append(delay)


def adapter_for(fake: FakeYahoo, symbols: list[str], sleeps: Sleeps | None = None) -> YahooAdapter:
    return YahooAdapter(symbols=symbols, clock=clock(), http=fake.client(), sleep=sleeps or Sleeps())


def test_ticker_mapping() -> None:
    assert yahoo_ticker("EURUSD") == "EURUSD=X"
    assert yahoo_ticker("GBPJPY") == "GBPJPY=X"
    assert yahoo_ticker("XAUUSD") == "GC=F"  # gold futures: Yahoo has no XAUUSD=X


async def test_ensure_auth_never_touches_the_network() -> None:
    fake = FakeYahoo([])
    status = await adapter_for(fake, ["EURUSD"]).ensure_auth()
    assert status.ok and status.method == "none" and "dev only" in status.message
    assert fake.requests == []


async def test_instruments_omit_tickers_yahoo_does_not_know() -> None:
    fake = FakeYahoo(["EURUSD=X", "USDJPY=X", "GC=F"])
    found = await adapter_for(fake, ["EURUSD", "USDJPY", "XAUUSD", "NOPEUSD"]).get_instruments()
    assert [(i.instrument_key, i.segment, i.instrument_type, i.lot_size) for i in found] == [
        ("FX|EURUSD", "FX", "SPOT", 1),
        ("FX|USDJPY", "FX", "SPOT", 1),
        ("FX|XAUUSD", "FX", "SPOT", 1),
    ]
    assert [i.tick_size for i in found] == pytest.approx([1e-5, 1e-3, 1e-2])
    assert {ticker_of(r) for r in fake.requests} == {"EURUSD=X", "USDJPY=X", "GC=F", "NOPEUSD=X"}


async def test_every_request_has_a_user_agent() -> None:
    fake = FakeYahoo(["EURUSD=X"])
    await adapter_for(fake, ["EURUSD"]).get_instruments()
    assert fake.requests and all("Mozilla" in r.headers["user-agent"] for r in fake.requests)


async def test_unknown_key_is_an_adapter_error_without_a_request() -> None:
    fake = FakeYahoo(["EURUSD=X"])
    adapter = adapter_for(fake, ["EURUSD"])
    for call in (
        adapter.get_intraday_history("FX|NOPE"),
        adapter.get_daily_history("NSE_EQ|X", TODAY - timedelta(days=5), TODAY),
        adapter.get_minute_history("FX|NOPE", TODAY),
    ):
        with pytest.raises(AdapterError):
            await call
    assert fake.requests == []


async def test_history_of_a_ticker_yahoo_lacks_is_an_adapter_error() -> None:
    fake = FakeYahoo([])
    with pytest.raises(AdapterError, match="no Yahoo data"):
        await adapter_for(fake, ["EURUSD"]).get_intraday_history(EUR)


async def test_daily_bars_are_stamped_at_their_fx_market_date() -> None:
    fake = FakeYahoo(["EURUSD=X"])
    seed_eurusd(fake)
    candles = await adapter_for(fake, ["EURUSD"]).get_daily_history(EUR, date(2026, 10, 5), TODAY)
    # London-midnight bars (23:00 UTC the evening before) fall on the next FX date's early hours.
    assert [c.ts.date() for c in candles] == [date(2026, 10, d) for d in (5, 6, 7, 8, 9, 12, 13, 14, 15, 16)]
    assert all(c.ts == at(c.ts.date(), time(0)) and c.interval == "1d" and c.volume == 0 for c in candles)
    assert candles[0].instrument_key == EUR and candles[0].open == 1.1


async def test_daily_history_drops_weekends_and_the_partial_current_day() -> None:
    fake = FakeYahoo(["EURUSD=X"])
    seed_eurusd(fake)
    # asking through today and beyond still yields only completed prior weekdays
    candles = await adapter_for(fake, ["EURUSD"]).get_daily_history(
        EUR, date(2026, 10, 5), TODAY + timedelta(days=3)
    )
    dates = [c.ts.date() for c in candles]
    assert all(d.weekday() < 5 for d in dates)
    assert TODAY not in dates and dates[-1] == date(2026, 10, 16)


async def test_daily_history_respects_the_requested_range() -> None:
    fake = FakeYahoo(["EURUSD=X"])
    seed_eurusd(fake)
    candles = await adapter_for(fake, ["EURUSD"]).get_daily_history(
        EUR, date(2026, 10, 8), date(2026, 10, 13)
    )
    assert [c.ts.date() for c in candles] == [date(2026, 10, d) for d in (8, 9, 12, 13)]
    assert await adapter_for(fake, ["EURUSD"]).get_daily_history(EUR, TODAY, TODAY - timedelta(days=1)) == []


async def test_null_bars_are_skipped_and_prices_rounded_to_the_pair_digits() -> None:
    fake = FakeYahoo(["USDJPY=X"])
    day = date(2026, 10, 14)
    fake.tickers["USDJPY=X"]["daily"] = [
        (london_midnight(day), 149.123456789, 149.5, 148.9, 149.0),
        (london_midnight(date(2026, 10, 15)), None, None, None, None),
        (london_midnight(date(2026, 10, 16)), 149.0, 149.1, 148.0, None),
    ]
    candles = await adapter_for(fake, ["USDJPY"]).get_daily_history("FX|USDJPY", day, TODAY)
    assert [(c.ts.date(), c.open) for c in candles] == [(day, 149.123)]


async def test_a_bar_whose_high_or_low_misses_its_open_close_is_widened() -> None:
    fake = FakeYahoo(["EURUSD=X"])
    fake.tickers["EURUSD=X"]["daily"] = [(london_midnight(date(2026, 10, 14)), 1.10, 1.09, 1.105, 1.12)]
    (bar,) = await adapter_for(fake, ["EURUSD"]).get_daily_history(EUR, date(2026, 10, 14), TODAY)
    assert bar.low <= min(bar.open, bar.close) and bar.high >= max(bar.open, bar.close)


async def test_intraday_has_only_finished_minutes_of_the_current_fx_day() -> None:
    fake = FakeYahoo(["EURUSD=X"])
    seed_eurusd(fake)
    candles = await adapter_for(fake, ["EURUSD"]).get_intraday_history(EUR)
    stamps = [c.ts for c in candles]
    assert (
        stamps == sorted(stamps) and len(candles) == 60
    )  # 09:00-09:59; null bar, yesterday's and 10:00 are out
    assert stamps[0] == NOW.replace(hour=9, minute=0, second=0) and stamps[-1].minute == 59
    assert all(c.interval == "1m" and c.volume == 0 and c.oi is None for c in candles)
    assert all(c.ts + timedelta(minutes=1) <= NOW for c in candles)


async def test_minute_history_for_a_day_uses_the_seven_day_window() -> None:
    fake = FakeYahoo(["EURUSD=X"])
    seed_eurusd(fake)
    candles = await adapter_for(fake, ["EURUSD"]).get_minute_history(EUR, TODAY)
    assert candles and all(c.ts.date() == TODAY for c in candles)
    assert fake.requests[-1].url.params["range"] == "7d" and fake.requests[-1].url.params["interval"] == "1m"
    assert await adapter_for(fake, ["EURUSD"]).get_minute_history(EUR, TODAY - timedelta(days=3)) == []


# -- stream -------------------------------------------------------------------------------------------------


async def collect(adapter: YahooAdapter, keys: list[str], *, until: int) -> list[FeedEvent]:
    """The first `until` events; the stream is infinite while Yahoo answers."""
    out: list[FeedEvent] = []
    stream = adapter.stream(keys)
    try:
        async for event in stream:
            out.append(event)
            if len(out) >= until:
                break
    finally:
        await stream.aclose()  # type: ignore[attr-defined]
    return out


async def test_stream_connects_then_emits_one_tick_per_symbol() -> None:
    fake = FakeYahoo(["EURUSD=X", "GC=F"])
    fake.tickers["EURUSD=X"].update(price=1.1234567)
    fake.tickers["GC=F"].update(price=4012.3456)
    events = await collect(adapter_for(fake, ["EURUSD", "XAUUSD"]), [EUR, "FX|XAUUSD"], until=3)
    assert isinstance(events[0], ConnectionEvent) and events[0].state == "connected"
    ticks = [e for e in events if isinstance(e, Tick)]
    assert [(t.instrument_key, t.ltp, t.ltq, t.volume_today, t.oi) for t in ticks] == [
        (EUR, 1.12346, 1, None, None),
        ("FX|XAUUSD", 4012.35, 1, None, None),
    ]
    assert ticks[0].exchange_ts.timestamp() == epoch(NOW) - 5 and ticks[0].received_ts == NOW
    assert {ticker_of(r) for r in fake.requests} == {"EURUSD=X", "GC=F"} and len(
        fake.requests
    ) == 2  # one request per symbol per poll
    assert fake.requests[0].url.params["interval"] == "1m" and fake.requests[0].url.params["range"] == "1d"


async def test_stream_emits_again_only_when_price_or_quote_time_changes() -> None:
    fake = FakeYahoo(["EURUSD=X"])
    data = fake.tickers["EURUSD=X"]
    polls = 0

    class Mover(Sleeps):
        async def __call__(self, delay: float) -> None:
            nonlocal polls
            polls += 1
            if polls == 2:
                data["price"] = 1.2  # price moves
            elif polls == 3:
                data["time"] += 60  # same price, newer quote
            await super().__call__(delay)

    sleeps = Mover()
    events = await collect(adapter_for(fake, ["EURUSD"], sleeps), [EUR], until=4)
    ticks = [e for e in events if isinstance(e, Tick)]
    assert [t.ltp for t in ticks] == [1.1, 1.2, 1.2]  # the unchanged second poll emitted nothing
    assert len(fake.requests) == 4 and sleeps.delays == [15.0] * 3


async def test_stream_skips_a_symbol_yahoo_does_not_know() -> None:
    fake = FakeYahoo(["EURUSD=X"])
    events = await collect(adapter_for(fake, ["EURUSD", "NOPEUSD"]), [EUR, "FX|NOPEUSD"], until=2)
    assert [e.instrument_key for e in events if isinstance(e, Tick)] == [EUR]


async def test_stream_rejects_an_unknown_key() -> None:
    fake = FakeYahoo(["EURUSD=X"])
    with pytest.raises(AdapterError):
        await collect(adapter_for(fake, ["EURUSD"]), ["FX|NOPE"], until=1)


async def test_stream_ends_with_disconnected_on_an_http_error() -> None:
    fake = FakeYahoo(["EURUSD=X"])
    fake.failures = [httpx.Response(403, text="nope")]
    events = [e async for e in adapter_for(fake, ["EURUSD"]).stream([EUR])]
    assert [type(e) for e in events] == [ConnectionEvent, ConnectionEvent]
    last = events[-1]
    assert isinstance(last, ConnectionEvent) and last.state == "disconnected" and "403" in last.detail


async def test_stream_ends_with_disconnected_on_a_network_error() -> None:
    fake = FakeYahoo(["EURUSD=X"])
    fake.failures = [httpx.ConnectError("boom https://secret.example/x")]
    events = [e async for e in adapter_for(fake, ["EURUSD"]).stream([EUR])]
    last = events[-1]
    assert isinstance(last, ConnectionEvent) and last.state == "disconnected"
    assert last.detail == "Yahoo request failed (ConnectError)"  # type only: never the message or a URL


@pytest.mark.parametrize("status", [429, 503])
async def test_rate_limits_and_server_errors_back_off_exponentially_then_succeed(status: int) -> None:
    fake = FakeYahoo(["EURUSD=X"])
    seed_eurusd(fake)
    fake.failures = [httpx.Response(status), httpx.Response(status)]
    sleeps = Sleeps()
    candles = await adapter_for(fake, ["EURUSD"], sleeps).get_intraday_history(EUR)
    assert len(candles) == 60 and len(fake.requests) == 3
    assert sleeps.delays == [1.0, 2.0]


async def test_gives_up_after_the_retries_with_a_short_error() -> None:
    fake = FakeYahoo(["EURUSD=X"])
    fake.failures = [httpx.Response(429)] * 10
    sleeps = Sleeps()
    with pytest.raises(AdapterError, match="HTTP 429"):
        await adapter_for(fake, ["EURUSD"], sleeps).get_intraday_history(EUR)
    assert sleeps.delays == [1.0, 2.0, 4.0] and len(fake.requests) == 4


async def test_a_chart_error_that_is_not_not_found_is_an_adapter_error() -> None:
    fake = FakeYahoo(["EURUSD=X"])
    body = {"chart": {"result": None, "error": {"code": "Bad Request", "description": "x"}}}
    fake.failures = [httpx.Response(200, content=json.dumps(body))]
    with pytest.raises(AdapterError, match="Bad Request"):
        await adapter_for(fake, ["EURUSD"]).get_intraday_history(EUR)


async def test_requests_are_limited_to_five_at_a_time() -> None:
    symbols = [f"AAA{i}" for i in range(12)]
    fake = FakeYahoo([f"{s}=X" for s in symbols])
    running = peak = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0.01)
        running -= 1
        return fake._handle(request)

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    adapter = YahooAdapter(symbols=symbols, clock=clock(), http=http, sleep=Sleeps())
    assert len(await adapter.get_instruments()) == 12
    assert peak == 5


def test_chart_helper_shape_matches_yahoo() -> None:
    body = chart({"regularMarketPrice": 1.0}, [(1, 1.0, 2.0, 0.5, 1.5)])
    result = body["chart"]["result"][0]
    assert result["timestamp"] == [1] and result["indicators"]["quote"][0]["close"] == [1.5]
