"""Trading journal: the user's own trades in a local DuckDB file, with P&L by trade and by day.

Nothing here is shared or sent anywhere. P&L is (exit - entry) x qty, sign-flipped for shorts, and
stays empty while a trade is open.
"""

from __future__ import annotations

import threading
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Literal

import duckdb
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

_SCHEMA = (
    "CREATE SEQUENCE IF NOT EXISTS journal_trade_ids START 1",
    """
    CREATE TABLE IF NOT EXISTS journal_trades (
        id BIGINT PRIMARY KEY DEFAULT nextval('journal_trade_ids'),
        trade_date DATE NOT NULL,
        symbol VARCHAR NOT NULL,
        side VARCHAR NOT NULL,
        qty BIGINT NOT NULL,
        entry DOUBLE NOT NULL,
        exit DOUBLE,
        tag VARCHAR,
        note VARCHAR NOT NULL,
        created_at VARCHAR NOT NULL,  -- ISO 8601 with offset (TIMESTAMPTZ reads need pytz)
        updated_at VARCHAR NOT NULL
    )
    """,
)
_COLUMNS = "id, trade_date, symbol, side, qty, entry, exit, tag, note, created_at, updated_at"

Symbol = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9&_-]{1,30}$")]


class TradeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    trade_date: date
    symbol: Symbol
    side: Literal["long", "short"]
    qty: int = Field(gt=0, le=10_000_000)
    entry: float = Field(gt=0)
    exit: float | None = Field(default=None, gt=0)
    tag: str | None = Field(default=None, max_length=40)
    note: str = Field(default="", max_length=2000)

    @field_validator("symbol", mode="before")
    @classmethod
    def _upper_symbol(cls, v: object) -> object:
        return v.strip().upper() if isinstance(v, str) else v

    @field_validator("tag")
    @classmethod
    def _blank_tag_is_none(cls, v: str | None) -> str | None:
        v = v.strip() if v is not None else None
        return v or None

    @field_validator("note")
    @classmethod
    def _strip_note(cls, v: str) -> str:
        return v.strip()


class Trade(TradeIn):
    id: int
    pnl: float | None
    created_at: datetime
    updated_at: datetime


class JournalSummary(BaseModel):
    trades: int
    closed: int
    wins: int
    losses: int
    win_rate: float | None
    net_pnl: float


class DayPnl(BaseModel):
    day: date
    pnl: float
    trades: int


class JournalOut(BaseModel):
    trades: list[Trade]
    summary: JournalSummary
    by_day: list[DayPnl]
    tags: list[str] = Field(default_factory=list)


def trade_pnl(t: TradeIn) -> float | None:
    if t.exit is None:
        return None
    sign = 1.0 if t.side == "long" else -1.0
    return round(sign * (t.exit - t.entry) * t.qty, 2) + 0.0


def summarise(trades: list[Trade], tags: list[str] | None = None) -> JournalOut:
    closed = [t for t in trades if t.pnl is not None]
    wins = sum(1 for t in closed if (t.pnl or 0) > 0)
    losses = sum(1 for t in closed if (t.pnl or 0) < 0)
    days: dict[date, list[float]] = defaultdict(list)
    for t in closed:
        days[t.trade_date].append(t.pnl or 0.0)
    return JournalOut(
        trades=trades,
        summary=JournalSummary(
            trades=len(trades),
            closed=len(closed),
            wins=wins,
            losses=losses,
            win_rate=wins / len(closed) if closed else None,
            net_pnl=round(sum(t.pnl or 0.0 for t in closed), 2) + 0.0,
        ),
        by_day=[DayPnl(day=d, pnl=round(sum(v), 2) + 0.0, trades=len(v)) for d, v in sorted(days.items())],
        tags=tags or [],
    )


class JournalStore:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._con = duckdb.connect(str(path))
        with self._lock:
            for statement in _SCHEMA:
                self._con.execute(statement)

    @staticmethod
    def _row(row: tuple[object, ...]) -> Trade:
        keys = _COLUMNS.split(", ")
        data = dict(zip(keys, row, strict=True))
        base = TradeIn.model_validate({k: data[k] for k in TradeIn.model_fields})
        return Trade(
            **base.model_dump(),
            id=int(str(data["id"])),
            pnl=trade_pnl(base),
            created_at=datetime.fromisoformat(str(data["created_at"])),
            updated_at=datetime.fromisoformat(str(data["updated_at"])),
        )

    def trades(
        self, *, start: date | None = None, end: date | None = None, tag: str | None = None
    ) -> list[Trade]:
        where: list[str] = []
        args: list[object] = []
        if start is not None:
            where.append("trade_date >= ?")
            args.append(start)
        if end is not None:
            where.append("trade_date <= ?")
            args.append(end)
        if tag:
            where.append("tag = ?")
            args.append(tag)
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        with self._lock:
            rows = self._con.execute(
                f"SELECT {_COLUMNS} FROM journal_trades {clause} ORDER BY trade_date DESC, id DESC", args
            ).fetchall()
        return [self._row(r) for r in rows]

    def get(self, trade_id: int) -> Trade | None:
        with self._lock:
            row = self._con.execute(
                f"SELECT {_COLUMNS} FROM journal_trades WHERE id = ?", [trade_id]
            ).fetchone()
        return self._row(row) if row is not None else None

    def add(self, t: TradeIn, *, now: datetime) -> Trade:
        with self._lock:
            row = self._con.execute(
                "INSERT INTO journal_trades (trade_date, symbol, side, qty, entry, exit, tag, note, created_at, updated_at)"
                f" VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING {_COLUMNS}",
                [
                    t.trade_date,
                    t.symbol,
                    t.side,
                    t.qty,
                    t.entry,
                    t.exit,
                    t.tag,
                    t.note,
                    now.isoformat(),
                    now.isoformat(),
                ],
            ).fetchone()
        assert row is not None
        return self._row(row)

    def update(self, trade_id: int, t: TradeIn, *, now: datetime) -> Trade | None:
        with self._lock:
            row = self._con.execute(
                "UPDATE journal_trades SET trade_date = ?, symbol = ?, side = ?, qty = ?, entry = ?, exit = ?,"
                f" tag = ?, note = ?, updated_at = ? WHERE id = ? RETURNING {_COLUMNS}",
                [
                    t.trade_date,
                    t.symbol,
                    t.side,
                    t.qty,
                    t.entry,
                    t.exit,
                    t.tag,
                    t.note,
                    now.isoformat(),
                    trade_id,
                ],
            ).fetchone()
        return self._row(row) if row is not None else None

    def delete(self, trade_id: int) -> bool:
        with self._lock:
            row = self._con.execute(
                "DELETE FROM journal_trades WHERE id = ? RETURNING id", [trade_id]
            ).fetchone()
        return row is not None

    def tags(self) -> list[str]:
        with self._lock:
            rows = self._con.execute(
                "SELECT DISTINCT tag FROM journal_trades WHERE tag IS NOT NULL ORDER BY tag"
            ).fetchall()
        return [str(r[0]) for r in rows]

    def close(self) -> None:
        with self._lock:
            self._con.close()
