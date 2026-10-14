from omf.engine.levels import compute_reference_levels
from tests.unit.engine.helpers import level, ob, swing

ZONE = ob("bullish", 98.0, 100.0)
BEAR_ZONE = ob("bearish", 100.0, 102.0)


def test_bullish_next_levels_from_unswept_liquidity() -> None:
    liq = [level(104.5), level(103.0), level(120.0), level(102.0, swept="10:30"), level(97.0, "below")]
    r = compute_reference_levels("bullish", 101.0, ZONE, liq, [], adr=5.0, max_distance_adr=3.0)
    assert (r.invalidation, r.next1, r.next2, r.next_source) == (98.0, 103.0, 104.5, "liquidity")
    assert r.room_to_risk == 0.667  # (103 − 101) / (101 − 98)


def test_falls_back_to_swing_highs() -> None:
    swings = [swing("high", 106.0), swing("high", 102.5), swing("low", 97.0), swing("high", 99.0)]
    r = compute_reference_levels(
        "bullish", 101.0, ZONE, [level(130.0)], swings, adr=5.0, max_distance_adr=3.0
    )
    assert (r.next1, r.next2, r.next_source) == (102.5, 106.0, "swing")


def test_blank_when_nothing_above() -> None:
    r = compute_reference_levels("bullish", 101.0, ZONE, [], [], adr=5.0, max_distance_adr=3.0)
    assert (r.invalidation, r.next1, r.next2, r.next_source, r.room_to_risk) == (
        98.0,
        None,
        None,
        "none",
        None,
    )


def test_no_active_zone() -> None:
    r = compute_reference_levels("bullish", 101.0, None, [level(103.0)], [], adr=5.0, max_distance_adr=3.0)
    assert (r.invalidation, r.next1, r.next2, r.next_source, r.room_to_risk) == (
        None,
        None,
        None,
        "none",
        None,
    )


def test_room_to_risk_none_when_price_at_or_below_invalidation() -> None:
    r = compute_reference_levels("bullish", 97.9, ZONE, [level(103.0)], [], adr=5.0, max_distance_adr=3.0)
    assert r.next1 == 103.0
    assert r.room_to_risk is None


def test_bearish_mirror() -> None:
    liq = [level(97.0, "below"), level(95.5, "below"), level(103.0)]
    r = compute_reference_levels("bearish", 99.0, BEAR_ZONE, liq, [], adr=5.0, max_distance_adr=3.0)
    assert (r.invalidation, r.next1, r.next2, r.next_source) == (102.0, 97.0, 95.5, "liquidity")
    assert r.room_to_risk == 0.667  # (99 − 97) / (102 − 99)


def test_no_direction() -> None:
    r = compute_reference_levels(None, 99.0, None, [], [], adr=5.0, max_distance_adr=3.0)
    assert r.next_source == "none"
