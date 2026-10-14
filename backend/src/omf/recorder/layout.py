"""On-disk layout of a recorded session (contracts §6.4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

META_FILE = "meta.json"
TICKS_DIR = "ticks"
CANDLES_FILE = "candles_1m.parquet"
SNAPSHOTS_FILE = "snapshots.jsonl"
TMP_SUFFIX = ".tmp"


class RecordingError(Exception):
    """A recording on disk is missing or inconsistent."""


@dataclass(frozen=True, slots=True)
class RecordingPaths:
    day_dir: Path

    @classmethod
    def for_date(cls, recordings_dir: Path, d: date) -> RecordingPaths:
        return cls(recordings_dir / d.isoformat())

    @property
    def meta(self) -> Path:
        return self.day_dir / META_FILE

    @property
    def ticks_dir(self) -> Path:
        return self.day_dir / TICKS_DIR

    @property
    def candles_1m(self) -> Path:
        return self.day_dir / CANDLES_FILE

    @property
    def snapshots(self) -> Path:
        return self.day_dir / SNAPSHOTS_FILE

    def tick_parts(self) -> list[Path]:
        if not self.ticks_dir.exists():
            return []
        return sorted(p for p in self.ticks_dir.glob("part-*.parquet") if p.is_file())


def next_part_path(ticks_dir: Path, first_received: datetime) -> Path:
    base = f"part-{first_received:%H%M%S}"
    candidate = ticks_dir / f"{base}.parquet"
    n = 0
    while candidate.exists():
        n += 1
        candidate = ticks_dir / f"{base}-{n:02d}.parquet"
    return candidate


def list_recordings(recordings_dir: Path) -> list[date]:
    if not recordings_dir.exists():
        return []
    out: list[date] = []
    for child in recordings_dir.iterdir():
        if not (child / META_FILE).is_file():
            continue
        try:
            out.append(date.fromisoformat(child.name))
        except ValueError:
            continue
    return sorted(out)
