"""Review finding 3 (part 2): a session recorded with zero candles (a holiday the calendar didn't know) must
not be served as the 'closing board'."""

from dataclasses import replace
from pathlib import Path

from omf.runtime.live import load_closing_view
from tests.fixtures.synthetic import SESSION_DATE
from tests.unit.runtime.helpers import market, write_recording


def test_day_without_candles_is_not_a_closing_view(tmp_path: Path) -> None:
    m = replace(market(n_minutes=3), candles=[])
    write_recording(tmp_path, m, snapshots=('{"as_of": "2026-01-05T09:16:00+05:30"}',))
    assert load_closing_view(tmp_path, before=SESSION_DATE) is None
