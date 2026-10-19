import base64
import logging
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi import Request
from pydantic import SecretStr

import omf.api.routes_broker as routes_broker
from omf.adapters.upstox.adapter import UpstoxAdapter
from omf.adapters.upstox.token_store import StoredToken
from omf.api.app import create_app
from omf.api.deps import AppServices
from omf.api.security import BindRefused, check_bind
from omf.config.loader import EnvSettings
from omf.config.schema import ServerConfig
from tests.unit.api.conftest import Ctx, client_for, make_ctx

PASSWORD = "correct horse battery staple"
ACCESS = "ACCESS-TOKEN-0987654321-secret"
PASTED = "ANALYTICS-TOKEN-abcdef1234567890"
API_SECRET = "api-secret-value-12345"


def basic(password: str, user: str = "me") -> dict[str, str]:
    return {"Authorization": "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()}


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "::1"])
def test_loopback_bind_always_allowed(host: str) -> None:
    check_bind(host, ServerConfig())


def test_public_bind_refused_by_default() -> None:
    with pytest.raises(BindRefused, match="OMF_TRUST_PROXY"):
        check_bind("0.0.0.0", ServerConfig())


def test_public_bind_allowed_behind_proxy_or_with_lan() -> None:
    check_bind("0.0.0.0", ServerConfig(behind_proxy=True))
    check_bind("0.0.0.0", ServerConfig(lan_access=True))


async def test_remote_client_refused_unless_behind_proxy(tmp_path: Path) -> None:
    ctx = await make_ctx(tmp_path)
    async with client_for(ctx.app, host="192.168.1.20") as client:
        r = await client.get("/api/health")
        assert r.status_code == 403 and "local connections" in r.json()["detail"]
    (tmp_path / "p").mkdir()
    proxied = await make_ctx(tmp_path / "p", server={"behind_proxy": True})
    async with client_for(proxied.app, host="172.18.0.3") as client:  # nginx container on the compose network
        assert (await client.get("/api/snapshot")).status_code == 200


async def test_lan_mode_requires_basic_auth(tmp_path: Path) -> None:
    env = EnvSettings(omf_lan_password=SecretStr(PASSWORD))
    ctx = await make_ctx(tmp_path, env=env, server={"lan_access": True})

    @ctx.app.get("/api/_probe")
    async def probe(request: Request) -> dict[str, bool]:
        return {"lan": bool(getattr(request.state, "lan_authenticated", False))}

    async with client_for(ctx.app, host="192.168.1.20") as client:
        assert (await client.get("/api/health")).status_code == 200  # health stays open for probes
        r = await client.get("/api/snapshot")
        assert r.status_code == 401 and r.headers["www-authenticate"] == 'Basic realm="Open Market Flow"'
        assert (await client.get("/api/snapshot", headers=basic("wrong"))).status_code == 401
        assert (await client.get("/api/snapshot", headers={"Authorization": "Basic !!!"})).status_code == 401
        ok = await client.get("/api/_probe", headers=basic(PASSWORD))
        assert ok.status_code == 200 and ok.json() == {"lan": True}


async def test_dev_cors_only_when_enabled(ctx: Ctx) -> None:
    preflight = {"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"}
    async with client_for(ctx.app) as client:
        r = await client.options("/api/snapshot", headers=preflight)
        assert "access-control-allow-origin" not in r.headers
    dev = create_app(ctx.live.cfg, EnvSettings(), live=ctx.live, start_live=False, dev_cors=True)
    async with client_for(dev) as client:
        r = await client.options("/api/snapshot", headers=preflight)
        assert r.headers["access-control-allow-origin"] == "http://localhost:5173"
        evil = await client.options("/api/snapshot", headers={**preflight, "Origin": "http://evil.example"})
        assert "access-control-allow-origin" not in evil.headers


