"""FastAPI application factory (contracts §7.1)."""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from omf import __version__
from omf.adapters.base import MarketDataAdapter
from omf.adapters.ctrader.adapter import CTraderAdapter
from omf.adapters.ctrader.tokens import CTraderToken, CTraderTokenStoreError, ctrader_token_store
from omf.adapters.upstox.token_store import TokenStoreError
from omf.api import routes_broker, routes_market, routes_meta, routes_replay, sse
from omf.api.deps import AppServices
from omf.api.routes_broker import token_store_for
from omf.api.routes_config import make_config_router
from omf.api.routes_journal import make_journal_router
from omf.api.routes_stats import make_stats_router
from omf.api.security import AccessControlMiddleware, install_log_redaction
from omf.config.loader import EnvSettings, LoadedConfig, repo_root
from omf.journal.store import JournalStore
from omf.market_calendar.clock import Clock
from omf.runtime.live import LiveSession, build_live_session
from omf.runtime.replay_session import ReplayManager
from omf.stats.cache import ZoneStatsCache
from omf.timeutil import IST


def create_app(
    loaded: LoadedConfig,
    env: EnvSettings,
    *,
    clock: Clock | None = None,
    adapter: MarketDataAdapter | None = None,
    live: LiveSession | None = None,
    start_live: bool = True,
    dev_cors: bool = False,
    frontend_dist: Path | None = None,
) -> FastAPI:
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="omf-engine")
    if live is None:
        live = build_live_session(loaded, env, clock=clock, adapter=adapter, executor=executor)
    loaded = live.cfg  # fake mode redirects paths (omf.runtime.fake_clock.fake_config)
    replay = ReplayManager(live.recordings_dir, executor=executor)
    services = AppServices(
        loaded=loaded,
        env=env,
        clock=live.clock,
        adapter=live.adapter,
        calendar=live.calendar,
        live=live,
        replay=replay,
        executor=executor,
        version=__version__,
    )
    stored: list[str] = []
    with contextlib.suppress(TokenStoreError, OSError):
        stored = [t.token.get_secret_value() for t in token_store_for(loaded).load().values()]
    with contextlib.suppress(CTraderTokenStoreError, OSError):
        ct = ctrader_token_store(loaded).load()
        if ct is not None:
            stored += [ct.access_token.get_secret_value(), ct.refresh_token.get_secret_value()]
    services.redactor = install_log_redaction(
        [
            env.upstox_api_secret,
            env.upstox_analytics_token,
            env.omf_lan_password,
            env.ctrader_client_secret,
            *stored,
        ]
    )
    if isinstance(live.adapter, CTraderAdapter):  # a refresh mints a new pair the logs must never show
        redactor = services.redactor

        def remember(token: CTraderToken) -> None:
            redactor.add(token.access_token)
            redactor.add(token.refresh_token)

        live.adapter.on_new_token = remember

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        task = asyncio.create_task(live.run(), name="omf-live") if start_live else None
        try:
            yield
        finally:
            live.stop()
            if task is not None:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
            await replay.stop()
            stats_cache.close()
            journal_store.close()
            live.events.close()
            aclose = getattr(live.adapter, "aclose", None)
            if aclose is not None:
                await aclose()
            executor.shutdown(wait=False, cancel_futures=True)

    app = FastAPI(
        title="Open Market Flow",
        version=__version__,
        description="Self-hosted intraday analytics for NSE F&O stocks. Analytics tool, not investment advice.",
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
    )
    app.state.services = services
    app.add_middleware(AccessControlMiddleware, server=loaded.app.server, password=env.omf_lan_password)
    if dev_cors:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
            allow_methods=["GET", "POST", "PUT", "DELETE"],
            allow_headers=["*"],
            allow_credentials=True,
        )
    app.include_router(routes_meta.router)
    app.include_router(routes_market.router)
    app.include_router(sse.router)
    app.include_router(routes_replay.router)
    app.include_router(routes_broker.router)
    scoring_store = live.scoring_store  # one store per app: routes, methodology and runners (Plan 07)
    data_dir = loaded.resolve_path(loaded.app.paths.data_dir)
    stats_cache = ZoneStatsCache(data_dir / loaded.app.stats.cache_file)
    app.include_router(
        make_stats_router(
            recordings_dir=loaded.resolve_path(loaded.app.paths.recordings_dir),
            cache=stats_cache,
            scoring=scoring_store.current,
            min_sample=loaded.app.stats.min_sample,
            today=lambda: datetime.now(IST).date(),
        )
    )
    journal_store = JournalStore(data_dir / "journal.duckdb")
    app.include_router(
        make_journal_router(
            store=journal_store,
            lan_access=loaded.app.server.lan_access,
            behind_proxy=loaded.app.server.behind_proxy,
            now=lambda: datetime.now(IST),
        )
    )
    app.include_router(
        make_config_router(
            store=scoring_store,
            scoring_path=loaded.config_dir / "scoring.yaml",
            backup_dir=data_dir / "config-backups",
            lan_access=loaded.app.server.lan_access,
            behind_proxy=loaded.app.server.behind_proxy,
            now=lambda: datetime.now(IST),
        )
    )
    dist = frontend_dist if frontend_dist is not None else repo_root() / "frontend" / "dist"
    if (dist / "index.html").is_file():
        mount_frontend(app, dist)
    return app


def mount_frontend(app: FastAPI, dist: Path) -> None:
    """Serve the built SPA from the backend (no-Docker setups). Docker uses nginx instead (Plan 06)."""
    root = dist.resolve()
    index = root / "index.html"
    if (root / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=root / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str) -> Response:
        if path == "api" or path.startswith("api/"):
            return JSONResponse({"detail": "Not Found"}, status_code=404)
        candidate = (root / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(root):
            return FileResponse(candidate)
        return FileResponse(index)
