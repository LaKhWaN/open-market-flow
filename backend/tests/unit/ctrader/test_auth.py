import json
import logging
import stat
from datetime import datetime, timedelta
from pathlib import Path

import httpx
import pytest
import respx
from pydantic import SecretStr

from omf.adapters.base import AdapterError
from omf.adapters.ctrader.auth import TOKEN_URL, authorize_url, exchange_code, refresh_token
from omf.adapters.ctrader.tokens import CTraderToken, CTraderTokenStore, CTraderTokenStoreError
from omf.timeutil import market_tz

CODE = "auth-code-xyz"
SECRET = "client-secret-xyz"
ACCESS = "access-token-xyz"
REFRESH = "refresh-token-xyz"
SECRETS = (CODE, SECRET, ACCESS, REFRESH)


@pytest.fixture
def now() -> datetime:
    return datetime(2026, 10, 19, 10, 0, tzinfo=market_tz())


def _ok(**over: object) -> httpx.Response:
    body = {
        "accessToken": "a",
        "refreshToken": "r",
        "expiresIn": 2628000,
        "tokenType": "bearer",
        "errorCode": None,
        "description": None,
    }
    return httpx.Response(200, json={**body, **over})


async def _exchange(now: datetime) -> CTraderToken:
    async with httpx.AsyncClient() as http:
        return await exchange_code(
            http, code=CODE, client_id="cid", client_secret=SecretStr(SECRET), redirect_uri="u", now=now
        )


def test_authorize_url_is_read_only_scope() -> None:
    url = authorize_url("cid", "http://127.0.0.1:8000/api/broker/callback", "st")
    q = httpx.URL(url).params
    assert (q["client_id"], q["scope"], q["product"], q["state"]) == ("cid", "accounts", "web", "st")
    assert q["redirect_uri"] == "http://127.0.0.1:8000/api/broker/callback"


@respx.mock
async def test_code_exchange_returns_token_with_expiry(now: datetime) -> None:
    route = respx.get(TOKEN_URL).mock(return_value=_ok())
    t = await _exchange(now)
    assert t.access_token.get_secret_value() == "a" and t.refresh_token.get_secret_value() == "r"
    assert (t.expires_at - now).total_seconds() == 2628000
    assert t.account_id is None
    q = route.calls.last.request.url.params
    assert q["grant_type"] == "authorization_code" and q["code"] == CODE
    assert q["client_secret"] == SECRET and q["redirect_uri"] == "u" and q["client_id"] == "cid"


@respx.mock
async def test_refresh_keeps_account_and_replaces_tokens(now: datetime) -> None:
    old = CTraderToken(SecretStr("old-a"), SecretStr("old-r"), now, account_id=42)
    route = respx.get(TOKEN_URL).mock(
        return_value=_ok(accessToken="new-a", refreshToken="new-r", expiresIn=60)
    )
    async with httpx.AsyncClient() as http:
        new = await refresh_token(http, token=old, client_id="cid", client_secret=SecretStr(SECRET), now=now)
    assert new.account_id == 42
    assert (new.access_token.get_secret_value(), new.refresh_token.get_secret_value()) == ("new-a", "new-r")
    assert new.expires_at == now + timedelta(seconds=60)
    q = route.calls.last.request.url.params
    assert q["grant_type"] == "refresh_token" and q["refresh_token"] == "old-r"


@pytest.mark.parametrize(
    "response",
    [
        _ok(errorCode="ACCESS_DENIED", description=f"bad {SECRET}"),
        httpx.Response(400, text=f"{SECRET} {CODE}"),
        httpx.Response(200, text="not json"),
        _ok(accessToken=None),
        _ok(refreshToken=""),
        _ok(expiresIn=None),
    ],
)
@respx.mock
async def test_token_errors_never_echo_secrets(response: httpx.Response, now: datetime) -> None:
    respx.get(TOKEN_URL).mock(return_value=response)
    with pytest.raises(AdapterError) as err:
        await _exchange(now)
    assert not any(s in str(err.value) for s in SECRETS)
    assert "token.ctrader" not in str(err.value) and "http" not in str(err.value)


@respx.mock
async def test_error_code_is_reported(now: datetime) -> None:
    respx.get(TOKEN_URL).mock(return_value=_ok(errorCode="ACCESS_DENIED"))
    with pytest.raises(AdapterError, match="cTrader token request failed: ACCESS_DENIED"):
        await _exchange(now)


@respx.mock
async def test_transport_failure_never_echoes_secrets(now: datetime) -> None:
    respx.get(TOKEN_URL).mock(side_effect=httpx.ConnectError(f"boom {TOKEN_URL}?client_secret={SECRET}"))
    with pytest.raises(AdapterError) as err:
        await _exchange(now)
    assert not any(s in str(err.value) for s in SECRETS) and "http" not in str(err.value)
    assert err.value.__cause__ is None and err.value.__suppress_context__


def test_store_round_trip_is_private(tmp_path: Path, now: datetime) -> None:
    store = CTraderTokenStore(tmp_path / "sub" / "ctrader_tokens.json")
    assert store.load() is None
    tok = CTraderToken(SecretStr(ACCESS), SecretStr(REFRESH), now + timedelta(days=30))
    store.save(tok)
    assert store.load() == tok
    assert stat.S_IMODE(store.path.stat().st_mode) == 0o600
    store.set_account(42)
    loaded = store.load()
    assert loaded is not None and loaded.account_id == 42
    assert loaded.access_token.get_secret_value() == ACCESS
    assert stat.S_IMODE(store.path.stat().st_mode) == 0o600
    assert ACCESS not in repr(loaded) and REFRESH not in repr(loaded)
    assert list(store.path.parent.glob(".*tmp")) == []


def test_set_account_without_token_raises(tmp_path: Path) -> None:
    with pytest.raises(CTraderTokenStoreError):
        CTraderTokenStore(tmp_path / "t.json").set_account(1)


@pytest.mark.parametrize(
    "content",
    [
        "{not json " + ACCESS,
        json.dumps([ACCESS]),
        json.dumps({"access_token": ACCESS}),
        json.dumps({"access_token": ACCESS, "refresh_token": REFRESH, "expires_at": "nope"}),
    ],
)
def test_corrupted_file_raises_without_secrets(tmp_path: Path, content: str) -> None:
    path = tmp_path / "t.json"
    path.write_text(content)
    with pytest.raises(CTraderTokenStoreError) as err:
        CTraderTokenStore(path).load()
    assert ACCESS not in str(err.value) and REFRESH not in str(err.value)


def test_httpx_request_urls_are_not_logged_at_info() -> None:
    assert not logging.getLogger("httpx").isEnabledFor(logging.INFO)
