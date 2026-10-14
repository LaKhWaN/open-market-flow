"""Zone statistics for a date range of complete recorded sessions."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from omf.config.schema import ScoringConfig
from omf.stats.cache import ZoneStatsCache
from omf.stats.source import RecordingReadError, list_recording_days, load_recorded_day, recording_fingerprint
from omf.stats.types import SkippedDayOut, ZoneOutcome, ZoneStatsOut
from omf.stats.zone_stats import aggregate_outcomes, zone_outcomes

NOTE = (
    "Counts describe order-block zones in your own recorded sessions, re-evaluated with the current scoring "
    "parameters. Hold rate = held / (held + invalidated), with a 95% Wilson interval. These figures describe "
    "past sessions only and are not a forecast of future price behaviour."
)
INCOMPLETE = "session not complete yet; counted from the next day"


def compute_zone_stats(
    *,
    recordings_dir: Path,
    cache: ZoneStatsCache,
    scoring: ScoringConfig,
    scoring_hash: str,
    start: date,
    end: date,
    today: date,
    min_sample: int,
) -> ZoneStatsOut:
    outcomes: list[ZoneOutcome] = []
    skipped: list[SkippedDayOut] = []
    sessions = 0
    for session_date, day_dir in list_recording_days(recordings_dir, start, end):
        if session_date >= today:
            skipped.append(SkippedDayOut(session_date=session_date, reason=INCOMPLETE))
            continue
        fingerprint = recording_fingerprint(day_dir)
        day_outcomes = cache.get(session_date, scoring_hash, fingerprint)
        if day_outcomes is None:
            try:
                day = load_recorded_day(day_dir)
            except RecordingReadError as exc:
                skipped.append(SkippedDayOut(session_date=session_date, reason=str(exc)))
                continue
            day_outcomes = zone_outcomes(day, scoring)
            cache.put(session_date, scoring_hash, fingerprint, day_outcomes)
        sessions += 1
        outcomes.extend(day_outcomes)
    return ZoneStatsOut(
        from_date=start,
        to_date=end,
        sessions=sessions,
        zones=len(outcomes),
        config_hash=scoring_hash,
        min_sample=min_sample,
        rows=aggregate_outcomes(outcomes, min_sample),
        skipped=skipped,
        note=NOTE,
    )
