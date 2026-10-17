"""omf backfill-day: rebuild a finished session from 1-minute history into a normal recording."""

from __future__ import annotations

import json
from datetime import date, time
from pathlib import Path

import pytest

from omf.adapters.fake import FakeAdapter
from omf.market_calendar.clock import ManualClock
from omf.recorder.layout import RecordingPaths
from omf.recorder.meta import read_meta
from omf.recorder.replay import ReplaySource
from omf.runtime.backfill_day import BackfillDayError, backfill_day
from omf.runtime.live import load_closing_view
from omf.runtime.recompute import RecomputeError, verify_recording
from omf.runtime.replay_session import ReplaySession
from tests.fixtures.synthetic import ts
from tests.unit.runtime.helpers import cfg_in

DAY = date(2026, 1, 6)  # Tuesday; fake data ignores holidays


def _setup(tmp_path: Path, now: str = "20:00", d: date = DAY):  # type: ignore[no-untyped-def]
    clock = ManualClock(ts(now, d))
    adapter = FakeAdapter(clock)
    return cfg_in(tmp_path), adapter, clock


async def _run(cfg, adapter, clock, d: date = DAY, **kw):  # type: ignore[no-untyped-def]
    return await backfill_day(
        cfg,
        adapter,
        d,
        session=adapter.session_for(d),
        clock=clock,
        sectors=adapter.sector_map(),
        **kw,
    )


async def test_backfills_every_minute_into_a_replayable_recording(tmp_path: Path) -> None:
    cfg, adapter, clock = _setup(tmp_path)
    result = await _run(cfg, adapter, clock)
    recordings = cfg.resolve_path(cfg.app.paths.recordings_dir)
    paths = RecordingPaths.for_date(recordings, DAY)
    assert result.day_dir == paths.day_dir
    assert result.minutes == 375 and result.stocks == len(adapter.stocks)

    meta = read_meta(paths.meta)
    assert meta.source == "history" and meta.record_ticks is False
    assert any("1-minute history" in w for w in meta.warnings)

    lines = list(ReplaySource(paths.day_dir).snapshots())
    stamps = [json.loads(line)["as_of"] for line in lines]
    assert stamps[0].endswith("09:16:00+05:30") and stamps[-1].endswith("15:30:00+05:30")

    replay = ReplaySession.from_source(ReplaySource(paths.day_dir))
    assert (replay.first_minute.time(), replay.last_minute.time()) == (time(9, 16), time(15, 30))

    closing = load_closing_view(recordings, before=date(2026, 1, 7))
    assert closing is not None and closing.session_date == DAY
    flow = closing.host.flow_at(closing.snapshot)
    assert flow.minutes == 375 and len(flow.stocks) == len(adapter.stocks)


async def test_refuses_unfinished_or_non_trading_days(tmp_path: Path) -> None:
    cfg, adapter, clock = _setup(tmp_path, now="11:00")
    with pytest.raises(BackfillDayError, match="not finished"):
        await _run(cfg, adapter, clock)
    with pytest.raises(BackfillDayError, match="not a trading day"):
        await backfill_day(cfg, adapter, date(2026, 1, 10), session=None, clock=clock)


async def test_never_overwrites_a_recording_without_force_and_never_a_live_one(tmp_path: Path) -> None:
    cfg, adapter, clock = _setup(tmp_path)
    await _run(cfg, adapter, clock)
    with pytest.raises(BackfillDayError, match="--force"):
        await _run(cfg, adapter, clock)
    again = await _run(cfg, adapter, clock, force=True)
    assert again.minutes == 375

    meta_path = RecordingPaths.for_date(cfg.resolve_path(cfg.app.paths.recordings_dir), DAY).meta
    live_meta = read_meta(meta_path).model_copy(update={"source": "live"})
    meta_path.write_text(live_meta.model_dump_json(), encoding="utf-8")
    with pytest.raises(BackfillDayError, match="live recording"):
        await _run(cfg, adapter, clock, force=True)


async def test_verify_explains_there_are_no_ticks(tmp_path: Path) -> None:
    cfg, adapter, clock = _setup(tmp_path)
    result = await _run(cfg, adapter, clock)
    with pytest.raises(RecomputeError, match="1-minute history"):
        verify_recording(result.day_dir)


def test_latest_finished_session_skips_today_until_the_close() -> None:
    from omf.runtime.backfill_day import latest_finished_session

    adapter = FakeAdapter(ManualClock(ts("10:00", DAY)))
    assert latest_finished_session(adapter.session_for, ts("10:00", DAY)) == date(2026, 1, 5)
    assert latest_finished_session(adapter.session_for, ts("15:31", DAY)) == DAY
    # Monday morning -> the previous Friday
    assert latest_finished_session(adapter.session_for, ts("09:00", date(2026, 1, 12))) == date(2026, 1, 9)
