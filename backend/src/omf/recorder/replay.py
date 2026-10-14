"""Read a recorded session back (contracts §6.4). Replay feeds these ticks through the same
CandleBuilder loop as live, so the rebuilt candles are identical."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from omf.models import Candle, Tick
from omf.recorder.arrow import table_to_candles, table_to_ticks
from omf.recorder.layout import RecordingError, RecordingPaths, list_recordings
from omf.recorder.meta import RecordingMeta, read_meta
from omf.timeutil import ONE_MINUTE

_PART = re.compile(r"^part-(\d{6})(?:-(\d+))?\.parquet$")


def _part_order(path: Path) -> tuple[str, int]:
    match = _PART.match(path.name)
    if match is None:
        raise RecordingError(f"unexpected file in ticks/: {path.name}")
    return match.group(1), int(match.group(2) or 0)


@dataclass(frozen=True, slots=True)
class RecordingSummary:
    date: date
    minutes: int
    has_ticks: bool


class ReplaySource:
    def __init__(self, day_dir: Path) -> None:
        self.paths = RecordingPaths(day_dir)
        self.meta: RecordingMeta = read_meta(self.paths.meta)

    @classmethod
    def for_date(cls, recordings_dir: Path, d: date) -> ReplaySource:
        return cls(RecordingPaths.for_date(recordings_dir, d).day_dir)

    def has_ticks(self) -> bool:
        return self.meta.record_ticks and bool(self.paths.tick_parts())

    def ticks(self) -> Iterator[Tick]:
        last: datetime | None = None
        for part in sorted(self.paths.tick_parts(), key=_part_order):
            ticks = table_to_ticks(pq.read_table(part))
            ticks.sort(key=lambda t: t.received_ts)  # stable: ties keep arrival order
            for tick in ticks:
                if last is not None and tick.received_ts < last:
                    raise RecordingError(
                        f"{part.name}: tick received at {tick.received_ts.isoformat()} is earlier than "
                        f"the previous tick at {last.isoformat()}"
                    )
                last = tick.received_ts
                yield tick

    def recorded_candles(self) -> list[Candle]:
        if not self.paths.candles_1m.exists():
            return []
        candles = table_to_candles(pq.read_table(self.paths.candles_1m))
        candles.sort(key=lambda c: (c.ts, c.instrument_key))
        return candles

    def seed_candles(self) -> list[Candle]:
        until = self.meta.backfilled_until
        if until is None:
            return []
        return [c for c in self.recorded_candles() if c.ts + ONE_MINUTE <= until]

    def minutes(self) -> int:
        if not self.paths.candles_1m.exists():
            return 0
        column = pq.read_table(self.paths.candles_1m, columns=["ts"]).column("ts")
        return len(set(column.cast(pa.int64()).to_pylist()))

    def snapshots(self) -> Iterator[str]:
        path = self.paths.snapshots
        if not path.exists():
            return
        lines = path.read_text(encoding="utf-8").split("\n")
        # lines[-1] is "" when the file ends with a newline; otherwise it is a write cut off by a crash.
        for number, line in enumerate(lines[:-1], start=1):
            if not line:
                continue
            try:
                json.loads(line)
            except json.JSONDecodeError:
                raise RecordingError(f"{path}: line {number} is not valid JSON") from None
            yield line


def list_sessions(recordings_dir: Path) -> list[RecordingSummary]:
    out: list[RecordingSummary] = []
    for d in list_recordings(recordings_dir):
        try:
            source = ReplaySource.for_date(recordings_dir, d)
        except RecordingError:
            continue
        out.append(RecordingSummary(d, source.minutes(), source.has_ticks()))
    return out
