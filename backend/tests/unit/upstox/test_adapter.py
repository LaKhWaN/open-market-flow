import gzip
import json
from datetime import date, time, timedelta
from pathlib import Path

import httpx
import pytest
import respx
from pydantic import SecretStr

from omf.adapters.base import AdapterError, MarketDataAdapter
from omf.adapters.upstox.adapter import UpstoxAdapter
from omf.adapters.upstox.auth import TokenResolver
from omf.adapters.upstox.client import API_BASE, UpstoxHttp
from omf.adapters.upstox.feed import UpstoxFeed
from omf.adapters.upstox.instruments import NSE_INSTRUMENTS_URL
from omf.adapters.upstox.token_store import TokenStore
from omf.config.loader import EnvSettings
from omf.market_calendar.clock import ManualClock
from omf.timeutil import at

D = date(2026, 1, 5)
NOW = at(D, time(8, 30))
PREV = date(2026, 1, 2)  # the business day before D
EQ = {
    "segment": "NSE_EQ",
    "name": "TEST ONE LTD",
    "instrument_type": "EQ",
    "instrument_key": "NSE_EQ|TEST0001",
    "lot_size": 1,
    "tick_size": 0.05,
    "trading_symbol": "TESTONE",
}


class NoWait:
    async def acquire(self) -> None:
        return None


def _adapter(tmp_path: Path) -> UpstoxAdapter:
    clock = ManualClock(NOW)
    env = EnvSettings(_env_file=None, upstox_analytics_token=SecretStr("a-token"))  # type: ignore[call-arg]
    tokens = TokenResolver(TokenStore(tmp_path / "tokens.json"), env, clock)
    http = UpstoxHttp(tokens, NoWait())  # type: ignore[arg-type]
    return UpstoxAdapter(http, tokens, UpstoxFeed(http, clock), clock, cache_dir=tmp_path / "cache")


async def test_is_a_market_data_adapter(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    assert isinstance(adapter, MarketDataAdapter)
    status = await adapter.ensure_auth()
    assert status.ok and status.method == "analytics_token"


@respx.mock
async def test_instruments_downloaded_once_per_day_and_cached(tmp_path: Path) -> None:
    route = respx.get(NSE_INSTRUMENTS_URL).mock(
        return_value=httpx.Response(200, content=gzip.compress(json.dumps([EQ]).encode()))
    )
    adapter = _adapter(tmp_path)
    first = await adapter.get_instruments()
    second = await adapter.get_instruments()
    assert [i.instrument_key for i in first] == ["NSE_EQ|TEST0001"] == [i.instrument_key for i in second]
    assert route.call_count == 1
    assert (tmp_path / "cache" / "NSE-20260105.json.gz").exists()


@respx.mock
async def test_old_instrument_caches_are_pruned(tmp_path: Path) -> None:
    respx.get(NSE_INSTRUMENTS_URL).mock(
        return_value=httpx.Response(200, content=gzip.compress(json.dumps([EQ]).encode()))
    )
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "NSE-20251201.json.gz").write_bytes(b"old")
    (cache / "NSE-20260103.json.gz").write_bytes(b"recent")
    await _adapter(tmp_path).get_instruments()
    assert sorted(p.name for p in cache.iterdir()) == ["NSE-20260103.json.gz", "NSE-20260105.json.gz"]


@respx.mock
async def test_empty_instrument_file_is_an_error(tmp_path: Path) -> None:
    respx.get(NSE_INSTRUMENTS_URL).mock(return_value=httpx.Response(200, content=gzip.compress(b"[]")))
    with pytest.raises(AdapterError, match="no NSE equities or stock futures"):
        await _adapter(tmp_path).get_instruments()


