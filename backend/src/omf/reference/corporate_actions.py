"""Manually maintained splits/bonuses (data/corporate_actions.csv) used to adjust ADR history.

`ratio` is a price divisor: prices on days before `ex_date` are divided by `ratio` so they are
comparable with prices on/after it. A 1-to-5 split is 5.0; a 1:1 bonus is 2.0.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Literal, cast

from omf.reference.errors import ReferenceDataError
from omf.reference.sectors import normalize_symbol

CORPORATE_ACTION_COLUMNS = ("symbol", "ex_date", "kind", "ratio", "note")
ActionKind = Literal["split", "bonus", "other"]
_KINDS: tuple[str, ...] = ("split", "bonus", "other")


@dataclass(frozen=True, slots=True)
class CorporateAction:
    symbol: str
    ex_date: date
    kind: ActionKind
    ratio: float
    note: str


def load_corporate_actions(path: Path) -> dict[str, tuple[CorporateAction, ...]]:
    if not path.is_file():
        raise ReferenceDataError(f"{path}: file not found")
    grouped: dict[str, list[CorporateAction]] = {}
    with path.open(newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        if tuple(reader.fieldnames or ()) != CORPORATE_ACTION_COLUMNS:
            raise ReferenceDataError(
                f"{path}: header must be '{','.join(CORPORATE_ACTION_COLUMNS)}', got {reader.fieldnames}"
            )
        for row in reader:
            action = _parse_row(path, reader.line_num, row)
            grouped.setdefault(action.symbol, []).append(action)
    return {symbol: tuple(sorted(items, key=lambda a: a.ex_date)) for symbol, items in grouped.items()}


def _parse_row(path: Path, line: int, row: dict[str, str]) -> CorporateAction:
    where = f"{path}: line {line}"
    symbol = normalize_symbol(row["symbol"] or "")
    if not symbol:
        raise ReferenceDataError(f"{where}: symbol is empty")
    try:
        ex_date = date.fromisoformat((row["ex_date"] or "").strip())
    except ValueError as exc:
        raise ReferenceDataError(f"{where}: ex_date must be YYYY-MM-DD") from exc
    kind = (row["kind"] or "").strip()
    if kind not in _KINDS:
        raise ReferenceDataError(f"{where}: kind must be one of {_KINDS}")
    try:
        ratio = float((row["ratio"] or "").strip())
    except ValueError as exc:
        raise ReferenceDataError(f"{where}: ratio must be a number") from exc
    if ratio <= 0:
        raise ReferenceDataError(f"{where}: ratio must be > 0")
    return CorporateAction(symbol, ex_date, cast(ActionKind, kind), ratio, (row["note"] or "").strip())
