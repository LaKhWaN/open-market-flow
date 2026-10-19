"""Yahoo adapter vs the adapter contract, against a fake chart API (synthetic prices)."""

from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import date, time, timedelta

import pytest

from omf.adapters.yahoo.adapter import YahooAdapter
from omf.market_calendar.calendar import SessionWindow
from omf.timeutil import FX, at, set_market_tz
from tests.adapters.conformance import ALL_CHECKS, ConformanceCase
from tests.adapters.yahoo.fake import NOW, TODAY, FakeYahoo, clock, seed_eurusd


@pytest.fixture
async def yahoo_case() -> AsyncIterator[ConformanceCase]:
    set_market_tz(FX)  # conftest resets it after the test
    fake = FakeYahoo(["EURUSD=X"])
    seed_eurusd(fake)
    quote = fake.tickers["EURUSD=X"]

    async def sleep(_: float) -> None:  # every poll sees a newer quote
        quote["price"] = round(quote["price"] + 0.0001, 5)

    adapter = YahooAdapter(symbols=["EURUSD"], clock=clock(), http=fake.client(), sleep=sleep)
    try:
        yield ConformanceCase(
            adapter=adapter,
            now=NOW,
            session=SessionWindow(
                session_date=TODAY,
                open=at(TODAY, time(0)),
                close=at(TODAY + timedelta(days=1), time(0)),
                pre_open_start=None,
            ),
            equity_key="FX|EURUSD",
            future_key=None,
            unknown_key="FX|NOPE",
            history_start=TODAY - timedelta(days=14),
            history_end=TODAY,
            stream_keys=("FX|EURUSD",),
            stream_ticks=3,
            expected_segments=("FX",),
        )
    finally:
        await adapter.aclose()


@pytest.mark.parametrize("check", ALL_CHECKS, ids=lambda c: c.__name__)
async def test_yahoo_adapter_conforms(
    yahoo_case: ConformanceCase, check: Callable[[ConformanceCase], Awaitable[None]]
) -> None:
    await check(yahoo_case)


async def test_daily_history_has_no_weekend_candles(yahoo_case: ConformanceCase) -> None:
    candles = await yahoo_case.adapter.get_daily_history(
        yahoo_case.equity_key, yahoo_case.history_start, yahoo_case.history_end
    )
    assert candles and all(c.ts.weekday() < 5 and c.ts.time() == time(0) for c in candles)
    assert date(2026, 10, 19) not in {c.ts.date() for c in candles}
