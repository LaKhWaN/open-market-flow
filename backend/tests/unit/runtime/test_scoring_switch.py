from pathlib import Path

from omf.config.loader import config_hash
from omf.config.schema import ScoringConfig, StrengthConfig
from omf.recorder.config_changes import (
    CONFIG_CHANGES_FILE,
    ScoringChange,
    append_scoring_changes,
    read_scoring_changes,
)
from omf.runtime.scoring_switch import ScoringSwitch, ScoringTimeline
from tests.fixtures.synthetic import ts

OLD = ScoringConfig()
NEW = ScoringConfig(strength=StrengthConfig(k=3.0))
H_OLD, H_NEW = config_hash(OLD), config_hash(NEW)


def test_first_minute_records_initial_config() -> None:
    switch = ScoringSwitch(OLD, H_OLD)
    assert switch.for_minute(ts("09:16")) == (OLD, H_OLD)
    assert switch.drain_changes() == [ScoringChange(ts("09:16"), H_OLD, OLD)]
    assert switch.drain_changes() == []


def test_schedule_applies_from_next_minute() -> None:
    switch = ScoringSwitch(OLD, H_OLD)
    switch.for_minute(ts("10:30"))
    switch.drain_changes()
    switch.schedule(NEW, H_NEW)  # arrives during minute 10:30
    assert switch.for_minute(ts("10:31")) == (NEW, H_NEW)
    assert switch.for_minute(ts("10:32")) == (NEW, H_NEW)
    assert switch.drain_changes() == [ScoringChange(ts("10:31"), H_NEW, NEW)]


def test_same_config_or_last_of_many_schedules() -> None:
    switch = ScoringSwitch(OLD, H_OLD)
    switch.for_minute(ts("09:16"))
    switch.drain_changes()
    switch.schedule(OLD, H_OLD)
    switch.for_minute(ts("09:17"))
    assert switch.drain_changes() == []
    switch.schedule(NEW, H_NEW)
    switch.schedule(OLD, H_OLD)  # user reverted before the minute closed
    assert switch.for_minute(ts("09:18")) == (OLD, H_OLD)
    assert switch.drain_changes() == []


def test_changes_file_round_trip_and_truncated_line(tmp_path: Path) -> None:
    changes = [ScoringChange(ts("09:16"), H_OLD, OLD), ScoringChange(ts("10:31"), H_NEW, NEW)]
    append_scoring_changes(tmp_path, changes[:1])
    append_scoring_changes(tmp_path, changes[1:])
    append_scoring_changes(tmp_path, [])
    with (tmp_path / CONFIG_CHANGES_FILE).open("a", encoding="utf-8") as fh:
        fh.write('{"effective_from": "2026-01-05T11:')  # crash mid-write
    assert read_scoring_changes(tmp_path) == changes
    assert read_scoring_changes(tmp_path / "missing") == []


def test_timeline_picks_latest_change_at_or_before_t(tmp_path: Path) -> None:
    append_scoring_changes(
        tmp_path, [ScoringChange(ts("09:16"), H_OLD, OLD), ScoringChange(ts("10:31"), H_NEW, NEW)]
    )
    timeline = ScoringTimeline.load(tmp_path)
    assert timeline is not None
    assert timeline.for_minute(ts("09:16")) == (OLD, H_OLD)
    assert timeline.for_minute(ts("10:30")) == (OLD, H_OLD)
    assert timeline.for_minute(ts("10:31")) == (NEW, H_NEW)
    assert timeline.for_minute(ts("15:30")) == (NEW, H_NEW)
    assert timeline.drain_changes() == []


def test_timeline_before_first_change_uses_first() -> None:
    timeline = ScoringTimeline([ScoringChange(ts("09:20"), H_OLD, OLD)])
    assert timeline.for_minute(ts("09:16")) == (OLD, H_OLD)


def test_timeline_load_without_file(tmp_path: Path) -> None:
    assert ScoringTimeline.load(tmp_path) is None
