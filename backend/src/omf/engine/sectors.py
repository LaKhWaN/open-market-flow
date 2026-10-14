"""Sector flow (spec §5.5, contracts §9 rule 5)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from omf.engine.types import SectorFlow


@dataclass(frozen=True, slots=True)
class SectorItem:
    sector: str
    signed_strength: float | None  # None when the stock has no valid ADR
    pct_change: float | None


def compute_sector_flow(
    items: Sequence[SectorItem], leading_count: int, lagging_count: int
) -> list[SectorFlow]:
    groups: dict[str, list[SectorItem]] = {}
    for it in items:
        groups.setdefault(it.sector, []).append(it)
    rows: list[tuple[str, float, float, int]] = []
    for sector, members in groups.items():
        strengths = [m.signed_strength for m in members if m.signed_strength is not None]
        pcts = [m.pct_change for m in members if m.pct_change is not None]
        score = sum(strengths) / len(strengths) if strengths else 0.0
        avg_pct = sum(pcts) / len(pcts) if pcts else 0.0
        rows.append((sector, score, avg_pct, len(members)))
    rows.sort(key=lambda r: (-r[1], r[0]))
    n = len(rows)
    leading = {r[0] for r in rows[:leading_count] if r[1] > 0}
    lagging = {r[0] for r in rows[max(0, n - lagging_count) :] if r[1] < 0}
    return [
        SectorFlow(
            sector=sector,
            score=score,
            avg_pct_change=avg_pct,
            count=count,
            rank=i,
            tag="leading" if sector in leading else "lagging" if sector in lagging else "neutral",
        )
        for i, (sector, score, avg_pct, count) in enumerate(rows, start=1)
    ]