async def test_tokens_never_in_responses_or_logs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Review Focus 5."""
    caplog.set_level(logging.DEBUG)

    async def fake_exchange(
        client: httpx.AsyncClient,
        *,
        code: str,
        api_key: str,
        api_secret: SecretStr,
        redirect_uri: str,
        now: datetime,
    ) -> StoredToken:
        logging.getLogger("omf.test").info("exchanging with secret %s", api_secret.get_secret_value())
        return StoredToken("access_token", SecretStr(ACCESS), now, now + timedelta(hours=5))

    monkeypatch.setattr(routes_broker, "exchange_code", fake_exchange)
    env = EnvSettings(
        upstox_api_key="test-api-key",
        upstox_api_secret=SecretStr(API_SECRET),
        upstox_redirect_uri="http://127.0.0.1:8000/api/broker/callback",
    )
    ctx = await make_ctx(tmp_path, env=env)
    services: AppServices = ctx.app.state.services
    services.adapter = UpstoxAdapter.from_config(services.loaded, env, ctx.clock)
    bodies: list[str] = []
    async with client_for(ctx.app) as client:
        bodies.append((await client.post("/api/broker/token", json={"token": PASTED})).text)
        login = await client.get("/api/broker/login", follow_redirects=False)
        state = parse_qs(urlparse(login.headers["location"]).query)["state"][0]
        cb = await client.get(
            "/api/broker/callback", params={"code": "c0de", "state": state}, follow_redirects=False
        )
        bodies.append(cb.text + str(cb.headers))
        symbol = ctx.live.members()[0].symbol
        for path in [
            "/api/health",
            "/api/status",
            "/api/snapshot",
            f"/api/stocks/{symbol}",
            "/api/universe",
            "/api/methodology",
            "/api/broker/status",
            "/api/replay/sessions",
            "/api/openapi.json",
        ]:
            r = await client.get(path)
            bodies.append(r.text + str(r.headers))
    logging.getLogger("omf.test").warning("accidental log of %s and %s", PASTED, ACCESS)
    try:
        raise RuntimeError(f"boom {ACCESS}")
    except RuntimeError:
        logging.getLogger("omf.test").exception("failure")
    logged = "\n".join(caplog.text.splitlines())
    for secret in (PASTED, ACCESS, API_SECRET):
        assert all(secret not in body for body in bodies), f"{secret[:8]}… leaked in a response"
        assert secret not in logged, f"{secret[:8]}… leaked in logs"
    assert "***" in logged


def test_log_redaction_keeps_structured_args_and_still_redacts_secrets() -> None:
    import logging

    from omf.api.security import install_log_redaction

    redactor = install_log_redaction(["super-secret-token-value"])
    assert redactor is not None
    # uvicorn's access formatter unpacks record.args (client, method, path, http_version, status): keep them.
    plain = logging.getLogRecordFactory()(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:1", "GET", "/api/health", "1.1", 200),
        None,
    )
    assert plain.args == ("127.0.0.1:1", "GET", "/api/health", "1.1", 200)
    assert plain.getMessage() == '127.0.0.1:1 - "GET /api/health HTTP/1.1" 200'
    leaky = logging.getLogRecordFactory()(
        "omf", logging.INFO, __file__, 1, "token is %s", ("super-secret-token-value",), None
    )
    assert "super-secret-token-value" not in leaky.getMessage()
    assert "***" in leaky.getMessage()


def test_published_non_loopback_port_requires_lan_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    """Review finding 6: behind the proxy every client check is skipped, so exposing the published port
    beyond loopback (OMF_BIND=0.0.0.0) without LAN mode + password must refuse to start."""
    monkeypatch.setenv("OMF_PUBLISHED_BIND", "0.0.0.0")
    with pytest.raises(BindRefused, match="OMF_BIND"):
        check_bind("0.0.0.0", ServerConfig(behind_proxy=True))
    check_bind("0.0.0.0", ServerConfig(behind_proxy=True, lan_access=True))  # opted in (needs the password)
    monkeypatch.setenv("OMF_PUBLISHED_BIND", "127.0.0.1")
    check_bind("0.0.0.0", ServerConfig(behind_proxy=True))
    monkeypatch.delenv("OMF_PUBLISHED_BIND")
    check_bind("0.0.0.0", ServerConfig(behind_proxy=True))  # not in Docker compose: unchanged


def test_installing_log_redaction_keeps_httpx_request_urls_out_of_info_logs() -> None:
    import logging

    from omf.api.security import install_log_redaction

    httpx_log = logging.getLogger("httpx")
    before = httpx_log.level
    httpx_log.setLevel(logging.INFO)
    try:
        install_log_redaction([])
        assert not httpx_log.isEnabledFor(logging.INFO)  # cTrader's token URL carries the secret
    finally:
        httpx_log.setLevel(before)
