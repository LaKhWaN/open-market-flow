import random
from datetime import datetime, timedelta

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from omf.candles.builder import CandleBuilder
from omf.market_calendar.calendar import SessionWindow
from omf.models import Candle, Tick
from tests.fixtures.synthetic import FUT_KEY, KEY, SESSION_DATE, make_1m_series, make_tick, ts

SESSION = SessionWindow(SESSION_DATE, ts("09:15"), ts("15:30"), ts("09:00"))
GRACE = 2.0


def t(hhmm: str, seconds: float = 0.0) -> datetime:
    return ts(hhmm) + timedelta(seconds=seconds)


def tick(
    hhmm: str,
    sec: float,
    ltp: float,
    *,
    vtt: int | None = None,
    ltq: int | None = None,
    oi: float | None = None,
    key: str = KEY,
    delay_ms: int = 100,
) -> Tick:
    return make_tick(t(hhmm, sec), ltp, key=key, volume_today=vtt, ltq=ltq, oi=oi, delay_ms=delay_ms)


def feed(builder: CandleBuilder, ticks: list[Tick]) -> tuple[list[Candle], list[Tick]]:
    """The runner driver rule: advance to each tick's receive time, then add the tick."""
    candles: list[Candle] = []
    returned: list[Tick] = []
    for item in ticks:
        candles += builder.advance(item.received_ts)
        returned.append(builder.on_tick(item))
    return candles, returned


def test_ohlc_and_session_open_bucket_volume() -> None:
    b = CandleBuilder(SESSION, GRACE)
    feed(
        b,
        [
            tick("09:15", 5, 100, vtt=100),
            tick("09:15", 20, 102, vtt=200),
            tick("09:15", 35, 99, vtt=300),
            tick("09:15", 50, 101, vtt=400),
        ],
    )
    assert b.advance(t("09:16", 1.9)) == []  # finished only at end + grace
    (c,) = b.advance(t("09:16", 2.0))
    assert (c.instrument_key, c.interval, c.ts) == (KEY, "1m", ts("09:15"))
    assert (c.open, c.high, c.low, c.close, c.volume, c.oi) == (100, 102, 99, 101, 400, None)


def test_volume_is_vtt_delta() -> None:
    b = CandleBuilder(SESSION, GRACE)
    candles, _ = feed(
        b, [tick("09:15", 5, 100, vtt=400), tick("09:16", 10, 101, vtt=450), tick("09:16", 40, 102, vtt=520)]
    )
    candles += b.advance(t("09:17", 2))
    assert [c.volume for c in candles] == [400, 120]


def test_ltq_fallback_when_no_vtt() -> None:
    b = CandleBuilder(SESSION, GRACE)
    feed(b, [tick("09:15", 5, 100, ltq=10), tick("09:15", 6, 100, ltq=15)])
    (c,) = b.advance(t("09:16", 2))
    assert c.volume == 25


def test_first_bucket_mid_session_without_seed_uses_ltq() -> None:
    b = CandleBuilder(SESSION, GRACE)
    candles, _ = feed(b, [tick("10:00", 5, 100, vtt=50_000, ltq=7), tick("10:01", 5, 100, vtt=50_100, ltq=3)])
    candles += b.advance(t("10:02", 2))
    assert [c.volume for c in candles] == [7, 100]


def test_open_close_oi_by_exchange_time_with_out_of_order_arrival() -> None:
    b = CandleBuilder(SESSION, GRACE)
    late_arrival = make_tick(t("09:15", 20), 98.0, key=FUT_KEY, oi=5.0, delay_ms=31_000)  # received 09:15:51
    feed(b, [tick("09:15", 50, 103.0, oi=10.0, key=FUT_KEY), late_arrival])
    (c,) = b.advance(t("09:16", 2))
    assert (c.open, c.close, c.high, c.low, c.oi) == (98.0, 103.0, 103.0, 98.0, 10.0)


def test_pre_open_and_after_close_ignored() -> None:
    b = CandleBuilder(SESSION, GRACE)
    feed(b, [tick("09:10", 0, 100), tick("15:30", 0, 100), tick("15:29", 59, 100, vtt=5)])
    assert b.ignored_ticks == 2
    (c,) = b.advance(t("16:00"))
    assert c.ts == ts("15:29")


def test_grace_boundary() -> None:
    b = CandleBuilder(SESSION, GRACE)
    inside = make_tick(t("09:15", 59.5), 101.0, delay_ms=2499)  # received 09:16:01.999
    at_edge = make_tick(t("09:15", 59.6), 150.0, delay_ms=2400)  # received 09:16:02.000 -> late
    candles, _ = feed(b, [tick("09:15", 1, 100.0), inside, at_edge])  # advance(09:16:02) emits 09:15 first
    candles += b.advance(t("09:16", 3))
    assert b.late_ticks == 1
    (c,) = candles
    assert (c.close, c.high) == (101.0, 101.0)


