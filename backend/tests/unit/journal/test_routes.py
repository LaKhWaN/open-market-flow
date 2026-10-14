"""Journal API: list with filters and summary, create/update/delete behind the X-OMF-Request guard."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI

from omf.api.routes_journal import make_journal_router
from omf.journal.store import JournalStore
from omf.timeutil import IST

H = {"X-OMF-Request": "1"}
TRADE = {
    "trade_date": "2026-10-14",
    "symbol": "jswenergy",
    "side": "long",
    "qty": 10,
    "entry": 480,
    "exit": 490,
    "tag": "retest",
}


def _app(tmp_path: Path, *, lan_access: bool = False) -> tuple[FastAPI, JournalStore]:
    store = JournalStore(tmp_path / "journal.duckdb")
    app = FastAPI()
    app.include_router(
        make_journal_router(
            store=store,
            lan_access=lan_access,
            behind_proxy=False,
            now=lambda: datetime(2026, 10, 15, 16, 0, tzinfo=IST),
        )
    )
    return app, store


@pytest.fixture
async def client(tmp_path: Path) -> AsyncIterator[httpx.AsyncClient]:
    app, store = _app(tmp_path)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 5000)), base_url="http://t"
    ) as c:
        yield c
    store.close()


async def test_create_list_update_delete(client: httpx.AsyncClient) -> None:
    empty = (await client.get("/api/journal")).json()
    assert empty["summary"]["trades"] == 0 and empty["trades"] == []

    created = await client.post("/api/journal", json=TRADE, headers=H)
    assert created.status_code == 201
    t = created.json()
    assert t["symbol"] == "JSWENERGY" and t["pnl"] == 100.0

    await client.post(
        "/api/journal", json={**TRADE, "trade_date": "2026-10-13", "tag": "breakout", "exit": None}, headers=H
    )
    body = (await client.get("/api/journal", params={"from": "2026-10-14", "to": "2026-10-14"})).json()
    assert [x["id"] for x in body["trades"]] == [t["id"]]
    assert body["summary"]["net_pnl"] == 100.0 and body["by_day"] == [
        {"day": "2026-10-14", "pnl": 100.0, "trades": 1}
    ]
    assert (await client.get("/api/journal", params={"tag": "breakout"})).json()["summary"]["trades"] == 1
    assert (await client.get("/api/journal")).json()["tags"] == ["breakout", "retest"]

    put = await client.put(f"/api/journal/{t['id']}", json={**TRADE, "exit": 470}, headers=H)
    assert put.status_code == 200 and put.json()["pnl"] == -100.0
    assert (await client.put("/api/journal/999", json=TRADE, headers=H)).status_code == 404

    assert (await client.delete(f"/api/journal/{t['id']}", headers=H)).status_code == 204
    assert (await client.delete(f"/api/journal/{t['id']}", headers=H)).status_code == 404


async def test_writes_need_the_header_and_valid_input(client: httpx.AsyncClient) -> None:
    assert (await client.post("/api/journal", json=TRADE)).status_code == 403
    assert (await client.delete("/api/journal/1")).status_code == 403
    assert (await client.post("/api/journal", json={**TRADE, "qty": 0}, headers=H)).status_code == 422
    assert (
        await client.get("/api/journal", params={"from": "2026-10-15", "to": "2026-10-01"})
    ).status_code == 422


async def test_lan_writes_need_sign_in(tmp_path: Path) -> None:
    app, store = _app(tmp_path, lan_access=True)
    transport = httpx.ASGITransport(app=app, client=("192.168.1.20", 5000))
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        assert (await c.get("/api/journal")).status_code == 200
        assert (await c.post("/api/journal", json=TRADE, headers=H)).status_code == 403
    store.close()
