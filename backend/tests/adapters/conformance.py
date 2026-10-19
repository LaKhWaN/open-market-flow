"""Conformance checks every MarketDataAdapter must pass (contracts §5, §6.1).

Usage: build a ConformanceCase for your adapter (synthetic data or recorded synthetic HTTP responses only),
then parametrize a test over ALL_CHECKS. See test_fake_conformance.py and test_upstox_conformance.py.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import pytest

from omf.adapters.base import AdapterError, AuthStatus, ConnectionEvent, MarketDataAdapter, MarketStatusEvent
from omf.market_calendar.calendar import SessionWindow
from omf.models import Candle, Tick
from omf.timeutil import market_tz

ONE_MINUTE = timedelta(minutes=1)


@dataclass(frozen=True)
class ConformanceCase:
    adapter: MarketDataAdapter
    now: datetime  # the adapter clock's current time
    session: SessionWindow  # today's session at `now`
    equity_key: str  # a listed F&O equity (for FX: any listed instrument)
    future_key: str | None  # its current-month future; None for an adapter with no futures (FX)
    unknown_key: str  # a key the adapter must reject
    history_start: date
    history_end: date
    stream_keys: Sequence[str]
    stream_ticks: int = 20  # 0 skips the stream check (covered by the adapter's own feed tests)
    expected_segments: tuple[str, ...] = ("NSE_EQ", "NSE_FO")  # the only segments the adapter may list


def _aware_market(value: datetime, what: str) -> None:
    assert value.tzinfo is not None, f"{what} must be timezone-aware"
    assert value.utcoffset() == value.astimezone(market_tz()).utcoffset(), (
        f"{what} must be market time, got {value.isoformat()}"
    )


def _check_candles(candles: Sequence[Candle], interval: str, what: str) -> None:
    assert candles, f"{what}: no candles"
    stamps = [c.ts for c in candles]
    assert stamps == sorted(stamps), f"{what}: candles not ascending"
    assert len(set(stamps)) == len(stamps), f"{what}: duplicate candle timestamps"
    for c in candles:
        _aware_market(c.ts, f"{what} ts")
        assert c.interval == interval, f"{what}: interval {c.interval!r} != {interval!r}"
        assert c.low <= min(c.open, c.close) <= max(c.open, c.close) <= c.high, (
            f"{what}: inconsistent OHLC at {c.ts}"
        )
        assert c.volume >= 0, f"{what}: negative volume at {c.ts}"


async def check_auth(case: ConformanceCase) -> None:
    status = await case.adapter.ensure_auth()
    assert isinstance(status, AuthStatus)
    assert status.method in ("analytics_token", "access_token", "none")
    if not status.ok:
        assert status.message, "a failed auth must explain itself"
    if status.expires_at is not None:
        _aware_market(status.expires_at.astimezone(market_tz()), "expires_at")


async def check_instruments(case: ConformanceCase) -> None:
    instruments = await case.adapter.get_instruments()
    keys = [i.instrument_key for i in instruments]
    assert len(set(keys)) == len(keys), "instrument keys must be unique"
    equities = {i.instrument_key for i in instruments if i.instrument_type == "EQ"}
    assert case.equity_key in keys
    if "NSE_EQ" in case.expected_segments:
        assert case.equity_key in equities
    if case.future_key is not None:
        assert case.future_key in keys
    for i in instruments:
        assert i.symbol and i.lot_size >= 1 and i.tick_size > 0, f"bad instrument {i.instrument_key}"
        assert i.segment in case.expected_segments, f"{i.instrument_key}: unexpected segment {i.segment}"
        if i.segment == "FX":
            assert (i.instrument_type, i.expiry, i.underlying_key) == ("SPOT", None, None), i.instrument_key
        elif i.instrument_type == "EQ":
            assert (i.segment, i.expiry, i.underlying_key) == ("NSE_EQ", None, None), i.instrument_key
        else:
            assert i.segment == "NSE_FO" and i.expiry is not None, i.instrument_key
            assert i.underlying_key in equities, (
                f"{i.instrument_key}: underlying {i.underlying_key} not listed"
            )


async def check_daily_history(case: ConformanceCase) -> None:
    candles = await case.adapter.get_daily_history(case.equity_key, case.history_start, case.history_end)
    _check_candles(candles, "1d", "daily history")
    for c in candles:
        assert case.history_start <= c.ts.date() <= case.history_end, (
            f"daily candle {c.ts} outside requested range"
        )


async def check_intraday_history(case: ConformanceCase) -> None:
    candles = await case.adapter.get_intraday_history(case.equity_key)
    _check_candles(candles, "1m", "intraday history")
    for c in candles:
        assert c.ts.second == 0 and c.ts.microsecond == 0, f"intraday ts {c.ts} not minute-aligned"
        assert case.session.contains(c.ts), f"intraday ts {c.ts} outside the session"
        assert c.ts + ONE_MINUTE <= case.now, f"intraday candle {c.ts} is not finished at {case.now}"


async def check_unknown_key(case: ConformanceCase) -> None:
    with pytest.raises(AdapterError):
        await case.adapter.get_intraday_history(case.unknown_key)


async def check_stream(case: ConformanceCase) -> None:
    if case.stream_ticks == 0:
        pytest.skip("stream conformance is covered by this adapter's own feed tests")
    wanted = set(case.stream_keys)
    last_volume: dict[str, int] = {}
    ticks = 0
    stream = case.adapter.stream(case.stream_keys)
    try:
        async with asyncio.timeout(10):
            async for event in stream:
                assert isinstance(event, (Tick, MarketStatusEvent, ConnectionEvent)), (
                    f"unexpected event {event!r}"
                )
                _aware_market(event.received_ts, "received_ts")
                if not isinstance(event, Tick):
                    continue
                assert event.instrument_key in wanted, f"tick for unrequested key {event.instrument_key}"
                _aware_market(event.exchange_ts, "exchange_ts")
                assert event.ltp > 0, f"non-positive ltp for {event.instrument_key}"
                if event.volume_today is not None:
                    previous = last_volume.get(event.instrument_key, 0)
                    assert event.volume_today >= previous, (
                        f"volume_today decreased for {event.instrument_key}"
                    )
                    last_volume[event.instrument_key] = event.volume_today
                ticks += 1
                if ticks >= case.stream_ticks:
                    break
    finally:
        close = getattr(stream, "aclose", None)
        if close is not None:
            await close()
    assert ticks >= case.stream_ticks, f"only {ticks} ticks before the stream ended"


ALL_CHECKS: tuple[Callable[[ConformanceCase], Awaitable[None]], ...] = (
    check_auth,
    check_instruments,
    check_daily_history,
    check_intraday_history,
    check_unknown_key,
    check_stream,
)
