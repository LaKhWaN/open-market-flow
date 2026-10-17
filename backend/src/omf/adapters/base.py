"""Broker adapter protocol and feed event types (contracts section 6.1)."""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal, Protocol, runtime_checkable

from omf.models import Candle, Instrument, Tick


class AdapterError(Exception):
    """A broker call failed or a key is unknown. Messages never include secrets."""


@dataclass(frozen=True, slots=True)
class AuthStatus:
    ok: bool
    method: Literal["analytics_token", "access_token", "none"]
    expires_at: datetime | None
    message: str


@dataclass(frozen=True, slots=True)
class MarketStatusEvent:
    received_ts: datetime
    segment_status: dict[str, str]


@dataclass(frozen=True, slots=True)
class ConnectionEvent:
    received_ts: datetime
    state: Literal["connected", "disconnected", "reconnecting"]
    detail: str


FeedEvent = Tick | MarketStatusEvent | ConnectionEvent


@runtime_checkable
class MarketDataAdapter(Protocol):
    name: str

    async def ensure_auth(self) -> AuthStatus: ...

    async def get_instruments(self) -> list[Instrument]: ...

    async def get_daily_history(self, instrument_key: str, start: date, end: date) -> list[Candle]: ...

    async def get_intraday_history(self, instrument_key: str) -> list[Candle]: ...

    def stream(self, instrument_keys: Sequence[str]) -> AsyncIterator[FeedEvent]: ...


@runtime_checkable
class QuoteSource(Protocol):
    """Optional: last price and previous close for instruments over REST (index strip at startup / after hours)."""

    async def get_quotes(
        self, instrument_keys: Sequence[str]
    ) -> dict[str, tuple[float | None, float | None]]: ...


@runtime_checkable
class MinuteHistory(Protocol):
    """Optional: 1-minute candles for any recent trading day (used by `omf backfill-day`)."""

    async def get_minute_history(self, instrument_key: str, day: date) -> list[Candle]: ...
