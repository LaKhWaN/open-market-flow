from omf.engine.breadth import BreadthItem, compute_breadth
from omf.engine.explain import explain_stock
from omf.engine.types import (
    CandleOut,
    ReferenceLevels,
    StrengthResult,
    VwapInfo,
    price_digits,
    set_price_digits,
)
from tests.unit.engine.helpers import ob


def test_prices_keep_market_precision() -> None:
    set_price_digits(5)
    try:
        c = CandleOut(
            ts="2026-10-19T00:00:00+03:00",
            open=1.085432,
            high=1.08561,
            low=1.0849,
            close=1.08551,
            volume=10,
            oi=None,
        )
        assert (c.open, c.high) == (1.08543, 1.08561)
    finally:
        set_price_digits(2)
    assert price_digits() == 2


def test_breadth_counts_small_forex_moves() -> None:
    items = [BreadthItem(1.08551, 1.08543, "bullish")]
    assert compute_breadth(items, mixed_band=0.10).up == 0  # 2 digits: unchanged
    set_price_digits(5)
    try:
        b = compute_breadth(items, mixed_band=0.10)
        assert (b.up, b.unchanged) == (1, 0)
    finally:
        set_price_digits(2)


def test_explain_prints_market_precision() -> None:
    strength = StrengthResult(
        direction="bullish",
        strength=1.0,
        move=0.0012,
        up_excursion=0.0015,
        down_excursion=0.0003,
        open=1.0850,
        high=1.0865,
        low=1.0847,
        last=1.0862,
    )
    levels = ReferenceLevels(invalidation=None, next1=None, next2=None, next_source="none", room_to_risk=None)
    set_price_digits(5)
    try:
        lines = explain_stock(
            strength=strength,
            adr=0.01,
            k=2.0,
            direction="bullish",
            active_zone=ob("bullish", 1.08401, 1.08432, broken=1.0859),
            levels=levels,
            vwap=VwapInfo(vwap=None, relation="unknown", distance_pct=None, distance_adr=None),
            oi=None,
        )
    finally:
        set_price_digits(2)
    assert any("1.08401–1.08432" in line for line in lines)