def test_returned_ticks_replay_identically() -> None:
    live = CandleBuilder(SESSION, GRACE)
    recorded: list[Tick] = []
    live_candles: list[Candle] = []
    recorded.append(live.on_tick(tick("09:15", 30, 100.0, vtt=10)))
    live_candles += live.advance(t("09:16", 2.5))  # timer fires; 09:15 bucket is emitted
    # Received at 09:16:01 (inside grace) but only processed after the timer, e.g. queue delay.
    stale = make_tick(t("09:15", 59.9), 105.0, volume_today=20, delay_ms=1100)
    returned = live.on_tick(stale)
    assert returned.received_ts == t("09:16", 2.5)
    assert live.late_ticks == 1
    recorded.append(returned)
    recorded.append(live.on_tick(tick("09:16", 10, 101.0, vtt=30)))
    live_candles += live.advance(t("09:17", 2))

    replay = CandleBuilder(SESSION, GRACE)
    replay_candles, _ = feed(replay, recorded)
    replay_candles += replay.advance(t("09:17", 2))
    assert replay_candles == live_candles
    assert replay.late_ticks == 1
    assert live_candles[0].high == 100.0  # the stale tick is excluded in both
    assert live_candles[1].volume == 20  # vtt 30 - baseline 10 (cumulative volume is never lost)


def test_advance_emits_once_sorted_by_ts_then_key() -> None:
    b = CandleBuilder(SESSION, GRACE)
    feed(
        b,
        [tick("09:16", 1, 50, key=FUT_KEY, oi=1.0), tick("09:15", 1, 100), tick("09:15", 2, 51, key=FUT_KEY)],
    )
    out = b.advance(t("09:17", 2))
    assert [(c.ts, c.instrument_key) for c in out] == [
        (ts("09:15"), KEY),
        (ts("09:15"), FUT_KEY),
        (ts("09:16"), FUT_KEY),  # "NSE_EQ|…" < "NSE_FO|…"
    ]
    assert b.advance(t("09:30")) == []


def test_seed_sets_baseline_and_marks_seeded_minutes_late() -> None:
    b = CandleBuilder(SESSION, GRACE)
    b.seed(make_1m_series([(100, 101, 99, 100.5)] * 3, start="09:15", volume=1000), until=ts("09:18"))
    assert b.seeded_until == ts("09:18")
    feed(b, [tick("09:17", 30, 100.0, vtt=3050), tick("09:18", 5, 101.0, vtt=3100)])
    assert b.late_ticks == 1
    (c,) = b.advance(t("09:19", 2))
    assert (c.ts, c.volume) == (ts("09:18"), 100)


def test_seed_after_tick_raises() -> None:
    b = CandleBuilder(SESSION, GRACE)
    b.on_tick(tick("09:15", 1, 100))
    with pytest.raises(RuntimeError, match="before any tick"):
        b.seed([])


def test_naive_times_rejected() -> None:
    b = CandleBuilder(SESSION, GRACE)
    with pytest.raises(ValueError, match="naive"):
        b.advance(datetime(2026, 1, 5, 9, 16))  # noqa: DTZ001


@settings(max_examples=60, deadline=None)
@given(
    minutes=st.lists(
        st.lists(
            st.tuples(st.integers(1, 58), st.integers(0, 200)),
            min_size=1,
            max_size=6,
            unique_by=lambda x: x[0],
        ),
        min_size=1,
        max_size=5,
    ),
    seed=st.integers(0, 10_000),
)
def test_shuffle_within_minute_gives_identical_candles(
    minutes: list[list[tuple[int, int]]], seed: int
) -> None:
    start = ts("09:20")
    groups: list[list[Tick]] = []
    vtt = 0
    for m, entries in enumerate(minutes):
        group: list[Tick] = []
        for sec, step in sorted(entries):
            vtt += 10
            group.append(
                make_tick(
                    start + timedelta(minutes=m, seconds=sec),
                    100 + step / 10,
                    volume_today=vtt,
                    ltq=10,
                    delay_ms=200,
                )
            )
        groups.append(group)
    rng = random.Random(seed)
    shuffled = [rng.sample(group, len(group)) for group in groups]

    def build(order: list[list[Tick]]) -> list[Candle]:
        b = CandleBuilder(SESSION, GRACE)
        out, _ = feed(b, [item for group in order for item in group])
        return out + b.advance(start + timedelta(minutes=len(order) + 1))

    assert build(shuffled) == build(groups)
