from datetime import date, time

import pytest

from omf.adapters.base import AdapterError
from omf.adapters.upstox.history import daily_candles_path, intraday_candles_path, parse_candles
from omf.timeutil import at

D = date(2026, 1, 5)


def test_paths_encode_key() -> None:
    assert daily_candles_path("NSE_EQ|TEST0001", date(2025, 11, 1), date(2026, 1, 2)) == (
        "/v3/historical-candle/NSE_EQ%7CTEST0001/days/1/2026-01-02/2025-11-01"
    )
    assert (
        intraday_candles_path("NSE_FO|900001") == "/v3/historical-candle/intraday/NSE_FO%7C900001/minutes/1"
    )


def test_intraday_sorted_and_equity_oi_none() -> None:
    payload = {
        "status": "success",
        "data": {
            "candles": [
                ["2026-01-05T09:16:00+05:30", 101.0, 102.0, 100.5, 101.5, 900, 0],
                ["2026-01-05T09:15:00+05:30", 100.0, 101.2, 99.8, 101.0, 1200, 0],
            ]
        },
    }
    candles = parse_candles(payload, "NSE_EQ|TEST0001", "1m")
    assert [c.ts for c in candles] == [at(D, time(9, 15)), at(D, time(9, 16))]
    first = candles[0]
    assert (first.open, first.high, first.low, first.close, first.volume, first.oi) == (
        100.0,
        101.2,
        99.8,
        101.0,
        1200,
        None,
    )
    assert first.interval == "1m" and first.instrument_key == "NSE_EQ|TEST0001"


def test_future_oi_kept_and_daily_ts_is_midnight() -> None:
    payload = {"data": {"candles": [["2026-01-02T00:00:00+05:30", 10.0, 11.0, 9.0, 10.5, 50, 123456.0]]}}
    (candle,) = parse_candles(payload, "NSE_FO|900001", "1d")
    assert candle.ts == at(date(2026, 1, 2), time(0, 0))
    assert candle.oi == 123456.0 and candle.interval == "1d"


def test_duplicate_timestamps_keep_first() -> None:
    row = ["2026-01-05T09:15:00+05:30", 1.0, 1.0, 1.0, 1.0, 1, 0]
    dup = ["2026-01-05T09:15:00+05:30", 2.0, 2.0, 2.0, 2.0, 2, 0]
    candles = parse_candles({"data": {"candles": [row, dup]}}, "NSE_EQ|TEST0001", "1m")
    assert len(candles) == 1 and candles[0].open == 1.0


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"data": {}},
        {"data": {"candles": [["2026-01-05T09:15:00", 1, 1, 1, 1, 1]]}},  # naive timestamp
        {"data": {"candles": [["2026-01-05T09:15:00+05:30", 1, 1]]}},  # too short
    ],
)
def test_malformed_payloads_raise(payload: dict[str, object]) -> None:
    with pytest.raises(AdapterError):
        parse_candles(payload, "NSE_EQ|TEST0001", "1m")


def test_minute_path_is_one_day() -> None:
    from omf.adapters.upstox.history import minute_candles_path

    assert minute_candles_path("NSE_EQ|TEST0001", D) == (
        "/v3/historical-candle/NSE_EQ%7CTEST0001/minutes/1/2026-01-05/2026-01-05"
    )
