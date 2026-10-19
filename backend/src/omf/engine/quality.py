"""Setup-quality score (spec §5.12, contracts §9 rule 14). Transparent weighted composite, 0–100."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from omf.engine.explain import fmt_price
from omf.engine.types import OiLabel, OrderBlock, Quality, QualityComponent, Side


@dataclass(frozen=True, slots=True)
class QualityParams:
    weights: Mapping[str, float]
    sector_full_scale: float
    zone_proximity_max_adr: float
    room_to_risk_floor: float
    room_to_risk_cap: float

    @classmethod
    def from_config(cls, q: Any) -> QualityParams:
        w = q.weights
        weights = dict(w) if isinstance(w, Mapping) else dict(w.model_dump())
        return cls(
            weights=weights,
            sector_full_scale=q.sector_full_scale,
            zone_proximity_max_adr=q.zone_proximity_max_adr,
            room_to_risk_floor=q.room_to_risk_floor,
            room_to_risk_cap=q.room_to_risk_cap,
        )


def strength_percentile(strength: float, universe: Sequence[float]) -> float:
    if not universe:
        return 0.0
    return sum(1 for s in universe if s <= strength) / len(universe)


def market_alignment(direction: Side, majority: str) -> float:
    if majority == "mixed":
        return 0.5
    aligned = (direction == "bullish" and majority == "up") or (direction == "bearish" and majority == "down")
    return 1.0 if aligned else 0.0


def sector_alignment(direction: Side, score: float | None, full_scale: float) -> float:
    if score is None or score == 0:
        return 0.0
    if (score > 0) != (direction == "bullish"):
        return 0.0
    return min(1.0, abs(score) / full_scale)


def zone_proximity(last: float, zone: OrderBlock | None, adr: float | None, max_adr: float) -> float:
    if zone is None:
        return 0.0
    if zone.zone_low <= last <= zone.zone_high:
        return 1.0
    if adr is None or adr <= 0:
        return 0.0
    dist = zone.zone_low - last if last < zone.zone_low else last - zone.zone_high
    return max(0.0, 1.0 - dist / (max_adr * adr))


def room_to_risk_value(r: float | None, floor: float, cap: float) -> float:
    if r is None:
        return 0.0
    return min(1.0, max(0.0, (r - floor) / (cap - floor)))


def oi_confirmation(direction: Side, label: OiLabel | None) -> float:
    agree = {"bullish": ("long_buildup", "short_covering"), "bearish": ("short_buildup", "long_unwinding")}
    return 1.0 if label in agree[direction] else 0.0


def compute_quality(
    *,
    direction: Side,
    strength: float,
    universe_strengths: Sequence[float],
    majority: str,
    sector_score: float | None,
    last: float,
    active_zone: OrderBlock | None,
    adr: float | None,
    room_to_risk: float | None,
    oi_label: OiLabel | None,
    params: QualityParams,
) -> Quality:
    pct = strength_percentile(strength, universe_strengths)
    zone_v = zone_proximity(last, active_zone, adr, params.zone_proximity_max_adr)
    if active_zone is None:
        zone_note = "no active zone"
    elif zone_v == 1.0:
        zone_note = "price inside active zone"
    else:
        zone_note = f"active zone {fmt_price(active_zone.zone_low)}–{fmt_price(active_zone.zone_high)}"
    parts: list[tuple[str, float, str]] = [
        ("strength", pct, f"strength percentile {pct:.2f} in today's universe"),
        ("market_alignment", market_alignment(direction, majority), f"breadth majority {majority}"),
        (
            "sector_alignment",
            sector_alignment(direction, sector_score, params.sector_full_scale),
            f"sector score {sector_score:+.2f}" if sector_score is not None else "sector score unavailable",
        ),
        ("zone_proximity", zone_v, zone_note),
        (
            "room_to_risk",
            room_to_risk_value(room_to_risk, params.room_to_risk_floor, params.room_to_risk_cap),
            f"room-to-risk {room_to_risk:.2f}" if room_to_risk is not None else "room-to-risk unavailable",
        ),
        (
            "oi_confirmation",
            oi_confirmation(direction, oi_label),
            f"OI label {oi_label}" if oi_label is not None else "OI unavailable",
        ),
    ]
    components = [
        QualityComponent(
            name=name,
            value=value,
            weight=params.weights[name],
            contribution=100 * params.weights[name] * value,
            note=note,
        )
        for name, value, note in parts
    ]
    total = 100 * sum(params.weights[name] * value for name, value, _ in parts)
    return Quality(total=total, components=components)
