"""Core domain types shared by every subsystem (contracts section 5).

Hot-path types: frozen, slotted dataclasses with no behaviour.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

Segment = Literal["NSE_EQ", "NSE_FO", "FX"]
InstrumentType = Literal["EQ", "FUT", "SPOT"]
Interval = Literal["1m", "5m", "1d"]
Direction = Literal["bullish", "bearish", "choppy"]


@dataclass(frozen=True, slots=True)
class Instrument:
    instrument_key: str  # broker key, e.g. "NSE_EQ|<ISIN>"; tests use fake keys like "NSE_EQ|TEST0001"
    symbol: str  # NSE symbol (equity); underlying symbol for futures
    trading_symbol: str  # broker trading symbol
    name: str
    segment: Segment
    instrument_type: InstrumentType
    lot_size: int
    tick_size: float
    expiry: date | None  # futures only
    underlying_key: str | None  # futures only -> equity instrument_key


@dataclass(frozen=True, slots=True)
class Tick:
    instrument_key: str
    exchange_ts: datetime  # ltt, IST-aware
    received_ts: datetime  # local receive time, IST-aware
    ltp: float
    ltq: int | None
    volume_today: int | None  # vtt (cumulative)
    oi: float | None
    prev_close: float | None  # cp


@dataclass(frozen=True, slots=True)
class Candle:
    instrument_key: str
    interval: Interval
    ts: datetime  # bucket start, IST-aware
    open: float
    high: float
    low: float
    close: float
    volume: int
    oi: float | None  # last OI seen in bucket (futures); None for equities


@dataclass(frozen=True, slots=True)
class UniverseMember:
    symbol: str
    name: str
    sector: str  # "Unclassified" if missing from sectors.csv
    equity: Instrument
    future: Instrument | None  # current-month (after rollover rule)
    banned: bool


@dataclass(frozen=True, slots=True)
class DayContext:
    """Fixed before market open. Saved in recording meta for replay determinism."""

    symbol: str
    session_date: date
    adr: float | None  # None -> stock not ranked
    adr_sessions_used: int
    prev_close: float | None
    prev_high: float | None
    prev_low: float | None
    prev_fut_close: float | None
    prev_fut_oi: float | None
    warnings: tuple[str, ...]  # e.g. "corporate_action_gap_truncated"
    # Mean daily volume of the last AVG_VOLUME_SESSIONS sessions before the day; None without history.
    avg_daily_volume: float | None = None
