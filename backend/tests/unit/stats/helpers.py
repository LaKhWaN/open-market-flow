"""Synthetic recording helpers for zone-statistics tests. All data is invented."""

import json
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Literal

import pyarrow as pa
import pyarrow.parquet as pq

from omf.models import Candle
from omf.stats.types import RecordedMember
from tests.fixtures.synthetic import OHLC, SESSION_DATE, make_1m_series, ts


def expand_5m_to_1m(
    key: str, bars5: Sequence[OHLC], *, start: str = "09:15", d: date = SESSION_DATE
) -> list[Candle]:
    """Five 1-min candles per 5-min bar: the first carries the bar's full range, the other four sit flat at its
    close. aggregate_5m() therefore rebuilds exactly the given 5-min bars."""
    bars1: list[OHLC] = []
    for open_, high, low, close in bars5:
        bars1.append((open_, high, low, close))
        bars1.extend([(close, close, close, close)] * 4)
    return make_1m_series(bars1, start=start, key=key, d=d)


def snap(
    hhmm: str, *, bullish: Sequence[str] = (), bearish: Sequence[str] = (), d: date = SESSION_DATE
) -> dict[str, object]:
    """The subset of a MarketSnapshot JSON line that stats reads."""
    return {
        "as_of": ts(hhmm, d).isoformat(),
        "bullish": [{"symbol": s} for s in bullish],
        "bearish": [{"symbol": s} for s in bearish],
    }


def write_recording(
    root: Path,
    d: date,
    members: Sequence[RecordedMember],
    candles: Sequence[Candle],
    snapshots: Sequence[dict[str, object]] | None = None,
    *,
    meta_style: Literal["nested", "flat"] = "nested",
) -> Path:
    """Write a synthetic recording day in the contracts §6.4 layout."""
    day_dir = root / d.isoformat()
    day_dir.mkdir(parents=True)
    if meta_style == "nested":
        universe = [
            {"symbol": m.symbol, "sector": m.sector, "equity": {"instrument_key": m.equity_key}}
            for m in members
        ]
    else:
        universe = [{"symbol": m.symbol, "sector": m.sector, "equity_key": m.equity_key} for m in members]
    (day_dir / "meta.json").write_text(
        json.dumps({"session_date": d.isoformat(), "universe": universe}), encoding="utf-8"
    )
    table = pa.table(
        {
            "instrument_key": pa.array([c.instrument_key for c in candles], type=pa.string()),
            "interval": pa.array([c.interval for c in candles], type=pa.string()),
            "ts": pa.array([c.ts for c in candles], type=pa.timestamp("us", tz="Asia/Kolkata")),
            "open": pa.array([c.open for c in candles], type=pa.float64()),
            "high": pa.array([c.high for c in candles], type=pa.float64()),
            "low": pa.array([c.low for c in candles], type=pa.float64()),
            "close": pa.array([c.close for c in candles], type=pa.float64()),
            "volume": pa.array([c.volume for c in candles], type=pa.int64()),
            "oi": pa.array([c.oi for c in candles], type=pa.float64()),
        }
    )
    pq.write_table(table, day_dir / "candles_1m.parquet")
    if snapshots is not None:
        lines = "".join(json.dumps(s) + "\n" for s in snapshots)
        (day_dir / "snapshots.jsonl").write_text(lines, encoding="utf-8")
    return day_dir
