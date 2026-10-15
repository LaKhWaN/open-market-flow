from datetime import date, time, timedelta

import pytest

from omf.config.schema import AdrConfig
from omf.history.day_context import build_day_context
from omf.models import Candle
from omf.reference.corporate_actions import CorporateAction
from omf.timeutil import at

SESSION = date(2026, 1, 5)
PREV = date(2026, 1, 2)


def _days(n: int, last: date) -> list[date]:
    out, d = [], last
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= timedelta(days=1)
    return sorted(out)


def _series(key: str, last: date, *, oi: float | None = None) -> list[Candle]:
    return [
        Candle(key, "1d", at(d, time(0, 0)), 100.0 + i, 103.0 + i, 99.0 + i, 101.0 + i, 1000, oi)
        for i, d in enumerate(_days(30, last))
    ]


def test_builds_prev_values_adr_and_future_oi() -> None:
    eq = _series("NSE_EQ|TEST", PREV)
    fut = _series("NSE_FO|TEST-FUT", PREV, oi=250_000.0)
    ctx = build_day_context(
        "TEST", SESSION, equity_daily=eq, future_daily=fut, adr_config=AdrConfig(), expected_prev_date=PREV
    )
    assert (ctx.symbol, ctx.session_date) == ("TEST", SESSION)
    assert ctx.adr == pytest.approx(4.0)
    assert (ctx.prev_close, ctx.prev_high, ctx.prev_low) == (eq[-1].close, eq[-1].high, eq[-1].low)
    assert (ctx.prev_fut_close, ctx.prev_fut_oi) == (fut[-1].close, 250_000.0)
    assert ctx.warnings == ()


def test_missing_previous_session_blanks_prev_values() -> None:
    eq = _series("NSE_EQ|TEST", date(2025, 12, 31))  # broker is missing 2026-01-01 and 2026-01-02
    ctx = build_day_context(
        "TEST", SESSION, equity_daily=eq, future_daily=[], adr_config=AdrConfig(), expected_prev_date=PREV
    )
    assert ctx.adr is not None  # ADR still uses what exists
    assert (ctx.prev_close, ctx.prev_high, ctx.prev_low) == (None, None, None)
    assert (ctx.prev_fut_close, ctx.prev_fut_oi) == (None, None)
    assert ctx.warnings == ("prev_session_missing:2026-01-02", "prev_future_session_missing:2026-01-02")


def test_split_effective_today_adjusts_prev_close() -> None:
    eq = _series("NSE_EQ|TEST", PREV)
    action = CorporateAction("TEST", SESSION, "split", 2.0, "1:2 split effective today")
    ctx = build_day_context(
        "TEST",
        SESSION,
        equity_daily=eq,
        future_daily=[],
        adr_config=AdrConfig(),
        actions=(action,),
        expected_prev_date=None,
    )
    assert ctx.prev_close == pytest.approx(eq[-1].close / 2)
    assert ctx.adr == pytest.approx(2.0)


def test_today_candle_is_never_used_as_previous() -> None:
    eq = _series("NSE_EQ|TEST", SESSION)  # includes a (partial) candle for the session date itself
    ctx = build_day_context(
        "TEST", SESSION, equity_daily=eq, future_daily=[], adr_config=AdrConfig(), expected_prev_date=PREV
    )
    assert ctx.prev_close == eq[-2].close


def test_average_daily_volume_uses_the_last_20_sessions_before_today() -> None:
    eq = [
        Candle("NSE_EQ|TEST", "1d", at(d, time(0, 0)), 100, 101, 99, 100, 1000 if i < 10 else 3000, None)
        for i, d in enumerate(_days(30, SESSION))  # includes a candle for today, which must be ignored
    ]
    ctx = build_day_context(
        "TEST", SESSION, equity_daily=eq, future_daily=[], adr_config=AdrConfig(), expected_prev_date=PREV
    )
    # the 20 sessions before SESSION are eq[9:29]: one at 1000, nineteen at 3000
    assert ctx.avg_daily_volume == pytest.approx((1000 + 19 * 3000) / 20)
    empty = build_day_context(
        "TEST", SESSION, equity_daily=[], future_daily=[], adr_config=AdrConfig(), expected_prev_date=PREV
    )
    assert empty.avg_daily_volume is None
