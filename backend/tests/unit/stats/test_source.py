from datetime import date
from pathlib import Path

import pytest

from omf.stats.source import RecordingReadError, list_recording_days, load_recorded_day, recording_fingerprint
from omf.stats.types import BoardSides, RecordedMember
from tests.fixtures.synthetic import SESSION_DATE, ts
from tests.unit.engine import ob_series as S
from tests.unit.stats.helpers import expand_5m_to_1m, snap, write_recording

AAA = RecordedMember(symbol="AAA", sector="Banks", equity_key="NSE_EQ|AAA")


def _candles():  # type: ignore[no-untyped-def]
    return expand_5m_to_1m(AAA.equity_key, S.BASE)


def test_round_trip(tmp_path: Path) -> None:
    day_dir = write_recording(tmp_path, SESSION_DATE, [AAA], _candles(), [snap("10:05", bullish=["AAA"])])
    day = load_recorded_day(day_dir)
    assert day.session_date == SESSION_DATE
    assert day.members == (AAA,)
    assert list(day.candles_1m[AAA.equity_key]) == _candles()
    assert day.boards == {ts("10:05"): BoardSides(bullish=frozenset({"AAA"}), bearish=frozenset())}


def test_flat_meta_style(tmp_path: Path) -> None:
    day_dir = write_recording(tmp_path, SESSION_DATE, [AAA], _candles(), meta_style="flat")
    assert load_recorded_day(day_dir).members == (AAA,)


def test_truncated_snapshot_line_is_skipped(tmp_path: Path) -> None:
    day_dir = write_recording(tmp_path, SESSION_DATE, [AAA], _candles(), [snap("10:05"), snap("10:06")])
    with (day_dir / "snapshots.jsonl").open("a", encoding="utf-8") as fh:
        fh.write('{"as_of": "2026-01-05T10:07')  # crash mid-write
    assert sorted(load_recorded_day(day_dir).boards) == [ts("10:05"), ts("10:06")]


def test_missing_snapshots_gives_empty_boards(tmp_path: Path) -> None:
    day_dir = write_recording(tmp_path, SESSION_DATE, [AAA], _candles(), snapshots=None)
    assert load_recorded_day(day_dir).boards == {}


def test_missing_candles(tmp_path: Path) -> None:
    day_dir = write_recording(tmp_path, SESSION_DATE, [AAA], _candles())
    (day_dir / "candles_1m.parquet").unlink()
    with pytest.raises(RecordingReadError, match="missing candles_1m.parquet"):
        load_recorded_day(day_dir)


def test_corrupt_candles(tmp_path: Path) -> None:
    day_dir = write_recording(tmp_path, SESSION_DATE, [AAA], _candles())
    (day_dir / "candles_1m.parquet").write_bytes(b"not a parquet file")
    with pytest.raises(RecordingReadError, match="unreadable candles_1m.parquet"):
        load_recorded_day(day_dir)


@pytest.mark.parametrize(
    ("meta", "message"),
    [
        ("{", "unreadable meta.json"),
        ('{"session_date": "2026-01-05"}', "no universe list"),
        ('{"universe": [{"symbol": "AAA"}]}', "universe entry 0"),
    ],
)
def test_bad_meta(tmp_path: Path, meta: str, message: str) -> None:
    day_dir = write_recording(tmp_path, SESSION_DATE, [AAA], _candles())
    (day_dir / "meta.json").write_text(meta, encoding="utf-8")
    with pytest.raises(RecordingReadError, match=message):
        load_recorded_day(day_dir)


def test_list_recording_days(tmp_path: Path) -> None:
    for name in ("2026-01-02", "2026-01-05", "2026-01-06", "notes", "2026-13-01"):
        (tmp_path / name).mkdir()
    (tmp_path / "2026-01-07").write_text("a file, not a directory", encoding="utf-8")
    days = list_recording_days(tmp_path, date(2026, 1, 5), date(2026, 1, 7))
    assert [d for d, _ in days] == [date(2026, 1, 5), date(2026, 1, 6)]
    assert days[0][1] == tmp_path / "2026-01-05"
    assert list_recording_days(tmp_path / "missing", date(2026, 1, 1), date(2026, 1, 31)) == []


def test_fingerprint_changes_when_recording_grows(tmp_path: Path) -> None:
    day_dir = write_recording(tmp_path, SESSION_DATE, [AAA], _candles(), [snap("10:05")])
    before = recording_fingerprint(day_dir)
    assert len(before) == 16 and recording_fingerprint(day_dir) == before
    with (day_dir / "snapshots.jsonl").open("a", encoding="utf-8") as fh:
        fh.write('{"as_of": "2026-01-05T10:06:00+05:30", "bullish": [], "bearish": []}\n')
    assert recording_fingerprint(day_dir) != before
