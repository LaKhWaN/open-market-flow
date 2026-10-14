from omf.engine.order_blocks import detect_order_blocks, select_active_zone
from omf.engine.swings import find_swings
from omf.engine.types import OrderBlock
from tests.fixtures.engine import ist, make_5m_series
from tests.unit.engine import ob_series as S
from tests.unit.engine.helpers import ob

KEY = "NSE_EQ|TEST"


def _blocks(bars: list[tuple[float, float, float, float]]) -> list[OrderBlock]:
    cs = make_5m_series(KEY, "09:15", bars)
    return detect_order_blocks("TEST", cs, find_swings(cs, n=2), "full_range", 20)


def test_tested_then_invalidated() -> None:
    bull = [b for b in _blocks(S.TEST_THEN_INVALID) if b.direction == "bullish"]
    assert len(bull) == 1
    b = bull[0]
    assert b.tested_at == ist("10:15")  # 10:10 candle low 99.8 <= 100, known when it finishes
    assert b.invalidated_at == ist("10:20")  # 10:15 candle closes 97.5 < 98
    assert b.state == "invalid"


def test_invalidation_also_breaks_swing_low_into_bearish_block() -> None:
    bear = [b for b in _blocks(S.TEST_THEN_INVALID) if b.direction == "bearish"]
    assert [(b.id, b.zone_low, b.zone_high, b.formed_at, b.displacement, b.state) for b in bear] == [
        ("TEST-bearish-1005", 105.8, 107.5, ist("10:20"), "fvg", "untested")
    ]


def test_same_candle_tests_and_invalidates() -> None:
    b = next(b for b in _blocks(S.SAME_CANDLE) if b.direction == "bullish")
    assert b.tested_at == b.invalidated_at == ist("10:15")
    assert b.state == "invalid"


def test_untested_when_price_stays_away() -> None:
    bars = [*S.BASE, (106.5, 107.5, 105.8, 107.0)]
    b = _blocks(bars)[0]
    assert (b.state, b.tested_at, b.invalidated_at) == ("untested", None, None)


def test_tested_but_still_valid() -> None:
    bars = [*S.BASE, (106.5, 107.5, 105.8, 107.0), (107.0, 107.2, 99.8, 100.5)]
    b = next(b for b in _blocks(bars) if b.direction == "bullish")
    assert (b.state, b.tested_at, b.invalidated_at) == ("tested", ist("10:15"), None)


def test_active_zone_is_latest_valid_in_direction() -> None:
    old = ob("bullish", 95.0, 96.0, formed="09:50")
    new = ob("bullish", 98.0, 100.0, formed="10:05")
    dead = ob("bullish", 101.0, 102.0, formed="10:30", state="invalid")
    bear = ob("bearish", 110.0, 111.0, formed="10:40")
    blocks = [old, new, dead, bear]
    assert select_active_zone(blocks, "bullish") == new
    assert select_active_zone(blocks, "bearish") == bear
    assert select_active_zone(blocks, None) is None
    assert select_active_zone([dead], "bullish") is None
