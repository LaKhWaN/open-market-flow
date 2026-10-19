"""Request/response models that are not engine types (contracts §7.1)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from omf.runtime.freshness import Freshness
from omf.runtime.state import ReplayState

Source = Literal["live", "replay"]


class _Out(BaseModel):
    model_config = ConfigDict(frozen=True)


class HealthOut(_Out):
    ok: bool
    version: str


class AuthStatusOut(_Out):
    ok: bool
    method: Literal["analytics_token", "access_token", "none"]
    expires_at: datetime | None
    message: str


class MarketOut(_Out):
    kind: Literal["nse", "forex"]
    broker: str
    price_digits: int
    display_timezone: str
    session_open_display: str  # "HH:MM" of the session open in display_timezone
    session_minutes: int
    currency_symbol: str


class StatusOut(_Out):
    source: Source
    freshness: Freshness
    as_of: datetime | None
    last_tick_at: datetime | None
    replay: ReplayState | None
    broker: AuthStatusOut
    session_date: date | None


class UniverseOut(_Out):
    symbol: str
    name: str
    sector: str
    banned: bool
    has_future: bool


class MethodologyOut(_Out):
    markdown: str
    config: dict[str, Any]


class RecordingSessionOut(_Out):
    date: date
    minutes: int
    has_ticks: bool


class ReplayStartIn(BaseModel):
    date: date
    speed: float = Field(default=1.0, ge=0.5, le=60.0)


class ReplayControlIn(BaseModel):
    action: Literal["play", "pause", "step", "seek", "speed", "stop"]
    minute: str | None = Field(default=None, pattern=r"^\d{2}:\d{2}$")
    speed: float | None = Field(default=None, ge=0.5, le=60.0)


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=4096)


class ErrorOut(_Out):
    detail: str
