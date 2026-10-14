from omf.engine.swings import find_swings
from tests.fixtures.engine import ist, make_5m_series

KEY = "NSE_EQ|TEST"
BARS = [
    (100.0, 101.0, 99.0, 100.5),  # 09:15
    (100.5, 102.0, 100.0, 101.5),  # 09:20
    (101.5, 105.0, 101.0, 104.0),  # 09:25  swing high 105
    (104.0, 104.5, 102.0, 103.0),  # 09:30
    (103.0, 103.5, 101.5, 102.0),  # 09:35
]


def test_swing_not_visible_before_right_side_candles_close() -> None:
    assert find_swings(make_5m_series(KEY, "09:15", BARS[:4]), n=2) == []


def test_swing_confirmed_when_nth_right_candle_finishes() -> None:
    swings = find_swings(make_5m_series(KEY, "09:15", BARS), n=2)
    assert len(swings) == 1
    s = swings[0]
    assert (s.kind, s.price, s.ts) == ("high", 105.0, ist("09:25"))
    assert s.confirmed_at == ist("09:40")  # 09:35 candle + 5 min


def test_equal_highs_do_not_form_a_swing() -> None:
    bars = [*BARS[:3], (104.0, 105.0, 102.0, 103.0), BARS[4], (102.0, 102.5, 101.0, 101.5)]
    assert [s for s in find_swings(make_5m_series(KEY, "09:15", bars), n=2) if s.kind == "high"] == []


def test_swing_low_mirror() -> None:
    bars = [
        (100.0, 101.0, 99.0, 99.5),
        (99.5, 100.0, 98.0, 98.5),
        (98.5, 99.0, 95.0, 96.0),  # swing low 95
        (96.0, 98.0, 95.5, 97.5),
        (97.5, 99.0, 97.0, 98.5),
    ]
    swings = find_swings(make_5m_series(KEY, "09:15", bars), n=2)
    assert [(s.kind, s.price, s.confirmed_at) for s in swings] == [("low", 95.0, ist("09:40"))]


def test_n_parameter() -> None:
    assert find_swings(make_5m_series(KEY, "09:15", BARS), n=3) == []


def test_flat_series_has_no_swings() -> None:
    assert find_swings(make_5m_series(KEY, "09:15", [(100.0, 100.0, 100.0, 100.0)] * 20), n=2) == []
