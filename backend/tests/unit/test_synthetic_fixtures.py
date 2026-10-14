from datetime import date, time, timedelta

import pytest

from omf.timeutil import at
from tests.fixtures.synthetic import (
    KEY,
    SESSION_DATE,
    bearish_bar,
    bullish_bar,
    closes_to_ohlc,
    make_1m,
    make_1m_series,
    make_5m_series,
    make_day_context,
    make_member,
    make_tick,
    ts,
)


def test_ts_builds_ist_session_time() -> None:
    assert ts("09:15") == at(SESSION_DATE, time(9, 15))
    assert ts("09:15", date(2026, 1, 6)).day == 6


def test_make_1m_validates_ohlc() -> None:
    candle = make_1m("09:15", 100, 101, 99, 100.5)
    assert candle.interval == "1m" and candle.instrument_key == KEY
    with pytest.raises(ValueError):
        make_1m("09:15", 100, 99, 98, 100)  # high below open


def test_series_timestamps_step() -> None:
    one = make_1m_series([(100, 101, 99, 100.5)] * 3, start="10:00", volume=[1, 2, 3])
    assert [c.ts for c in one] == [ts("10:00"), ts("10:01"), ts("10:02")]
    assert [c.volume for c in one] == [1, 2, 3]
    five = make_5m_series([(100, 101, 99, 100.5)] * 2)
    assert five[1].ts - five[0].ts == timedelta(minutes=5)
    assert all(c.interval == "5m" for c in five)


def test_closes_to_ohlc_is_continuous() -> None:
    bars = closes_to_ohlc([101, 100, 102], first_open=100)
    assert bars[0][0] == 100 and bars[1][0] == 101 and bars[2][0] == 100
    for o, h, low, c in bars:
        assert h >= max(o, c) and low <= min(o, c)


def test_directional_bars() -> None:
    assert bullish_bar(100, 2) == (100, 102, 100, 102)
    assert bearish_bar(100, 2, wick=0.5) == (100, 100.5, 97.5, 98)


def test_member_and_context_defaults() -> None:
    member = make_member("ALPHA", sector="Metals")
    assert member.equity.instrument_key == "NSE_EQ|ALPHA"
    assert member.future is not None and member.future.underlying_key == "NSE_EQ|ALPHA"
    assert make_member("BETA", with_future=False).future is None
    ctx = make_day_context(adr=10.0, prev_close=100.0)
    assert (ctx.prev_high, ctx.prev_low) == (105.0, 95.0)


def test_make_tick_delay() -> None:
    tick = make_tick("09:15", 100.0, volume_today=10, delay_ms=250)
    assert tick.received_ts - tick.exchange_ts == timedelta(milliseconds=250)
