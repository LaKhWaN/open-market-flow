"""Pre-market job (spec §5.1, §5.2, §6.1): instruments -> F&O universe -> daily history -> DayContext.

The result is saved to <data_dir>/prepared/YYYY-MM-DD.json. The live session loads it and copies it
into the recording's meta.json, so replay never needs the broker or the history store."""

from __future__ import annotations

import asyncio
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from omf.adapters.base import AdapterError, MarketDataAdapter, MinuteHistory
from omf.adapters.factory import build_adapter
from omf.adapters.fake import FakeAdapter
from omf.config.loader import EnvSettings, LoadedConfig
from omf.history.day_context import build_day_context
from omf.history.store import HistoryStore, sync_daily_history
from omf.market_calendar.calendar import SessionWindow, TradingCalendar
from omf.market_calendar.clock import Clock, WallClock
from omf.models import Candle, DayContext, UniverseMember
from omf.recorder.records import DayContextRecord, MemberRecord
from omf.reference.ban_list import BanList, BanSource, fetch_ban_list
from omf.reference.corporate_actions import CorporateAction, load_corporate_actions
from omf.reference.sectors import load_sectors
from omf.reference.universe import build_fx_universe, build_universe
from omf.timeutil import at, ensure_ist

HISTORY_BUFFER_DAYS = 7
MAX_LOOKBACK_DAYS = 15

SessionLookup = Callable[[date], SessionWindow | None]


class NotATradingDayError(Exception):
    """The requested date has no session (weekend, holiday, or a date the calendar rules out)."""


@dataclass(frozen=True, slots=True)
class PreparedDay:
    session_date: date
    session: SessionWindow
    universe: tuple[UniverseMember, ...]
    day_context: Mapping[str, DayContext]
    ban_list: BanList
    warnings: tuple[str, ...]

    @property
    def instrument_keys(self) -> list[str]:
        keys: list[str] = []
        for member in self.universe:
            keys.append(member.equity.instrument_key)
            if member.future is not None:
                keys.append(member.future.instrument_key)
        return keys


async def fill_previous_session_from_minutes(
    store: HistoryStore, adapter: MinuteHistory, keys: list[str], day: date, *, concurrency: int = 5
) -> int:
    """Build the daily candle for `day` from its 1-minute candles where daily history lacks it.

    The broker publishes yesterday's daily candle some hours after the close (Upstox: not yet at 01:00 IST)
    while its minute history already has the day. Without this, a prepare run in that gap caches a day with
    no previous close. Close is the last traded price (the exchange's official close can differ slightly);
    the next incremental sync refetches from this date, so the official candle replaces it once published.
    """
    stale = [k for k in dict.fromkeys(keys) if (store.latest_date(k) or date.min) < day]
    if not stale:
        return 0
    semaphore = asyncio.Semaphore(concurrency)

    async def one(key: str) -> Candle | None:
        async with semaphore:
            try:
                minutes = await adapter.get_minute_history(key, day)
            except AdapterError:
                return None
        if not minutes:
            return None
        return Candle(
            instrument_key=key,
            interval="1d",
            ts=at(day, time(0, 0)),
            open=minutes[0].open,
            high=max(c.high for c in minutes),
            low=min(c.low for c in minutes),
            close=minutes[-1].close,
            volume=sum(c.volume for c in minutes),
            oi=next((c.oi for c in reversed(minutes) if c.oi is not None), None),
        )

    built = [c for c in await asyncio.gather(*(one(k) for k in stale)) if c is not None]
    store.upsert_daily(built)
    return len(built)


def expected_previous_session(
    cfg: LoadedConfig, session_for: SessionLookup, d: date, *, fake: bool
) -> date | None:
    """The previous session the daily history must contain, or None when it cannot be known.

    With no calendar entry for the year (real broker), weekday holidays look like trading days, so guessing
    would blank every previous close; None means "use the latest daily candle before `d`".
    """
    if not fake and not TradingCalendar(cfg.calendar, cfg.app.session).has_year(d.year):
        return None
    return previous_session_date(session_for, d)


