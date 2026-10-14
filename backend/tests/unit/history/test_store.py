from datetime import date, time
from pathlib import Path

import pytest

from omf.adapters.fake import FakeAdapter
from omf.history.store import HistoryStore, sync_daily_history
from omf.market_calendar.clock import ManualClock
from omf.models import Candle
from omf.timeutil import at

D = date(2026, 1, 5)


def _daily(key: str, day: date, close: float, oi: float | None = None) -> Candle:
    return Candle(key, "1d", at(day, time(0, 0)), close - 1, close + 1, close - 2, close, 1000, oi)


def test_upsert_get_latest_and_replace(tmp_path: Path) -> None:
    with HistoryStore(tmp_path / "db" / "omf.duckdb") as store:
        assert store.latest_date("NSE_EQ|TEST") is None
        assert (
            store.upsert_daily(
                [_daily("NSE_EQ|TEST", date(2026, 1, 1), 100), _daily("NSE_EQ|TEST", date(2026, 1, 2), 101)]
            )
            == 2
        )
        store.upsert_daily([_daily("NSE_EQ|TEST", date(2026, 1, 2), 105)])
        got = store.get_daily("NSE_EQ|TEST", date(2026, 1, 1), date(2026, 1, 2))
        assert [c.close for c in got] == [100, 105]
        assert got[0] == _daily("NSE_EQ|TEST", date(2026, 1, 1), 100)
        assert store.latest_date("NSE_EQ|TEST") == date(2026, 1, 2)
        store.upsert_daily([_daily("NSE_FO|TEST-FUT", date(2026, 1, 2), 102, oi=5000.0)])
        assert store.get_daily("NSE_FO|TEST-FUT", D, D) == []
        assert store.get_daily("NSE_FO|TEST-FUT", date(2026, 1, 2), D)[0].oi == 5000.0
        store.delete("NSE_EQ|TEST")
        assert store.latest_date("NSE_EQ|TEST") is None


def test_rejects_non_daily(tmp_path: Path) -> None:
    with HistoryStore(tmp_path / "omf.duckdb") as store, pytest.raises(ValueError, match="1d"):
        store.upsert_daily([Candle("K", "1m", at(D, time(9, 15)), 1, 1, 1, 1, 1, None)])


class CountingAdapter:
    def __init__(self, inner: FakeAdapter) -> None:
        self.inner = inner
        self.calls: list[tuple[str, date, date]] = []

    async def get_daily_history(self, key: str, start: date, end: date) -> list[Candle]:
        self.calls.append((key, start, end))
        return await self.inner.get_daily_history(key, start, end)


async def test_sync_is_incremental_and_collects_failures(tmp_path: Path) -> None:
    fake = FakeAdapter(ManualClock(at(D, time(8, 0))))
    adapter = CountingAdapter(fake)
    key = f"NSE_EQ|{fake.stocks[0].symbol}"
    start, end = date(2025, 11, 1), date(2026, 1, 2)
    with HistoryStore(tmp_path / "omf.duckdb") as store:
        report = await sync_daily_history(store, adapter, [key, "NSE_EQ|NOPE"], start, end)  # type: ignore[arg-type]
        assert report.requested == 2
        assert report.fetched_candles > 40
        assert set(report.failed) == {"NSE_EQ|NOPE"}
        assert store.latest_date(key) == end
        adapter.calls.clear()
        await sync_daily_history(store, adapter, [key], start, end)  # type: ignore[arg-type]
        assert adapter.calls == [(key, end, end)]
        adapter.calls.clear()
        await sync_daily_history(store, adapter, [key], start, end, refresh=True)  # type: ignore[arg-type]
        assert adapter.calls == [(key, start, end)]
