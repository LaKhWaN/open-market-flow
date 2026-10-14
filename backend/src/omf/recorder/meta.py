"""meta.json: everything replay needs to reproduce a session exactly (universe, day context,
scoring config, session window, grace, backfill boundary)."""

from __future__ import annotations

import os
from datetime import date, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from omf import __version__
from omf.config.schema import ScoringConfig
from omf.market_calendar.calendar import REGULAR, SessionWindow
from omf.models import DayContext, UniverseMember
from omf.recorder.layout import TMP_SUFFIX, RecordingError
from omf.recorder.records import DayContextRecord, MemberRecord
from omf.timeutil import ensure_ist

if TYPE_CHECKING:
    from omf.config.loader import LoadedConfig
    from omf.prepare import PreparedDay


class RecordingMeta(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    format_version: Literal[1] = 1
    session_date: date
    session_open: datetime
    session_close: datetime
    session_name: str = REGULAR
    grace_seconds: float
    broker: str
    app_version: str
    scoring_hash: str
    app_hash: str
    scoring: dict[str, Any]
    universe: list[MemberRecord]
    day_context: list[DayContextRecord]
    ban_list_source: str
    started_at: datetime
    backfilled_until: datetime | None = None
    record_ticks: bool = True
    # "history": rebuilt after the fact from 1-minute candles by `omf backfill-day` (no ticks).
    source: Literal["live", "history"] = "live"
    warnings: list[str] = Field(default_factory=list)

    def members(self) -> list[UniverseMember]:
        return [record.to_model() for record in self.universe]

    def contexts(self) -> dict[str, DayContext]:
        return {record.symbol: record.to_model() for record in self.day_context}

    def session_window(self) -> SessionWindow:
        return SessionWindow(
            self.session_date,
            ensure_ist(self.session_open),
            ensure_ist(self.session_close),
            None,
            self.session_name,
        )

    def scoring_config(self) -> ScoringConfig:
        return ScoringConfig.model_validate(self.scoring)

    @classmethod
    def from_prepared(
        cls,
        prepared: PreparedDay,
        cfg: LoadedConfig,
        *,
        broker: str,
        started_at: datetime,
        app_version: str = __version__,
    ) -> RecordingMeta:
        session = prepared.session
        return cls(
            session_date=prepared.session_date,
            session_open=session.open,
            session_close=session.close,
            session_name=session.name,
            grace_seconds=cfg.app.session.engine_delay_seconds,
            broker=broker,
            app_version=app_version,
            scoring_hash=cfg.scoring_hash,
            app_hash=cfg.app_hash,
            scoring=cfg.scoring.model_dump(mode="json"),
            universe=[MemberRecord.of(m) for m in prepared.universe],
            day_context=[DayContextRecord.of(prepared.day_context[m.symbol]) for m in prepared.universe],
            ban_list_source=prepared.ban_list.source,
            started_at=started_at,
            record_ticks=cfg.app.recording.ticks,
            warnings=list(prepared.warnings),
        )


def write_meta(path: Path, meta: RecordingMeta) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + TMP_SUFFIX)
    tmp.write_text(meta.model_dump_json(indent=2), encoding="utf-8")
    os.replace(tmp, path)


def read_meta(path: Path) -> RecordingMeta:
    try:
        return RecordingMeta.model_validate_json(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise RecordingError(f"no recording metadata at {path}") from None
    except ValidationError as exc:
        raise RecordingError(
            f"{path} is not a valid recording meta: {exc.error_count()} problem(s)"
        ) from None
