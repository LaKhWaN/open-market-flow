"""Build the F&O universe: every NSE equity with an unexpired stock future (spec §5.1)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from omf.models import Instrument, UniverseMember
from omf.reference.sectors import UNCLASSIFIED, sector_for

Rollover = Literal["on_expiry_day", "day_after_expiry"]


@dataclass(frozen=True, slots=True)
class UniverseBuild:
    members: list[UniverseMember]
    warnings: list[str] = field(default_factory=list)


def select_current_future(
    futures: Sequence[Instrument], session_date: date, rollover: Rollover
) -> Instrument | None:
    def is_live(future: Instrument) -> bool:
        if future.expiry is None:
            return False
        if rollover == "on_expiry_day":
            return future.expiry > session_date
        return future.expiry >= session_date

    live = sorted((f for f in futures if is_live(f)), key=lambda f: (f.expiry, f.instrument_key))
    return live[0] if live else None


def build_fx_universe(instruments: Sequence[Instrument], symbols: Sequence[str]) -> UniverseBuild:
    """The configured forex pairs in configured order (exact symbol match); sector = base currency."""
    by_symbol = {i.symbol: i for i in instruments if i.segment == "FX"}
    members = [
        UniverseMember(
            symbol=s,
            name=by_symbol[s].name,
            sector="METALS" if s.startswith(("XAU", "XAG")) else s[:3],
            equity=by_symbol[s],
            future=None,
            banned=False,
        )
        for s in symbols
        if s in by_symbol
    ]
    missing = [s for s in symbols if s not in by_symbol]
    warnings = [f"symbols not offered by this broker: {', '.join(missing)}"] if missing else []
    return UniverseBuild(members, warnings)


def build_universe(
    instruments: Sequence[Instrument],
    session_date: date,
    *,
    sectors: Mapping[str, str],
    banned: frozenset[str],
    rollover: Rollover,
) -> UniverseBuild:
    equities = {i.instrument_key: i for i in instruments if i.segment == "NSE_EQ"}
    futures_by_underlying: dict[str, list[Instrument]] = {}
    for inst in instruments:
        if inst.segment == "NSE_FO" and inst.underlying_key:
            futures_by_underlying.setdefault(inst.underlying_key, []).append(inst)

    members: list[UniverseMember] = []
    warnings: list[str] = []
    for underlying_key in sorted(futures_by_underlying):
        equity = equities.get(underlying_key)
        if equity is None:
            warnings.append(f"future underlying {underlying_key} not found among NSE equities; skipped")
            continue
        future = select_current_future(futures_by_underlying[underlying_key], session_date, rollover)
        if future is None:
            warnings.append(f"{equity.symbol}: no unexpired future on {session_date.isoformat()}; skipped")
            continue
        members.append(
            UniverseMember(
                symbol=equity.symbol,
                name=equity.name,
                sector=sector_for(equity.symbol, sectors),
                equity=equity,
                future=future,
                banned=equity.symbol in banned,
            )
        )
    members.sort(key=lambda m: m.symbol)
    unclassified = [m.symbol for m in members if m.sector == UNCLASSIFIED]
    if unclassified:
        warnings.append(
            f"{len(unclassified)} stocks missing from data/sectors.csv (shown as {UNCLASSIFIED}): "
            + ", ".join(unclassified)
        )
    return UniverseBuild(members, warnings)
