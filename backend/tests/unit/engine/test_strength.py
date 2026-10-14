from hypothesis import given
from hypothesis import strategies as st

from omf.engine.strength import compute_strength
from tests.fixtures.engine import make_1m

KEY = "NSE_EQ|TEST"


def test_bullish_one_sided_move() -> None:
    cs = make_1m(KEY, "09:15", [(100.0, 101.0, 99.5, 100.8), (100.8, 103.0, 100.6, 102.5)])
    r = compute_strength(cs, adr=5.0, k=2.0)
    assert r is not None
    assert r.direction == "bullish"
    assert (r.open, r.high, r.low, r.last) == (100.0, 103.0, 99.5, 102.5)
    assert (r.up_excursion, r.down_excursion) == (3.0, 0.5)
    assert r.move == 2.5
    assert r.strength == 0.5


def test_bearish_mirror() -> None:
    cs = make_1m(KEY, "09:15", [(100.0, 100.5, 99.0, 99.2), (99.2, 99.4, 97.0, 97.5)])
    r = compute_strength(cs, adr=5.0, k=2.0)
    assert r is not None
    assert r.direction == "bearish"
    assert r.move == 2.5
    assert r.strength == 0.5


def test_two_sided_move_is_choppy() -> None:
    r = compute_strength(make_1m(KEY, "09:15", [(100.0, 102.0, 98.5, 101.0)]), adr=5.0, k=2.0)
    assert r is not None
    assert (r.direction, r.strength, r.move) == ("choppy", 0.0, 0.0)


def test_k_parameter_changes_classification() -> None:
    r = compute_strength(make_1m(KEY, "09:15", [(100.0, 102.0, 98.5, 101.0)]), adr=5.0, k=1.0)
    assert r is not None and r.direction == "bullish"


def test_up_excursion_but_price_below_open_is_choppy() -> None:
    r = compute_strength(make_1m(KEY, "09:15", [(100.0, 104.0, 99.5, 99.8)]), adr=5.0, k=2.0)
    assert r is not None and r.direction == "choppy"


def test_missing_adr_keeps_direction_with_zero_strength() -> None:
    cs = make_1m(KEY, "09:15", [(100.0, 101.0, 99.5, 100.8), (100.8, 103.0, 100.6, 102.5)])
    for adr in (None, 0.0):
        r = compute_strength(cs, adr=adr, k=2.0)
        assert r is not None
        assert (r.direction, r.strength) == ("bullish", 0.0)


def test_flat_day_is_choppy() -> None:
    r = compute_strength(make_1m(KEY, "09:15", [(100.0, 100.0, 100.0, 100.0)] * 30), adr=5.0, k=2.0)
    assert r is not None and (r.direction, r.strength) == ("choppy", 0.0)


def test_empty_input_returns_none() -> None:
    assert compute_strength([], adr=5.0, k=2.0) is None


@given(
    st.lists(st.tuples(st.integers(-30, 30), st.integers(0, 20), st.integers(0, 20)), min_size=1, max_size=40)
)
def test_strength_invariants(raw: list[tuple[int, int, int]]) -> None:
    bars = [
        (100.0 + b / 10, 100.0 + b / 10 + u / 10, 100.0 + b / 10 - d / 10, 100.0 + b / 10) for b, u, d in raw
    ]
    r = compute_strength(make_1m(KEY, "09:15", bars), adr=3.0, k=2.0)
    assert r is not None
    assert r.strength >= 0.0
    if r.direction == "choppy":
        assert r.strength == 0.0
    if r.direction == "bullish":
        assert r.last > r.open
    if r.direction == "bearish":
        assert r.last < r.open
