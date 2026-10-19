"""Rule-generated 'Why it's here' text (spec §4.2). Neutral, analytical wording only (spec §4.6, §9.2)."""

from __future__ import annotations

import re

from omf.engine.types import OiInfo, OrderBlock, ReferenceLevels, Side, StrengthResult, VwapInfo, price_digits

BANNED_WORDS = re.compile(
    r"\b(buy|buying|sell|selling|target|targets|sure-shot|recommend\w*|institutional)\b", re.IGNORECASE
)

_OI_TEXT = {
    "long_buildup": "long build-up",
    "short_buildup": "short build-up",
    "short_covering": "short covering",
    "long_unwinding": "long unwinding",
}


def fmt_mult(x: float) -> str:
    s = f"{x:.1f}"
    return s[:-2] if s.endswith(".0") else s


def fmt_price(value: float) -> str:
    return f"{value:.{price_digits()}f}"


def _move_sentence(s: StrengthResult, adr: float | None) -> str:
    if s.direction == "choppy":
        where = "above" if s.last > s.open else "below" if s.last < s.open else "at"
        return (
            f"No one-sided move yet: up-excursion {fmt_price(s.up_excursion)}, "
            f"down-excursion {fmt_price(s.down_excursion)}, price {where} the open."
        )
    pct = abs(s.last - s.open) / s.open * 100
    bullish = s.direction == "bullish"
    lead, other = (s.up_excursion, s.down_excursion) if bullish else (s.down_excursion, s.up_excursion)
    lead_name, other_name = ("up", "down") if bullish else ("down", "up")
    ratio = (
        f"no {other_name}-excursion"
        if other == 0
        else f"{lead_name}-excursion {fmt_mult(lead / other)}× {other_name}-excursion"
    )
    size = (
        f"{fmt_mult(s.strength)}× its average daily range"
        if adr is not None and adr > 0
        else "average daily range unavailable"
    )
    return f"{'Up' if bullish else 'Down'} {pct:.1f}% from open, {size}, move is one-sided ({ratio})."


def _zone_sentences(direction: Side, zone: OrderBlock | None) -> list[str]:
    if zone is None:
        return [f"No active {direction} order block."]
    bullish = direction == "bullish"
    out = [
        f"{'Bullish' if bullish else 'Bearish'} order block {fmt_price(zone.zone_low)}–{fmt_price(zone.zone_high)} "
        f"formed {zone.formed_at:%H:%M} after a 5-min close {'above' if bullish else 'below'} {fmt_price(zone.broken_swing_price)}."
    ]
    if zone.state == "tested":
        out.append("Price has traded into the zone since it formed.")
    edge = zone.zone_low if bullish else zone.zone_high
    out.append(f"Invalidated on a 5-min close {'below' if bullish else 'above'} {fmt_price(edge)}.")
    return out


def _levels_sentence(levels: ReferenceLevels) -> str | None:
    values = [fmt_price(x) for x in (levels.next1, levels.next2) if x is not None]
    if not values:
        return None
    noun = "levels" if len(values) > 1 else "level"
    room = f" (room-to-risk {levels.room_to_risk:.1f})" if levels.room_to_risk is not None else ""
    return f"Next reference {noun}: {', '.join(values)}{room}."


def _vwap_sentence(v: VwapInfo) -> str | None:
    if v.vwap is None or v.relation == "unknown" or v.distance_pct is None:
        return None
    if v.relation == "at":
        return f"Price is at VWAP {fmt_price(v.vwap)}."
    adr_part = f" ({abs(v.distance_adr):.1f} ADR)" if v.distance_adr is not None else ""
    return f"Price is {abs(v.distance_pct):.2f}% {v.relation} VWAP{adr_part}."


def _oi_sentence(oi: OiInfo) -> str:
    if oi.label == "no_clear_signal":
        return "Futures: no clear OI signal."
    return f"Futures: {_OI_TEXT[oi.label]} (OI {oi.oi_change_pct:+.1f}%, futures price {oi.fut_price_change_pct:+.1f}%)."


def explain_stock(
    *,
    strength: StrengthResult,
    adr: float | None,
    k: float,
    direction: Side | None,
    active_zone: OrderBlock | None,
    levels: ReferenceLevels,
    vwap: VwapInfo,
    oi: OiInfo | None,
) -> list[str]:
    """`k` is accepted so callers pass the live config; the choppy sentence reports raw excursions instead."""
    del k
    out = [_move_sentence(strength, adr)]
    if direction is not None:
        out.extend(_zone_sentences(direction, active_zone))
        lvl = _levels_sentence(levels)
        if lvl:
            out.append(lvl)
    v = _vwap_sentence(vwap)
    if v:
        out.append(v)
    if oi is not None:
        out.append(_oi_sentence(oi))
    return out
