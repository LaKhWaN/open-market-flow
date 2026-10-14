"""Bullish/bearish board ranking (spec §5.3, contracts §9 rule 3)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from omf.engine.types import MarketSnapshot, Side
from omf.models import Direction


@dataclass(frozen=True, slots=True)
class RankCandidate:
    symbol: str
    direction: Direction
    strength: float
    pct_change: float
    banned: bool


@dataclass(frozen=True, slots=True)
class Ranked:
    symbol: str
    rank: int
    rank_change: int | None  # positive = moved up
    new_in_top: bool


def rank_side(
    cands: Sequence[RankCandidate],
    side: Side,
    prev_ranks: Mapping[str, int],
    size: int,
    highlight_top_n: int,
    exclude_banned: bool,
) -> list[Ranked]:
    eligible = [c for c in cands if c.direction == side and not (exclude_banned and c.banned)]
    eligible.sort(key=lambda c: (-c.strength, -abs(c.pct_change), c.symbol))
    out: list[Ranked] = []
    for rank, c in enumerate(eligible[:size], start=1):
        prev = prev_ranks.get(c.symbol)
        out.append(
            Ranked(
                symbol=c.symbol,
                rank=rank,
                rank_change=None if prev is None else prev - rank,
                new_in_top=rank <= highlight_top_n and (prev is None or prev > highlight_top_n),
            )
        )
    return out


def previous_ranks(snapshot: MarketSnapshot | None, side: Side) -> dict[str, int]:
    if snapshot is None:
        return {}
    rows = snapshot.bullish if side == "bullish" else snapshot.bearish
    return {r.symbol: r.rank for r in rows}
