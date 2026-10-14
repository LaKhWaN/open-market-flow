from datetime import date, timedelta
from pathlib import Path

import pytest

from omf.recorder.layout import RecordingError
from omf.recorder.replay import RecordingSummary, ReplaySource, list_sessions
from omf.recorder.writer import RecordingWriter
from tests.fixtures.recording import make_meta
from tests.fixtures.synthetic import SESSION_DATE, make_1m_series, make_tick, ts


def test_ticks_come_back_in_received_order_across_parts(tmp_path: Path) -> None:
    writer = RecordingWriter(tmp_path, make_meta())
    first = [make_tick(ts("09:15") + timedelta(seconds=s), 100.0 + s) for s in (5, 20, 35)]
    writer.write_ticks(first)
    writer.flush()
    second = [make_tick(ts("09:16") + timedelta(seconds=s), 200.0 + s) for s in (5, 20)]
    writer.write_ticks(second)
    writer.close()
    source = ReplaySource.for_date(tmp_path, SESSION_DATE)
    assert list(source.ticks()) == first + second
    assert source.has_ticks() is True


def test_collision_suffixed_part_is_read_after_its_base(tmp_path: Path) -> None:
    writer = RecordingWriter(tmp_path, make_meta())
    writer.write_ticks([make_tick(ts("09:15"), 1.0, delay_ms=100)])
    writer.flush()
    writer.write_ticks([make_tick(ts("09:15"), 2.0, delay_ms=700)])  # same HH:MM:SS -> "-01" part
    writer.close()
    assert sorted(p.name for p in writer.paths.tick_parts()) == [
        "part-091500-01.parquet",
        "part-091500.parquet",
    ]
    assert [t.ltp for t in ReplaySource.for_date(tmp_path, SESSION_DATE).ticks()] == [1.0, 2.0]


def test_ticks_going_backwards_across_parts_is_an_error(tmp_path: Path) -> None:
    writer = RecordingWriter(tmp_path, make_meta())
    writer.write_ticks([make_tick(ts("09:15"), 1.0), make_tick(ts("09:30"), 2.0)])
    writer.flush()
    writer.write_ticks([make_tick(ts("09:20"), 3.0)])  # part-092000 starts before part-091500 ended
    writer.close()
    with pytest.raises(RecordingError, match="earlier"):
        list(ReplaySource.for_date(tmp_path, SESSION_DATE).ticks())


def test_tmp_parts_are_ignored(tmp_path: Path) -> None:
    with RecordingWriter(tmp_path, make_meta()) as writer:
        writer.write_ticks([make_tick(ts("09:15"), 1.0)])
    (writer.paths.ticks_dir / "part-091600.parquet.tmp").write_bytes(b"half written")
    assert [t.ltp for t in ReplaySource.for_date(tmp_path, SESSION_DATE).ticks()] == [1.0]


def test_seed_candles_stop_at_backfill_boundary(tmp_path: Path) -> None:
    bars = [(10.0, 11.0, 9.0, 10.5)] * 5
    with RecordingWriter(tmp_path, make_meta(backfilled_until=ts("09:17"))) as writer:
        writer.write_candles(make_1m_series(bars, start="09:15", key="NSE_EQ|AAA"))
    source = ReplaySource.for_date(tmp_path, SESSION_DATE)
    assert [c.ts for c in source.seed_candles()] == [ts("09:15"), ts("09:16")]
    assert [c.ts for c in source.recorded_candles()] == [ts(f"09:1{m}") for m in range(5, 10)]


def test_no_backfill_means_no_seed(tmp_path: Path) -> None:
    with RecordingWriter(tmp_path, make_meta()) as writer:
        writer.write_candles(make_1m_series([(1.0, 1.0, 1.0, 1.0)], start="09:15", key="NSE_EQ|AAA"))
    assert ReplaySource.for_date(tmp_path, SESSION_DATE).seed_candles() == []


def test_truncated_last_snapshot_line_is_skipped(tmp_path: Path) -> None:
    with RecordingWriter(tmp_path, make_meta()) as writer:
        writer.append_snapshot('{"as_of": "09:16"}')
        writer.append_snapshot('{"as_of": "09:17"}')
    with writer.paths.snapshots.open("a", encoding="utf-8") as handle:
        handle.write('{"as_of": "09:1')  # process killed mid-write
    assert list(ReplaySource.for_date(tmp_path, SESSION_DATE).snapshots()) == [
        '{"as_of": "09:16"}',
        '{"as_of": "09:17"}',
    ]


def test_corrupt_middle_snapshot_line_is_an_error(tmp_path: Path) -> None:
    with RecordingWriter(tmp_path, make_meta()) as writer:
        pass
    writer.paths.snapshots.write_text('{"as_of": "09:16"}\nnot json\n{"as_of": "09:18"}\n', encoding="utf-8")
    with pytest.raises(RecordingError, match="line 2"):
        list(ReplaySource.for_date(tmp_path, SESSION_DATE).snapshots())


def test_list_sessions_and_minutes(tmp_path: Path) -> None:
    with RecordingWriter(tmp_path, make_meta()) as writer:
        writer.write_ticks([make_tick(ts("09:15"), 1.0)])
        writer.write_candles(make_1m_series([(1.0, 1.0, 1.0, 1.0)] * 3, start="09:15", key="NSE_EQ|AAA"))
        writer.write_candles(make_1m_series([(2.0, 2.0, 2.0, 2.0)] * 3, start="09:15", key="NSE_EQ|BBB"))
    second_day = date(2026, 1, 6)
    with RecordingWriter(tmp_path, make_meta(second_day, record_ticks=False)):
        pass
    (tmp_path / "2026-01-07").mkdir()  # no meta.json -> not a recording
    assert list_sessions(tmp_path) == [
        RecordingSummary(SESSION_DATE, 3, True),
        RecordingSummary(second_day, 0, False),
    ]


def test_missing_meta_raises(tmp_path: Path) -> None:
    with pytest.raises(RecordingError, match="no recording metadata"):
        ReplaySource(tmp_path / "2026-01-05")


def test_ticks_not_recorded(tmp_path: Path) -> None:
    with RecordingWriter(tmp_path, make_meta(record_ticks=False)) as writer:
        writer.write_ticks([make_tick(ts("09:15"), 1.0)])
    source = ReplaySource.for_date(tmp_path, SESSION_DATE)
    assert source.has_ticks() is False
    assert list(source.ticks()) == []
