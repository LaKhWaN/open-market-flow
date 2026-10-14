from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from pydantic import SecretStr

import omf.api.routes_broker as routes_broker
from omf.adapters.base import AdapterError
from omf.adapters.upstox.adapter import UpstoxAdapter
from omf.adapters.upstox.token_store import StoredToken
from omf.api.deps import AppServices
from omf.config.loader import EnvSettings
from tests.unit.api.conftest import Ctx, client_for, make_ctx

ENV = EnvSettings(
    upstox_api_key="test-api-key",
    upstox_api_secret=SecretStr("test-api-secret-value"),
    upstox_redirect_uri="http://127.0.0.1:8000/api/broker/callback",
)
PASTED = "ANALYTICS-TOKEN-abcdef1234567890"


async def upstox_ctx(tmp_path: Path, env: EnvSettings = ENV) -> Ctx:
    ctx = await make_ctx(tmp_path, env=env)
    services: AppServices = ctx.app.state.services
    services.adapter = UpstoxAdapter.from_config(services.loaded, env, ctx.clock)
    return ctx


async def test_fake_broker_rejects_token(client: httpx.AsyncClient) -> None:
    r = await client.post("/api/broker/token", json={"token": PASTED})
    assert r.status_code == 409


async def test_paste_token_saves_and_reports(tmp_path: Path) -> None:
    ctx = await upstox_ctx(tmp_path)
    async with client_for(ctx.app) as client:
        before = (await client.get("/api/broker/status")).json()
        assert before["ok"] is False and before["method"] == "none"
        r = await client.post("/api/broker/token", json={"token": PASTED})
        assert r.status_code == 200
        assert r.json()["ok"] is True and r.json()["method"] == "analytics_token"
        assert PASTED not in r.text
    services: AppServices = ctx.app.state.services
    saved = routes_broker.token_store_for(services.loaded).load()
    assert saved["analytics_token"].token.get_secret_value() == PASTED


async def test_short_token_rejected(tmp_path: Path) -> None:
    ctx = await upstox_ctx(tmp_path)
    async with client_for(ctx.app) as client:
        assert (await client.post("/api/broker/token", json={"token": "short"})).status_code == 422


async def test_login_redirects_with_single_use_state(tmp_path: Path) -> None:
    ctx = await upstox_ctx(tmp_path)
    async with client_for(ctx.app) as client:
        r = await client.get("/api/broker/login", follow_redirects=False)
        assert r.status_code == 307
        url = urlparse(r.headers["location"])
        query = parse_qs(url.query)
        assert url.netloc == "api.upstox.com"
        assert query["client_id"] == ["test-api-key"] and query["response_type"] == ["code"]
        assert len(query["state"][0]) >= 24


async def test_login_without_config_is_400(tmp_path: Path) -> None:
    ctx = await upstox_ctx(tmp_path, env=EnvSettings())
    async with client_for(ctx.app) as client:
        r = await client.get("/api/broker/login", follow_redirects=False)
        assert r.status_code == 400 and "UPSTOX_API_KEY" in r.json()["detail"]


async def test_callback_exchanges_code_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    async def fake_exchange(
        client: httpx.AsyncClient,
        *,
        code: str,
        api_key: str,
        api_secret: SecretStr,
        redirect_uri: str,
        now: datetime,
    ) -> StoredToken:
        calls.append(code)
        return StoredToken(
            "access_token", SecretStr("ACCESS-TOKEN-0987654321"), now, now + timedelta(hours=5)
        )

    monkeypatch.setattr(routes_broker, "exchange_code", fake_exchange)
    ctx = await upstox_ctx(tmp_path)
    async with client_for(ctx.app) as client:
        login = await client.get("/api/broker/login", follow_redirects=False)
        state = parse_qs(urlparse(login.headers["location"]).query)["state"][0]
        ok = await client.get(
            "/api/broker/callback", params={"code": "abc", "state": state}, follow_redirects=False
        )
        assert ok.status_code == 303 and ok.headers["location"] == "/settings?broker=connected"
        replay = await client.get(
            "/api/broker/callback", params={"code": "abc", "state": state}, follow_redirects=False
        )
        assert replay.headers["location"] == "/settings?broker=error&reason=state"
        denied = await client.get(
            "/api/broker/callback", params={"error": "access_denied", "state": "x"}, follow_redirects=False
        )
        assert denied.headers["location"] == "/settings?broker=error&reason=denied"
        status = (await client.get("/api/broker/status")).json()
        assert status["method"] == "access_token"
    assert calls == ["abc"]


async def test_callback_exchange_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    async def failing(*args: object, **kw: object) -> StoredToken:
        raise AdapterError("Upstox token exchange failed: HTTP 401")

    monkeypatch.setattr(routes_broker, "exchange_code", failing)
    ctx = await upstox_ctx(tmp_path)
    async with client_for(ctx.app) as client:
        login = await client.get("/api/broker/login", follow_redirects=False)
        state = parse_qs(urlparse(login.headers["location"]).query)["state"][0]
        r = await client.get(
            "/api/broker/callback", params={"code": "abc", "state": state}, follow_redirects=False
        )
        assert r.headers["location"] == "/settings?broker=error&reason=exchange"


async def test_expired_state_rejected(tmp_path: Path) -> None:
    ctx = await upstox_ctx(tmp_path)
    async with client_for(ctx.app) as client:
        login = await client.get("/api/broker/login", follow_redirects=False)
        state = parse_qs(urlparse(login.headers["location"]).query)["state"][0]
        ctx.clock.advance(timedelta(minutes=11))
        r = await client.get(
            "/api/broker/callback", params={"code": "abc", "state": state}, follow_redirects=False
        )
        assert r.headers["location"] == "/settings?broker=error&reason=state"
