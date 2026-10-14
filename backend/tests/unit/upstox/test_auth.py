import logging
from datetime import date, time, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx
from pydantic import SecretStr

from omf.adapters.base import AdapterError
from omf.adapters.upstox.auth import (
    AUTHORIZE_URL,
    TOKEN_URL,
    TokenResolver,
    access_token_expiry,
    authorize_url,
    exchange_code,
)
from omf.adapters.upstox.token_store import StoredToken, TokenStore
from omf.config.loader import EnvSettings
from omf.market_calendar.clock import ManualClock
from omf.timeutil import at

D = date(2026, 1, 5)
NOW = at(D, time(8, 0))


def _env(analytics: str | None = None) -> EnvSettings:
    return EnvSettings(
        _env_file=None,  # type: ignore[call-arg]
        upstox_analytics_token=SecretStr(analytics) if analytics else None,
    )


def _resolver(tmp_path: Path, env: EnvSettings, now: object = NOW) -> tuple[TokenResolver, TokenStore]:
    store = TokenStore(tmp_path / "tokens.json")
    return TokenResolver(store, env, ManualClock(now)), store  # type: ignore[arg-type]


def test_access_token_expiry_is_next_0330() -> None:
    assert access_token_expiry(at(D, time(10, 0))) == at(D + timedelta(days=1), time(3, 30))
    assert access_token_expiry(at(D, time(2, 0))) == at(D, time(3, 30))
    assert access_token_expiry(at(D, time(3, 30))) == at(D + timedelta(days=1), time(3, 30))


def test_authorize_url_has_required_params() -> None:
    url = authorize_url("my-key", "http://127.0.0.1:8000/api/broker/callback", "state-xyz")
    parsed = urlparse(url)
    assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == AUTHORIZE_URL
    query = parse_qs(parsed.query)
    assert query == {
        "response_type": ["code"],
        "client_id": ["my-key"],
        "redirect_uri": ["http://127.0.0.1:8000/api/broker/callback"],
        "state": ["state-xyz"],
    }


@respx.mock
async def test_exchange_code_posts_form_and_returns_access_token() -> None:
    route = respx.post(TOKEN_URL).mock(return_value=httpx.Response(200, json={"access_token": "daily-abc"}))
    async with httpx.AsyncClient() as client:
        token = await exchange_code(
            client, code="c0de", api_key="k", api_secret=SecretStr("s"), redirect_uri="http://r", now=NOW
        )
    sent = parse_qs(route.calls.last.request.content.decode())
    assert sent == {
        "code": ["c0de"],
        "client_id": ["k"],
        "client_secret": ["s"],
        "redirect_uri": ["http://r"],
        "grant_type": ["authorization_code"],
    }
    assert token.kind == "access_token"
    assert token.token.get_secret_value() == "daily-abc"
    assert token.expires_at == at(D + timedelta(days=1), time(3, 30))


@respx.mock
async def test_exchange_code_accepts_token_under_data() -> None:
    respx.post(TOKEN_URL).mock(return_value=httpx.Response(200, json={"data": {"access_token": "nested"}}))
    async with httpx.AsyncClient() as client:
        token = await exchange_code(
            client, code="c", api_key="k", api_secret=SecretStr("s"), redirect_uri="http://r", now=NOW
        )
    assert token.token.get_secret_value() == "nested"


@respx.mock
async def test_exchange_code_failure_does_not_leak_secret() -> None:
    respx.post(TOKEN_URL).mock(return_value=httpx.Response(401, json={"error": "bad"}))
    async with httpx.AsyncClient() as client:
        with pytest.raises(AdapterError) as excinfo:
            await exchange_code(
                client,
                code="c",
                api_key="k",
                api_secret=SecretStr("top-secret"),
                redirect_uri="http://r",
                now=NOW,
            )
    assert "top-secret" not in str(excinfo.value)
    assert "401" in str(excinfo.value)


def test_saved_analytics_token_overrides_env(tmp_path: Path) -> None:
    resolver, store = _resolver(tmp_path, _env("from-env"))
    assert resolver.analytics_token() is not None
    assert resolver.analytics_token().get_secret_value() == "from-env"  # type: ignore[union-attr]
    store.save(StoredToken("analytics_token", SecretStr("from-settings"), NOW, None))
    assert resolver.analytics_token().get_secret_value() == "from-settings"  # type: ignore[union-attr]
    assert resolver.status().message.startswith("Analytics token saved in Settings")


def test_blank_env_token_is_ignored(tmp_path: Path) -> None:
    resolver, _ = _resolver(tmp_path, _env("   "))
    assert resolver.analytics_token() is None


def test_candidates_order_and_expired_access_token_ignored(tmp_path: Path) -> None:
    resolver, store = _resolver(tmp_path, _env("a-token"))
    store.save(StoredToken("access_token", SecretStr("d-token"), NOW, NOW + timedelta(hours=1)))
    assert [(m, t.get_secret_value()) for m, t in resolver.candidates()] == [
        ("analytics_token", "a-token"),
        ("access_token", "d-token"),
    ]
    expired, store2 = _resolver(tmp_path / "x", _env(None), now=NOW + timedelta(hours=2))
    store2.save(StoredToken("access_token", SecretStr("d-token"), NOW, NOW + timedelta(hours=1)))
    assert expired.candidates() == []
    status = expired.status()
    assert not status.ok and status.method == "none"


def test_status_with_access_token_only(tmp_path: Path) -> None:
    resolver, store = _resolver(tmp_path, _env(None))
    expires = at(D + timedelta(days=1), time(3, 30))
    store.save(StoredToken("access_token", SecretStr("d"), NOW, expires))
    status = resolver.status()
    assert status.ok and status.method == "access_token" and status.expires_at == expires


def test_tokens_never_logged(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    resolver, store = _resolver(tmp_path, _env("env-secret"))
    store.save(StoredToken("access_token", SecretStr("daily-secret"), NOW, NOW + timedelta(hours=1)))
    resolver.candidates()
    resolver.status()
    assert "env-secret" not in caplog.text
    assert "daily-secret" not in caplog.text
