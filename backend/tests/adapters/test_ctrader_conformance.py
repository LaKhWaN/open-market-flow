"""cTrader adapter vs the adapter contract, against the in-process fake Open API server (synthetic data)."""

from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import pytest

from omf.adapters.ctrader.proto import OpenApiModelMessages_pb2 as mm
from omf.market_calendar.calendar import SessionWindow
from omf.market_calendar.clock import ManualClock
from omf.timeutil import FX, at, set_market_tz
from tests.adapters.conformance import ALL_CHECKS, ConformanceCase
from tests.adapters.ctrader.fake_server import FakeCTrader
from tests.adapters.ctrader.harness import NOW, build_adapter

D = date(2026, 10, 19)


def _ms(moment: datetime) -> int:
    return int(moment.timestamp() * 1000)


@pytest.fixture
async def ctrader_case(tmp_path: Path) -> AsyncIterator[ConformanceCase]:
    set_market_tz(FX)  # conftest resets it after the test
    async with FakeCTrader(client_id="id", client_secret="client-secret-xyz") as server:
        server.add_symbol(1, "EURUSD", 5, "Euro vs US Dollar")
        for back in range(0, 21):  # a D1 bar opens at 17:00 New York (21:00 UTC in summer) every calendar day
            opened = datetime(2026, 10, 18, 21, tzinfo=UTC) - timedelta(days=back)
            base = 1.10 + back / 1000
            server.add_bar(1, mm.D1, _ms(opened), base, base + 0.002, base - 0.001, base + 0.001, 1000 + back)
        for minute in range(9 * 60, 10 * 60):  # FX 09:00 .. 09:59 today, all finished at 10:00:30
            opened = datetime(2026, 10, 19, 6, 0, tzinfo=UTC) + timedelta(minutes=minute - 9 * 60)
            base = 1.10 + (minute % 7) / 10000
            server.add_bar(1, mm.M1, _ms(opened), base, base + 0.0002, base - 0.0001, base + 0.0001, 10)
        adapter, _ = build_adapter(server, tmp_path, ManualClock(NOW), symbols=["EURUSD"])
        try:
            yield ConformanceCase(
                adapter=adapter,
                now=NOW,
                session=SessionWindow(
                    session_date=D,
                    open=at(D, time(0)),
                    close=at(D + timedelta(days=1), time(0)),
                    pre_open_start=None,
                ),
                equity_key="FX|EURUSD",
                future_key=None,
                unknown_key="FX|NOPE",
                history_start=D - timedelta(days=14),
                history_end=D,
                stream_keys=("FX|EURUSD",),
                stream_ticks=0,  # covered by the stream tests in tests/unit/ctrader/test_adapter.py
                expected_segments=("FX",),
            )
        finally:
            await adapter.aclose()  # type: ignore[attr-defined]


@pytest.mark.parametrize("check", ALL_CHECKS, ids=lambda c: c.__name__)
async def test_ctrader_adapter_conforms(
    ctrader_case: ConformanceCase, check: Callable[[ConformanceCase], Awaitable[None]]
) -> None:
    await check(ctrader_case)


async def test_daily_history_has_no_weekend_candles(ctrader_case: ConformanceCase) -> None:
    candles = await ctrader_case.adapter.get_daily_history(
        ctrader_case.equity_key, ctrader_case.history_start, ctrader_case.history_end
    )
    assert candles and all(c.ts.weekday() < 5 for c in candles)
    assert all(c.ts.time() == time(0) for c in candles)
