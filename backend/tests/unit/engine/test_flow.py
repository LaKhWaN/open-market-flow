"""build_flow: per-minute % paths, day range, volume pace and volume-at-price profiles."""

from __future__ import annotations

import pytest

from omf.engine.flow import build_flow
from tests.fixtures.engine import ist, make_1m
from tests.unit.engine.helpers import ctx, eq_key, member

OPEN = ist("09:15")


def _flow(
    t: str, candles: dict[str, list], *, prev_close: float | None = 100.0, profile: tuple[str, ...] = ()
):  # type: ignore[type-arg]
    symbols = sorted(candles)
    return build_flow(
        t=ist(t),
        mode="replay",
        session_open=OPEN,
        members=[member(s) for s in symbols],
        contexts={s: ctx(s, prev_close=prev_close) for s in symbols},
        candles_1m={eq_key(s): candles[s] for s in symbols},
        profile_symbols=profile,
        profile_bins=4,
        pace_minutes=15,
        session_minutes=375,
    )


def test_path_is_pct_from_prev_close_per_finished_minute_with_gaps_carried() -> None:
    bars = make_1m(eq_key("A"), "09:15", [(100, 101.5, 99.5, 101), (101, 102.5, 100.5, 102)])
    flow = _flow("09:18", {"A": bars})
    (s,) = flow.stocks
    assert flow.minutes == 3
    assert s.path == [1.0, 2.0, 2.0]  # 09:17 missing -> last close carried forward
    assert s.pct_change == 2.0
    assert (s.open, s.high, s.low, s.last) == (100, 102.5, 99.5, 102)
    assert s.volume == 2000


def test_unfinished_minute_is_ignored() -> None:
    bars = make_1m(eq_key("A"), "09:15", [(100, 101, 99, 101), (101, 105, 101, 105)])
    flow = _flow("09:16", {"A": bars})
    assert flow.stocks[0].path == [1.0]
    assert flow.stocks[0].high == 101


def test_minutes_before_first_trade_are_null() -> None:
    bars = make_1m(eq_key("A"), "09:17", [(100, 100, 100, 100)])
    assert _flow("09:18", {"A": bars}).stocks[0].path == [None, None, 0.0]


def test_no_prev_close_means_no_pct() -> None:
    bars = make_1m(eq_key("A"), "09:15", [(100, 101, 99, 101)])
    s = _flow("09:16", {"A": bars}, prev_close=None).stocks[0]
    assert s.path == [None]
    assert s.pct_change is None
    assert s.last == 101


def test_volume_pace_compares_recent_minutes_with_the_session_average() -> None:
    bars = make_1m(eq_key("A"), "09:15", [(100, 100, 100, 100)] * 30, volume=[100] * 15 + [300] * 15)
    s = _flow("09:45", {"A": bars}).stocks[0]
    assert s.vol_pace == pytest.approx(1.5)


def test_no_trades_means_no_pace() -> None:
    s = _flow("09:20", {"A": []}).stocks[0]
    assert s.vol_pace is None
    assert s.volume == 0
    assert s.path == [None] * 5


def test_profiles_only_for_requested_symbols_and_keep_all_volume() -> None:
    a = make_1m(
        eq_key("A"),
        "09:15",
        [(100, 100, 100, 100), (104, 104, 104, 104), (103, 103, 102, 102)],
        volume=[10, 20, 30],
    )
    b = make_1m(eq_key("B"), "09:15", [(100, 100, 100, 100)])
    flow = _flow("09:18", {"A": a, "B": b}, profile=("A",))
    assert set(flow.profiles) == {"A"}
    bins = flow.profiles["A"]
    assert len(bins) == 4
    assert bins[0].price_low == 100 and bins[-1].price_high == 104
    assert sum(x.up_volume + x.down_volume for x in bins) == 60
    assert bins[-1].up_volume == 20  # 104 close >= open
    assert sum(x.down_volume for x in bins) == 30  # the 103 -> 102 candle


def test_direction_comes_from_the_snapshot_map() -> None:
    bars = make_1m(eq_key("A"), "09:15", [(100, 101, 99, 101)])
    flow = build_flow(
        t=ist("09:16"),
        mode="live",
        session_open=OPEN,
        members=[member("A"), member("B")],
        contexts={"A": ctx("A")},
        candles_1m={eq_key("A"): bars},
        profile_symbols=(),
        directions={"A": ("bullish", 0.8)},
        session_minutes=375,
    )
    a, b = flow.stocks
    assert (a.direction, a.signed_strength) == ("bullish", 0.8)
    assert (b.direction, b.signed_strength, b.pct_change) == (None, None, None)


def test_relative_volume_compares_with_the_average_day_scaled_to_elapsed_time() -> None:
    from dataclasses import replace

    bars = make_1m(eq_key("A"), "09:15", [(100, 100, 100, 100)] * 30, volume=200)
    flow = build_flow(
        t=ist("09:45"),
        mode="live",
        session_open=OPEN,
        members=[member("A"), member("B")],
        contexts={"A": replace(ctx("A"), avg_daily_volume=75_000.0), "B": ctx("B")},
        candles_1m={eq_key("A"): bars, eq_key("B"): bars},
        profile_symbols=(),
        session_minutes=375,
    )
    a, b = flow.stocks
    # 6000 traded in 30 of 375 minutes; an average day would have 75000 * 30/375 = 6000 by now
    assert a.rel_volume == pytest.approx(1.0)
    assert b.rel_volume is None  # no average known


def test_pace_is_blank_until_the_window_has_passed() -> None:
    bars = make_1m(eq_key("A"), "09:15", [(100, 100, 100, 100)] * 10)
    assert _flow("09:25", {"A": bars}).stocks[0].vol_pace is None


def test_relative_volume_uses_the_session_length() -> None:
    from dataclasses import replace

    bars = make_1m(eq_key("A"), "09:15", [(100, 100, 100, 100)] * 30, volume=200)
    kwargs = dict(
        t=ist("09:45"),
        mode="live",
        session_open=OPEN,
        members=[member("A")],
        contexts={"A": replace(ctx("A"), avg_daily_volume=75_000.0)},
        candles_1m={eq_key("A"): bars},
        profile_symbols=(),
    )
    nse = build_flow(**kwargs, session_minutes=375)  # type: ignore[arg-type]
    fx = build_flow(**kwargs, session_minutes=1439)  # type: ignore[arg-type]
    assert nse.stocks[0].rel_volume == pytest.approx(1.0)
    assert fx.stocks[0].rel_volume == pytest.approx(
        1439 / 375 * 1.0, abs=1e-3
    )  # rel_volume is rounded to 3 places


def test_zero_volume_candles_give_blank_pace_and_relative_volume_not_nan() -> None:
    """Yahoo forex bars carry no volume: pace and relative volume stay blank and the profile still builds."""
    from dataclasses import replace

    bars = make_1m(eq_key("A"), "09:15", [(100, 101, 99, 100), (100, 102, 100, 102)] * 15, volume=0)
    flow = build_flow(
        t=ist("09:45"),
        mode="live",
        session_open=OPEN,
        members=[member("A")],
        contexts={"A": replace(ctx("A"), avg_daily_volume=None)},
        candles_1m={eq_key("A"): bars},
        profile_symbols=("A",),
        session_minutes=375,
    )
    (a,) = flow.stocks
    assert (a.volume, a.vol_pace, a.rel_volume) == (0, None, None)
    assert all(x.up_volume == x.down_volume == 0 for x in flow.profiles["A"])
