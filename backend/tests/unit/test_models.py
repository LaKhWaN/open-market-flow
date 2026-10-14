import dataclasses
from datetime import date, time

import pytest

from omf.models import Candle, DayContext, Instrument, Tick, UniverseMember
from omf.timeutil import at

D = date(2026, 1, 5)


def _equity() -> Instrument:
    return Instrument(
        instrument_key="NSE_EQ|TEST",
        symbol="TEST",
        trading_symbol="TEST",
        name="Test Ltd",
        segment="NSE_EQ",
        instrument_type="EQ",
        lot_size=1,
        tick_size=0.05,
        expiry=None,
        underlying_key=None,
    )


def test_candle_is_frozen_and_slotted() -> None:
    candle = Candle("NSE_EQ|TEST", "1m", at(D, time(9, 15)), 100.0, 101.0, 99.5, 100.5, 1000, None)
    with pytest.raises(dataclasses.FrozenInstanceError):
        candle.close = 1.0  # type: ignore[misc]
    assert not hasattr(candle, "__dict__")


def test_instrument_is_hashable_value_object() -> None:
    assert len({_equity(), _equity()}) == 1


def test_universe_member_and_day_context() -> None:
    future = dataclasses.replace(
        _equity(),
        instrument_key="NSE_FO|TEST-FUT",
        segment="NSE_FO",
        instrument_type="FUT",
        expiry=date(2026, 1, 27),
        underlying_key="NSE_EQ|TEST",
    )
    member = UniverseMember("TEST", "Test Ltd", "Test Sector", _equity(), future, banned=False)
    assert member.future is not None and member.future.underlying_key == member.equity.instrument_key
    ctx = DayContext("TEST", D, 10.0, 35, 100.0, 105.0, 95.0, None, None, ())
    assert ctx.adr == 10.0 and ctx.warnings == ()


def test_tick_fields() -> None:
    ts = at(D, time(9, 15, 5))
    tick = Tick("NSE_EQ|TEST", ts, ts, 100.0, 10, 1000, None, 99.0)
    assert tick.volume_today == 1000 and tick.prev_close == 99.0
