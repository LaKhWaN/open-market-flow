from omf.engine.order_blocks import detect_order_blocks
from omf.engine.swings import find_swings
from omf.engine.types import OrderBlock
from tests.fixtures.engine import ist, make_5m_series
from tests.unit.engine import ob_series as S
from tests.unit.engine.helpers import mirror_bars

KEY = "NSE_EQ|TEST"


def _blocks(bars: list[tuple[float, float, float, float]], zone: str = "full_range") -> list[OrderBlock]:
    cs = make_5m_series(KEY, "09:15", bars)
    return detect_order_blocks("TEST", cs, find_swings(cs, n=2), zone, 20)  # type: ignore[arg-type]


def test_bullish_order_block_with_fvg() -> None:
    blocks = _blocks(S.BASE)
    assert len(blocks) == 1
    b = blocks[0]
    assert b.id == "TEST-bullish-0945"
    assert b.direction == "bullish"
    assert (b.candle_ts, b.bos_ts, b.formed_at) == (ist("09:45"), ist("10:00"), ist("10:05"))
    assert (b.zone_low, b.zone_high) == (98.0, 100.0)
    assert b.broken_swing_price == 105.0
    assert b.displacement == "fvg"
    assert b.state == "untested"


def test_body_zone_mode() -> None:
    b = _blocks(S.BASE, zone="body")[0]
    assert (b.zone_low, b.zone_high) == (98.5, 99.5)


def test_range_displacement_without_fvg() -> None:
    blocks = _blocks(S.RANGE)
    assert [(b.direction, b.displacement, b.zone_low, b.zone_high) for b in blocks] == [
        ("bullish", "range", 98.0, 100.0)
    ]


def test_weak_displacement_is_discarded() -> None:
    assert _blocks(S.DISCARD) == []


def test_wick_through_swing_is_not_a_break() -> None:
    assert _blocks(S.WICK_ONLY) == []


def test_close_through_swing_is_a_break() -> None:
    blocks = _blocks(S.WICK_THEN_CLOSE)
    assert [(b.bos_ts, b.candle_ts) for b in blocks] == [(ist("10:05"), ist("09:45"))]


def test_swing_breaks_only_once() -> None:
    extra = [*S.BASE, (106.5, 108.0, 106.0, 107.8), (107.8, 109.0, 107.5, 108.9)]
    assert len([b for b in _blocks(extra) if b.direction == "bullish"]) == 1


def test_bearish_mirror() -> None:
    blocks = _blocks(mirror_bars(S.BASE))
    assert len(blocks) == 1
    b = blocks[0]
    assert b.id == "TEST-bearish-0945"
    assert (b.zone_low, b.zone_high) == (100.0, 102.0)
    assert b.broken_swing_price == 95.0
    assert b.displacement == "fvg"
    assert b.formed_at == ist("10:05")


def test_no_candles() -> None:
    assert detect_order_blocks("TEST", [], [], "full_range", 20) == []
