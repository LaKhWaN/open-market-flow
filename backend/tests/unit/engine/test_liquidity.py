from omf.engine.liquidity import compute_liquidity
from omf.engine.swings import find_swings
from omf.engine.types import LiquidityLevel
from tests.fixtures.engine import ist, make_5m_series

KEY = "NSE_EQ|TEST"
BARS = [
    (100.0, 101.0, 99.0, 100.5),  # 09:15
    (100.5, 102.0, 100.0, 101.0),  # 09:20
    (101.0, 105.0, 100.5, 102.0),  # 09:25 swing high 105
    (102.0, 103.0, 100.0, 100.5),  # 09:30
    (100.5, 101.0, 99.5, 100.0),  # 09:35 swing low 99.5
    (100.0, 102.0, 99.8, 101.5),  # 09:40
    (101.5, 105.5, 101.0, 103.0),  # 09:45 swing high 105.5
    (103.0, 104.0, 101.5, 102.0),  # 09:50
    (102.0, 103.0, 100.8, 101.0),  # 09:55
    (101.0, 106.0, 100.9, 105.8),  # 10:00 closes above 105.5 and 104
]


def _levels(tolerance_adr: float = 0.1) -> dict[str, LiquidityLevel]:
    cs = make_5m_series(KEY, "09:15", BARS)
    out = compute_liquidity("TEST", cs, find_swings(cs, n=2), 10.0, tolerance_adr, 104.0, 99.0, ist("09:15"))
    return {lv.id: lv for lv in out}


def test_equal_highs_merge_and_sweep() -> None:
    lv = _levels()["TEST-sh-0925"]
    assert lv.kind == "equal_highs"
    assert lv.side == "above"
    assert lv.price == 105.5
    assert lv.member_ts == [ist("09:25"), ist("09:45")]
    assert lv.created_at == ist("09:40")
    assert lv.swept_at == ist("10:05")


def test_previous_day_levels() -> None:
    levels = _levels()
    pdh, pdl = levels["TEST-pdh"], levels["TEST-pdl"]
    assert (pdh.kind, pdh.price, pdh.created_at, pdh.swept_at) == (
        "prev_day_high",
        104.0,
        ist("09:15"),
        ist("10:05"),
    )
    assert (pdl.kind, pdl.side, pdl.swept_at) == ("prev_day_low", "below", None)


def test_unswept_swing_low() -> None:
    lv = _levels()["TEST-sl-0935"]
    assert (lv.kind, lv.price, lv.created_at, lv.swept_at) == ("swing_low", 99.5, ist("09:50"), None)


def test_ids_and_order() -> None:
    assert list(_levels()) == ["TEST-pdh", "TEST-pdl", "TEST-sh-0925", "TEST-sl-0935"]


def test_tight_tolerance_keeps_levels_separate() -> None:
    levels = _levels(tolerance_adr=0.01)
    assert (levels["TEST-sh-0925"].kind, levels["TEST-sh-0925"].price) == ("swing_high", 105.0)
    assert (levels["TEST-sh-0945"].kind, levels["TEST-sh-0945"].price) == ("swing_high", 105.5)
    assert levels["TEST-sh-0925"].swept_at == levels["TEST-sh-0945"].swept_at == ist("10:05")


def test_wick_beyond_level_does_not_sweep() -> None:
    cs = make_5m_series(KEY, "09:15", [*BARS[:9], (101.0, 106.0, 100.9, 103.0)])
    out = compute_liquidity("TEST", cs, find_swings(cs, n=2), 10.0, 0.1, 104.0, 99.0, ist("09:15"))
    assert all(lv.swept_at is None for lv in out if lv.side == "above")


def test_missing_previous_day_values() -> None:
    cs = make_5m_series(KEY, "09:15", BARS)
    out = compute_liquidity("TEST", cs, find_swings(cs, n=2), None, 0.1, None, None, ist("09:15"))
    assert all(lv.kind not in ("prev_day_high", "prev_day_low") for lv in out)
