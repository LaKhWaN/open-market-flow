from datetime import timedelta
from pathlib import Path

from omf.market_calendar.clock import ManualClock
from omf.runtime.fake_clock import FAKE_SESSION_DATE, FakeSessionClock, fake_config
from omf.timeutil import at, parse_hhmm
from tests.fixtures.synthetic import ts
from tests.unit.runtime.helpers import cfg_in


def test_fake_clock_starts_at_start_and_moves_with_base() -> None:
    base = ManualClock(ts("23:40"))
    start = at(FAKE_SESSION_DATE, parse_hhmm("10:15"))
    clock = FakeSessionClock(base, start=start)
    assert clock.now() == start
    base.advance(timedelta(seconds=90))
    assert clock.now() == start + timedelta(seconds=90)


def test_fake_config_redirects_paths(tmp_path: Path) -> None:
    cfg = fake_config(cfg_in(tmp_path))
    data = tmp_path / "var" / "fake"
    assert cfg.resolve_path(cfg.app.paths.data_dir) == data
    assert cfg.resolve_path(cfg.app.paths.recordings_dir) == data / "recordings"
    assert cfg.resolve_path(cfg.app.paths.db_path) == data / "omf.duckdb"
