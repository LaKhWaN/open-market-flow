import time

from omf.config.schema import ScoringConfig
from omf.engine.snapshot import EngineInput, build_snapshot
from tests.fixtures.engine import ist, synthetic_day


def test_full_universe_snapshot_under_budget() -> None:
    day = synthetic_day(n_stocks=200, seed=11)
    assert all(len(v) == 375 for v in day.candles_1m.values())
    inp = EngineInput(
        t=ist("15:30", day.session_date),
        universe=day.universe,
        day_context=day.day_context,
        candles_1m=day.candles_1m,
        futures_1m=day.futures_1m,
        previous=None,
        config=ScoringConfig(),
        mode="replay",
    )
    build_snapshot(inp)  # warm-up: imports, pydantic schema build
    start = time.perf_counter()
    snap = build_snapshot(inp)
    elapsed = time.perf_counter() - start
    assert len(snap.map) == 200
    assert elapsed < 1.5, f"build_snapshot took {elapsed:.2f}s for 200 stocks × 375 minutes"
