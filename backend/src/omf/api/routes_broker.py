"""Broker connection: status, paste an analytics token, or daily OAuth login (spec §4.5, contracts §11.5)."""

from __future__ import annotations

import logging
import secrets
from datetime import timedelta
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import SecretStr

from omf.adapters.base import AdapterError
from omf.adapters.upstox.auth import authorize_url, exchange_code
from omf.adapters.upstox.token_store import StoredToken, TokenStore
from omf.api.deps import AppServices, get_services
from omf.api.routes_market import broker_status
from omf.api.schemas import AuthStatusOut, ErrorOut, TokenIn
from omf.config.loader import LoadedConfig

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/broker", tags=["broker"])
Services = Annotated[AppServices, Depends(get_services)]
OAUTH_STATE_TTL = timedelta(minutes=10)


def token_store_for(loaded: LoadedConfig) -> TokenStore:
    return TokenStore(loaded.resolve_path(loaded.app.paths.data_dir) / "tokens.json")


def _settings_redirect(query: str) -> RedirectResponse:
    return RedirectResponse(f"/settings?{query}", status_code=303)


@router.get("/status", response_model=AuthStatusOut)
async def status(services: Services) -> AuthStatusOut:
    return await broker_status(services)


@router.post("/token", response_model=AuthStatusOut, responses={409: {"model": ErrorOut}})
async def save_token(body: TokenIn, services: Services) -> AuthStatusOut:
    if services.adapter.name == "fake":
        raise HTTPException(409, "the fake broker does not use tokens")
    store = token_store_for(services.loaded)
    store.save(StoredToken("analytics_token", SecretStr(body.token.strip()), services.clock.now(), None))
    if services.redactor:
        services.redactor.add(body.token.strip())
    log.info("analytics token saved to %s", store.path)
    return await broker_status(services)


@router.get("/login", status_code=307, responses={400: {"model": ErrorOut}})
async def login(services: Services) -> RedirectResponse:
    env = services.env
    if not env.upstox_api_key or not env.upstox_redirect_uri:
        raise HTTPException(400, "Set UPSTOX_API_KEY and UPSTOX_REDIRECT_URI in .env, then restart")
    now = services.clock.now()
    for stale in [s for s, expiry in services.oauth_states.items() if expiry <= now]:
        del services.oauth_states[stale]
    state = secrets.token_urlsafe(24)
    services.oauth_states[state] = now + OAUTH_STATE_TTL
    return RedirectResponse(
        authorize_url(env.upstox_api_key, env.upstox_redirect_uri, state), status_code=307
    )


@router.get("/callback", status_code=303)
async def callback(
    services: Services, code: str | None = None, state: str | None = None, error: str | None = None
) -> RedirectResponse:
    if error is not None or code is None:
        return _settings_redirect("broker=error&reason=denied")
    expiry = services.oauth_states.pop(state or "", None)
    now = services.clock.now()
    if expiry is None or expiry <= now:
        return _settings_redirect("broker=error&reason=state")
    env = services.env
    if not env.upstox_api_key or not env.upstox_redirect_uri or env.upstox_api_secret is None:
        return _settings_redirect("broker=error&reason=config")
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            token = await exchange_code(
                client,
                code=code,
                api_key=env.upstox_api_key,
                api_secret=env.upstox_api_secret,
                redirect_uri=env.upstox_redirect_uri,
                now=now,
            )
            if services.redactor:
                services.redactor.add(token.token.get_secret_value())
    except AdapterError as exc:
        log.warning("Upstox login failed: %s", exc)  # AdapterError messages never contain secrets (Plan 03)
        return _settings_redirect("broker=error&reason=exchange")
    token_store_for(services.loaded).save(token)
    log.info("Upstox access token saved (valid until %s)", token.expires_at)
    return _settings_redirect("broker=connected")
