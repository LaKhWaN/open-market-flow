import asyncio
import dataclasses
import logging
import shutil
from datetime import timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx
from pydantic import SecretStr

import omf.api.routes_market as routes_market
from omf.adapters.base import AuthStatus
from omf.adapters.ctrader.adapter import CTraderAdapter
from omf.adapters.ctrader.auth import AUTH_URL, TOKEN_URL
from omf.adapters.ctrader.tokens import CTraderToken, CTraderTokenStore, ctrader_token_store
from omf.api.deps import AppServices
from omf.config.loader import EnvSettings, load_config, repo_root
from tests.fixtures.synthetic import ts
from tests.unit.api.conftest import Ctx, client_for, make_ctx

ENV = EnvSettings(
    ctrader_client_id="ct-client-id",
    ctrader_client_secret=SecretStr("ct-client-secret-value"),
    ctrader_redirect_uri="http://127.0.0.1:8000/api/broker/callback",
)
ACCESS = "ct-access-token-value-1"
REFRESH = "ct-refresh-token-value-1"
NO_ENV_MESSAGE = "Set CTRADER_CLIENT_ID and CTRADER_REDIRECT_URI in .env, then restart"


def token_ok() -> httpx.Response:
    return httpx.Response(
        200, json={"accessToken": ACCESS, "refreshToken": REFRESH, "expiresIn": 2628000, "errorCode": None}
    )


async def ctrader_ctx(tmp_path: Path, env: EnvSettings = ENV) -> Ctx:
    ctx = await make_ctx(tmp_path, env=env)
    shutil.copytree(repo_root() / "config" / "forex", tmp_path / "forex-config")
    cfg = load_config(tmp_path / "forex-config", env=EnvSettings())
    paths = cfg.app.paths.model_copy(update={"data_dir": tmp_path / "var"})
    cfg = dataclasses.replace(cfg, app=cfg.app.model_copy(update={"paths": paths}))
    services: AppServices = ctx.app.state.services
    services.loaded = cfg
    services.adapter = CTraderAdapter.from_config(cfg, env, ctx.clock)
    return ctx


def store_of(ctx: Ctx) -> CTraderTokenStore:
    services: AppServices = ctx.app.state.services
    return CTraderTokenStore(
        services.loaded.resolve_path(services.loaded.app.paths.data_dir) / "ctrader_tokens.json"
    )


async def login_state(client: httpx.AsyncClient) -> str:
    r = await client.get("/api/broker/login", follow_redirects=False)
    return parse_qs(urlparse(r.headers["location"]).query)["state"][0]


async def test_login_redirects_to_ctrader_with_read_only_scope(tmp_path: Path) -> None:
    ctx = await ctrader_ctx(tmp_path)
    async with client_for(ctx.app) as client:
        r = await client.get("/api/broker/login", follow_redirects=False)
    assert r.status_code == 307
    assert r.headers["location"].startswith(AUTH_URL)
    query = parse_qs(urlparse(r.headers["location"]).query)
    assert query["scope"] == ["accounts"] and query["client_id"] == ["ct-client-id"]
    assert len(query["state"][0]) >= 24
    assert "ct-client-secret-value" not in r.headers["location"]


async def test_login_without_client_id_explains_the_env_vars(tmp_path: Path) -> None:
    ctx = await ctrader_ctx(tmp_path, env=EnvSettings())
    async with client_for(ctx.app) as client:
        r = await client.get("/api/broker/login", follow_redirects=False)
    assert r.status_code == 400 and r.json()["detail"] == NO_ENV_MESSAGE


