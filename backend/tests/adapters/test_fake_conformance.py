from collections.abc import Awaitable, Callable
from datetime import date, time, timedelta

import pytest

from omf.adapters.fake import FakeAdapter
from omf.market_calendar.clock import ManualClock
from omf.models import Candle
from tests.adapters.conformance import ALL_CHECKS, ConformanceCase, check_daily_history
from tests.fixtures.synthetic import ts

D = date(2026, 1, 6)  # fake data ignores holidays; current fake expiry 2026-01-27


def _case(adapter_cls: type[FakeAdapter] = FakeAdapter) -> ConformanceCase:
    now = ts("10:00", D) + timedelta(seconds=30)
    adapter = adapter_cls(ManualClock(now), stream_until=time(10, 5))
    session = adapter.session_for(D)
    assert session is not None
    return ConformanceCase(
        adapter=adapter,
        now=now,
        session=session,
        equity_key="NSE_EQ|FAKEBANK",
        future_key="NSE_FO|FAKEBANK-20260127",
        unknown_key="NSE_EQ|NOPE",
        history_start=D - timedelta(days=40),
        history_end=D,
        stream_keys=("NSE_EQ|FAKEBANK", "NSE_FO|FAKEBANK-20260127"),
    )


@pytest.mark.parametrize("check", ALL_CHECKS, ids=lambda c: c.__name__)
async def test_fake_adapter_conforms(check: Callable[[ConformanceCase], Awaitable[None]]) -> None:
    await check(_case())


class _DescendingHistory(FakeAdapter):
    async def get_daily_history(self, instrument_key: str, start: date, end: date) -> list[Candle]:
        return list(reversed(await super().get_daily_history(instrument_key, start, end)))


async def test_suite_catches_unsorted_history() -> None:
    with pytest.raises(AssertionError, match="not ascending"):
        await check_daily_history(_case(_DescendingHistory))
