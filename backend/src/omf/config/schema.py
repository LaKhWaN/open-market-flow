"""Pydantic schemas for config/scoring.yaml, config/app.yaml and config/calendar.yaml (contracts section 8).

Unknown keys are rejected everywhere (`extra="forbid"`) so typos fail loudly.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    NonNegativeFloat,
    PositiveFloat,
    PositiveInt,
    field_validator,
    model_validator,
)

from omf.timeutil import parse_hhmm


def _hhmm(value: object) -> dt.time:
    if isinstance(value, dt.time):
        return value
    if not isinstance(value, str):
        raise ValueError(
            'times must be quoted strings like "10:30" '
            "(unquoted YAML times such as 10:30 are read as numbers)"
        )
    return parse_hhmm(value)


Hhmm = Annotated[dt.time, BeforeValidator(_hhmm)]


class Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# ---------------------------------------------------------------- scoring.yaml


class AdrConfig(Section):
    window_calendar_days: PositiveInt = 50
    method: Literal["high_low", "close_open"] = "high_low"
    min_sessions: PositiveInt = 10
    gap_threshold: PositiveFloat = 0.25


class StrengthConfig(Section):
    k: PositiveFloat = 2.0


class BoardConfig(Section):
    size: PositiveInt = 20
    highlight_top_n: PositiveInt = 10
    exclude_banned: bool = True

    @model_validator(mode="after")
    def _highlight_within_board(self) -> BoardConfig:
        if self.highlight_top_n > self.size:
            raise ValueError("highlight_top_n must be <= size")
        return self


class BreadthConfig(Section):
    mixed_band: float = Field(default=0.10, gt=0, lt=1)


class SectorsConfig(Section):
    leading_count: PositiveInt = 3
    lagging_count: PositiveInt = 3


class SwingsConfig(Section):
    n: int = Field(default=2, ge=1)


class OrderBlocksConfig(Section):
    zone: Literal["full_range", "body"] = "full_range"
    avg_range_lookback: PositiveInt = 20


class LiquidityConfig(Section):
    equal_level_tolerance_adr: PositiveFloat = 0.1


class LevelsConfig(Section):
    next_level_max_distance_adr: PositiveFloat = 3.0


class OiConfig(Section):
    min_abs_change_pct: PositiveFloat = 2.0
    rollover: Literal["on_expiry_day", "day_after_expiry"] = "on_expiry_day"


class QualityWeights(Section):
    strength: NonNegativeFloat = 0.30
    market_alignment: NonNegativeFloat = 0.15
    sector_alignment: NonNegativeFloat = 0.15
    zone_proximity: NonNegativeFloat = 0.15
    room_to_risk: NonNegativeFloat = 0.15
    oi_confirmation: NonNegativeFloat = 0.10

    def as_dict(self) -> dict[str, float]:
        return {
            "strength": self.strength,
            "market_alignment": self.market_alignment,
            "sector_alignment": self.sector_alignment,
            "zone_proximity": self.zone_proximity,
            "room_to_risk": self.room_to_risk,
            "oi_confirmation": self.oi_confirmation,
        }

    @model_validator(mode="after")
    def _sum_to_one(self) -> QualityWeights:
        total = sum(self.as_dict().values())
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"quality weights must sum to 1.0, got {total:.6f}")
        return self


class QualityConfig(Section):
    weights: QualityWeights = Field(default_factory=QualityWeights)
    sector_full_scale: PositiveFloat = 0.5
    zone_proximity_max_adr: PositiveFloat = 0.5
    room_to_risk_floor: PositiveFloat = 0.5
    room_to_risk_cap: PositiveFloat = 2.0

    @model_validator(mode="after")
    def _floor_below_cap(self) -> QualityConfig:
        if self.room_to_risk_floor >= self.room_to_risk_cap:
            raise ValueError("room_to_risk_floor must be < room_to_risk_cap")
        return self


class ScoringConfig(Section):
    version: Literal[1] = 1
    adr: AdrConfig = Field(default_factory=AdrConfig)
    strength: StrengthConfig = Field(default_factory=StrengthConfig)
    board: BoardConfig = Field(default_factory=BoardConfig)
    breadth: BreadthConfig = Field(default_factory=BreadthConfig)
    sectors: SectorsConfig = Field(default_factory=SectorsConfig)
    swings: SwingsConfig = Field(default_factory=SwingsConfig)
    order_blocks: OrderBlocksConfig = Field(default_factory=OrderBlocksConfig)
    liquidity: LiquidityConfig = Field(default_factory=LiquidityConfig)
    levels: LevelsConfig = Field(default_factory=LevelsConfig)
    oi: OiConfig = Field(default_factory=OiConfig)
    quality: QualityConfig = Field(default_factory=QualityConfig)


# -------------------------------------------------------------------- app.yaml


class ServerConfig(Section):
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    lan_access: bool = False
    behind_proxy: bool = False  # true only inside Docker behind the bundled nginx (OMF_TRUST_PROXY=1)


class SessionConfig(Section):
    timezone: Literal["Asia/Kolkata", "FX"] = "Asia/Kolkata"
    open: Hhmm = dt.time(9, 15)
    close: Hhmm = dt.time(15, 30)
    pre_open_start: Hhmm = dt.time(9, 0)
    engine_delay_seconds: float = Field(default=2.0, ge=0, le=30)
    prepare_lead_minutes: int = Field(default=30, ge=-15, le=120)  # live wakes at open minus this

    @model_validator(mode="after")
    def _ordered(self) -> SessionConfig:
        if not (self.pre_open_start <= self.open < self.close):
            raise ValueError("session times must satisfy pre_open_start <= open < close")
        return self


class FreshnessConfig(Section):
    stale_after_seconds: PositiveFloat = 15.0


class BrokerConfig(Section):
    name: Literal["upstox", "fake", "ctrader", "yahoo"] = "upstox"
    environment: Literal["demo", "live"] = "demo"


class PathsConfig(Section):
    data_dir: Path = Path("../var")
    recordings_dir: Path = Path("../var/recordings")
    db_path: Path = Path("../var/omf.duckdb")


class RecordingConfig(Section):
    enabled: bool = True
    ticks: bool = True
    flush_interval_seconds: PositiveInt = 60


class BanListConfig(Section):
    enabled: bool = True
    url: str = "https://nsearchives.nseindia.com/content/fo/fo_secban.csv"


class HistoryConfig(Section):
    fetch_concurrency: PositiveInt = 5
    max_requests_per_second: float = Field(default=20.0, gt=0, le=50)  # Upstox limit: 50/s


class StatsConfig(Section):
    min_sample: PositiveInt = 30  # fewer held-or-invalidated zones in a group → "insufficient data"
    cache_file: str = "stats.duckdb"  # created inside paths.data_dir


class IndexItem(Section):
    key: str = Field(min_length=3)  # broker instrument key, e.g. "NSE_INDEX|Nifty 50"
    label: str = Field(min_length=1, max_length=16)


DEFAULT_INDICES: tuple[IndexItem, ...] = (
    IndexItem(key="NSE_INDEX|Nifty 50", label="NIFTY 50"),
    IndexItem(key="NSE_INDEX|Nifty Bank", label="BANK NIFTY"),
    IndexItem(key="BSE_INDEX|SENSEX", label="SENSEX"),
    IndexItem(key="NSE_INDEX|Nifty Fin Service", label="FIN NIFTY"),
    IndexItem(key="NSE_INDEX|NIFTY MID SELECT", label="MIDCAP SEL"),
    IndexItem(key="NSE_INDEX|India VIX", label="INDIA VIX"),
)


class MarketConfig(Section):
    """Live index strip (prices only; never ranked or recorded)."""

    kind: Literal["nse", "forex"] = "nse"
    symbols: tuple[str, ...] = ()
    price_digits: int = Field(default=2, ge=0, le=8)
    display_timezone: str = "Asia/Kolkata"
    indices: tuple[IndexItem, ...] = DEFAULT_INDICES
    quotes_interval_seconds: float = Field(default=1.0, ge=0.25, le=10)

    @field_validator("display_timezone")
    @classmethod
    def _known_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (KeyError, ValueError) as exc:  # ZoneInfoNotFoundError is a KeyError
            raise ValueError(f"unknown time zone {value!r}") from exc
        return value


class AppConfig(Section):
    server: ServerConfig = Field(default_factory=ServerConfig)
    session: SessionConfig = Field(default_factory=SessionConfig)
    freshness: FreshnessConfig = Field(default_factory=FreshnessConfig)
    broker: BrokerConfig = Field(default_factory=BrokerConfig)
    paths: PathsConfig = Field(default_factory=PathsConfig)
    recording: RecordingConfig = Field(default_factory=RecordingConfig)
    ban_list: BanListConfig = Field(default_factory=BanListConfig)
    history: HistoryConfig = Field(default_factory=HistoryConfig)
    stats: StatsConfig = Field(default_factory=StatsConfig)
    market: MarketConfig = Field(default_factory=MarketConfig)


# --------------------------------------------------------------- calendar.yaml


class Holiday(Section):
    date: dt.date
    name: str


class SpecialSession(Section):
    date: dt.date
    name: str
    open: Hhmm
    close: Hhmm

    @model_validator(mode="after")
    def _ordered(self) -> SpecialSession:
        if self.open >= self.close:
            raise ValueError("special session open must be before close")
        return self


class YearCalendar(Section):
    holidays: tuple[Holiday, ...] = ()
    special_sessions: tuple[SpecialSession, ...] = ()


class DefaultSession(Section):
    open: Hhmm = dt.time(9, 15)
    close: Hhmm = dt.time(15, 30)


class CalendarConfig(Section):
    timezone: Literal["Asia/Kolkata", "FX"] = "Asia/Kolkata"
    default_session: DefaultSession = Field(default_factory=DefaultSession)
    years: dict[int, YearCalendar] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _dates_match_years(self) -> CalendarConfig:
        for year, cal in self.years.items():
            for kind, entries in (("holiday", cal.holidays), ("special session", cal.special_sessions)):
                seen: set[dt.date] = set()
                for entry in entries:
                    if entry.date.year != year:
                        raise ValueError(f"{kind} {entry.date} is listed under year {year}")
                    if entry.date in seen:
                        raise ValueError(f"{kind} {entry.date} is listed twice")
                    seen.add(entry.date)
        return self
