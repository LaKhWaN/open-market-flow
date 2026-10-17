from datetime import date, datetime, time, timedelta

import pytest

from omf.adapters.base import AdapterError, ConnectionEvent, MarketDataAdapter, MarketStatusEvent
from omf.adapters.fake import FakeAdapter, fake_expiry
from omf.market_calendar.clock import ManualClock
from omf.models import Candle, Tick
from omf.timeutil import floor_minute
from tests.fixtures.synthetic import ts

D = date(2026, 1, 6)  # a Tuesday (fake data ignores holidays)


def adapter_at(hhmm: str, d: date = D, **kwargs: object) -> tuple[FakeAdapter, ManualClock]:
    clock = ManualClock(ts(hhmm, d))
    return FakeAdapter(clock, **kwargs), clock  # type: ignore[arg-type]


def _classify(candles: list[Candle], k: float = 2.0) -> str:
    o = candles[0].open
    h = max(c.high for c in candles)
    low = min(c.low for c in candles)
    p = candles[-1].close
    up, down = h - o, o - low
    if up > k * down and p > o:
        return "bullish"
    if down > k * up and p < o:
        return "bearish"
    return "choppy"


def test_fake_expiry_is_last_tuesday() -> None:
    assert fake_expiry(2026, 1) == date(2026, 1, 27)
    assert fake_expiry(2026, 2) == date(2026, 2, 24)


async def test_protocol_and_auth() -> None:
    adapter, _ = adapter_at("09:00")
    assert isinstance(adapter, MarketDataAdapter)
    status = await adapter.ensure_auth()
    assert status.ok and status.method == "none"


async def test_instruments_cover_equities_and_two_futures_each() -> None:
    adapter, _ = adapter_at("09:00")
    instruments = await adapter.get_instruments()
    equities = [i for i in instruments if i.instrument_type == "EQ"]
    futures = [i for i in instruments if i.instrument_type == "FUT"]
    assert len(equities) == 12 and len(futures) == 24
    equity_keys = {e.instrument_key for e in equities}
    assert all(f.underlying_key in equity_keys for f in futures)
    assert {f.expiry for f in futures} == {date(2026, 1, 27), date(2026, 2, 24)}
    assert "NSE_FO|FAKEBANK-20260127" in {f.instrument_key for f in futures}
    assert adapter.sector_map()["FAKEBANK"] == "Financial Services"


async def test_unknown_key_raises() -> None:
    adapter, _ = adapter_at("09:00")
    with pytest.raises(AdapterError):
        await adapter.get_intraday_history("NSE_EQ|NOPE")


async def test_daily_history_completed_weekdays_only_and_deterministic() -> None:
    adapter, _ = adapter_at("09:00")
    candles = await adapter.get_daily_history("NSE_EQ|FAKEBANK", date(2025, 12, 15), D)
    days = [c.ts.date() for c in candles]
    assert D not in days
    assert all(d.weekday() < 5 for d in days)
    assert days == sorted(days) and days[-1] == date(2026, 1, 5)
    assert all(c.interval == "1d" and c.ts.time() == time(0, 0) for c in candles)
    assert all(c.high >= max(c.open, c.close) and c.low <= min(c.open, c.close) for c in candles)
    again, _ = adapter_at("09:00")
    assert await again.get_daily_history("NSE_EQ|FAKEBANK", date(2025, 12, 15), D) == candles
    other, _ = adapter_at("09:00", seed=8)
    assert await other.get_daily_history("NSE_EQ|FAKEBANK", date(2025, 12, 15), D) != candles


async def test_intraday_only_finished_minutes() -> None:
    adapter, _ = adapter_at("10:00")
    clock_adapter, clock = adapter_at("10:00")
    clock.set(ts("10:00", D) + timedelta(seconds=30))
    candles = await clock_adapter.get_intraday_history("NSE_EQ|FAKEBANK")
    assert len(candles) == 45
    assert candles[0].ts == ts("09:15", D) and candles[-1].ts == ts("09:59", D)
    assert await adapter.get_intraday_history("NSE_EQ|FAKEBANK") == candles
    prev_close = (await adapter.get_daily_history("NSE_EQ|FAKEBANK", date(2025, 12, 29), D))[-1].close
    assert abs(candles[0].open / prev_close - 1) < 0.02


@pytest.mark.parametrize("d", [date(2026, 1, 5), date(2026, 1, 6), date(2026, 1, 7)])
async def test_trend_profiles_produce_directional_days(d: date) -> None:
    adapter, _ = adapter_at("15:31", d)
    for stock in adapter.stocks:
        candles = await adapter.get_intraday_history(f"NSE_EQ|{stock.symbol}")
        assert len(candles) == 375
        if stock.profile == "trend_up":
            assert _classify(candles) == "bullish", stock.symbol
        if stock.profile == "trend_down":
            assert _classify(candles) == "bearish", stock.symbol


