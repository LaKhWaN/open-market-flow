from datetime import timedelta
from pathlib import Path

import pytest
from typer.testing import CliRunner

from omf.candles.builder import CandleBuilder
from omf.cli import app
from omf.config.schema import ScoringConfig
from omf.market_calendar.clock import ManualClock
from omf.recorder.writer import RecordingWriter
from omf.runtime.engine_host import EngineHost
from omf.runtime.recompute import RecomputeError, arecompute_recording, verify_recording
from omf.runtime.runner import SessionRunner
from tests.fixtures.synthetic import SESSION_DATE, ts
from tests.unit.runtime.helpers import market, recording_meta, tick_stream, write_recording


async def record_live_day(tmp_path: Path, minutes: int = 10) -> Path:
    m = market(1)
    writer = RecordingWriter(tmp_path, recording_meta(m))
    host = EngineHost(m.universe, m.contexts, mode="live", session=m.session)
    runner = SessionRunner(
        "live",
        host,
        m.session,
        scoring=ScoringConfig(),
        grace_seconds=2.0,
        first_eval=ts("09:16"),
        clock=ManualClock(ts("09:00")),
        builder=CandleBuilder(m.session, 2.0),
        recorder=writer,
    )
    for tick in tick_stream(minutes=minutes):
        await runner.process_event(tick)
    await runner.finish(ts("09:15") + timedelta(minutes=minutes, seconds=2))
    writer.close()
    return writer.paths.day_dir


async def test_recompute_from_ticks_is_byte_identical(tmp_path: Path) -> None:
    day_dir = await record_live_day(tmp_path)
    recorded = (day_dir / "snapshots.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(recorded) == 10
    assert await arecompute_recording(day_dir) == recorded


async def test_verify_reports_first_mismatch(tmp_path: Path) -> None:
    day_dir = await record_live_day(tmp_path)
    path = day_dir / "snapshots.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[3] = lines[3].replace('"mode":"live"', '"mode":"replay"')
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    result = await await_verify(day_dir)
    assert not result.ok and result.first_mismatch == ts("09:19")


def await_verify(day_dir: Path):  # type: ignore[no-untyped-def]
    import asyncio

    return asyncio.get_running_loop().run_in_executor(None, verify_recording, day_dir)


async def test_verify_ok(tmp_path: Path) -> None:
    day_dir = await record_live_day(tmp_path)
    result = await await_verify(day_dir)
    assert result.ok and result.recorded == result.recomputed == 10


async def test_recording_without_ticks_cannot_be_recomputed(tmp_path: Path) -> None:
    day_dir = write_recording(tmp_path, market(5), record_ticks=False)
    with pytest.raises(RecomputeError, match="no ticks"):
        await arecompute_recording(day_dir)


async def test_cli_verify_recording(tmp_path: Path) -> None:
    await record_live_day(tmp_path)
    runner = CliRunner()
    import asyncio

    result = await asyncio.to_thread(
        runner.invoke, app, ["verify-recording", SESSION_DATE.isoformat(), "--recordings-dir", str(tmp_path)]
    )
    assert result.exit_code == 0, result.output
    assert "OK: 10 minutes identical" in result.output
    missing = await asyncio.to_thread(
        runner.invoke, app, ["verify-recording", "2020-01-01", "--recordings-dir", str(tmp_path)]
    )
    assert missing.exit_code == 1
