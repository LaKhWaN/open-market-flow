"""OMF_BROKER=fake: map wall time onto a synthetic session day so the app works at any hour (contracts §11.3)."""

from __future__ import annotations

import dataclasses
from datetime import date, datetime, time

from omf.config.loader import LoadedConfig
from omf.market_calendar.clock import Clock

FAKE_SESSION_DATE = date(2026, 1, 5)  # a Monday; same as the synthetic test fixtures
FAKE_START = time(10, 15)  # one hour in, so backfill gives every board some history


class FakeSessionClock:
    def __init__(self, base: Clock, *, start: datetime) -> None:
        self._base = base
        self._start = start
        self._origin = base.now()

    def now(self) -> datetime:
        return self._start + (self._base.now() - self._origin)


def fake_config(cfg: LoadedConfig) -> LoadedConfig:
    """Keep synthetic data apart from real recordings: everything goes under <data_dir>/fake/."""
    root = cfg.resolve_path(cfg.app.paths.data_dir) / "fake"
    paths = cfg.app.paths.model_copy(
        update={"data_dir": root, "recordings_dir": root / "recordings", "db_path": root / "omf.duckdb"}
    )
    return dataclasses.replace(cfg, app=cfg.app.model_copy(update={"paths": paths}))
