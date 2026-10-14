from pathlib import Path

from omf.stats.cache import ZoneStatsCache
from omf.stats.types import ZoneOutcome
from tests.fixtures.synthetic import SESSION_DATE, ts

OUTCOMES = [
    ZoneOutcome(
        SESSION_DATE, "AAA", "Banks", "bullish", "fvg", ts("10:05"), "09:15-10:15", "held", None, True
    ),
    ZoneOutcome(
        SESSION_DATE, "BBB", "IT", "bearish", "range", ts("12:40"), "12:00-14:00", "invalidated", 25, None
    ),
]


def test_round_trip(tmp_path: Path) -> None:
    cache = ZoneStatsCache(tmp_path / "stats.duckdb")
    cache.put(SESSION_DATE, "h1", "fp1", OUTCOMES)
    assert cache.get(SESSION_DATE, "h1", "fp1") == OUTCOMES


def test_get_misses_on_other_hash_or_fingerprint(tmp_path: Path) -> None:
    cache = ZoneStatsCache(tmp_path / "stats.duckdb")
    cache.put(SESSION_DATE, "h1", "fp1", OUTCOMES)
    assert cache.get(SESSION_DATE, "h2", "fp1") is None
    assert cache.get(SESSION_DATE, "h1", "fp2") is None


def test_empty_result_is_cached(tmp_path: Path) -> None:
    cache = ZoneStatsCache(tmp_path / "stats.duckdb")
    cache.put(SESSION_DATE, "h1", "fp1", [])
    assert cache.get(SESSION_DATE, "h1", "fp1") == []


def test_put_replaces_previous_entry(tmp_path: Path) -> None:
    cache = ZoneStatsCache(tmp_path / "stats.duckdb")
    cache.put(SESSION_DATE, "h1", "fp1", OUTCOMES)
    cache.put(SESSION_DATE, "h1", "fp2", OUTCOMES[:1])
    assert cache.get(SESSION_DATE, "h1", "fp1") is None
    assert cache.get(SESSION_DATE, "h1", "fp2") == OUTCOMES[:1]


def test_persists_across_instances(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "stats.duckdb"
    first = ZoneStatsCache(path)
    first.put(SESSION_DATE, "h1", "fp1", OUTCOMES)
    first.close()
    assert ZoneStatsCache(path).get(SESSION_DATE, "h1", "fp1") == OUTCOMES
