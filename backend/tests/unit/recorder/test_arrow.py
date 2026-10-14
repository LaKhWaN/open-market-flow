from datetime import timedelta

import pyarrow as pa

from omf.recorder.arrow import (
    CANDLE_SCHEMA,
    TICK_SCHEMA,
    candles_to_table,
    table_to_candles,
    table_to_ticks,
    ticks_to_table,
)
from omf.timeutil import IST
from tests.fixtures.synthetic import FUT_KEY, make_1m_series, make_tick, ts


def test_ticks_round_trip_exactly_with_nulls_and_microseconds() -> None:
    ticks = [
        make_tick(
            ts("09:15") + timedelta(seconds=5, microseconds=123_456),
            100.05,
            volume_today=10,
            ltq=10,
            prev_close=99.0,
        ),
        make_tick(ts("09:15") + timedelta(seconds=6), 101.0, key=FUT_KEY, oi=12_345.0),
    ]
    table = ticks_to_table(ticks)
    assert table.schema == TICK_SCHEMA
    assert table.schema.field("exchange_ts").type == pa.timestamp("us", tz="Asia/Kolkata")
    back = table_to_ticks(table)
    assert back == ticks
    assert all(t.exchange_ts.tzinfo == IST for t in back)


def test_candles_round_trip() -> None:
    candles = make_1m_series([(100, 101, 99, 100.5), (100.5, 102, 100, 101)], start="09:15", oi=[None, 5.0])
    table = candles_to_table(candles)
    assert table.schema == CANDLE_SCHEMA
    assert table_to_candles(table) == candles


def test_empty_round_trip() -> None:
    assert table_to_ticks(ticks_to_table([])) == []
    assert table_to_candles(candles_to_table([])) == []
