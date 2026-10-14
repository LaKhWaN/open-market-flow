"""Synthetic RecordingMeta for recorder tests (no market data)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, time

from omf.config.schema import ScoringConfig
from omf.recorder.meta import RecordingMeta
from omf.recorder.records import DayContextRecord, MemberRecord
from omf.timeutil import at
from tests.fixtures.synthetic import SESSION_DATE, make_day_context, make_member


def make_meta(
    session_date: date = SESSION_DATE,
    *,
    symbols: Sequence[str] = ("AAA", "BBB"),
    backfilled_until: datetime | None = None,
    record_ticks: bool = True,
) -> RecordingMeta:
    members = [make_member(s) for s in symbols]
    return RecordingMeta(
        session_date=session_date,
        session_open=at(session_date, time(9, 15)),
        session_close=at(session_date, time(15, 30)),
        grace_seconds=2.0,
        broker="fake",
        app_version="0.1.0",
        scoring_hash="0" * 16,
        app_hash="1" * 16,
        scoring=ScoringConfig().model_dump(mode="json"),
        universe=[MemberRecord.of(m) for m in members],
        day_context=[DayContextRecord.of(make_day_context(s, session_date=session_date)) for s in symbols],
        ban_list_source="disabled",
        started_at=at(session_date, time(9, 0)),
        backfilled_until=backfilled_until,
        record_ticks=record_ticks,
    )