@respx.mock
async def test_daily_history_filters_to_range(tmp_path: Path) -> None:
    path = "/v3/historical-candle/NSE_EQ%7CTEST0001/days/1/2026-01-02/2025-12-31"
    respx.get(f"{API_BASE}{path}").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": {
                    "candles": [
                        ["2026-01-02T00:00:00+05:30", 10, 11, 9, 10.5, 100, 0],
                        ["2025-12-30T00:00:00+05:30", 10, 11, 9, 10.5, 100, 0],
                        ["2025-12-31T00:00:00+05:30", 10, 12, 9, 11.0, 100, 0],
                    ]
                }
            },
        )
    )
    candles = await _adapter(tmp_path).get_daily_history(
        "NSE_EQ|TEST0001", date(2025, 12, 31), date(2026, 1, 2)
    )
    assert [c.ts.date() for c in candles] == [date(2025, 12, 31), date(2026, 1, 2)]


async def test_daily_history_empty_range_makes_no_request(tmp_path: Path) -> None:
    assert await _adapter(tmp_path).get_daily_history("NSE_EQ|TEST0001", D, D - timedelta(days=1)) == []


@respx.mock
async def test_intraday_history(tmp_path: Path) -> None:
    path = "/v3/historical-candle/intraday/NSE_EQ%7CTEST0001/minutes/1"
    respx.get(f"{API_BASE}{path}").mock(
        return_value=httpx.Response(
            200, json={"data": {"candles": [["2026-01-05T09:15:00+05:30", 1, 2, 0.5, 1.5, 10, 0]]}}
        )
    )
    (candle,) = await _adapter(tmp_path).get_intraday_history("NSE_EQ|TEST0001")
    assert candle.ts == at(D, time(9, 15)) and candle.interval == "1m"


@respx.mock
async def test_minute_history_for_a_past_day(tmp_path: Path) -> None:
    path = "/v3/historical-candle/NSE_EQ%7CTEST0001/minutes/1/2026-01-02/2026-01-02"
    respx.get(f"{API_BASE}{path}").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": {
                    "candles": [
                        ["2026-01-02T09:16:00+05:30", 1, 2, 0.5, 1.5, 10, 0],
                        ["2026-01-02T09:15:00+05:30", 1, 2, 0.5, 1.5, 10, 0],
                    ]
                }
            },
        )
    )
    candles = await _adapter(tmp_path).get_minute_history("NSE_EQ|TEST0001", PREV)
    assert [c.ts for c in candles] == [at(PREV, time(9, 15)), at(PREV, time(9, 16))]
    assert all(c.interval == "1m" for c in candles)


@respx.mock
async def test_minute_history_for_today_uses_the_intraday_endpoint(tmp_path: Path) -> None:
    # Upstox's historical-candle endpoint has no rows for the current day; intraday serves it.
    today = NOW.date()
    respx.get(f"{API_BASE}/v3/historical-candle/intraday/NSE_EQ%7CTEST0001/minutes/1").mock(
        return_value=httpx.Response(
            200, json={"data": {"candles": [[f"{today.isoformat()}T09:15:00+05:30", 1, 2, 0.5, 1.5, 10, 0]]}}
        )
    )
    (candle,) = await _adapter(tmp_path).get_minute_history("NSE_EQ|TEST0001", today)
    assert candle.ts == at(today, time(9, 15))


@respx.mock
async def test_quotes_for_indices(tmp_path: Path) -> None:
    respx.get(f"{API_BASE}/v3/market-quote/ltp").mock(
        return_value=httpx.Response(
            200,
            json={
                "status": "success",
                "data": {
                    "NSE_INDEX:Nifty 50": {
                        "instrument_token": "NSE_INDEX|Nifty 50",
                        "last_price": 22777.85,
                        "cp": 22622.7,
                    },
                    "BSE_INDEX:SENSEX": {
                        "instrument_token": "BSE_INDEX|SENSEX",
                        "last_price": 73345.79,
                        "cp": None,
                    },
                },
            },
        )
    )
    quotes = await _adapter(tmp_path).get_quotes(["NSE_INDEX|Nifty 50", "BSE_INDEX|SENSEX", "NSE_INDEX|Nope"])
    assert quotes == {"NSE_INDEX|Nifty 50": (22777.85, 22622.7), "BSE_INDEX|SENSEX": (73345.79, None)}
    assert (
        respx.calls.last.request.url.params["instrument_key"]
        == "NSE_INDEX|Nifty 50,BSE_INDEX|SENSEX,NSE_INDEX|Nope"
    )
