from datetime import time

from omf.adapters.base import AdapterError
from omf.adapters.fake import FakeAdapter
from omf.candles.backfill import backfill_intraday
from omf.market_calendar.calendar import SessionWindow
from omf.market_calendar.clock import ManualClock
from omf.models import Candle
from omf.timeutil import ONE_MINUTE, at
from tests.fixtures.synthetic import SESSION_DATE, make_1m_series, ts

SESSION = SessionWindow(SESSION_DATE, ts("09:15"), ts("15:30"), ts("09:00"))


async def test_backfill_from_fake_adapter_mid_session() -> None:
    clock = ManualClock(at(SESSION_DATE, time(10, 30, 20)))
    adapter = FakeAdapter(clock)
    key = f"NSE_EQ|{adapter.stocks[0].symbol}"
    result = await backfill_intraday(adapter, [key, key, "NSE_EQ|NOPE"], clock.now(), SESSION)
    assert result.until == ts("10:30")
    candles = result.candles[key]
    assert len(candles) == 75  # 09:15 .. 10:29
    assert candles[0].ts == ts("09:15") and candles[-1].ts == ts("10:29")
    assert all(c.ts + ONE_MINUTE <= result.until for c in candles)
    assert list(result.failed) == ["NSE_EQ|NOPE"]
    assert result.incomplete == []
    assert result.all_candles() == sorted(candles, key=lambda c: (c.ts, c.instrument_key))


class LaggingAdapter:
    async def get_intraday_history(self, instrument_key: str) -> list[Candle]:
        if instrument_key == "NSE_EQ|BAD":
            raise AdapterError("HTTP 500")
        # Broker has not published 10:29 yet, and also returns the in-progress 10:30 candle.
        return make_1m_series([(1.0, 1.0, 1.0, 1.0)] * 76, start="09:15", key=instrument_key)[
            :74
        ] + make_1m_series([(1.0, 1.0, 1.0, 1.0)], start="10:30", key=instrument_key)


async def test_lagging_broker_marks_incomplete_and_drops_unfinished_minute() -> None:
    result = await backfill_intraday(
        LaggingAdapter(),
        ["NSE_EQ|TEST", "NSE_EQ|BAD"],
        ts("10:30"),
        SESSION,  # type: ignore[arg-type]
    )
    assert result.candles["NSE_EQ|TEST"][-1].ts == ts("10:28")
    assert result.incomplete == ["NSE_EQ|TEST"]
    assert result.failed == {"NSE_EQ|BAD": "HTTP 500"}


async def test_before_open_returns_empty_without_calls() -> None:
    result = await backfill_intraday(LaggingAdapter(), ["NSE_EQ|TEST"], ts("09:10"), SESSION)  # type: ignore[arg-type]
    assert result.until == SESSION.open and result.candles == {} and result.failed == {}
