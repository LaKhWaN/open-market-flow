"""Engine entry point (contracts §6.3). Pure: truncates every input to minute t, then composes the rules."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from omf.candles.aggregate import aggregate_5m
from omf.config.schema import ScoringConfig
from omf.engine.board import RankCandidate, previous_ranks, rank_side
from omf.engine.breadth import BreadthItem, compute_breadth
from omf.engine.explain import explain_stock
from omf.engine.levels import compute_reference_levels
from omf.engine.liquidity import compute_liquidity
from omf.engine.oi import classify_oi
from omf.engine.order_blocks import detect_order_blocks, select_active_zone
from omf.engine.quality import QualityParams, compute_quality
from omf.engine.sectors import SectorItem, compute_sector_flow
from omf.engine.strength import compute_strength
from omf.engine.swings import find_swings
from omf.engine.types import (
    BoardRow,
    Breadth,
    LiquidityLevel,
    MapPoint,
    MarketSnapshot,
    OiInfo,
    OrderBlock,
    Quality,
    ReferenceLevels,
    Side,
    StockDetail,
    StrengthResult,
    SwingPoint,
    VwapInfo,
    candle_out,
)
from omf.engine.vwap import compute_vwap
from omf.models import Candle, DayContext, UniverseMember

ONE_MIN = timedelta(minutes=1)
SIDES: tuple[Side, Side] = ("bullish", "bearish")


@dataclass(frozen=True, slots=True)
class EngineInput:
    t: datetime
    universe: Sequence[UniverseMember]
    day_context: Mapping[str, DayContext]
    candles_1m: Mapping[str, Sequence[Candle]]
    futures_1m: Mapping[str, Sequence[Candle]]
    previous: MarketSnapshot | None
    config: ScoringConfig
    mode: Literal["live", "replay"]


def finished_1m(candles: Iterable[Candle], t: datetime) -> tuple[Candle, ...]:
    """Finished 1-min candles at t, ascending; for duplicate ts the later item wins."""
    by_ts: dict[datetime, Candle] = {}
    for c in candles:
        if c.ts + ONE_MIN <= t:
            by_ts[c.ts] = c
    return tuple(by_ts[ts] for ts in sorted(by_ts))


@dataclass(frozen=True, slots=True)
class _Base:
    member: UniverseMember
    ctx: DayContext | None
    eq: tuple[Candle, ...]
    fut: tuple[Candle, ...]
    strength: StrengthResult | None
    adr: float | None  # valid (> 0) ADR or None
    pct_change: float | None

    @property
    def last(self) -> float | None:
        return self.eq[-1].close if self.eq else None

    @property
    def signed(self) -> float | None:
        if self.adr is None or self.strength is None:
            return None
        sign = {"bullish": 1.0, "bearish": -1.0, "choppy": 0.0}[self.strength.direction]
        return sign * self.strength.strength


@dataclass(frozen=True, slots=True)
class _Analysis:
    candles_5m: list[Candle]
    swings: list[SwingPoint]
    order_blocks: list[OrderBlock]
    active_zone: OrderBlock | None
    liquidity: list[LiquidityLevel]
    levels: ReferenceLevels
    vwap: VwapInfo
    vwap_series: list[tuple[datetime, float]]
    oi: OiInfo | None


@dataclass(frozen=True, slots=True)
class _Context:
    bases: dict[str, _Base]
    breadth: Breadth
    sector_scores: dict[str, float]
    universe_strengths: list[float]
    params: QualityParams


def _base(inp: EngineInput, m: UniverseMember) -> _Base:
    ctx = inp.day_context.get(m.symbol)
    eq = finished_1m(inp.candles_1m.get(m.equity.instrument_key, ()), inp.t)
    fut = finished_1m(inp.futures_1m.get(m.future.instrument_key, ()), inp.t) if m.future else ()
    adr = ctx.adr if ctx is not None and ctx.adr is not None and ctx.adr > 0 else None
    strength = compute_strength(eq, adr, inp.config.strength.k) if eq else None
    pct = None
    if eq and ctx is not None and ctx.prev_close:
        pct = (eq[-1].close - ctx.prev_close) / ctx.prev_close * 100
    return _Base(member=m, ctx=ctx, eq=eq, fut=fut, strength=strength, adr=adr, pct_change=pct)


def _exclusion(b: _Base) -> str | None:
    if not b.eq:
        return "no_data"
    if b.adr is None:
        return "no_adr"
    if b.pct_change is None:
        return "no_prev_close"
    return None


def _analyze(inp: EngineInput, b: _Base, direction: Side | None) -> _Analysis:
    cfg = inp.config
    symbol = b.member.symbol
    last = b.eq[-1].close
    c5 = aggregate_5m(b.eq, inp.t)
    swings = find_swings(c5, cfg.swings.n)
    blocks = detect_order_blocks(
        symbol, c5, swings, cfg.order_blocks.zone, cfg.order_blocks.avg_range_lookback
    )
    active = select_active_zone(blocks, direction)
    liquidity = compute_liquidity(
        symbol,
        c5,
        swings,
        b.adr,
        cfg.liquidity.equal_level_tolerance_adr,
        b.ctx.prev_high if b.ctx else None,
        b.ctx.prev_low if b.ctx else None,
        b.eq[0].ts,
    )
    levels = compute_reference_levels(
        direction, last, active, liquidity, swings, b.adr, cfg.levels.next_level_max_distance_adr
    )
    vwap, series = compute_vwap(b.eq, last, b.adr, b.member.equity.tick_size)
    oi = None
    if b.member.future is not None and b.ctx is not None:
        oi = classify_oi(
            b.member.future.trading_symbol,
            b.fut,
            b.ctx.prev_fut_close,
            b.ctx.prev_fut_oi,
            cfg.oi.min_abs_change_pct,
        )
    return _Analysis(c5, swings, blocks, active, liquidity, levels, vwap, series, oi)


def _quality(b: _Base, side: Side, a: _Analysis, ctx: _Context) -> Quality:
    assert b.strength is not None
    return compute_quality(
        direction=side,
        strength=b.strength.strength,
        universe_strengths=ctx.universe_strengths,
        majority=ctx.breadth.majority,
        sector_score=ctx.sector_scores.get(b.member.sector),
        last=b.eq[-1].close,
        active_zone=a.active_zone,
        adr=b.adr,
        room_to_risk=a.levels.room_to_risk,
        oi_label=a.oi.label if a.oi else None,
        params=ctx.params,
    )


def _build(inp: EngineInput) -> tuple[MarketSnapshot, _Context]:
    cfg = inp.config
    bases = [_base(inp, m) for m in sorted(inp.universe, key=lambda m: m.symbol)]
    breadth = compute_breadth(
        [
            BreadthItem(
                b.last, b.ctx.prev_close if b.ctx else None, b.strength.direction if b.strength else None
            )
            for b in bases
        ],
        cfg.breadth.mixed_band,
    )
    sectors = compute_sector_flow(
        [SectorItem(b.member.sector, b.signed, b.pct_change) for b in bases],
        cfg.sectors.leading_count,
        cfg.sectors.lagging_count,
    )
    excluded = {b.member.symbol: r for b in bases if (r := _exclusion(b)) is not None}
    context = _Context(
        bases={b.member.symbol: b for b in bases},
        breadth=breadth,
        sector_scores={s.sector: s.score for s in sectors},
        universe_strengths=[
            b.strength.strength for b in bases if b.adr is not None and b.strength is not None
        ],
        params=QualityParams.from_config(cfg.quality),
    )
    cands = [
        RankCandidate(
            b.member.symbol, b.strength.direction, b.strength.strength, b.pct_change, b.member.banned
        )
        for b in bases
        if b.member.symbol not in excluded and b.strength is not None and b.pct_change is not None
    ]
    boards: dict[Side, list[BoardRow]] = {}
    for side in SIDES:
        ranked = rank_side(
            cands,
            side,
            previous_ranks(inp.previous, side),
            cfg.board.size,
            cfg.board.highlight_top_n,
            cfg.board.exclude_banned,
        )
        rows: list[BoardRow] = []
        for rk in ranked:
            b = context.bases[rk.symbol]
            assert b.strength is not None and b.pct_change is not None
            a = _analyze(inp, b, side)
            rows.append(
                BoardRow(
                    rank=rk.rank,
                    rank_change=rk.rank_change,
                    new_in_top=rk.new_in_top,
                    symbol=b.member.symbol,
                    name=b.member.name,
                    sector=b.member.sector,
                    ltp=b.eq[-1].close,
                    pct_change=b.pct_change,
                    strength=b.strength.strength,
                    setup_label=a.oi.label if a.oi else None,
                    quality=_quality(b, side, a, context).total,
                    spark=[c.close for c in a.candles_5m],
                )
            )
        boards[side] = rows
    snapshot = MarketSnapshot(
        as_of=inp.t,
        mode=inp.mode,
        breadth=breadth,
        sectors=sectors,
        bullish=boards["bullish"],
        bearish=boards["bearish"],
        map=[
            MapPoint(
                symbol=b.member.symbol,
                sector=b.member.sector,
                direction=b.strength.direction if b.strength else "choppy",
                pct_change=b.pct_change,
                signed_strength=b.signed,
                banned=b.member.banned,
            )
            for b in bases
        ],
        banned=sorted(b.member.symbol for b in bases if b.member.banned),
        excluded=excluded,
    )
    return snapshot, context


def build_snapshot(inp: EngineInput) -> MarketSnapshot:
    return _build(inp)[0]


_EMPTY_LEVELS = ReferenceLevels(
    invalidation=None, next1=None, next2=None, next_source="none", room_to_risk=None
)
_EMPTY_VWAP = VwapInfo(vwap=None, relation="unknown", distance_pct=None, distance_adr=None)


def build_stock_detail(inp: EngineInput, symbol: str) -> StockDetail:
    if not any(m.symbol == symbol for m in inp.universe):
        raise KeyError(symbol)
    snapshot, context = _build(inp)
    b = context.bases[symbol]
    side: Side | None = None
    rank: int | None = None
    for s in SIDES:
        rows = snapshot.bullish if s == "bullish" else snapshot.bearish
        row = next((r for r in rows if r.symbol == symbol), None)
        if row is not None:
            side, rank = s, row.rank
    ctx = b.ctx
    common = {
        "as_of": inp.t,
        "symbol": symbol,
        "name": b.member.name,
        "sector": b.member.sector,
        "pct_change": b.pct_change,
        "adr": b.adr,
        "prev_day_high": ctx.prev_high if ctx else None,
        "prev_day_low": ctx.prev_low if ctx else None,
        "board": side,
        "board_rank": rank,
    }
    if not b.eq or b.strength is None:
        return StockDetail(
            **common,
            candles_1m=[],
            candles_5m=[],
            strength=None,
            vwap=_EMPTY_VWAP,
            vwap_series=[],
            swings=[],
            order_blocks=[],
            active_zone_id=None,
            liquidity=[],
            levels=_EMPTY_LEVELS,
            oi=None,
            quality=None,
            why=["No finished 1-minute candles yet for this stock."],
        )
    zone_dir: Side | None = side
    if zone_dir is None and b.strength.direction != "choppy":
        zone_dir = b.strength.direction
    a = _analyze(inp, b, zone_dir)
    return StockDetail(
        **common,
        candles_1m=[candle_out(c) for c in b.eq],
        candles_5m=[candle_out(c) for c in a.candles_5m],
        strength=b.strength,
        vwap=a.vwap,
        vwap_series=a.vwap_series,
        swings=a.swings,
        order_blocks=a.order_blocks,
        active_zone_id=a.active_zone.id if a.active_zone else None,
        liquidity=a.liquidity,
        levels=a.levels,
        oi=a.oi,
        quality=_quality(b, side, a, context) if side is not None else None,
        why=explain_stock(
            strength=b.strength,
            adr=b.adr,
            k=inp.config.strength.k,
            direction=zone_dir,
            active_zone=a.active_zone,
            levels=a.levels,
            vwap=a.vwap,
            oi=a.oi,
        ),
    )
