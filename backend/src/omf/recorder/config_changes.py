"""config_changes.jsonl — which scoring config was in effect from which minute (addition to contracts §6.4)."""

from __future__ import annotations

import json
import logging
import os
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pydantic import ValidationError

from omf.config.schema import ScoringConfig

log = logging.getLogger(__name__)

CONFIG_CHANGES_FILE = "config_changes.jsonl"


@dataclass(frozen=True, slots=True)
class ScoringChange:
    effective_from: datetime  # first evaluation minute that used this config
    scoring_hash: str
    scoring: ScoringConfig


def append_scoring_changes(day_dir: Path, changes: Sequence[ScoringChange]) -> None:
    if not changes:
        return
    day_dir.mkdir(parents=True, exist_ok=True)
    with (day_dir / CONFIG_CHANGES_FILE).open("a", encoding="utf-8") as fh:
        for change in changes:
            record = {
                "effective_from": change.effective_from.isoformat(),
                "scoring_hash": change.scoring_hash,
                "scoring": change.scoring.model_dump(mode="json"),
            }
            fh.write(json.dumps(record, sort_keys=True) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def read_scoring_changes(day_dir: Path) -> list[ScoringChange]:
    path = day_dir / CONFIG_CHANGES_FILE
    if not path.is_file():
        return []
    changes: list[ScoringChange] = []
    with path.open(encoding="utf-8") as fh:
        for number, line in enumerate(fh, start=1):
            text = line.strip()
            if not text:
                continue
            try:
                obj = json.loads(text)
                changes.append(
                    ScoringChange(
                        effective_from=datetime.fromisoformat(obj["effective_from"]),
                        scoring_hash=str(obj["scoring_hash"]),
                        scoring=ScoringConfig.model_validate(obj["scoring"]),
                    )
                )
            except (json.JSONDecodeError, KeyError, TypeError, ValueError, ValidationError):
                log.warning("%s line %d unreadable; skipped", path, number)
    return sorted(changes, key=lambda c: c.effective_from)
