"""Thin HTTP layer for Upstox REST: rate limit, retries, token fallback. No payload knowledge."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
from pydantic import SecretStr

from omf.adapters.base import AdapterError
from omf.adapters.upstox.auth import NO_TOKEN_MESSAGE, TokenResolver
from omf.adapters.upstox.ratelimit import RateLimiter

log = logging.getLogger(__name__)

API_BASE = "https://api.upstox.com"
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})


class UpstoxHttpError(AdapterError):
    def __init__(self, message: str, status: int | None) -> None:
        super().__init__(message)
        self.status = status


class UpstoxAuthError(UpstoxHttpError):
    """Every available token was rejected (401/403), or there is no token at all."""


class UpstoxHttp:
    def __init__(
        self,
        tokens: TokenResolver,
        limiter: RateLimiter,
        *,
        client: httpx.AsyncClient | None = None,
        base_url: str = API_BASE,
        max_retries: int = 4,
        backoff_base: float = 0.5,
        backoff_max: float = 8.0,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._tokens = tokens
        self._limiter = limiter
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=10.0))
        self._base_url = base_url.rstrip("/")
        self._max_retries = max_retries
        self._backoff_base = backoff_base
        self._backoff_max = backoff_max
        self._sleep = sleep

    async def get_json(self, path: str) -> dict[str, Any]:
        candidates = self._tokens.candidates()
        if not candidates:
            raise UpstoxAuthError(NO_TOKEN_MESSAGE, None)
        last_error: UpstoxAuthError | None = None
        for method, token in candidates:
            try:
                return await self._get_with_retries(path, token)
            except UpstoxAuthError as exc:
                log.warning("Upstox rejected the %s for GET %s (HTTP %s)", method, path, exc.status)
                last_error = exc
        assert last_error is not None
        raise last_error

    async def get_bytes(self, url: str) -> bytes:
        for attempt in range(self._max_retries + 1):
            try:
                response = await self._client.get(url)
            except httpx.TransportError as exc:
                if attempt == self._max_retries:
                    raise UpstoxHttpError(f"GET {url}: network error {type(exc).__name__}", None) from None
                await self._sleep(self._backoff(attempt, None))
                continue
            if response.status_code in RETRY_STATUSES and attempt < self._max_retries:
                await self._sleep(self._backoff(attempt, response.headers.get("Retry-After")))
                continue
            if response.status_code != 200:
                raise UpstoxHttpError(f"GET {url}: HTTP {response.status_code}", response.status_code)
            return response.content
        raise AssertionError("unreachable")

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def _get_with_retries(self, path: str, token: SecretStr) -> dict[str, Any]:
        url = f"{self._base_url}{path}"
        headers = {"Authorization": f"Bearer {token.get_secret_value()}", "Accept": "application/json"}
        for attempt in range(self._max_retries + 1):
            await self._limiter.acquire()
            try:
                response = await self._client.get(url, headers=headers)
            except httpx.TransportError as exc:
                if attempt == self._max_retries:
                    raise UpstoxHttpError(f"GET {path}: network error {type(exc).__name__}", None) from None
                await self._sleep(self._backoff(attempt, None))
                continue
            status = response.status_code
            if status in (401, 403):
                raise UpstoxAuthError(f"GET {path}: HTTP {status} (token rejected or not permitted)", status)
            if status in RETRY_STATUSES and attempt < self._max_retries:
                await self._sleep(self._backoff(attempt, response.headers.get("Retry-After")))
                continue
            if status != 200:
                raise UpstoxHttpError(f"GET {path}: HTTP {status}", status)
            try:
                payload = response.json()
            except ValueError:
                raise UpstoxHttpError(f"GET {path}: response is not JSON", status) from None
            if not isinstance(payload, dict):
                raise UpstoxHttpError(f"GET {path}: expected a JSON object", status)
            return payload
        raise AssertionError("unreachable")

    def _backoff(self, attempt: int, retry_after: str | None) -> float:
        if retry_after is not None:
            try:
                return float(min(self._backoff_max, max(0.0, float(retry_after))))
            except ValueError:
                pass
        return float(min(self._backoff_max, self._backoff_base * 2**attempt))
