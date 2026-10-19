"""cTrader (Spotware) OAuth: authorize URL, code exchange and refresh.

Spotware's token endpoint is a GET with the code, secret and tokens in the query string, so this module
never logs or formats a URL, and no AdapterError message carries one. httpx logs every request URL at INFO,
so its logger is held at WARNING here.
"""

from __future__ import annotations

import logging
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlencode

import httpx
from pydantic import SecretStr

from omf.adapters.base import AdapterError
from omf.adapters.ctrader.tokens import CTraderToken
from omf.timeutil import ensure_ist

AUTH_URL = "https://id.ctrader.com/my/settings/openapi/grantingaccess/"
TOKEN_URL = "https://openapi.ctrader.com/apps/token"

logging.getLogger("httpx").setLevel(logging.WARNING)  # its INFO line would put the token URL in logs


def authorize_url(client_id: str, redirect_uri: str, state: str) -> str:
    query = urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "scope": "accounts",
            "product": "web",
            "state": state,
        }
    )
    return f"{AUTH_URL}?{query}"


async def _token_request(http: httpx.AsyncClient, params: dict[str, str], now: datetime) -> CTraderToken:
    try:
        response = await http.get(TOKEN_URL, params=params)
    except httpx.HTTPError as exc:  # str(exc) can embed the URL, so only the type is reported
        raise AdapterError(f"cTrader token request failed: network error {type(exc).__name__}") from None
    try:
        payload: Any = response.json()
    except ValueError:
        payload = None
    if not isinstance(payload, dict):
        raise AdapterError(f"cTrader token request failed: HTTP {response.status_code}, not a JSON object")
    if payload.get("errorCode") is not None:
        raise AdapterError(f"cTrader token request failed: {payload['errorCode']}")
    if response.status_code != 200:
        raise AdapterError(f"cTrader token request failed: HTTP {response.status_code}")
    access, refresh, expires_in = (
        payload.get("accessToken"),
        payload.get("refreshToken"),
        payload.get("expiresIn"),
    )
    if not (isinstance(access, str) and access and isinstance(refresh, str) and refresh):
        raise AdapterError("cTrader token request failed: no tokens in response")
    if isinstance(expires_in, bool) or not isinstance(expires_in, int | float):
        raise AdapterError("cTrader token request failed: no expiry in response")
    return CTraderToken(
        SecretStr(access), SecretStr(refresh), ensure_ist(now) + timedelta(seconds=expires_in)
    )


async def exchange_code(
    http: httpx.AsyncClient,
    *,
    code: str,
    client_id: str,
    client_secret: SecretStr,
    redirect_uri: str,
    now: datetime,
) -> CTraderToken:
    return await _token_request(
        http,
        {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "client_id": client_id,
            "client_secret": client_secret.get_secret_value(),
        },
        now,
    )


async def refresh_token(
    http: httpx.AsyncClient,
    *,
    token: CTraderToken,
    client_id: str,
    client_secret: SecretStr,
    now: datetime,
) -> CTraderToken:
    new = await _token_request(
        http,
        {
            "grant_type": "refresh_token",
            "refresh_token": token.refresh_token.get_secret_value(),
            "client_id": client_id,
            "client_secret": client_secret.get_secret_value(),
        },
        now,
    )
    return replace(new, account_id=token.account_id)
