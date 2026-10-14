"""The scoring config currently in effect for this process, shared by API routes and runners."""

from __future__ import annotations

import threading
from collections.abc import Callable

from omf.config.loader import config_hash
from omf.config.schema import ScoringConfig

Listener = Callable[[ScoringConfig, str], None]


class ScoringConfigStore:
    def __init__(self, scoring: ScoringConfig) -> None:
        self._lock = threading.Lock()
        self._current = (scoring, config_hash(scoring))
        self._listeners: list[Listener] = []

    def current(self) -> tuple[ScoringConfig, str]:
        with self._lock:
            return self._current

    def replace(self, scoring: ScoringConfig) -> str:
        new_hash = config_hash(scoring)
        with self._lock:
            self._current = (scoring, new_hash)
            listeners = list(self._listeners)
        for listener in listeners:
            listener(scoring, new_hash)
        return new_hash

    def add_listener(self, listener: Listener) -> Callable[[], None]:
        with self._lock:
            self._listeners.append(listener)

        def unsubscribe() -> None:
            with self._lock:
                if listener in self._listeners:
                    self._listeners.remove(listener)

        return unsubscribe
