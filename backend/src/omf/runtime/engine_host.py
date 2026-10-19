"""Holds one session's universe + finished candles and calls the pure engine.

The engine is recomputed from scratch for any minute t (contracts §0). Rank change at t only needs the
ranks at t - 1, so any minute is reproducible with at most two engine calls.
"""

from __future__ import annotations

import asyncio
import logging
from collections import OrderedDict
from collections.abc import Iterable, Mapping, Sequence
from concurrent.futures import Executor
from dataclasses import replace
from datetime import datetime
from functools import partial
from typing import Final, Literal

from omf.config.loader import config_hash
from omf.config.schema import ScoringConfig
from omf.engine.flow import build_flow
from omf.engine.snapshot import EngineInput, build_snapshot, build_stock_detail
from omf.engine.types import FlowSnapshot, MarketSnapshot, StockDetail
from omf.market_calendar.calendar import SessionWindow
from omf.models import Candle, DayContext, UniverseMember
from omf.timeutil import ONE_MINUTE

log = logging.getLogger(__name__)

Mode = Literal["live", "replay"]
DETAIL_CACHE_SIZE: Final = 256


class _Auto:
    def __repr__(self) -> str:
        return "AUTO"


AUTO: Final = _Auto()
PreviousArg = MarketSnapshot | None | _Auto


class EngineError(Exception):
    def __init__(self, symbol: str) -> None:
        super().__init__(f"the engine could not evaluate {symbol}")
        self.symbol = symbol


