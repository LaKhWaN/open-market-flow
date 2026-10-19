"""Market breadth (spec §5.4, contracts §9 rule 4)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from omf.engine.types import Breadth, price_digits
from omf.models import Direction


@dataclass(frozen=True, slots=True)
class BreadthItem:
    last: float | None
    prev_close: float | None
    direction: Direction | None


def _majority(up: int, down: int, mixed_band: float) -> Literal["up", "down", "mixed"]:
    total = up + down
    if total == 0:
        return "mixed"
    if up > down and (up - down) / total >= mixed_band:
        return "up"
    if down > up and (down - up) / total >= mixed_band:
        return "down"
    return "mixed"


def compute_breadth(items: Sequence[BreadthItem], mixed_band: float) -> Breadth:
    up = down = unchanged = 0
    dirs = {"bullish": 0, "bearish": 0, "choppy": 0}
    for it in items:
        if it.last is not None and it.prev_close is not None:
            last, prev = round(it.last, price_digits()), round(it.prev_close, price_digits())
            if last > prev:
                up += 1
            elif last < prev:
                down += 1
            else:
                unchanged += 1
        if it.direction is not None:
            dirs[it.direction] += 1
    return Breadth(
        up=up,
        down=down,
        unchanged=unchanged,
        bullish=dirs["bullish"],
        bearish=dirs["bearish"],
        choppy=dirs["choppy"],
        majority=_majority(up, down, mixed_band),
    )
