"""Upstox adapter vs the adapter contract, using invented data served by respx. No network, no real data."""

import gzip
import json
from collections.abc import Awaitable, Callable, Iterator
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
import respx
from pydantic import SecretStr

from omf.adapters.base import MarketDataAdapter
from omf.market_calendar.calendar import SessionWindow
from omf.market_calendar.clock import ManualClock
from omf.timeutil import IST
from tests.adapters.conformance import ALL_CHECKS, ConformanceCase

D = date(2026, 1, 6)
NOW = datetime(2026, 1, 6, 10, 0, 30, tzinfo=IST)
EQ_KEY = "NSE_EQ|TESTEQ000001"
FUT_KEY = "NSE_FO|900001"
EXPIRY_MS = int(datetime(2026, 1, 27, 15, 30, tzinfo=IST).timestamp() * 1000)

INSTRUMENTS = [
    {
        "segment": "NSE_EQ",
        "name": "TEST BANK LIMITED",
        "exchange": "NSE",
        "isin": "TESTEQ000001",
        "instrument_type": "EQ",
        "instrument_key": EQ_KEY,
        "lot_size": 1,
        "freeze_quantity": 100000.0,
        "exchange_token": "900000",
        "tick_size": 0.05,
        "trading_symbol": "TESTBANK",
        "short_name": "Test Bank",
        "security_type": "NORMAL",
    },
    {
        "weekly": False,
        "segment": "NSE_FO",
        "name": "TESTBANK",
        "exchange": "NSE",
        "expiry": EXPIRY_MS,
        "instrument_type": "FUT",
        "underlying_symbol": "TESTBANK",
        "instrument_key": FUT_KEY,
        "lot_size": 500,
        "freeze_quantity": 50000.0,
        "exchange_token": "900001",
        "minimum_lot": 500,
        "underlying_key": EQ_KEY,
        "tick_size": 0.05,
        "underlying_type": "EQUITY",
        "trading_symbol": "TESTBANK FUT 27 JAN 26",
        "strike_price": 0.0,
    },
]


def _daily_rows() -> list[list[object]]:
    rows: list[list[object]] = []
    for back in range(1, 29):
        day = D - timedelta(days=back)
        if day.weekday() >= 5:
            continue
        base = 100.0 + back
        rows.append(
            [f"{day.isoformat()}T00:00:00+05:30", base, base + 2.0, base - 1.0, base + 1.0, 100000 + back, 0]
        )
    return rows  # newest first; the adapter must sort


def _intraday_rows() -> list[list[object]]:
    start = datetime(2026, 1, 6, 9, 15, tzinfo=IST)
    rows = []
    for i in range(45):  # 09:15 … 09:59, all finished at 10:00:30
        base = 100.0 + i * 0.1
        rows.append(
            [
                (start + timedelta(minutes=i)).isoformat(),
                base,
                base + 0.2,
                base - 0.1,
                base + 0.1,
                1000 + i,
                0,
            ]
        )
    return list(reversed(rows))


def _routes(router: respx.Router) -> None:
    error = {"status": "error", "errors": [{"message": "Invalid instrument key"}]}
    router.get("https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz").respond(
        200, content=gzip.compress(json.dumps(INSTRUMENTS).encode())
    )
    router.get(url__regex=r"https://api\.upstox\.com/v3/historical-candle/.*NOPE.*").respond(400, json=error)
    router.get(url__regex=r"https://api\.upstox\.com/v3/historical-candle/intraday/.+/minutes/1$").respond(
        200, json={"status": "success", "data": {"candles": _intraday_rows()}}
    )
    router.get(url__regex=r"https://api\.upstox\.com/v3/historical-candle/.+/days/1/.+").respond(
        200, json={"status": "success", "data": {"candles": _daily_rows()}}
    )


def make_upstox_adapter(tmp_path: Path, clock: ManualClock) -> MarketDataAdapter:
    """The only place that knows the Upstox adapter's constructor (verify against Plan 03, Step 1)."""
    from omf.adapters.upstox.adapter import UpstoxAdapter
    from omf.config.loader import EnvSettings
    from tests.unit.runtime.helpers import cfg_in

    env = EnvSettings(upstox_analytics_token=SecretStr("synthetic-test-token"))
    cfg = cfg_in(
        tmp_path, broker="upstox"
    )  # repo config with every runtime path (tokens, caches) inside tmp_path
    return UpstoxAdapter.from_config(cfg, env, clock)


@pytest.fixture
def upstox_case(tmp_path: Path) -> Iterator[ConformanceCase]:
    with respx.mock(assert_all_called=False) as router:
        _routes(router)
        session = SessionWindow(
            session_date=D,
            open=datetime(2026, 1, 6, 9, 15, tzinfo=IST),
            close=datetime(2026, 1, 6, 15, 30, tzinfo=IST),
            pre_open_start=datetime(2026, 1, 6, 9, 0, tzinfo=IST),
        )
        yield ConformanceCase(
            adapter=make_upstox_adapter(tmp_path, ManualClock(NOW)),
            now=NOW,
            session=session,
            equity_key=EQ_KEY,
            future_key=FUT_KEY,
            unknown_key="NSE_EQ|NOPE",
            history_start=D - timedelta(days=40),
            history_end=D,
            stream_keys=(EQ_KEY,),
            stream_ticks=0,
        )


@pytest.mark.parametrize("check", ALL_CHECKS, ids=lambda c: c.__name__)
async def test_upstox_adapter_conforms(
    upstox_case: ConformanceCase, check: Callable[[ConformanceCase], Awaitable[None]]
) -> None:
    await check(upstox_case)
