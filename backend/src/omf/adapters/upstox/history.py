"""Upstox V3 historical / intraday candle endpoints: path builders and response parsing."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime, time
from typing import Any, Literal
from urllib.parse import quote

from omf.adapters.base import AdapterError
from omf.models import Candle
from omf.timeutil import at, ensure_ist, floor_minute


def _key(instrument_key: str) -> str:
    return quote(instrument_key, safe="")


def daily_candles_path(instrument_key: str, start: date, end: date) -> str:
    return f"/v3/historical-candle/{_key(instrument_key)}/days/1/{end.isoformat()}/{start.isoformat()}"


def intraday_candles_path(instrument_key: str) -> str:
    return f"/v3/historical-candle/intraday/{_key(instrument_key)}/minutes/1"


def minute_candles_path(instrument_key: str, day: date) -> str:
    """1-minute candles for one past (or the current) trading day."""
    return f"/v3/historical-candle/{_key(instrument_key)}/minutes/1/{day.isoformat()}/{day.isoformat()}"


def _parse_ts(raw: Any) -> datetime:
    return ensure_ist(datetime.fromisoformat(str(raw)))


def parse_candles(
    payload: Mapping[str, Any], instrument_key: str, interval: Literal["1m", "1d"]
) -> list[Candle]:
    data = payload.get("data")
    rows = data.get("candles") if isinstance(data, Mapping) else None
    if not isinstance(rows, list):
        raise AdapterError(f"candles for {instrument_key}: response has no data.candles list")
    is_equity = instrument_key.startswith("NSE_EQ|")
    by_ts: dict[datetime, Candle] = {}
    for index, row in enumerate(rows):
        try:
            if not isinstance(row, list) or len(row) < 6:
                raise ValueError("row too short")
            stamp = _parse_ts(row[0])
            ts = at(stamp.date(), time(0, 0)) if interval == "1d" else floor_minute(stamp)
            raw_oi = row[6] if len(row) > 6 else None
            candle = Candle(
                instrument_key=instrument_key,
                interval=interval,
                ts=ts,
                open=float(row[1]),
                high=float(row[2]),
                low=float(row[3]),
                close=float(row[4]),
                volume=int(row[5]),
                oi=None if is_equity or raw_oi is None else float(raw_oi),
            )
        except (TypeError, ValueError) as exc:
            raise AdapterError(f"candles for {instrument_key}: bad row {index} ({exc})") from None
        by_ts.setdefault(ts, candle)
    return [by_ts[ts] for ts in sorted(by_ts)]