def previous_session_date(session_for: SessionLookup, d: date) -> date | None:
    day = d
    for _ in range(MAX_LOOKBACK_DAYS):
        day -= timedelta(days=1)
        if session_for(day) is not None:
            return day
    return None


def _session_lookup(adapter: MarketDataAdapter, cfg: LoadedConfig) -> SessionLookup:
    if isinstance(adapter, FakeAdapter):
        return adapter.session_for  # fake data ignores holidays (contracts §11.3)
    return TradingCalendar(cfg.calendar, cfg.app.session).session_for


def _data_dir(cfg: LoadedConfig) -> Path:
    return cfg.resolve_path(cfg.app.paths.data_dir)


def _load_actions(cfg: LoadedConfig, warnings: list[str]) -> dict[str, tuple[CorporateAction, ...]]:
    path = cfg.reference_dir / "corporate_actions.csv"
    if not path.is_file():
        warnings.append("corporate_actions_missing")
        return {}
    return load_corporate_actions(path)


async def prepare_day(
    adapter: MarketDataAdapter,
    cfg: LoadedConfig,
    session_date: date,
    *,
    store: HistoryStore,
    sectors: Mapping[str, str] | None = None,
    ban_list: BanList | None = None,
    refresh_history: bool = False,
) -> PreparedDay:
    session_for = _session_lookup(adapter, cfg)
    session = session_for(session_date)
    if session is None:
        raise NotATradingDayError(f"{session_date.isoformat()} is not a trading day")
    fake = isinstance(adapter, FakeAdapter)
    warnings: list[str] = []
    if not fake:
        warnings.extend(TradingCalendar(cfg.calendar, cfg.app.session).warnings_for(session_date))

    forex = cfg.app.market.kind == "forex"
    if forex:  # no sectors.csv, ban list or corporate actions: pairs only
        sectors = {}
        ban_list = BanList(session_date, frozenset(), "disabled", None)
    if sectors is None:
        if isinstance(adapter, FakeAdapter):
            sectors = adapter.sector_map()
        else:
            ref = cfg.reference_dir
            sectors = load_sectors(ref / "sectors.csv", ref / "sector_overrides.csv")
    if ban_list is None:
        if fake:
            ban_list = BanList(session_date, frozenset(), "disabled", None)
        else:
            ban_list = await fetch_ban_list(
                cfg.app.ban_list, _data_dir(cfg) / "cache" / "ban_list", session_date
            )
    if ban_list.warning:
        warnings.append(f"ban_list:{ban_list.warning}")

    instruments = await adapter.get_instruments()
    if forex:
        built = build_fx_universe(instruments, cfg.app.market.symbols)
    else:
        built = build_universe(
            instruments,
            session_date,
            sectors=sectors,
            banned=ban_list.symbols,
            rollover=cfg.scoring.oi.rollover,
        )
    warnings.extend(built.warnings)
    actions = {} if forex else _load_actions(cfg, warnings)

    start = session_date - timedelta(days=cfg.scoring.adr.window_calendar_days + HISTORY_BUFFER_DAYS)
    end = session_date - timedelta(days=1)
    keys: list[str] = []
    for member in built.members:
        keys.append(member.equity.instrument_key)
        if member.future is not None:
            keys.append(member.future.instrument_key)
    report = await sync_daily_history(
        store,
        adapter,
        keys,
        start,
        end,
        concurrency=cfg.app.history.fetch_concurrency,
        refresh=refresh_history,
    )
    warnings.extend(f"history_fetch_failed:{key}" for key in sorted(report.failed))

    expected_prev = expected_previous_session(cfg, session_for, session_date, fake=fake)
    if expected_prev is not None and isinstance(adapter, MinuteHistory):
        filled = await fill_previous_session_from_minutes(
            store, adapter, keys, expected_prev, concurrency=cfg.app.history.fetch_concurrency
        )
        if filled:
            warnings.append(f"prev_session_from_minutes:{expected_prev.isoformat()}:{filled}")
    contexts: dict[str, DayContext] = {}
    for member in built.members:
        future_daily = (
            store.get_daily(member.future.instrument_key, start, end) if member.future is not None else []
        )
        contexts[member.symbol] = build_day_context(
            member.symbol,
            session_date,
            equity_daily=store.get_daily(member.equity.instrument_key, start, end),
            future_daily=future_daily,
            adr_config=cfg.scoring.adr,
            actions=actions.get(member.symbol, ()),
            expected_prev_date=expected_prev,
        )
    return PreparedDay(
        session_date=session_date,
        session=session,
        universe=tuple(built.members),
        day_context=contexts,
        ban_list=ban_list,
        warnings=tuple(warnings),
    )


