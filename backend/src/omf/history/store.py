"""DuckDB cache of daily candles (equities and futures), filled incrementally from the broker."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, time
from pathlib import Path
from types import TracebackType

import duckdb

from omf.adapters.base import AdapterError, MarketDataAdapter
from omf.models import Candle
from omf.timeutil import at

_SCHEMA = """
CREATE TABLE IF NOT EXISTS daily_candles (
    instrument_key VARCHAR NOT NULL,
    day DATE NOT NULL,
    open DOUBLE NOT NULL,
    high DOUBLE NOT NULL,
    low DOUBLE NOT NULL,
    close DOUBLE NOT NULL,
    volume BIGINT NOT NULL,
    oi DOUBLE,
    PRIMARY KEY (instrument_key, day)
)
"""


class HistoryStore:
    def __init__(self, db_path: Path) -> None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._con = duckdb.connect(str(db_path))
        self._con.execute(_SCHEMA)

    def __enter__(self) -> HistoryStore:
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        self.close()

    def close(self) -> None:
        self._con.close()

    def upsert_daily(self, candles: Sequence[Candle]) -> int:
        rows = []
        for c in candles:
            if c.interval != "1d":
                raise ValueError(f"HistoryStore holds 1d candles only, got {c.interval}")
            rows.append((c.instrument_key, c.ts.date(), c.open, c.high, c.low, c.close, c.volume, c.oi))
        if rows:
            self._con.executemany(
                "INSERT OR REPLACE INTO daily_candles VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows
            )
        return len(rows)

    def get_daily(self, instrument_key: str, start: date, end: date) -> list[Candle]:
        rows = self._con.execute(
            "SELECT day, open, high, low, close, volume, oi FROM daily_candles "
            "WHERE instrument_key = ? AND day BETWEEN ? AND ? ORDER BY day",
            [instrument_key, start, end],
        ).fetchall()
        return [
            Candle(
                instrument_key,
                "1d",
                at(day, time(0, 0)),
                float(o),
                float(h),
                float(lo),
                float(c),
                int(v),
                None if oi is None else float(oi),
            )
            for day, o, h, lo, c, v, oi in rows
        ]

    def latest_date(self, instrument_key: str) -> date | None:
        row = self._con.execute(
            "SELECT max(day) FROM daily_candles WHERE instrument_key = ?", [instrument_key]
        ).fetchone()
        value = row[0] if row else None
        return value if isinstance(value, date) else None

    def delete(self, instrument_key: str) -> None:
        self._con.execute("DELETE FROM daily_candles WHERE instrument_key = ?", [instrument_key])


@dataclass(frozen=True, slots=True)
class SyncReport:
    requested: int
    fetched_candles: int
    failed: dict[str, str] = field(default_factory=dict)


async def sync_daily_history(
    store: HistoryStore,
    adapter: MarketDataAdapter,
    instrument_keys: Sequence[str],
    start: date,
    end: date,
    *,
    concurrency: int = 5,
    refresh: bool = False,
) -> SyncReport:
    keys = list(dict.fromkeys(instrument_keys))
    semaphore = asyncio.Semaphore(concurrency)

    async def fetch(key: str) -> tuple[str, list[Candle] | str]:
        if refresh:
            store.delete(key)
            begin = start
        else:
            latest = store.latest_date(key)
            begin = start if latest is None or latest < start else latest
        if begin > end:
            return key, []
        async with semaphore:
            try:
                return key, await adapter.get_daily_history(key, begin, end)
            except AdapterError as exc:
                return key, str(exc)

    fetched = 0
    failed: dict[str, str] = {}
    for key, outcome in await asyncio.gather(*(fetch(k) for k in keys)):
        if isinstance(outcome, str):
            failed[key] = outcome
        else:
            fetched += store.upsert_daily(outcome)
    return SyncReport(requested=len(keys), fetched_candles=fetched, failed=failed)