async def test_future_oi_follows_profile() -> None:
    adapter, _ = adapter_at("15:31")
    profile = {s.symbol: s.profile for s in adapter.stocks}
    for symbol in ("FAKEBANK", "FAKEFIN"):
        key = f"NSE_FO|{symbol}-20260127"
        last_oi = (await adapter.get_intraday_history(key))[-1].oi
        prev_oi = (await adapter.get_daily_history(key, date(2025, 12, 29), D))[-1].oi
        assert last_oi is not None and prev_oi is not None
        if profile[symbol] == "trend_up":
            assert last_oi / prev_oi > 1.05
        else:
            assert last_oi / prev_oi < 0.97


def _rebuild(ticks: list[Tick], volume_before: int) -> list[tuple[datetime, float, float, float, float, int]]:
    by_minute: dict[datetime, list[Tick]] = {}
    for tick in ticks:
        by_minute.setdefault(floor_minute(tick.exchange_ts), []).append(tick)
    out = []
    previous = volume_before
    for minute in sorted(by_minute):
        group = sorted(by_minute[minute], key=lambda t: t.exchange_ts)
        last = group[-1].volume_today
        assert last is not None
        prices = [t.ltp for t in group]
        out.append((minute, prices[0], max(prices), min(prices), prices[-1], last - previous))
        previous = last
    return out


async def test_stream_ticks_rebuild_intraday_candles() -> None:
    adapter, clock = adapter_at("10:00", stream_until=time(10, 10))
    key = "NSE_EQ|FAKEBANK"
    events = [event async for event in adapter.stream([key])]
    assert isinstance(events[0], ConnectionEvent) and events[0].state == "connected"
    assert isinstance(events[1], MarketStatusEvent) and events[1].segment_status["NSE_EQ"] == "open"
    ticks = [e for e in events[2:] if isinstance(e, Tick)]
    assert len(ticks) == 40
    assert [t.received_ts for t in ticks] == sorted(t.received_ts for t in ticks)
    assert all(t.received_ts - t.exchange_ts == timedelta(milliseconds=150) for t in ticks)

    volume_before = sum(c.volume for c in await adapter.get_intraday_history(key))
    rebuilt = _rebuild(ticks, volume_before)
    clock.set(ts("10:10", D))
    expected = [
        (c.ts, c.open, c.high, c.low, c.close, c.volume)
        for c in await adapter.get_intraday_history(key)
        if c.ts >= ts("10:00", D)
    ]
    assert rebuilt == expected


async def test_stream_on_weekend_reports_closed_and_ends() -> None:
    adapter, _ = adapter_at("10:00", date(2026, 1, 10))  # Saturday
    events = [event async for event in adapter.stream(["NSE_EQ|FAKEBANK"])]
    assert len(events) == 2
    assert isinstance(events[1], MarketStatusEvent) and events[1].segment_status["NSE_EQ"] == "closed"


async def test_minute_history_for_a_past_day_is_the_full_session() -> None:
    adapter, _ = adapter_at("20:00", date(2026, 1, 8))
    key = (await adapter.get_instruments())[0].instrument_key
    candles = await adapter.get_minute_history(key, D)
    assert len(candles) == 375
    assert candles[0].ts == ts("09:15", D) and candles[-1].ts == ts("15:29", D)
    assert await adapter.get_minute_history(key, date(2026, 1, 10)) == []  # Saturday
    # today, mid-session: only finished minutes, same as intraday history
    live, _ = adapter_at("10:00", D)
    assert await live.get_minute_history(key, D) == await live.get_intraday_history(key)


async def test_fake_indices_follow_the_synthetic_market() -> None:
    adapter, clock = adapter_at("09:15")
    keys = ["NSE_INDEX|Nifty 50", "NSE_INDEX|India VIX"]
    first = await adapter.get_quotes(keys)
    assert set(first) == set(keys) and all(ltp and prev for ltp, prev in first.values())
    ticks = []
    async for event in adapter.stream([*keys, (await adapter.get_instruments())[0].instrument_key]):
        if isinstance(event, Tick) and event.instrument_key in keys:
            ticks.append(event)
        if len(ticks) >= 4:
            break
    assert {t.instrument_key for t in ticks} == set(keys)
    assert all(t.prev_close is not None and t.volume_today is None for t in ticks)
