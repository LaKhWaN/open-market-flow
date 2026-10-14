import pytest

from omf.engine.vwap import compute_vwap
from tests.fixtures.engine import ist, make_1m

KEY = "NSE_EQ|TEST"
CANDLES = make_1m(
    KEY, "09:15", [(100.0, 102.0, 98.0, 100.0), (102.0, 106.0, 102.0, 104.0)], volume=[100, 300]
)


def test_vwap_value_and_series() -> None:
    info, series = compute_vwap(CANDLES, last=104.0, adr=5.0, tick_size=0.05)
    assert info.vwap == 103.0  # (100×100 + 104×300) / 400
    assert info.relation == "above"
    assert info.distance_pct == 0.97
    assert info.distance_adr == 0.2
    assert [(ts, pytest.approx(v)) for ts, v in series] == [(ist("09:15"), 100.0), (ist("09:16"), 103.0)]


def test_below_and_at() -> None:
    assert compute_vwap(CANDLES, last=102.0, adr=5.0, tick_size=0.05)[0].relation == "below"
    assert compute_vwap(CANDLES, last=103.02, adr=5.0, tick_size=0.05)[0].relation == "at"


def test_zero_volume() -> None:
    zero = make_1m(KEY, "09:15", [(100.0, 101.0, 99.0, 100.5)], volume=0)
    info, series = compute_vwap(zero, last=100.5, adr=5.0, tick_size=0.05)
    assert (info.vwap, info.relation, info.distance_pct, info.distance_adr) == (None, "unknown", None, None)
    assert series == []


def test_missing_adr_keeps_pct_distance() -> None:
    info, _ = compute_vwap(CANDLES, last=104.0, adr=None, tick_size=0.05)
    assert (info.distance_pct, info.distance_adr) == (0.97, None)


def test_flat_prices_vwap() -> None:
    flat = make_1m(KEY, "09:15", [(100.0, 100.0, 100.0, 100.0)] * 5)
    assert compute_vwap(flat, last=100.0, adr=5.0, tick_size=0.05)[0].relation == "at"
