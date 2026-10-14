from datetime import timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from omf.candles.aggregate import aggregate_5m, bucket_start_5m
from tests.fixtures.engine import ist, make_1m

KEY = "NSE_EQ|TEST"


def _ten_minutes() -> list[tuple[float, float, float, float]]:
    return [(100.0 + i, 100.5 + i, 99.5 + i, 100.25 + i) for i in range(10)]


def test_two_finished_buckets_from_ten_minutes() -> None:
    out = aggregate_5m(make_1m(KEY, "09:15", _ten_minutes(), volume=10), ist("09:25"))
    assert [c.ts for c in out] == [ist("09:15"), ist("09:20")]
    first = out[0]
    assert first.interval == "5m"
    assert first.instrument_key == KEY
    assert first.open == pytest.approx(100.0)
    assert first.high == pytest.approx(104.5)
    assert first.low == pytest.approx(99.5)
    assert first.close == pytest.approx(104.25)
    assert first.volume == 50


def test_unfinished_bucket_is_not_emitted() -> None:
    out = aggregate_5m(make_1m(KEY, "09:15", _ten_minutes()), ist("09:24"))
    assert [c.ts for c in out] == [ist("09:15")]


def test_bucket_with_missing_minute() -> None:
    candles = [c for c in make_1m(KEY, "09:15", _ten_minutes()[:5], volume=10) if c.ts != ist("09:17")]
    out = aggregate_5m(candles, ist("09:20"))
    assert len(out) == 1
    assert out[0].volume == 40
    assert out[0].open == pytest.approx(100.0)
    assert out[0].close == pytest.approx(104.25)


def test_empty_bucket_is_omitted() -> None:
    bars = _ten_minutes()
    candles = make_1m(KEY, "09:15", bars[:5]) + make_1m(KEY, "09:25", bars[5:])
    out = aggregate_5m(candles, ist("09:30"))
    assert [c.ts for c in out] == [ist("09:15"), ist("09:25")]


def test_oi_is_last_non_null_in_bucket() -> None:
    out = aggregate_5m(
        make_1m(KEY, "09:15", _ten_minutes()[:5], oi=[None, 5.0, None, 7.0, None]), ist("09:20")
    )
    assert out[0].oi == 7.0


def test_unsorted_input() -> None:
    candles = make_1m(KEY, "09:15", _ten_minutes())
    assert aggregate_5m(list(reversed(candles)), ist("09:25")) == aggregate_5m(candles, ist("09:25"))


def test_bucket_start() -> None:
    assert bucket_start_5m(ist("09:19")) == ist("09:15")
    assert bucket_start_5m(ist("09:20")) == ist("09:20")


@given(
    st.lists(st.tuples(st.integers(0, 50), st.integers(0, 20), st.integers(0, 20)), min_size=1, max_size=60),
    st.integers(1, 61),
)
def test_aggregation_invariants(raw: list[tuple[int, int, int]], cut: int) -> None:
    bars = [(100.0 + b, 100.0 + b + up / 10, 100.0 + b - dn / 10, 100.0 + b) for b, up, dn in raw]
    candles = make_1m(KEY, "09:15", bars)
    t = ist("09:15") + timedelta(minutes=cut)
    for c5 in aggregate_5m(candles, t):
        members = [c for c in candles if bucket_start_5m(c.ts) == c5.ts]
        assert c5.ts + timedelta(minutes=5) <= t
        assert c5.high == max(c.high for c in members)
        assert c5.low == min(c.low for c in members)
        assert c5.open == members[0].open
        assert c5.close == members[-1].close
