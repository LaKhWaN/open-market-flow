"""Hypothesis properties: rule outputs for a prefix of the day equal the full-day outputs known by then."""

from datetime import timedelta

from hypothesis import given, settings
from hypothesis import strategies as st

from omf.engine.order_blocks import detect_order_blocks
from omf.engine.swings import find_swings
from omf.models import Candle
from tests.fixtures.engine import make_5m_series

KEY = "NSE_EQ|PROP"
FIVE_MIN = timedelta(minutes=5)

steps = st.lists(
    st.tuples(st.integers(-20, 20), st.integers(0, 10), st.integers(0, 10), st.integers(-10, 10)),
    min_size=5,
    max_size=60,
)


def _series(raw: list[tuple[int, int, int, int]]) -> list[Candle]:
    price = 1000.0
    bars = []
    for gap, up, down, body in raw:
        o = round(price + gap * 0.1, 1)
        c = round(o + body * 0.1, 1)
        bars.append((o, round(max(o, c) + up * 0.1, 1), round(min(o, c) - down * 0.1, 1), c))
        price = c
    return make_5m_series(KEY, "09:15", bars)


@settings(max_examples=150, deadline=None)
@given(steps)
def test_swings_on_prefix_equal_confirmed_full_swings(raw: list[tuple[int, int, int, int]]) -> None:
    cs = _series(raw)
    full = find_swings(cs, n=2)
    for k in range(1, len(cs) + 1):
        end = cs[k - 1].ts + FIVE_MIN
        assert find_swings(cs[:k], n=2) == [s for s in full if s.confirmed_at <= end]


@settings(max_examples=150, deadline=None)
@given(steps, st.sampled_from(["full_range", "body"]))
def test_order_block_formation_never_changes_later(raw: list[tuple[int, int, int, int]], zone: str) -> None:
    cs = _series(raw)

    def key(b):  # type: ignore[no-untyped-def]
        return (b.id, b.zone_low, b.zone_high, b.bos_ts, b.displacement, b.broken_swing_price)

    full = detect_order_blocks("P", cs, find_swings(cs, 2), zone, 20)  # type: ignore[arg-type]
    for k in range(1, len(cs) + 1):
        prefix = cs[:k]
        end = prefix[-1].ts + FIVE_MIN
        part = detect_order_blocks("P", prefix, find_swings(prefix, 2), zone, 20)  # type: ignore[arg-type]
        assert [key(b) for b in part] == [key(b) for b in full if b.formed_at <= end]


@settings(max_examples=150, deadline=None)
@given(steps)
def test_invalid_blocks_have_ordered_timestamps(raw: list[tuple[int, int, int, int]]) -> None:
    cs = _series(raw)
    for b in detect_order_blocks("P", cs, find_swings(cs, 2), "full_range", 20):
        assert b.zone_low <= b.zone_high
        if b.invalidated_at is not None:
            assert b.tested_at is not None and b.tested_at <= b.invalidated_at
            assert b.formed_at < b.invalidated_at
