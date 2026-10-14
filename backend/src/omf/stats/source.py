"""Read the user's local recordings (contracts §6.4) for zone statistics. Never writes."""

from __future__ import annotations

import hashlib
import json
import logging
from collections import defaultdict
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from omf.models import Candle
from omf.stats.types import BoardSides, RecordedDay, RecordedMember
from omf.timeutil import IST

log = logging.getLogger(__name__)

META_FILE = "meta.json"
CANDLES_FILE = "candles_1m.parquet"
SNAPSHOTS_FILE = "snapshots.jsonl"
_CANDLE_COLUMNS = ["instrument_key", "interval", "ts", "open", "high", "low", "close", "volume", "oi"]


class RecordingReadError(Exception):
    """A recording day cannot be used; the message says why (shown to the user as a skip reason)."""


def list_recording_days(root: Path, start: date, end: date) -> list[tuple[date, Path]]:
    """Day directories named YYYY-MM-DD with start <= date <= end, ascending."""
    if not root.is_dir():
        return []
    days: list[tuple[date, Path]] = []
    for child in root.iterdir():
        if not child.is_dir():
            continue
        try:
            day = date.fromisoformat(child.name)
        except ValueError:
            continue
        if start <= day <= end:
            days.append((day, child))
    return sorted(days)


def recording_fingerprint(day_dir: Path) -> str:
    """Changes whenever a file stats depends on is added, removed, grown or rewritten."""
    digest = hashlib.sha256()
    for name in (META_FILE, CANDLES_FILE, SNAPSHOTS_FILE):
        path = day_dir / name
        if path.is_file():
            st = path.stat()
            digest.update(f"{name}:{st.st_size}:{st.st_mtime_ns};".encode())
        else:
            digest.update(f"{name}:missing;".encode())
    return digest.hexdigest()[:16]


def load_recorded_day(day_dir: Path) -> RecordedDay:
    try:
        session_date = date.fromisoformat(day_dir.name)
    except ValueError as exc:
        raise RecordingReadError(f"{day_dir.name}: directory name is not a date") from exc
    return RecordedDay(
        session_date=session_date,
        members=_read_members(day_dir / META_FILE),
        candles_1m=_read_candles(day_dir / CANDLES_FILE),
        boards=_read_boards(day_dir / SNAPSHOTS_FILE),
    )


def _ist(value: Any) -> datetime:
    if not isinstance(value, datetime):
        raise RecordingReadError(f"expected a timestamp, got {type(value).__name__}")
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    converted: datetime = value.astimezone(IST)
    return converted


def _member(item: object) -> RecordedMember | None:
    if not isinstance(item, dict):
        return None
    symbol = item.get("symbol")
    key = item.get("equity_key")
    equity = item.get("equity")
    if key is None and isinstance(equity, dict):
        key = equity.get("instrument_key")
    sector = item.get("sector") or "Unclassified"
    if not isinstance(symbol, str) or not isinstance(key, str) or not isinstance(sector, str):
        return None
    return RecordedMember(symbol=symbol, sector=sector, equity_key=key)


def _read_members(path: Path) -> tuple[RecordedMember, ...]:
    if not path.is_file():
        raise RecordingReadError(f"missing {META_FILE}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RecordingReadError(f"unreadable {META_FILE}: {exc}") from exc
    universe = raw.get("universe") if isinstance(raw, dict) else None
    if not isinstance(universe, list):
        raise RecordingReadError(f"{META_FILE} has no universe list")
    members: list[RecordedMember] = []
    for index, item in enumerate(universe):
        member = _member(item)
        if member is None:
            raise RecordingReadError(
                f"{META_FILE}: universe entry {index} lacks symbol or equity instrument_key"
            )
        members.append(member)
    return tuple(members)


def _read_candles(path: Path) -> dict[str, list[Candle]]:
    if not path.is_file():
        raise RecordingReadError(f"missing {CANDLES_FILE}")
    try:
        rows: list[dict[str, Any]] = pq.read_table(path, columns=_CANDLE_COLUMNS).to_pylist()
    except (OSError, pa.ArrowException, KeyError, ValueError) as exc:
        raise RecordingReadError(f"unreadable {CANDLES_FILE}: {exc}") from exc
    by_key: dict[str, list[Candle]] = defaultdict(list)
    for row in rows:
        if row["interval"] != "1m":
            continue
        by_key[row["instrument_key"]].append(
            Candle(
                instrument_key=row["instrument_key"],
                interval="1m",
                ts=_ist(row["ts"]),
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
                volume=int(row["volume"]),
                oi=None if row["oi"] is None else float(row["oi"]),
            )
        )
    return {key: sorted(candles, key=lambda c: c.ts) for key, candles in by_key.items()}


def _read_boards(path: Path) -> dict[datetime, BoardSides]:
    """as_of → board membership. Unreadable lines (e.g. a crash mid-write) are skipped with a warning."""
    if not path.is_file():
        return {}
    boards: dict[datetime, BoardSides] = {}
    with path.open(encoding="utf-8") as fh:
        for number, line in enumerate(fh, start=1):
            text = line.strip()
            if not text:
                continue
            try:
                obj = json.loads(text)
                as_of = _ist(datetime.fromisoformat(obj["as_of"]))
                sides = BoardSides(
                    bullish=frozenset(row["symbol"] for row in obj["bullish"]),
                    bearish=frozenset(row["symbol"] for row in obj["bearish"]),
                )
            except (json.JSONDecodeError, KeyError, TypeError, ValueError, RecordingReadError):
                log.warning("%s line %d unreadable; skipped", path, number)
                continue
            boards[as_of] = sides
    return boards
