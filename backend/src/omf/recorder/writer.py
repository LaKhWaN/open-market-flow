"""Write a session to var/recordings/YYYY-MM-DD/ (contracts §6.4). Crash-safe: temp file + rename."""

from __future__ import annotations

import os
from collections.abc import Iterable
from datetime import datetime, timedelta
from pathlib import Path
from types import TracebackType
from typing import Any

import pyarrow.parquet as pq

from omf.models import Candle, Tick
from omf.recorder.arrow import candles_to_table, table_to_candles, ticks_to_table
from omf.recorder.layout import TMP_SUFFIX, RecordingPaths, next_part_path
from omf.recorder.meta import RecordingMeta, write_meta


def _atomic_parquet(table: Any, path: Path) -> None:
    tmp = path.with_name(path.name + TMP_SUFFIX)
    pq.write_table(table, tmp, compression="zstd")
    os.replace(tmp, path)


class RecordingWriter:
    def __init__(
        self, recordings_dir: Path, meta: RecordingMeta, *, flush_interval_seconds: float = 60.0
    ) -> None:
        self.paths = RecordingPaths.for_date(recordings_dir, meta.session_date)
        self.paths.ticks_dir.mkdir(parents=True, exist_ok=True)
        for stale in self.paths.day_dir.rglob(f"*{TMP_SUFFIX}"):
            stale.unlink(missing_ok=True)
        self._meta = meta
        self._interval = timedelta(seconds=flush_interval_seconds)
        self._ticks: list[Tick] = []
        self._candles: dict[tuple[str, datetime], Candle] = {}
        if self.paths.candles_1m.exists():
            for candle in table_to_candles(pq.read_table(self.paths.candles_1m)):
                self._candles[(candle.instrument_key, candle.ts)] = candle
        self._candles_dirty = False
        self._last_flush: datetime | None = None
        write_meta(self.paths.meta, meta)

    def __enter__(self) -> RecordingWriter:
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        self.close()

    @property
    def meta(self) -> RecordingMeta:
        return self._meta

    def write_ticks(self, ticks: Iterable[Tick]) -> None:
        if self._meta.record_ticks:
            self._ticks.extend(ticks)

    def write_candles(self, candles: Iterable[Candle]) -> None:
        for candle in candles:
            if candle.interval != "1m":
                raise ValueError(f"only 1m candles are recorded, got {candle.interval}")
            self._candles[(candle.instrument_key, candle.ts)] = candle
            self._candles_dirty = True

    def update_meta(self, **changes: Any) -> RecordingMeta:
        self._meta = self._meta.model_copy(update=changes)
        write_meta(self.paths.meta, self._meta)
        return self._meta

    def maybe_flush(self, now: datetime) -> bool:
        if self._last_flush is None:
            self._last_flush = now
            return False
        if now - self._last_flush < self._interval:
            return False
        self.flush()
        self._last_flush = now
        return True

    def flush(self) -> None:
        if self._ticks:
            path = next_part_path(self.paths.ticks_dir, self._ticks[0].received_ts)
            _atomic_parquet(ticks_to_table(self._ticks), path)
            self._ticks = []
        if self._candles_dirty:
            ordered = sorted(self._candles.values(), key=lambda c: (c.ts, c.instrument_key))
            _atomic_parquet(candles_to_table(ordered), self.paths.candles_1m)
            self._candles_dirty = False

    def append_snapshot(self, snapshot_json: str) -> None:
        if "\n" in snapshot_json:
            raise ValueError("snapshot JSON must be a single line (no newline)")
        with self.paths.snapshots.open("a", encoding="utf-8") as handle:
            handle.write(snapshot_json + "\n")
            handle.flush()
            os.fsync(handle.fileno())

    def close(self) -> None:
        self.flush()
