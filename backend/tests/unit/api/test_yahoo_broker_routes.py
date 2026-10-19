import dataclasses
import shutil
from pathlib import Path

from omf.adapters.yahoo.adapter import YahooAdapter
from omf.api.deps import AppServices
from omf.config.loader import EnvSettings, load_config, repo_root
from tests.unit.api.conftest import Ctx, client_for, make_ctx


async def yahoo_ctx(tmp_path: Path) -> Ctx:
    ctx = await make_ctx(tmp_path)
    shutil.copytree(repo_root() / "config" / "forex", tmp_path / "forex-config")
    env = EnvSettings(omf_broker="yahoo")
    cfg = load_config(tmp_path / "forex-config", env=env)
    paths = cfg.app.paths.model_copy(update={"data_dir": tmp_path / "var"})
    cfg = dataclasses.replace(cfg, app=cfg.app.model_copy(update={"paths": paths}))
    services: AppServices = ctx.app.state.services
    services.loaded = cfg
    services.adapter = YahooAdapter.from_config(cfg, env, ctx.clock)
    return ctx


async def test_status_is_ok_without_any_login(tmp_path: Path) -> None:
    ctx = await yahoo_ctx(tmp_path)
    async with client_for(ctx.app) as client:
        body = (await client.get("/api/broker/status")).json()
        market = (await client.get("/api/market")).json()
    assert body["ok"] is True and body["method"] == "none" and "dev only" in body["message"]
    assert market["broker"] == "yahoo" and market["kind"] == "forex"


async def test_there_is_nothing_to_log_in_to(tmp_path: Path) -> None:
    ctx = await yahoo_ctx(tmp_path)
    async with client_for(ctx.app) as client:
        assert (await client.post("/api/broker/token", json={"token": "x" * 40})).status_code == 409
        assert (await client.get("/api/broker/login", follow_redirects=False)).status_code == 409
        r = await client.get("/api/broker/callback?code=abc", follow_redirects=False)
    assert r.status_code == 303 and "broker=error" in r.headers["location"]
