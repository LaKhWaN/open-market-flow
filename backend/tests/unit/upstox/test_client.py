import logging
from datetime import date, time, timedelta
from pathlib import Path

import httpx
import pytest
import respx
from pydantic import SecretStr

from omf.adapters.upstox.auth import TokenResolver
from omf.adapters.upstox.client import API_BASE, UpstoxAuthError, UpstoxHttp, UpstoxHttpError
from omf.adapters.upstox.token_store import StoredToken, TokenStore
from omf.config.loader import EnvSettings
from omf.market_calendar.clock import ManualClock
from omf.timeutil import at

NOW = at(date(2026, 1, 5), time(8, 0))
PATH = "/v3/historical-candle/intraday/NSE_EQ%7CTEST0001/minutes/1"


class CountingLimiter:
    def __init__(self) -> None:
        self.calls = 0

    async def acquire(self) -> None:
        self.calls += 1


class Sleeps:
    def __init__(self) -> None:
        self.values: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.values.append(seconds)


def _http(
    tmp_path: Path, *, analytics: str | None = "a-token", access: str | None = None
) -> tuple[UpstoxHttp, CountingLimiter, Sleeps]:
    store = TokenStore(tmp_path / "tokens.json")
    if access:
        store.save(StoredToken("access_token", SecretStr(access), NOW, NOW + timedelta(hours=10)))
    env = EnvSettings(_env_file=None, upstox_analytics_token=SecretStr(analytics) if analytics else None)  # type: ignore[call-arg]
    limiter, sleeps = CountingLimiter(), Sleeps()
    http = UpstoxHttp(TokenResolver(store, env, ManualClock(NOW)), limiter, sleep=sleeps)  # type: ignore[arg-type]
    return http, limiter, sleeps


@respx.mock
async def test_get_json_sends_bearer_and_returns_payload(tmp_path: Path) -> None:
    route = respx.get(f"{API_BASE}{PATH}").mock(
        return_value=httpx.Response(200, json={"status": "success", "data": {}})
    )
    http, limiter, _ = _http(tmp_path)
    assert await http.get_json(PATH) == {"status": "success", "data": {}}
    request = route.calls.last.request
    assert request.headers["Authorization"] == "Bearer a-token"
    assert request.url.raw_path.decode() == PATH  # %7C is preserved, not double-encoded
    assert limiter.calls == 1
    await http.aclose()


@respx.mock
async def test_retries_429_honouring_retry_after_then_succeeds(tmp_path: Path) -> None:
    respx.get(f"{API_BASE}{PATH}").mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "3"}),
            httpx.Response(503),
            httpx.Response(200, json={"ok": True}),
        ]
    )
    http, limiter, sleeps = _http(tmp_path)
    assert await http.get_json(PATH) == {"ok": True}
    assert sleeps.values == [3.0, 1.0]  # Retry-After, then 0.5 * 2**1
    assert limiter.calls == 3


@respx.mock
async def test_retries_exhausted_raises_with_status(tmp_path: Path) -> None:
    respx.get(f"{API_BASE}{PATH}").mock(return_value=httpx.Response(500))
    http, _, sleeps = _http(tmp_path)
    with pytest.raises(UpstoxHttpError) as excinfo:
        await http.get_json(PATH)
    assert excinfo.value.status == 500
    assert len(sleeps.values) == 4


@respx.mock
async def test_transport_error_is_retried(tmp_path: Path) -> None:
    respx.get(f"{API_BASE}{PATH}").mock(
        side_effect=[httpx.ConnectError("boom"), httpx.Response(200, json={})]
    )
    http, _, sleeps = _http(tmp_path)
    assert await http.get_json(PATH) == {}
    assert sleeps.values == [0.5]


@respx.mock
async def test_401_falls_back_to_access_token(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.headers["Authorization"] == "Bearer a-token":
            return httpx.Response(401)
        return httpx.Response(200, json={"via": "access"})

    respx.get(f"{API_BASE}{PATH}").mock(side_effect=handler)
    http, _, _ = _http(tmp_path, access="d-token")
    assert await http.get_json(PATH) == {"via": "access"}


@respx.mock
async def test_all_tokens_rejected_raises_auth_error_without_token(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    respx.get(f"{API_BASE}{PATH}").mock(return_value=httpx.Response(403))
    http, _, _ = _http(tmp_path, access="d-token")
    with pytest.raises(UpstoxAuthError) as excinfo:
        await http.get_json(PATH)
    assert excinfo.value.status == 403
    for secret in ("a-token", "d-token"):
        assert secret not in str(excinfo.value)
        assert secret not in caplog.text


async def test_no_token_raises_auth_error(tmp_path: Path) -> None:
    http, _, _ = _http(tmp_path, analytics=None)
    with pytest.raises(UpstoxAuthError, match="No Upstox token"):
        await http.get_json(PATH)


@respx.mock
async def test_non_json_response_is_an_error(tmp_path: Path) -> None:
    respx.get(f"{API_BASE}{PATH}").mock(return_value=httpx.Response(200, text="<html>"))
    http, _, _ = _http(tmp_path)
    with pytest.raises(UpstoxHttpError, match="not JSON"):
        await http.get_json(PATH)


@respx.mock
async def test_get_bytes_has_no_auth_header(tmp_path: Path) -> None:
    route = respx.get("https://assets.example/file.gz").mock(
        return_value=httpx.Response(200, content=b"\x1f\x8b")
    )
    http, _, _ = _http(tmp_path)
    assert await http.get_bytes("https://assets.example/file.gz") == b"\x1f\x8b"
    assert "Authorization" not in route.calls.last.request.headers
