"""Which scoring config a runner uses at each evaluation minute.

Live: ScoringSwitch applies edits from the next minute and reports each effective change so the recorder can
append it to config_changes.jsonl. Replay: ScoringTimeline reads that file back so a replayed day uses exactly
the configs the live run used.
"""

from __future__ import annotations

import threading
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Protocol

from omf.config.schema import ScoringConfig
from omf.recorder.config_changes import ScoringChange, read_scoring_changes


class ScoringSource(Protocol):
    def for_minute(self, t: datetime) -> tuple[ScoringConfig, str]: ...

    def drain_changes(self) -> list[ScoringChange]: ...


class ScoringSwitch:
    def __init__(self, scoring: ScoringConfig, scoring_hash: str) -> None:
        self._lock = threading.Lock()
        self._active = (scoring, scoring_hash)
        self._pending: tuple[ScoringConfig, str] | None = None
        self._announced = False
        self._changes: list[ScoringChange] = []

    def schedule(self, scoring: ScoringConfig, scoring_hash: str) -> None:
        """Called from any thread (e.g. a ScoringConfigStore listener). Takes effect at the next for_minute()."""
        with self._lock:
            self._pending = (scoring, scoring_hash)

    def for_minute(self, t: datetime) -> tuple[ScoringConfig, str]:
        with self._lock:
            changed = False
            if self._pending is not None:
                if self._pending[1] != self._active[1]:
                    self._active = self._pending
                    changed = True
                self._pending = None
            if changed or not self._announced:
                scoring, scoring_hash = self._active
                self._changes.append(
                    ScoringChange(effective_from=t, scoring_hash=scoring_hash, scoring=scoring)
                )
                self._announced = True
            return self._active

    def drain_changes(self) -> list[ScoringChange]:
        with self._lock:
            changes, self._changes = self._changes, []
            return changes


class ScoringTimeline:
    def __init__(self, changes: Sequence[ScoringChange]) -> None:
        if not changes:
            raise ValueError("a timeline needs at least one change")
        self._changes = sorted(changes, key=lambda c: c.effective_from)

    @classmethod
    def load(cls, day_dir: Path) -> ScoringTimeline | None:
        changes = read_scoring_changes(day_dir)
        return cls(changes) if changes else None

    def for_minute(self, t: datetime) -> tuple[ScoringConfig, str]:
        chosen = self._changes[0]
        for change in self._changes:
            if change.effective_from > t:
                break
            chosen = change
        return chosen.scoring, chosen.scoring_hash

    def drain_changes(self) -> list[ScoringChange]:
        return []
