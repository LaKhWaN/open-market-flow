import json
from datetime import timedelta
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from omf.recorder.arrow import table_to_candles, table_to_ticks
from omf.recorder.layout import RecordingPaths, list_recordings, next_part_path
from omf.recorder.meta import read_meta
from omf.recorder.writer import RecordingWriter
from tests.fixtures.recording import make_meta
from tests.fixtures.synthetic import SESSION_DATE, make_1m_series, make_tick, ts


def test_meta_written_and_round_trips(tmp_path: Path) -> None:
    meta = make_meta()
    with RecordingWriter(tmp_path, meta) as writer:
        assert writer.paths.day_dir == tmp_path / "2026-01-05"
    loaded = read_meta(RecordingPaths.for_date(tmp_path, SESSION_DATE).meta)
    assert loaded == meta
    assert [m.symbol for m in loaded.members()] == ["AAA", "BBB"]
    assert set(loaded.contexts()) == {"AAA", "BBB"}
    window = loaded.session_window()
    assert (window.open, window.close) == (ts("09:15"), ts("15:30"))
    assert loaded.scoring_config().strength.k == 2.0
    assert list_recordings(tmp_path) == [SESSION_DATE]


def test_ticks_flush_on_interval_into_parts(tmp_path: Path) -> None:
    writer = RecordingWriter(tmp_path, make_meta(), flush_interval_seconds=60)
    first = [make_tick(ts("09:15") + timedelta(seconds=s), 100 + s) for s in (5, 20)]
    writer.write_ticks(first)
    assert writer.maybe_flush(ts("09:15") + timedelta(seconds=20)) is False  # starts the timer
    writer.write_ticks([make_tick(ts("09:16") + timedelta(seconds=5), 130.0)])
    assert writer.maybe_flush(ts("09:16") + timedelta(seconds=20)) is True
    writer.write_ticks([make_tick(ts("09:17"), 140.0)])
    writer.close()
    parts = writer.paths.tick_parts()
    assert [p.name for p in parts] == ["part-091505.parquet", "part-091700.parquet"]
    assert [t.ltp for t in table_to_ticks(pq.read_table(parts[0]))] == [105.0, 120.0, 130.0]


def test_part_name_collision_gets_suffix(tmp_path: Path) -> None:
    ticks_dir = tmp_path / "ticks"
    ticks_dir.mkdir()
    first = next_part_path(ticks_dir, ts("09:15"))
    first.write_bytes(b"x")
    assert next_part_path(ticks_dir, ts("09:15")).name == "part-091500-01.parquet"


def test_candles_merge_latest_wins_and_sorted(tmp_path: Path) -> None:
    writer = RecordingWriter(tmp_path, make_meta())
    writer.write_candles(make_1m_series([(1, 2, 0.5, 1.5)] * 2, start="09:15", key="NSE_EQ|BBB"))
    writer.write_candles(make_1m_series([(9, 9, 9, 9)], start="09:15", key="NSE_EQ|AAA"))
    writer.write_candles(make_1m_series([(3, 3, 3, 3)], start="09:16", key="NSE_EQ|BBB"))  # replaces 09:16
    writer.close()
    candles = table_to_candles(pq.read_table(writer.paths.candles_1m))
    assert [(c.ts, c.instrument_key, c.open) for c in candles] == [
        (ts("09:15"), "NSE_EQ|AAA", 9),
        (ts("09:15"), "NSE_EQ|BBB", 1),
        (ts("09:16"), "NSE_EQ|BBB", 3),
    ]


def test_append_snapshot(tmp_path: Path) -> None:
    writer = RecordingWriter(tmp_path, make_meta())
    writer.append_snapshot(json.dumps({"as_of": "09:16"}))
    writer.append_snapshot(json.dumps({"as_of": "09:17"}))
    with pytest.raises(ValueError, match="newline"):
        writer.append_snapshot('{"a":\n1}')
    writer.close()
    assert writer.paths.snapshots.read_text().splitlines() == ['{"as_of": "09:16"}', '{"as_of": "09:17"}']


def test_restart_same_day_keeps_candles_and_cleans_tmp(tmp_path: Path) -> None:
    with RecordingWriter(tmp_path, make_meta()) as first:
        first.write_candles(make_1m_series([(1, 1, 1, 1)], start="09:15", key="NSE_EQ|AAA"))
        first.write_ticks([make_tick(ts("09:15"), 1.0)])
    paths = first.paths
    (paths.ticks_dir / "part-091600.parquet.tmp").write_bytes(b"half written")
    (paths.day_dir / "candles_1m.parquet.tmp").write_bytes(b"half written")
    restarted_meta = make_meta(backfilled_until=ts("10:30"))
    with RecordingWriter(tmp_path, restarted_meta) as second:
        second.write_candles(make_1m_series([(2, 2, 2, 2)], start="10:30", key="NSE_EQ|AAA"))
    assert not list(paths.day_dir.rglob("*.tmp"))
    candles = table_to_candles(pq.read_table(paths.candles_1m))
    assert [c.ts for c in candles] == [ts("09:15"), ts("10:30")]
    assert read_meta(paths.meta).backfilled_until == ts("10:30")
    assert len(paths.tick_parts()) == 1


def test_update_meta_and_ticks_disabled(tmp_path: Path) -> None:
    writer = RecordingWriter(tmp_path, make_meta(record_ticks=False))
    writer.write_ticks([make_tick(ts("09:15"), 1.0)])
    updated = writer.update_meta(backfilled_until=ts("09:45"), warnings=["feed reconnected 1 time"])
    writer.close()
    assert writer.paths.tick_parts() == []
    assert read_meta(writer.paths.meta) == updated
    assert updated.backfilled_until == ts("09:45")
