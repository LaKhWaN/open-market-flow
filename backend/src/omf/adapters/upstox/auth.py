"""Upstox authentication helpers and token precedence (contracts §1, §11.5).

Precedence:
  1. analytics token saved via Settings (tokens.json)
  2. analytics token from the UPSTOX_ANALYTICS_TOKEN env var
  3. OAuth access token from the daily login (tokens.json), until 03:30 IST
"""

from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import Literal
from urllib.parse import urlencode

import httpx
from pydantic import SecretStr

from omf.adapters.base import AdapterError, AuthStatus
from omf.adapters.upstox.token_store import StoredToken, TokenStore
from omf.config.loader import EnvSettings
from omf.market_calendar.clock import Clock
from omf.timeutil import at, ensure_ist

AUTHORIZE_URL = "https://api.upstox.com/v2/login/authorization/dialog"
TOKEN_URL = "https://api.upstox.com/v2/login/authorization/token"
ACCESS_TOKEN_EXPIRY = time(3, 30)
NO_TOKEN_MESSAGE = (
    "No Upstox token. Paste your analytics token in Settings (or set UPSTOX_ANALYTICS_TOKEN in .env), "
    "or log in with Upstox for a daily token."
)

AuthMethod = Literal["analytics_token", "access_token"]


def access_token_expiry(issued_at: datetime) -> datetime:
    """Upstox access tokens stop working at the next 03:30 IST."""
    issued = ensure_ist(issued_at)
    candidate = at(issued.date(), ACCESS_TOKEN_EXPIRY)
    if candidate <= issued:
        candidate = at(issued.date() + timedelta(days=1), ACCESS_TOKEN_EXPIRY)
    return candidate


def authorize_url(api_key: str, redirect_uri: str, state: str) -> str:
    query = urlencode(
        {"response_type": "code", "client_id": api_key, "redirect_uri": redirect_uri, "state": state}
    )
    return f"{AUTHORIZE_URL}?{query}"


async def exchange_code(
    client: httpx.AsyncClient,
    *,
    code: str,
    api_key: str,
    api_secret: SecretStr,
    redirect_uri: str,
    now: datetime,
) -> StoredToken:
    try:
        response = await client.post(
            TOKEN_URL,
            data={
                "code": code,
                "client_id": api_key,
                "client_secret": api_secret.get_secret_value(),
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
            headers={"Accept": "application/json"},
        )
    except httpx.TransportError as exc:
        raise AdapterError(f"Upstox token exchange failed: network error {type(exc).__name__}") from None
    if response.status_code != 200:
        raise AdapterError(f"Upstox token exchange failed: HTTP {response.status_code}")
    try:
        payload = response.json()
    except ValueError:
        raise AdapterError("Upstox token exchange failed: response is not JSON") from None
    token = payload.get("access_token") if isinstance(payload, dict) else None
    if token is None and isinstance(payload, dict) and isinstance(payload.get("data"), dict):
        token = payload["data"].get("access_token")
    if not isinstance(token, str) or not token:
        raise AdapterError("Upstox token exchange failed: no access_token in response")
    issued = ensure_ist(now)
    return StoredToken("access_token", SecretStr(token), issued, access_token_expiry(issued))


class TokenResolver:
    def __init__(self, store: TokenStore, env: EnvSettings, clock: Clock) -> None:
        self._store = store
        self._env = env
        self._clock = clock

    @property
    def store(self) -> TokenStore:
        return self._store

    def _env_analytics(self) -> SecretStr | None:
        token = self._env.upstox_analytics_token
        if token is None or not token.get_secret_value().strip():
            return None
        return SecretStr(token.get_secret_value().strip())

    def _stored_valid(self, kind: AuthMethod) -> StoredToken | None:
        stored = self._store.load().get(kind)
        if stored is None or not stored.is_valid(self._clock.now()):
            return None
        return stored

    def analytics_token(self) -> SecretStr | None:
        stored = self._stored_valid("analytics_token")
        return stored.token if stored is not None else self._env_analytics()

    def access_token(self) -> SecretStr | None:
        stored = self._stored_valid("access_token")
        return stored.token if stored is not None else None

    def candidates(self) -> list[tuple[AuthMethod, SecretStr]]:
        out: list[tuple[AuthMethod, SecretStr]] = []
        analytics = self.analytics_token()
        if analytics is not None:
            out.append(("analytics_token", analytics))
        access = self.access_token()
        if access is not None:
            out.append(("access_token", access))
        return out

    def status(self) -> AuthStatus:
        saved = self._stored_valid("analytics_token")
        if saved is not None:
            return AuthStatus(True, "analytics_token", saved.expires_at, "Analytics token saved in Settings")
        if self._env_analytics() is not None:
            return AuthStatus(True, "analytics_token", None, "Analytics token from UPSTOX_ANALYTICS_TOKEN")
        access = self._stored_valid("access_token")
        if access is not None:
            until = access.expires_at.strftime("%H:%M on %d %b") if access.expires_at else "unknown"
            return AuthStatus(
                True, "access_token", access.expires_at, f"Daily login token, valid until {until}"
            )
        return AuthStatus(False, "none", None, NO_TOKEN_MESSAGE)
