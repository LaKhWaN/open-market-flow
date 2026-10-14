"""Clocks. Live code uses WallClock; tests and replay drive a ManualClock."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Protocol

from omf.timeutil import ensure_ist, now_ist


class Clock(Protocol):
    def now(self) -> datetime: ...


class WallClock:
    def now(self) -> datetime:
        return now_ist()


class ManualClock:
    """A clock that only moves when told to, and never backwards."""

    def __init__(self, start: datetime) -> None:
        self._now = ensure_ist(start)

    def now(self) -> datetime:
        return self._now

    def set(self, value: datetime) -> None:
        target = ensure_ist(value)
        if target < self._now:
            raise ValueError(f"ManualClock cannot move backwards ({self._now} -> {target})")
        self._now = target

    def advance(self, delta: timedelta | float) -> datetime:
        step = delta if isinstance(delta, timedelta) else timedelta(seconds=delta)
        self.set(self._now + step)
        return self._now
