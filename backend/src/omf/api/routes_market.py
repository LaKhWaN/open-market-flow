from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from omf.api.deps import AppServices, get_services
from omf.api.schemas import AuthStatusOut, ErrorOut, Source, StatusOut, UniverseOut
from omf.engine.types import FlowSnapshot, MarketSnapshot, StockDetail
from omf.runtime.engine_host import EngineError
from omf.runtime.freshness import compute_freshness
from omf.runtime.quotes import QuotesOut
from omf.runtime.replay_session import ReplaySession

router = APIRouter(prefix="/api", tags=["market"])
Services = Annotated[AppServices, Depends(get_services)]
SourceQ = Annotated[Source, Query()]
NOT_FOUND: dict[int | str, dict[str, Any]] = {404: {"model": ErrorOut}}


BROKER_STATUS_TIMEOUT = 10.0  # cTrader's ensure_auth opens a socket; the status poll must never hang


async def broker_status(services: AppServices) -> AuthStatusOut:
    try:
        status = await asyncio.wait_for(services.adapter.ensure_auth(), BROKER_STATUS_TIMEOUT)
    except TimeoutError:
        return AuthStatusOut(
            ok=False, method="none", expires_at=None, message="The broker did not answer in time"
        )
    return AuthStatusOut(
        ok=status.ok, method=status.method, expires_at=status.expires_at, message=status.message
    )


def active_replay(services: AppServices) -> ReplaySession:
    session = services.replay.current
    if session is None:
        raise HTTPException(404, "no replay is running")
    return session


def snapshot_for(services: AppServices, source: Source) -> MarketSnapshot | None:
    if source == "replay":
        return active_replay(services).state.latest
    return services.live.latest_snapshot()


async def build_status(services: AppServices, source: Source) -> StatusOut:
    broker = await broker_status(services)
    if source == "replay":
        session = services.replay.current
        latest = session.state.latest if session is not None else None
        return StatusOut(
            source="replay",
            freshness="REPLAY",
            as_of=latest.as_of if latest else None,
            last_tick_at=None,
            replay=session.replay_state() if session is not None else None,
            broker=broker,
            session_date=session.meta.session_date if session is not None else None,
        )
    live = services.live
    st = live.state
    latest = live.latest_snapshot()
    freshness = compute_freshness(
        now=live.clock.now(),
        replay=False,
        session=st.session,
        is_holiday=st.is_holiday,
        last_tick_at=st.last_tick_at,
        stale_after_seconds=services.loaded.app.freshness.stale_after_seconds,
    )
    return StatusOut(
        source="live",
        freshness=freshness,
        as_of=latest.as_of if latest else None,
        last_tick_at=st.last_tick_at,
        replay=None,
        broker=broker,
        session_date=st.session_date,
    )


@router.get("/status", response_model=StatusOut)
async def status(services: Services, source: SourceQ = "live") -> StatusOut:
    return await build_status(services, source)


@router.get("/snapshot", response_model=MarketSnapshot, responses=NOT_FOUND)
async def snapshot(services: Services, source: SourceQ = "live") -> MarketSnapshot:
    snap = snapshot_for(services, source)
    if snap is None:
        raise HTTPException(404, "no snapshot yet")
    return snap


@router.get("/stocks/{symbol}", response_model=StockDetail, responses={**NOT_FOUND, 503: {"model": ErrorOut}})
async def stock_detail(
    symbol: str,
    services: Services,
    source: SourceQ = "live",
    interval: Annotated[Literal["1m", "5m"] | None, Query()] = None,
    as_of: Annotated[datetime | None, Query()] = None,
) -> StockDetail:
    symbol = symbol.upper()
    try:
        if source == "replay":
            detail = await active_replay(services).detail(symbol, as_of)
        else:
            detail = await services.live.detail(symbol, as_of)
    except KeyError:
        raise HTTPException(404, f"unknown symbol {symbol}") from None
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from None
    except EngineError:
        raise HTTPException(503, f"the engine could not evaluate {symbol} at this minute") from None
    if interval == "5m":
        detail = detail.model_copy(update={"candles_1m": []})
    return detail


@router.get("/flow", response_model=FlowSnapshot, responses=NOT_FOUND)
async def flow(
    services: Services,
    source: SourceQ = "live",
    as_of: Annotated[datetime | None, Query()] = None,
) -> FlowSnapshot:
    """Every stock's per-minute % path, day range and volume pace, plus volume profiles for the board."""
    try:
        if source == "replay":
            return await active_replay(services).flow(as_of)
        return await services.live.flow(as_of)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from None


@router.get("/quotes", response_model=QuotesOut)
async def quotes(services: Services) -> QuotesOut:
    """Latest index levels and stock prices (live only; updated between the minute boards)."""
    return services.live.quotes.snapshot()


@router.get("/universe", response_model=list[UniverseOut])
async def universe(services: Services) -> list[UniverseOut]:
    return [
        UniverseOut(
            symbol=m.symbol, name=m.name, sector=m.sector, banned=m.banned, has_future=m.future is not None
        )
        for m in sorted(services.live.members(), key=lambda m: m.symbol)
    ]
