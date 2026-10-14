"""Small deterministic market for runtime and API tests (synthetic; no real instruments)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from omf.config.loader import config_hash
from omf.config.schema import AppConfig, ScoringConfig
from omf.market_calendar.calendar import REGULAR, SessionWindow
from omf.models import Candle, DayContext, Tick, UniverseMember
from omf.recorder.meta import RecordingMeta
from omf.recorder.records import DayContextRecord, MemberRecord
from omf.recorder.writer import RecordingWriter
from tests.fixtures.synthetic import (
    SESSION_DATE,
    make_1m_series,
    make_day_context,
    make_member,
    make_tick,
    ts,
)

SESSION = SessionWindow(SESSION_DATE, ts("09:15"), ts("15:30"), ts("09:00"), REGULAR)
OHLC = tuple[float, float, float, float]

# symbol → (start price, step per minute): rising, falling, flat-ish
PROFILES: dict[str, tuple[float, float]] = {"UPP": (100.0, 0.2), "DWN": (200.0, -0.3), "FLT": (50.0, 0.0)}


def trend_bars(start: float, step: float, n: int) -> list[OHLC]:
    bars: list[OHLC] = []
    price = start
    for i in range(n):
        o = price
        c = round(price + step if step else price + (0.05 if i % 2 else -0.05), 2)
        bars.append((o, round(max(o, c) + 0.05, 2), round(min(o, c) - 0.05, 2), c))
        price = c
    return bars


@dataclass(frozen=True)
class Market:
    universe: list[UniverseMember]
    contexts: dict[str, DayContext]
    candles: list[Candle]
    session: SessionWindow


def market(n_minutes: int = 30, *, symbols: tuple[str, ...] = ("UPP", "DWN", "FLT")) -> Market:
    universe: list[UniverseMember] = []
    contexts: dict[str, DayContext] = {}
    candles: list[Candle] = []
    for symbol in symbols:
        start, step = PROFILES[symbol]
        member = make_member(symbol, sector=f"Sector {symbol[0]}", with_future=False)
        universe.append(member)
        contexts[symbol] = make_day_context(symbol, adr=10.0, prev_close=start)
        candles.extend(make_1m_series(trend_bars(start, step, n_minutes), key=member.equity.instrument_key))
    candles.sort(key=lambda c: (c.ts, c.instrument_key))
    return Market(universe, contexts, candles, SESSION)


def tick_stream(
    symbols: tuple[str, ...] = ("UPP", "DWN", "FLT"),
    *,
    start: str = "09:15",
    minutes: int = 10,
    seconds: tuple[float, ...] = (5, 25, 45),
    delay_ms: int = 100,
) -> list[Tick]:
    """Ticks that build trend_bars-like candles; cumulative volume grows 300 per tick."""
    out: list[Tick] = []
    for symbol in symbols:
        base, step = PROFILES[symbol]
        volume = 0
        for i in range(minutes):
            for j, sec in enumerate(seconds):
                volume += 300
                drift = (
                    step * (i + (j + 1) / len(seconds))
                    if step
                    else (0.0, 0.05, -0.05)[(i * len(seconds) + j) % 3]
                )
                at_ = ts(start) + timedelta(minutes=i, seconds=sec)
                out.append(
                    make_tick(
                        at_,
                        round(base + drift, 2),
                        key=f"NSE_EQ|{symbol}",
                        volume_today=volume,
                        prev_close=base,
                        delay_ms=delay_ms,
                    )
                )
    out.sort(key=lambda t: (t.received_ts, t.instrument_key))
    return out


class MemoryRecorder:
    """In-memory stand-in for RecordingWriter (same method names)."""

    def __init__(self) -> None:
        self.ticks: list[Tick] = []
        self.candles: list[Candle] = []
        self.snapshots: list[str] = []
        self.flushes = 0

    def write_ticks(self, ticks: object) -> None:
        self.ticks.extend(ticks)  # type: ignore[call-overload]

    def write_candles(self, candles: object) -> None:
        self.candles.extend(candles)  # type: ignore[call-overload]

    def maybe_flush(self, now: datetime) -> bool:
        return False

    def flush(self) -> None:
        self.flushes += 1

    def append_snapshot(self, snapshot_json: str) -> None:
        self.snapshots.append(snapshot_json)


def recording_meta(
    m: Market, *, backfilled_until: datetime | None = None, record_ticks: bool = True
) -> RecordingMeta:
    scoring = ScoringConfig()
    return RecordingMeta(
        session_date=m.session.session_date,
        session_open=m.session.open,
        session_close=m.session.close,
        grace_seconds=2.0,
        broker="fake",
        app_version="test",
        scoring_hash=config_hash(scoring),
        app_hash=config_hash(AppConfig()),
        scoring=scoring.model_dump(mode="json"),
        universe=[MemberRecord.of(member) for member in m.universe],
        day_context=[DayContextRecord.of(m.contexts[member.symbol]) for member in m.universe],
        ban_list_source="disabled",
        started_at=m.session.open,
        backfilled_until=backfilled_until,
        record_ticks=record_ticks,
    )


def write_recording(
    recordings_dir: Path,
    m: Market,
    *,
    backfilled_until: datetime | None = None,
    snapshots: tuple[str, ...] = (),
    ticks: tuple[Tick, ...] = (),
    record_ticks: bool = True,
) -> Path:
    writer = RecordingWriter(
        recordings_dir, recording_meta(m, backfilled_until=backfilled_until, record_ticks=record_ticks)
    )
    writer.write_candles(m.candles)
    if ticks:
        writer.write_ticks(ticks)
    for line in snapshots:
        writer.append_snapshot(line)
    writer.close()
    return writer.paths.day_dir