class EngineHost:
    def __init__(
        self,
        universe: Sequence[UniverseMember],
        day_context: Mapping[str, DayContext],
        *,
        mode: Mode,
        session: SessionWindow,
        executor: Executor | None = None,
    ) -> None:
        self._members = sorted(universe, key=lambda m: m.symbol)
        self._by_symbol = {m.symbol: m for m in self._members}
        self._contexts = dict(day_context)
        self._mode: Mode = mode
        self._first_minute = session.open + ONE_MINUTE
        self._session_minutes = len(session.evaluation_minutes())
        self._executor = executor
        self._equity_keys = {m.equity.instrument_key for m in self._members}
        self._future_keys = {m.future.instrument_key for m in self._members if m.future is not None}
        self._candles: dict[str, list[Candle]] = {k: [] for k in self._equity_keys | self._future_keys}
        self._details: OrderedDict[tuple[datetime, str, str], StockDetail] = OrderedDict()

    # ------------------------------------------------------------------ data

    @property
    def members(self) -> list[UniverseMember]:
        return list(self._members)

    def member(self, symbol: str) -> UniverseMember | None:
        return self._by_symbol.get(symbol)

    @property
    def mode(self) -> Mode:
        return self._mode

    @property
    def first_minute(self) -> datetime:
        return self._first_minute

    @property
    def contexts(self) -> dict[str, DayContext]:
        return dict(self._contexts)

    def add_candles(self, candles: Iterable[Candle]) -> None:
        for candle in candles:
            bucket = self._candles.get(candle.instrument_key)
            if bucket is not None:
                bucket.append(candle)

    def candles_for(self, key: str) -> list[Candle]:
        return list(self._candles.get(key, []))

    # ---------------------------------------------------------------- engine

    def _input(self, t: datetime, config: ScoringConfig, previous: MarketSnapshot | None) -> EngineInput:
        return EngineInput(
            t=t,
            universe=tuple(self._members),
            day_context=self._contexts,
            candles_1m={k: tuple(self._candles[k]) for k in self._equity_keys},
            futures_1m={k: tuple(self._candles[k]) for k in self._future_keys},
            previous=previous,
            config=config,
            mode=self._mode,
        )

    def _inputs(
        self, t: datetime, config: ScoringConfig, previous: PreviousArg
    ) -> tuple[EngineInput, EngineInput | None]:
        """Main input plus (when previous=AUTO and t-1 is in session) the input for t-1 with previous=None."""
        if isinstance(previous, _Auto):
            before = t - ONE_MINUTE
            prev_inp = self._input(before, config, None) if before >= self._first_minute else None
            return self._input(t, config, None), prev_inp
        return self._input(t, config, previous), None

    @staticmethod
    def _run(inp: EngineInput, prev_inp: EngineInput | None) -> MarketSnapshot:
        if prev_inp is not None:
            inp = replace(inp, previous=_safe_build(prev_inp))
        return _safe_build(inp)

    def snapshot_at(self, t: datetime, config: ScoringConfig, previous: PreviousArg = AUTO) -> MarketSnapshot:
        return self._run(*self._inputs(t, config, previous))

    async def asnapshot_at(
        self, t: datetime, config: ScoringConfig, previous: PreviousArg = AUTO
    ) -> MarketSnapshot:
        inp, prev_inp = self._inputs(t, config, previous)  # copied on the loop thread
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._executor, partial(self._run, inp, prev_inp))

    def detail_at(
        self, t: datetime, symbol: str, config: ScoringConfig, previous: PreviousArg = AUTO
    ) -> StockDetail:
        if symbol not in self._by_symbol:
            raise KeyError(symbol)
        key = (t, symbol, config_hash(config))
        cached = self._details.get(key)
        if cached is not None:
            self._details.move_to_end(key)
            return cached
        inp, prev_inp = self._inputs(t, config, previous)
        detail = self._run_detail(inp, prev_inp, symbol)
        self._remember(key, detail)
        return detail

    async def adetail_at(
        self, t: datetime, symbol: str, config: ScoringConfig, previous: PreviousArg = AUTO
    ) -> StockDetail:
        if symbol not in self._by_symbol:
            raise KeyError(symbol)
        key = (t, symbol, config_hash(config))
        cached = self._details.get(key)
        if cached is not None:
            return cached
        inp, prev_inp = self._inputs(t, config, previous)
        loop = asyncio.get_running_loop()
        detail = await loop.run_in_executor(self._executor, partial(self._run_detail, inp, prev_inp, symbol))
        self._remember(key, detail)
        return detail

    def flow_at(self, snapshot: MarketSnapshot) -> FlowSnapshot:
        """Flow-board trails at the snapshot's minute; profiles for its board stocks."""
        return build_flow(
            t=snapshot.as_of,
            mode=snapshot.mode,
            session_open=self._first_minute - ONE_MINUTE,
            members=self._members,
            contexts=self._contexts,
            candles_1m=self._candles,
            profile_symbols=[r.symbol for r in snapshot.bullish + snapshot.bearish],
            directions={p.symbol: (p.direction, p.signed_strength) for p in snapshot.map},
            session_minutes=self._session_minutes,
        )

    async def aflow_at(self, snapshot: MarketSnapshot) -> FlowSnapshot:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._executor, partial(self.flow_at, snapshot))

    @staticmethod
    def _run_detail(inp: EngineInput, prev_inp: EngineInput | None, symbol: str) -> StockDetail:
        if prev_inp is not None:
            inp = replace(inp, previous=_safe_build(prev_inp))
        try:
            return build_stock_detail(inp, symbol)
        except KeyError:
            raise
        except Exception as exc:
            log.exception("engine failed for %s at %s", symbol, inp.t.isoformat())
            raise EngineError(symbol) from exc

    def _remember(self, key: tuple[datetime, str, str], detail: StockDetail) -> None:
        self._details[key] = detail
        while len(self._details) > DETAIL_CACHE_SIZE:
            self._details.popitem(last=False)


def _safe_build(inp: EngineInput) -> MarketSnapshot:
    try:
        return build_snapshot(inp)
    except Exception:
        log.exception("engine failed at %s; probing stocks one by one", inp.t.isoformat())
        bad: list[str] = []
        for member in inp.universe:
            try:
                build_snapshot(replace(inp, universe=(member,), previous=None))
            except Exception:
                bad.append(member.symbol)
        if not bad:
            raise
        good = tuple(m for m in inp.universe if m.symbol not in bad)
        snap = build_snapshot(replace(inp, universe=good))
        excluded = dict(snap.excluded)
        excluded.update({symbol: "engine_error" for symbol in bad})
        log.error("excluded after engine errors at %s: %s", inp.t.isoformat(), ", ".join(sorted(bad)))
        return snap.model_copy(update={"excluded": dict(sorted(excluded.items()))})