# --------------------------------------------------------------------------- persistence


class PreparedDayFile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    format_version: Literal[1] = 1
    prepared_at: datetime
    session_date: date
    session_open: datetime
    session_close: datetime
    session_pre_open: datetime | None
    session_name: str
    universe: list[MemberRecord]
    day_context: list[DayContextRecord]
    ban_trade_date: date
    ban_symbols: list[str]
    ban_source: BanSource
    ban_warning: str | None
    warnings: list[str]


def prepared_path(cfg: LoadedConfig, d: date) -> Path:
    return _data_dir(cfg) / "prepared" / f"{d.isoformat()}.json"


def save_prepared(path: Path, prepared: PreparedDay, prepared_at: datetime) -> None:
    session = prepared.session
    record = PreparedDayFile(
        prepared_at=prepared_at,
        session_date=prepared.session_date,
        session_open=session.open,
        session_close=session.close,
        session_pre_open=session.pre_open_start,
        session_name=session.name,
        universe=[MemberRecord.of(m) for m in prepared.universe],
        day_context=[DayContextRecord.of(prepared.day_context[m.symbol]) for m in prepared.universe],
        ban_trade_date=prepared.ban_list.trade_date,
        ban_symbols=sorted(prepared.ban_list.symbols),
        ban_source=prepared.ban_list.source,
        ban_warning=prepared.ban_list.warning,
        warnings=list(prepared.warnings),
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(record.model_dump_json(indent=2), encoding="utf-8")
    os.replace(tmp, path)


def load_prepared(path: Path) -> PreparedDay:
    record = PreparedDayFile.model_validate_json(path.read_text(encoding="utf-8"))
    pre_open = ensure_ist(record.session_pre_open) if record.session_pre_open is not None else None
    session = SessionWindow(
        record.session_date,
        ensure_ist(record.session_open),
        ensure_ist(record.session_close),
        pre_open,
        record.session_name,
    )
    return PreparedDay(
        session_date=record.session_date,
        session=session,
        universe=tuple(m.to_model() for m in record.universe),
        day_context={c.symbol: c.to_model() for c in record.day_context},
        ban_list=BanList(
            record.ban_trade_date, frozenset(record.ban_symbols), record.ban_source, record.ban_warning
        ),
        warnings=tuple(record.warnings),
    )


# --------------------------------------------------------------------------- entry point


async def run_prepare(
    cfg: LoadedConfig,
    env: EnvSettings,
    session_date: date,
    *,
    refresh_history: bool = False,
    clock: Clock | None = None,
) -> tuple[PreparedDay, Path]:
    clock = clock if clock is not None else WallClock()
    adapter = build_adapter(cfg, env, clock)
    db_path = cfg.resolve_path(cfg.app.paths.db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        status = await adapter.ensure_auth()
        if not status.ok:
            raise AdapterError(f"broker login needed: {status.message}")
        with HistoryStore(db_path) as store:
            prepared = await prepare_day(
                adapter, cfg, session_date, store=store, refresh_history=refresh_history
            )
    finally:
        aclose = getattr(adapter, "aclose", None)
        if aclose is not None:
            await aclose()
    path = prepared_path(cfg, session_date)
    save_prepared(path, prepared, clock.now())
    return prepared, path
