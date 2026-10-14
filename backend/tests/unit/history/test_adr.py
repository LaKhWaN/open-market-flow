from datetime import date, time, timedelta

import pytest

from omf.config.schema import AdrConfig
from omf.history.adr import adjust_for_corporate_actions, compute_adr
from omf.models import Candle
from omf.reference.corporate_actions import CorporateAction
from omf.timeutil import at

SESSION = date(2026, 1, 5)
KEY = "NSE_EQ|TEST"
EX = date(2025, 12, 15)


def _weekdays(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _candle(d: date, o: float, h: float, lo: float, c: float, volume: int = 1000) -> Candle:
    return Candle(KEY, "1d", at(d, time(0, 0)), o, h, lo, c, volume, None)


def _flat_days(days: list[date], price: float, rng: float) -> list[Candle]:
    return [_candle(d, price, price + rng / 2, price - rng / 2, price) for d in days]


WINDOW_DAYS = _weekdays(SESSION - timedelta(days=50), SESSION - timedelta(days=1))


def test_high_low_mean_over_completed_sessions_in_window() -> None:
    before_window = _flat_days(_weekdays(date(2025, 10, 1), SESSION - timedelta(days=51)), 100, 50)
    today = _flat_days([SESSION], 100, 50)
    result = compute_adr(before_window + _flat_days(WINDOW_DAYS, 100, 4) + today, SESSION, AdrConfig())
    assert result.adr == pytest.approx(4.0)
    assert result.sessions_used == len(WINDOW_DAYS)
    assert result.warnings == ()


def test_close_open_method() -> None:
    candles = [_candle(d, 100, 103, 97, 101) for d in WINDOW_DAYS]
    assert compute_adr(candles, SESSION, AdrConfig(method="close_open")).adr == pytest.approx(1.0)


def _split_series() -> list[Candle]:
    before = _flat_days([d for d in WINDOW_DAYS if d < EX], 1000, 20)  # pre-split price level, range 20
    after = _flat_days([d for d in WINDOW_DAYS if d >= EX], 200, 4)  # 1:5 split
    return before + after


def test_listed_split_is_adjusted_without_truncation() -> None:
    action = CorporateAction("TEST", EX, "split", 5.0, "1:5 split")
    result = compute_adr(_split_series(), SESSION, AdrConfig(), (action,))
    assert result.adr == pytest.approx(4.0)
    assert result.sessions_used == len(WINDOW_DAYS)
    assert result.warnings == ()


def test_unlisted_split_gap_truncates_window() -> None:
    result = compute_adr(_split_series(), SESSION, AdrConfig())
    assert result.adr == pytest.approx(4.0)  # NOT inflated by the 1000 -> 200 jump
    assert result.sessions_used == len([d for d in WINDOW_DAYS if d >= EX])
    assert result.warnings == (f"corporate_action_gap_truncated:{EX.isoformat()}",)


def test_insufficient_history_after_truncation() -> None:
    late_ex = date(2025, 12, 29)
    candles = _flat_days([d for d in WINDOW_DAYS if d < late_ex], 1000, 20) + _flat_days(
        [d for d in WINDOW_DAYS if d >= late_ex], 200, 4
    )
    result = compute_adr(candles, SESSION, AdrConfig())
    assert result.adr is None
    assert result.sessions_used == 5
    assert result.warnings == (
        f"corporate_action_gap_truncated:{late_ex.isoformat()}",
        "insufficient_history:5",
    )


def test_zero_range_is_excluded() -> None:
    result = compute_adr(_flat_days(WINDOW_DAYS, 100, 0), SESSION, AdrConfig())
    assert result.adr is None and result.warnings == ("zero_range",)


def test_adjustment_rules() -> None:
    split = CorporateAction("TEST", EX, "split", 5.0, "")
    bonus = CorporateAction("TEST", date(2025, 12, 22), "bonus", 2.0, "")
    future = CorporateAction("TEST", date(2026, 2, 1), "split", 10.0, "")  # after session date: ignored
    candles = [
        _candle(date(2025, 12, 1), 1000, 1010, 990, 1000, 100),
        _candle(date(2025, 12, 16), 200, 202, 198, 200, 500),
    ]
    first, second = adjust_for_corporate_actions(candles, (split, bonus, future), SESSION)
    assert (first.open, first.high, first.low, first.close, first.volume) == (100.0, 101.0, 99.0, 100.0, 1000)
    assert (second.open, second.close, second.volume) == (100.0, 100.0, 1000)
