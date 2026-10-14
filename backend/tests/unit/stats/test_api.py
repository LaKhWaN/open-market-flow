from datetime import date
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Response

from omf.api.routes_stats import make_stats_router
from omf.config.schema import ScoringConfig
from omf.stats.cache import ZoneStatsCache
from omf.stats.types import RecordedMember
from omf.wording import find_banned_terms
from tests.unit.engine import ob_series as S
from tests.unit.stats.helpers import expand_5m_to_1m, snap, write_recording

AAA = RecordedMember(symbol="AAA", sector="Banks", equity_key="NSE_EQ|AAA")
TODAY = date(2026, 1, 8)
D1, D2 = date(2026, 1, 5), date(2026, 1, 6)
HELD = [*S.BASE, (106.5, 107.5, 105.8, 107.0), (107.0, 107.2, 99.8, 100.5)]
RANGE = "from=2026-01-01&to=2026-01-08"


def _record(root: Path, d: date, bars: list[tuple[float, float, float, float]]) -> Path:
    candles = expand_5m_to_1m(AAA.equity_key, bars, d=d)
    return write_recording(root / "rec", d, [AAA], candles, [snap("10:05", bullish=["AAA"], d=d)])


def _app(root: Path) -> FastAPI:
    app = FastAPI()
    app.include_router(
        make_stats_router(
            recordings_dir=root / "rec",
            cache=ZoneStatsCache(root / "stats.duckdb"),
            scoring=lambda: (ScoringConfig(), "h1"),
            min_sample=1,
            today=lambda: TODAY,
        )
    )
    return app


async def _get(app: FastAPI, url: str) -> Response:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return await client.get(url)


async def test_counts_outcomes_across_sessions(tmp_path: Path) -> None:
    _record(tmp_path, D1, HELD)
    _record(tmp_path, D2, S.TEST_THEN_INVALID)
    res = await _get(_app(tmp_path), f"/api/stats/zones?{RANGE}")
    assert res.status_code == 200
    body = res.json()
    assert (body["sessions"], body["zones"], body["min_sample"], body["config_hash"]) == (2, 3, 1, "h1")
    everything = body["rows"][0]
    assert (
        everything["dimension"],
        everything["held"],
        everything["invalidated"],
        everything["untested"],
    ) == ("all", 1, 1, 1)
    assert everything["hold_rate"] == 0.5
    on_board = next(r for r in body["rows"] if r["dimension"] == "on_board" and r["key"] == "on_board")
    assert on_board["zones"] == 2  # both bullish zones formed at 10:05 with AAA on the bullish board
    assert body["skipped"] == []
    assert find_banned_terms(body["note"]) == []


async def test_today_is_not_counted(tmp_path: Path) -> None:
    _record(tmp_path, D1, HELD)
    _record(tmp_path, TODAY, HELD)
    body = (await _get(_app(tmp_path), f"/api/stats/zones?{RANGE}")).json()
    assert body["sessions"] == 1
    assert body["skipped"] == [
        {"session_date": "2026-01-08", "reason": "session not complete yet; counted from the next day"}
    ]


async def test_corrupt_day_is_skipped(tmp_path: Path) -> None:
    _record(tmp_path, D1, HELD)
    (_record(tmp_path, D2, HELD) / "candles_1m.parquet").unlink()
    res = await _get(_app(tmp_path), f"/api/stats/zones?{RANGE}")
    assert res.status_code == 200
    body = res.json()
    assert body["sessions"] == 1
    assert body["skipped"] == [{"session_date": "2026-01-06", "reason": "missing candles_1m.parquet"}]


async def test_no_recordings(tmp_path: Path) -> None:
    body = (await _get(_app(tmp_path), f"/api/stats/zones?{RANGE}")).json()
    assert (body["sessions"], body["zones"], body["rows"], body["skipped"]) == (0, 0, [], [])


async def test_default_range_ends_yesterday(tmp_path: Path) -> None:
    body = (await _get(_app(tmp_path), "/api/stats/zones")).json()
    assert (body["from_date"], body["to_date"]) == ("2025-10-10", "2026-01-07")


@pytest.mark.parametrize("query", ["from=2026-01-06&to=2026-01-05", "from=2025-01-01&to=2026-01-07"])
async def test_bad_ranges_are_rejected(tmp_path: Path, query: str) -> None:
    assert (await _get(_app(tmp_path), f"/api/stats/zones?{query}")).status_code == 422


async def test_second_request_uses_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _record(tmp_path, D1, HELD)
    app = _app(tmp_path)
    first = (await _get(app, f"/api/stats/zones?{RANGE}")).json()

    def boom(*_: object) -> None:
        raise AssertionError("recomputed despite a valid cache entry")

    monkeypatch.setattr("omf.stats.service.zone_outcomes", boom)
    assert (await _get(app, f"/api/stats/zones?{RANGE}")).json() == first


async def test_cache_invalidated_when_recording_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    day_dir = _record(tmp_path, D1, HELD)
    app = _app(tmp_path)
    assert (await _get(app, f"/api/stats/zones?{RANGE}")).json()["zones"] == 1
    with (day_dir / "snapshots.jsonl").open("a", encoding="utf-8") as fh:
        fh.write('{"as_of": "2026-01-05T10:06:00+05:30", "bullish": [], "bearish": []}\n')
    monkeypatch.setattr("omf.stats.service.zone_outcomes", lambda *_: [])
    assert (await _get(app, f"/api/stats/zones?{RANGE}")).json()["zones"] == 0
