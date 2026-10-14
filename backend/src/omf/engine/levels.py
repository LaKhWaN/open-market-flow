"""Reference levels (spec §5.9, contracts §9 rule 11). Numbers only, no advice."""

from __future__ import annotations

from collections.abc import Sequence

from omf.engine.types import LiquidityLevel, OrderBlock, ReferenceLevels, Side, SwingPoint

_NONE = ReferenceLevels(invalidation=None, next1=None, next2=None, next_source="none", room_to_risk=None)


def compute_reference_levels(
    direction: Side | None,
    last: float,
    active_zone: OrderBlock | None,
    liquidity: Sequence[LiquidityLevel],
    swings: Sequence[SwingPoint],
    adr: float | None,
    max_distance_adr: float,
) -> ReferenceLevels:
    if direction is None or active_zone is None:
        return _NONE
    bullish = direction == "bullish"
    invalidation = active_zone.zone_low if bullish else active_zone.zone_high
    max_dist = max_distance_adr * adr if adr is not None and adr > 0 else float("inf")
    side = "above" if bullish else "below"

    def beyond(price: float) -> bool:
        return price > last if bullish else price < last

    liq = sorted(
        {
            lv.price
            for lv in liquidity
            if lv.side == side
            and lv.swept_at is None
            and beyond(lv.price)
            and abs(lv.price - last) <= max_dist
        },
        reverse=not bullish,
    )
    source = "liquidity"
    candidates = liq
    if not candidates:
        kind = "high" if bullish else "low"
        candidates = sorted(
            {s.price for s in swings if s.kind == kind and beyond(s.price)}, reverse=not bullish
        )
        source = "swing"
    if not candidates:
        return ReferenceLevels(
            invalidation=invalidation, next1=None, next2=None, next_source="none", room_to_risk=None
        )
    next1 = candidates[0]
    next2 = candidates[1] if len(candidates) > 1 else None
    risk = last - invalidation if bullish else invalidation - last
    room = abs(next1 - last) / risk if risk > 0 else None
    return ReferenceLevels(
        invalidation=invalidation,
        next1=next1,
        next2=next2,
        next_source=source,
        room_to_risk=room,
    )
