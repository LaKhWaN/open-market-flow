"""Shared services for route handlers."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime

from fastapi import Request

from omf.adapters.base import MarketDataAdapter
from omf.api.security import SecretRedactor
from omf.config.loader import EnvSettings, LoadedConfig
from omf.market_calendar.calendar import TradingCalendar
from omf.market_calendar.clock import Clock
from omf.runtime.live import LiveSession
from omf.runtime.replay_session import ReplayManager


@dataclass
class AppServices:
    loaded: LoadedConfig
    env: EnvSettings
    clock: Clock
    adapter: MarketDataAdapter
    calendar: TradingCalendar
    live: LiveSession
    replay: ReplayManager
    executor: ThreadPoolExecutor
    version: str
    oauth_states: dict[str, datetime] = field(default_factory=dict)
    redactor: SecretRedactor | None = None


def get_services(request: Request) -> AppServices:
    services: AppServices = request.app.state.services
    return services
