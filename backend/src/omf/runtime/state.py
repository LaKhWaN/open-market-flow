"""Per-runner mutable state read by the API."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from omf.config.schema import ScoringConfig
from omf.engine.types import MarketSnapshot
from omf.market_calendar.calendar import SessionWindow

Source = Literal["live", "replay"]
ConnectionState = Literal["idle", "connected", "disconnected", "reconnecting"]


class ReplayState(BaseModel):
    model_config = ConfigDict(frozen=True)

    date: date
    minute: str
    playing: bool
    speed: float
    first_minute: str
    last_minute: str


@dataclass
class RunnerState:
    source: Source
    session_date: date | None = None
    session: SessionWindow | None = None
    is_holiday: bool = False
    snapshots: dict[datetime, MarketSnapshot] = field(default_factory=dict)
    configs: dict[datetime, ScoringConfig] = field(default_factory=dict)
    latest: MarketSnapshot | None = None
    last_tick_at: datetime | None = None
    connection: ConnectionState = "idle"
    market_message: str = ""
    replay: ReplayState | None = None

    def record(self, snapshot: MarketSnapshot, config: ScoringConfig) -> None:
        self.snapshots[snapshot.as_of] = snapshot
        self.configs[snapshot.as_of] = config
        if self.latest is None or snapshot.as_of >= self.latest.as_of:
            self.latest = snapshot

    def snapshot_at(self, t: datetime) -> MarketSnapshot | None:
        return self.snapshots.get(t)

    def config_at(self, t: datetime) -> ScoringConfig | None:
        return self.configs.get(t)