@respx.mock
async def test_callback_saves_token_and_redirects_to_settings(tmp_path: Path) -> None:
    ctx = await ctrader_ctx(tmp_path)
    store_of(ctx).save(
        CTraderToken(SecretStr("old-a"), SecretStr("old-r"), ctx.clock.now() + timedelta(days=5), 42)
    )
    route = respx.get(TOKEN_URL).mock(return_value=token_ok())
    async with client_for(ctx.app) as client:
        state = await login_state(client)
        r = await client.get("/api/broker/callback", params={"code": "the-code", "state": state})
        assert r.status_code == 303 and r.headers["location"] == "/settings?broker=connected"
        again = await client.get("/api/broker/callback", params={"code": "the-code", "state": state})
        assert again.headers["location"] == "/settings?broker=error&reason=state"  # single use
    assert route.call_count == 1
    saved = store_of(ctx).load()
    assert saved is not None and saved.access_token.get_secret_value() == ACCESS
    assert saved.account_id is None  # re-selected for the configured environment
    assert (tmp_path / "var" / "ctrader_tokens.json").exists()


@respx.mock
async def test_callback_without_state_uses_the_single_pending_login(tmp_path: Path) -> None:
    ctx = await ctrader_ctx(tmp_path)
    respx.get(TOKEN_URL).mock(return_value=token_ok())
    async with client_for(ctx.app) as client:
        await login_state(client)
        r = await client.get("/api/broker/callback", params={"code": "c"})
        assert r.headers["location"] == "/settings?broker=connected"
        r = await client.get("/api/broker/callback", params={"code": "c"})  # nothing pending any more
        assert r.headers["location"] == "/settings?broker=error&reason=state"


@respx.mock
async def test_callback_without_state_is_rejected_unless_exactly_one_fresh_login_is_pending(
    tmp_path: Path,
) -> None:
    ctx = await ctrader_ctx(tmp_path)
    route = respx.get(TOKEN_URL).mock(return_value=token_ok())
    async with client_for(ctx.app) as client:
        await login_state(client)
        await login_state(client)
        r = await client.get("/api/broker/callback", params={"code": "c"})
        assert r.headers["location"] == "/settings?broker=error&reason=state"
        ctx.clock.advance(timedelta(minutes=11))  # both expired
        r = await client.get("/api/broker/callback", params={"code": "c"})
        assert r.headers["location"] == "/settings?broker=error&reason=state"
    assert not route.called


@respx.mock
async def test_a_wrong_state_never_falls_back_to_the_pending_login(tmp_path: Path) -> None:
    ctx = await ctrader_ctx(tmp_path)
    route = respx.get(TOKEN_URL).mock(return_value=token_ok())
    async with client_for(ctx.app) as client:
        await login_state(client)
        r = await client.get("/api/broker/callback", params={"code": "c", "state": "forged"})
        assert r.headers["location"] == "/settings?broker=error&reason=state"
    assert not route.called and len(ctx.app.state.services.oauth_states) == 1


@respx.mock
async def test_exchange_failure_redirects_without_echoing_secrets(tmp_path: Path) -> None:
    ctx = await ctrader_ctx(tmp_path)
    respx.get(TOKEN_URL).mock(
        return_value=httpx.Response(400, json={"errorCode": "ACCESS_DENIED", "description": "x"})
    )
    async with client_for(ctx.app) as client:
        state = await login_state(client)
        r = await client.get("/api/broker/callback", params={"code": "secret-code-123", "state": state})
    assert r.status_code == 303 and r.headers["location"] == "/settings?broker=error&reason=exchange"
    assert "secret-code-123" not in r.text + r.headers["location"]
    assert store_of(ctx).load() is None


async def test_callback_denied_and_missing_config(tmp_path: Path) -> None:
    ctx = await ctrader_ctx(tmp_path)
    async with client_for(ctx.app) as client:
        r = await client.get("/api/broker/callback", params={"error": "access_denied"})
        assert r.headers["location"] == "/settings?broker=error&reason=denied"
    ctx = await ctrader_ctx(
        tmp_path / "b", env=EnvSettings(ctrader_client_id="x", ctrader_redirect_uri="http://r")
    )
    async with client_for(ctx.app) as client:
        state = await login_state(client)
        r = await client.get("/api/broker/callback", params={"code": "c", "state": state})
        assert r.headers["location"] == "/settings?broker=error&reason=config"


