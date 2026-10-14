"""Tick/Candle <-> Arrow tables. Timestamps go through integer epoch microseconds so round trips are
exact and always come back as IST-aware datetimes."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import pyarrow as pa

from omf.models import Candle, Tick
from omf.timeutil import IST, ensure_ist

IST_TIMESTAMP = pa.timestamp("us", tz="Asia/Kolkata")
TICK_SCHEMA = pa.schema(
    [
        ("instrument_key", pa.string()),
        ("exchange_ts", IST_TIMESTAMP),
        ("received_ts", IST_TIMESTAMP),
        ("ltp", pa.float64()),
        ("ltq", pa.int64()),
        ("volume_today", pa.int64()),
        ("oi", pa.float64()),
        ("prev_close", pa.float64()),
    ]
)
CANDLE_SCHEMA = pa.schema(
    [
        ("instrument_key", pa.string()),
        ("interval", pa.string()),
        ("ts", IST_TIMESTAMP),
        ("open", pa.float64()),
        ("high", pa.float64()),
        ("low", pa.float64()),
        ("close", pa.float64()),
        ("volume", pa.int64()),
        ("oi", pa.float64()),
    ]
)
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_MICRO = timedelta(microseconds=1)


def _ts_array(values: Sequence[datetime]) -> Any:
    micros = [(ensure_ist(v) - _EPOCH) // _MICRO for v in values]
    return pa.array(micros, type=pa.int64()).cast(IST_TIMESTAMP)


def _ts_values(column: Any) -> list[datetime]:
    return [
        (_EPOCH + timedelta(microseconds=us)).astimezone(IST) for us in column.cast(pa.int64()).to_pylist()
    ]


def ticks_to_table(ticks: Sequence[Tick]) -> Any:
    return pa.Table.from_arrays(
        [
            pa.array([t.instrument_key for t in ticks], pa.string()),
            _ts_array([t.exchange_ts for t in ticks]),
            _ts_array([t.received_ts for t in ticks]),
            pa.array([t.ltp for t in ticks], pa.float64()),
            pa.array([t.ltq for t in ticks], pa.int64()),
            pa.array([t.volume_today for t in ticks], pa.int64()),
            pa.array([t.oi for t in ticks], pa.float64()),
            pa.array([t.prev_close for t in ticks], pa.float64()),
        ],
        schema=TICK_SCHEMA,
    )


def table_to_ticks(table: Any) -> list[Tick]:
    table = table.select(TICK_SCHEMA.names)
    keys = table.column("instrument_key").to_pylist()
    exchange = _ts_values(table.column("exchange_ts"))
    received = _ts_values(table.column("received_ts"))
    ltp = table.column("ltp").to_pylist()
    ltq = table.column("ltq").to_pylist()
    vtt = table.column("volume_today").to_pylist()
    oi = table.column("oi").to_pylist()
    prev = table.column("prev_close").to_pylist()
    return [
        Tick(keys[i], exchange[i], received[i], float(ltp[i]), ltq[i], vtt[i], oi[i], prev[i])
        for i in range(table.num_rows)
    ]


def candles_to_table(candles: Sequence[Candle]) -> Any:
    return pa.Table.from_arrays(
        [
            pa.array([c.instrument_key for c in candles], pa.string()),
            pa.array([c.interval for c in candles], pa.string()),
            _ts_array([c.ts for c in candles]),
            pa.array([c.open for c in candles], pa.float64()),
            pa.array([c.high for c in candles], pa.float64()),
            pa.array([c.low for c in candles], pa.float64()),
            pa.array([c.close for c in candles], pa.float64()),
            pa.array([c.volume for c in candles], pa.int64()),
            pa.array([c.oi for c in candles], pa.float64()),
        ],
        schema=CANDLE_SCHEMA,
    )


def table_to_candles(table: Any) -> list[Candle]:
    table = table.select(CANDLE_SCHEMA.names)
    cols = {name: table.column(name).to_pylist() for name in CANDLE_SCHEMA.names if name != "ts"}
    stamps = _ts_values(table.column("ts"))
    return [
        Candle(
            cols["instrument_key"][i],
            cols["interval"][i],
            stamps[i],
            float(cols["open"][i]),
            float(cols["high"][i]),
            float(cols["low"][i]),
            float(cols["close"][i]),
            int(cols["volume"][i]),
            cols["oi"][i],
        )
        for i in range(table.num_rows)
    ]
