import dataclasses
import shutil
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import time, timedelta
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI

from omf.api.app import create_app
from omf.config.loader import EnvSettings
from omf.market_calendar.calendar import TradingCalendar
from omf.market_calendar.clock import ManualClock
from omf.runtime.fake_clock import fake_config
from omf.runtime.live import LiveSession
from tests.fixtures.synthetic import ts
from tests.unit.runtime.helpers import ClockedFakeAdapter, ClockSleep, cfg_in


@dataclass
class Ctx:
    app: FastAPI
    live: LiveSession
    clock: ManualClock


async def make_ctx(
    tmp_path: Path,
    *,
    env: EnvSettings | None = None,
    server: dict[str, object] | None = None,
    copy_config: bool = False,
) -> Ctx:
    cfg = fake_config(cfg_in(tmp_path))
    if copy_config:  # tests that write scoring.yaml must never touch the repo's real config
        sandbox = tmp_path / "repo-copy"
        shutil.copytree(cfg.config_dir, sandbox / "config")
        shutil.copytree(cfg.reference_dir, sandbox / "data")
        cfg = dataclasses.replace(cfg, config_dir=sandbox / "config")
    if server:
        cfg = dataclasses.replace(
            cfg, app=cfg.app.model_copy(update={"server": cfg.app.server.model_copy(update=server)})
        )
    clock = ManualClock(ts("10:00"))
    adapter = ClockedFakeAdapter(clock, stream_until=time(10, 5))
    live = LiveSession(
        cfg,
        env or EnvSettings(),
        adapter,
        clock,
        calendar=TradingCalendar(cfg.calendar, cfg.app.session),
        sleep=ClockSleep(clock),
        timer_interval=0.01,
        fake=True,
    )
    await live.run(stop_at=ts("10:05") + timedelta(seconds=2))
    app = create_app(
        cfg, env or EnvSettings(), live=live, start_live=False, frontend_dist=tmp_path / "no-frontend-dist"
    )
    return Ctx(app, live, clock)


@pytest.fixture
async def ctx(tmp_path: Path) -> Ctx:
    return await make_ctx(tmp_path)


def client_for(app: FastAPI, host: str = "127.0.0.1") -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=app, client=(host, 50000))
    return httpx.AsyncClient(transport=transport, base_url="http://testserver")


@pytest.fixture
async def client(ctx: Ctx) -> AsyncIterator[httpx.AsyncClient]:
    async with client_for(ctx.app) as c:
        yield c