async def test_paste_token_is_upstox_only(tmp_path: Path) -> None:
    ctx = await ctrader_ctx(tmp_path)
    async with client_for(ctx.app) as client:
        r = await client.post("/api/broker/token", json={"token": "x" * 30})
    assert r.status_code == 409
    assert r.json()["detail"] == "cTrader uses OAuth login; paste-token is Upstox only"


async def test_status_without_client_credentials_explains_the_env_vars(tmp_path: Path) -> None:
    ctx = await ctrader_ctx(tmp_path, env=EnvSettings())
    async with client_for(ctx.app) as client:
        r = await client.get("/api/broker/status")
    assert r.status_code == 200
    assert r.json()["ok"] is False and r.json()["method"] == "none"
    assert r.json()["message"] == "Set CTRADER_CLIENT_ID and CTRADER_CLIENT_SECRET in .env"


async def test_status_reports_the_adapters_status_and_never_hangs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx = await ctrader_ctx(tmp_path)
    services: AppServices = ctx.app.state.services

    async def ok() -> AuthStatus:
        return AuthStatus(True, "access_token", None, "cTrader demo account 6")

    async def hang() -> AuthStatus:
        await asyncio.sleep(60)
        raise AssertionError

    monkeypatch.setattr(routes_market, "BROKER_STATUS_TIMEOUT", 0.05)
    async with client_for(ctx.app) as client:
        monkeypatch.setattr(services.adapter, "ensure_auth", ok)
        assert (await client.get("/api/broker/status")).json()["message"] == "cTrader demo account 6"
        monkeypatch.setattr(services.adapter, "ensure_auth", hang)
        r = await client.get("/api/broker/status")
    assert r.status_code == 200 and r.json()["ok"] is False and "did not answer" in r.json()["message"]


@respx.mock
async def test_secrets_never_logged(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    ctx = await ctrader_ctx(tmp_path)
    respx.get(TOKEN_URL).mock(return_value=token_ok())
    async with client_for(ctx.app) as client:
        state = await login_state(client)
        await client.get("/api/broker/callback", params={"code": "the-code", "state": state})
        await client.get("/api/broker/status")
    # the callback taught the redactor the new tokens, so even a stray log line is scrubbed
    logging.getLogger("stray").warning("oops %s %s %s", ACCESS, REFRESH, "ct-client-secret-value")
    for secret in (ACCESS, REFRESH, "ct-client-secret-value", "the-code"):
        assert secret not in caplog.text


async def test_startup_seeds_the_redactor_and_hooks_token_refreshes(tmp_path: Path) -> None:
    from omf.api.app import create_app
    from omf.market_calendar.clock import ManualClock

    shutil.copytree(repo_root() / "config" / "forex", tmp_path / "config" / "forex")
    cfg = load_config(tmp_path / "config" / "forex", env=EnvSettings())
    cfg_now = ts("10:00")
    clock = ManualClock(cfg_now)
    store = ctrader_token_store(cfg)
    store.save(CTraderToken(SecretStr("stored-access-token-1"), SecretStr("stored-refresh-token-1"), cfg_now))
    adapter = CTraderAdapter.from_config(cfg, ENV, clock)
    app = create_app(
        cfg, ENV, clock=clock, adapter=adapter, start_live=False, frontend_dist=tmp_path / "no-dist"
    )
    redactor = app.state.services.redactor
    assert (
        redactor.redact("stored-access-token-1 stored-refresh-token-1 ct-client-secret-value")
        == "*** *** ***"
    )
    assert adapter.on_new_token is not None
    adapter.on_new_token(
        CTraderToken(SecretStr("fresh-access-token-22"), SecretStr("fresh-refresh-token-22"), cfg_now)
    )
    assert redactor.redact("fresh-access-token-22 fresh-refresh-token-22") == "*** ***"
