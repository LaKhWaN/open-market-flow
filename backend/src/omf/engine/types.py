"""Snapshot and API models (contracts §7). Floats are rounded at construction."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict

from omf.models import Candle, Direction


def _rounder(ndigits: int) -> Callable[[float], float]:
    def _round(value: float) -> float:
        # "+ 0.0" turns -0.0 into 0.0 so JSON stays byte-identical across runs.
        return round(float(value), ndigits) + 0.0

    return _round


_price_digits = 2


def set_price_digits(n: int) -> None:
    global _price_digits
    _price_digits = n


def price_digits() -> int:
    return _price_digits


def _round_price(value: float) -> float:
    return round(float(value), _price_digits) + 0.0


Price = Annotated[float, AfterValidator(_round_price)]
Pct = Annotated[float, AfterValidator(_rounder(2))]
Ratio = Annotated[float, AfterValidator(_rounder(3))]
Score = Annotated[float, AfterValidator(_rounder(3))]
Total = Annotated[float, AfterValidator(_rounder(1))]

Side = Literal["bullish", "bearish"]
OiLabel = Literal["long_buildup", "short_buildup", "short_covering", "long_unwinding", "no_clear_signal"]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class StrengthResult(_Frozen):
    direction: Direction
    strength: Ratio
    move: Price
    up_excursion: Price
    down_excursion: Price
    open: Price
    high: Price
    low: Price
    last: Price


class Breadth(_Frozen):
    up: int
    down: int
    unchanged: int
    bullish: int
    bearish: int
    choppy: int
    majority: Literal["up", "down", "mixed"]


class SectorFlow(_Frozen):
    sector: str
    score: Ratio
    avg_pct_change: Pct
    count: int
    rank: int
    tag: Literal["leading", "lagging", "neutral"]


class SwingPoint(_Frozen):
    kind: Literal["high", "low"]
    ts: datetime
    price: Price
    confirmed_at: datetime


class OrderBlock(_Frozen):
    id: str
    direction: Side
    candle_ts: datetime
    bos_ts: datetime
    formed_at: datetime
    broken_swing_price: Price
    zone_low: Price
    zone_high: Price
    displacement: Literal["fvg", "range"]
    state: Literal["untested", "tested", "invalid"]
    tested_at: datetime | None
    invalidated_at: datetime | None


class LiquidityLevel(_Frozen):
    id: str
    kind: Literal["swing_high", "swing_low", "equal_highs", "equal_lows", "prev_day_high", "prev_day_low"]
    side: Literal["above", "below"]
    price: Price
    created_at: datetime
    swept_at: datetime | None
    member_ts: list[datetime]


class ReferenceLevels(_Frozen):
    invalidation: Price | None
    next1: Price | None
    next2: Price | None
    next_source: Literal["liquidity", "swing", "none"]
    room_to_risk: Ratio | None


class VwapInfo(_Frozen):
    vwap: Price | None
    relation: Literal["above", "below", "at", "unknown"]
    distance_pct: Pct | None
    distance_adr: Ratio | None


class OiInfo(_Frozen):
    label: OiLabel
    oi_change_pct: Pct
    fut_price_change_pct: Pct
    future_symbol: str


class QualityComponent(_Frozen):
    name: Literal[
        "strength",
        "market_alignment",
        "sector_alignment",
        "zone_proximity",
        "room_to_risk",
        "oi_confirmation",
    ]
    value: Score
    weight: Score
    contribution: Score
    note: str


class Quality(_Frozen):
    total: Total
    components: list[QualityComponent]


class BoardRow(_Frozen):
    rank: int
    rank_change: int | None
    new_in_top: bool
    symbol: str
    name: str
    sector: str
    ltp: Price
    pct_change: Pct
    strength: Ratio
    setup_label: OiLabel | None
    quality: Total | None
    spark: list[Price]


class MapPoint(_Frozen):
    symbol: str
    sector: str
    direction: Direction
    pct_change: Pct | None
    signed_strength: Ratio | None
    banned: bool


class MarketSnapshot(_Frozen):
    as_of: datetime
    mode: Literal["live", "replay"]
    breadth: Breadth
    sectors: list[SectorFlow]
    bullish: list[BoardRow]
    bearish: list[BoardRow]
    map: list[MapPoint]
    banned: list[str]
    excluded: dict[str, str]


class CandleOut(_Frozen):
    ts: datetime
    open: Price
    high: Price
    low: Price
    close: Price
    volume: int
    oi: float | None


def candle_out(c: Candle) -> CandleOut:
    return CandleOut(ts=c.ts, open=c.open, high=c.high, low=c.low, close=c.close, volume=c.volume, oi=c.oi)


class StockDetail(_Frozen):
    as_of: datetime
    symbol: str
    name: str
    sector: str
    candles_1m: list[CandleOut]
    candles_5m: list[CandleOut]
    strength: StrengthResult | None
    pct_change: Pct | None
    adr: Price | None
    vwap: VwapInfo
    vwap_series: list[tuple[datetime, Price]]
    prev_day_high: Price | None
    prev_day_low: Price | None
    swings: list[SwingPoint]
    order_blocks: list[OrderBlock]
    active_zone_id: str | None
    liquidity: list[LiquidityLevel]
    levels: ReferenceLevels
    oi: OiInfo | None
    quality: Quality | None
    why: list[str]
    board: Side | None
    board_rank: int | None


class FlowStock(_Frozen):
    """One stock's intraday trail for the flow board."""

    symbol: str
    sector: str
    direction: Direction | None
    signed_strength: Ratio | None
    banned: bool
    pct_change: Pct | None
    # % change from the previous close at the close of each finished minute from the open;
    # None until the first trade. A minute with no trade carries the last close forward.
    path: list[Pct | None]
    open: Price | None
    high: Price | None
    low: Price | None
    last: Price | None
    volume: int
    # Average volume per minute over the last `pace_minutes` vs. the session-so-far average; None until
    # more than `pace_minutes` have passed (before that both windows are the same and it is always 1).
    vol_pace: Ratio | None
    # Volume so far vs. the 20-session average daily volume scaled to the elapsed share of the session.
    rel_volume: Ratio | None


class FlowProfileBin(_Frozen):
    price_low: Price
    price_high: Price
    up_volume: int
    down_volume: int


class FlowSnapshot(_Frozen):
    as_of: datetime
    mode: Literal["live", "replay"]
    session_open: datetime
    minutes: int
    stocks: list[FlowStock]
    profiles: dict[str, list[FlowProfileBin]]
