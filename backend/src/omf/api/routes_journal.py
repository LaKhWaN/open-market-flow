"""Trading journal API. Reads are open like the rest of the app; writes need the X-OMF-Request header
(forces a CORS preflight, so other pages cannot post) and, with LAN access on, this computer or sign-in."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Query, Request, Response

from omf.api.routes_config import NOT_ALLOWED, writes_allowed
from omf.journal.store import JournalOut, JournalStore, Trade, TradeIn, summarise


def make_journal_router(
    *, store: JournalStore, lan_access: bool, behind_proxy: bool, now: Callable[[], datetime]
) -> APIRouter:
    router = APIRouter(prefix="/api/journal", tags=["journal"])

    def guard(request: Request, x_omf_request: str | None) -> None:
        if x_omf_request != "1":
            raise HTTPException(status_code=403, detail="missing X-OMF-Request: 1 header")
        if not writes_allowed(request, lan_access=lan_access, behind_proxy=behind_proxy):
            raise HTTPException(status_code=403, detail=NOT_ALLOWED)

    @router.get("", response_model=JournalOut)
    async def journal(
        start: Annotated[date | None, Query(alias="from")] = None,
        end: Annotated[date | None, Query(alias="to")] = None,
        tag: Annotated[str | None, Query(max_length=40)] = None,
    ) -> JournalOut:
        if start is not None and end is not None and start > end:
            raise HTTPException(status_code=422, detail="'from' must be on or before 'to'")
        trades = await asyncio.to_thread(store.trades, start=start, end=end, tag=tag)
        return summarise(trades, await asyncio.to_thread(store.tags))

    @router.post("", response_model=Trade, status_code=201)
    async def create(
        request: Request, body: TradeIn, x_omf_request: Annotated[str | None, Header()] = None
    ) -> Trade:
        guard(request, x_omf_request)
        return await asyncio.to_thread(store.add, body, now=now())

    @router.put("/{trade_id}", response_model=Trade)
    async def update(
        request: Request, trade_id: int, body: TradeIn, x_omf_request: Annotated[str | None, Header()] = None
    ) -> Trade:
        guard(request, x_omf_request)
        updated = await asyncio.to_thread(store.update, trade_id, body, now=now())
        if updated is None:
            raise HTTPException(status_code=404, detail=f"no trade {trade_id}")
        return updated

    @router.delete("/{trade_id}", status_code=204)
    async def delete(
        request: Request, trade_id: int, x_omf_request: Annotated[str | None, Header()] = None
    ) -> Response:
        guard(request, x_omf_request)
        if not await asyncio.to_thread(store.delete, trade_id):
            raise HTTPException(status_code=404, detail=f"no trade {trade_id}")
        return Response(status_code=204)

    return router
