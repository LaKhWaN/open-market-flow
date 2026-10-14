import pytest

from omf.engine.oi import classify_oi
from tests.fixtures.engine import make_1m

KEY = "NSE_FO|TEST-FUT"


def _fut(close: float, oi: float | None) -> list:  # type: ignore[type-arg]
    return make_1m(KEY, "09:15", [(100.0, 101.5, 98.5, 100.0), (100.0, 101.5, 98.5, close)], oi=[1000.0, oi])


@pytest.mark.parametrize(
    ("close", "oi", "label"),
    [
        (101.0, 1050.0, "long_buildup"),
        (99.0, 1050.0, "short_buildup"),
        (101.0, 950.0, "short_covering"),
        (99.0, 950.0, "long_unwinding"),
    ],
)
def test_oi_table(close: float, oi: float, label: str) -> None:
    info = classify_oi(
        "TEST FUT", _fut(close, oi), prev_fut_close=100.0, prev_fut_oi=1000.0, min_abs_change_pct=2.0
    )
    assert info is not None
    assert info.label == label
    assert abs(info.oi_change_pct) == 5.0
    assert abs(info.fut_price_change_pct) == 1.0
    assert info.future_symbol == "TEST FUT"


def test_below_threshold_is_no_clear_signal() -> None:
    info = classify_oi("TEST FUT", _fut(101.0, 1010.0), 100.0, 1000.0, 2.0)
    assert info is not None and (info.label, info.oi_change_pct) == ("no_clear_signal", 1.0)


def test_unchanged_price_is_no_clear_signal() -> None:
    info = classify_oi("TEST FUT", _fut(100.0, 1100.0), 100.0, 1000.0, 2.0)
    assert info is not None and info.label == "no_clear_signal"


def test_uses_last_non_null_oi() -> None:
    info = classify_oi("TEST FUT", _fut(101.0, None), 100.0, 950.0, 2.0)
    assert info is not None and info.oi_change_pct == 5.26  # last OI 1000 vs 950


def test_missing_future_data_returns_none() -> None:
    assert classify_oi("TEST FUT", [], 100.0, 1000.0, 2.0) is None
    assert classify_oi("TEST FUT", _fut(101.0, 1050.0), 100.0, None, 2.0) is None
    assert classify_oi("TEST FUT", _fut(101.0, 1050.0), None, 1000.0, 2.0) is None
    assert classify_oi("TEST FUT", _fut(101.0, 1050.0), 100.0, 0.0, 2.0) is None
    no_oi = make_1m(KEY, "09:15", [(100.0, 101.0, 99.0, 101.0)], oi=None)
    assert classify_oi("TEST FUT", no_oi, 100.0, 1000.0, 2.0) is None
