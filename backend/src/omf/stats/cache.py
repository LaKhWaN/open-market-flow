"""DuckDB cache of zone outcomes per (session date, scoring hash), guarded by a recording fingerprint."""

from __future__ import annotations

import threading
from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path
from typing import cast

import duckdb

from omf.stats.types import Displacement, Outcome, TimeBucket, ZoneDirection, ZoneOutcome

_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS zone_cache_days (
        session_date DATE NOT NULL,
        config_hash VARCHAR NOT NULL,
        fingerprint VARCHAR NOT NULL,
        PRIMARY KEY (session_date, config_hash)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS zone_outcomes (
        session_date DATE NOT NULL,
        config_hash VARCHAR NOT NULL,
        seq INTEGER NOT NULL,
        symbol VARCHAR NOT NULL,
        sector VARCHAR NOT NULL,
        direction VARCHAR NOT NULL,
        displacement VARCHAR NOT NULL,
        formed_at VARCHAR NOT NULL,
        time_bucket VARCHAR NOT NULL,
        outcome VARCHAR NOT NULL,
        minutes_to_invalidation INTEGER,
        on_board BOOLEAN
    )
    """,
)


class ZoneStatsCache:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._con = duckdb.connect(str(path))
        with self._lock:
            for statement in _SCHEMA:
                self._con.execute(statement)

    def get(self, session_date: date, config_hash: str, fingerprint: str) -> list[ZoneOutcome] | None:
        with self._lock:
            found = self._con.execute(
                "SELECT fingerprint FROM zone_cache_days WHERE session_date = ? AND config_hash = ?",
                [session_date, config_hash],
            ).fetchone()
            if found is None or found[0] != fingerprint:
                return None
            rows = self._con.execute(
                "SELECT symbol, sector, direction, displacement, formed_at, time_bucket, outcome, "
                "minutes_to_invalidation, on_board FROM zone_outcomes "
                "WHERE session_date = ? AND config_hash = ? ORDER BY seq",
                [session_date, config_hash],
            ).fetchall()
        return [
            ZoneOutcome(
                session_date=session_date,
                symbol=row[0],
                sector=row[1],
                direction=cast(ZoneDirection, row[2]),
                displacement=cast(Displacement, row[3]),
                formed_at=datetime.fromisoformat(row[4]),
                time_bucket=cast(TimeBucket, row[5]),
                outcome=cast(Outcome, row[6]),
                minutes_to_invalidation=row[7],
                on_board=row[8],
            )
            for row in rows
        ]

    def put(
        self, session_date: date, config_hash: str, fingerprint: str, outcomes: Sequence[ZoneOutcome]
    ) -> None:
        key = [session_date, config_hash]
        with self._lock:
            self._con.execute("BEGIN TRANSACTION")
            try:
                self._con.execute("DELETE FROM zone_outcomes WHERE session_date = ? AND config_hash = ?", key)
                self._con.execute(
                    "DELETE FROM zone_cache_days WHERE session_date = ? AND config_hash = ?", key
                )
                if outcomes:
                    self._con.executemany(
                        "INSERT INTO zone_outcomes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        [
                            [
                                session_date,
                                config_hash,
                                seq,
                                z.symbol,
                                z.sector,
                                z.direction,
                                z.displacement,
                                z.formed_at.isoformat(),
                                z.time_bucket,
                                z.outcome,
                                z.minutes_to_invalidation,
                                z.on_board,
                            ]
                            for seq, z in enumerate(outcomes)
                        ],
                    )
                self._con.execute("INSERT INTO zone_cache_days VALUES (?, ?, ?)", [*key, fingerprint])
                self._con.execute("COMMIT")
            except Exception:
                self._con.execute("ROLLBACK")
                raise

    def close(self) -> None:
        with self._lock:
            self._con.close()
