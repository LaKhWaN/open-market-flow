"""Pydantic mirrors of the domain dataclasses, used for meta.json and prepared-day files."""

from __future__ import annotations

from dataclasses import fields
from datetime import date

from pydantic import BaseModel, ConfigDict

from omf.models import DayContext, Instrument, InstrumentType, Segment, UniverseMember


class _Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class InstrumentRecord(_Record):
    instrument_key: str
    symbol: str
    trading_symbol: str
    name: str
    segment: Segment
    instrument_type: InstrumentType
    lot_size: int
    tick_size: float
    expiry: date | None
    underlying_key: str | None

    @classmethod
    def of(cls, instrument: Instrument) -> InstrumentRecord:
        return cls.model_validate({f.name: getattr(instrument, f.name) for f in fields(instrument)})

    def to_model(self) -> Instrument:
        return Instrument(**self.model_dump())


class MemberRecord(_Record):
    symbol: str
    name: str
    sector: str
    equity: InstrumentRecord
    future: InstrumentRecord | None
    banned: bool

    @classmethod
    def of(cls, member: UniverseMember) -> MemberRecord:
        return cls(
            symbol=member.symbol,
            name=member.name,
            sector=member.sector,
            equity=InstrumentRecord.of(member.equity),
            future=InstrumentRecord.of(member.future) if member.future is not None else None,
            banned=member.banned,
        )

    def to_model(self) -> UniverseMember:
        return UniverseMember(
            symbol=self.symbol,
            name=self.name,
            sector=self.sector,
            equity=self.equity.to_model(),
            future=self.future.to_model() if self.future is not None else None,
            banned=self.banned,
        )


class DayContextRecord(_Record):
    symbol: str
    session_date: date
    adr: float | None
    adr_sessions_used: int
    prev_close: float | None
    prev_high: float | None
    prev_low: float | None
    prev_fut_close: float | None
    prev_fut_oi: float | None
    warnings: tuple[str, ...]
    avg_daily_volume: float | None = None  # absent in recordings made before 2026-10-15

    @classmethod
    def of(cls, ctx: DayContext) -> DayContextRecord:
        return cls.model_validate({f.name: getattr(ctx, f.name) for f in fields(ctx)})

    def to_model(self) -> DayContext:
        return DayContext(**self.model_dump())
