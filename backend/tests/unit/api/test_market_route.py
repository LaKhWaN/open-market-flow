import shutil
from pathlib import Path

from omf.api.deps import AppServices
from omf.config.loader import EnvSettings, load_config, repo_root
from tests.unit.api.conftest import client_for, make_ctx

KEYS = (
    "kind",
    "broker",
    "price_digits",
    "display_timezone",
    "session_open_display",
    "session_minutes",
    "currency_symbol",
)


def profile(body: dict[str, object]) -> tuple[object, ...]:
    return tuple(body[k] for k in KEYS)


async def market_body(tmp_path: Path, profile_dir: str) -> dict[str, object]:
    ctx = await make_ctx(tmp_path)
    src = repo_root() / "config"
    if profile_dir == "forex":
        shutil.copytree(src / "forex", tmp_path / "cfg")
    else:
        shutil.copytree(src, tmp_path / "cfg", ignore=shutil.ignore_patterns("forex"))
    services: AppServices = ctx.app.state.services
    services.loaded = load_config(tmp_path / "cfg", env=EnvSettings())
    async with client_for(ctx.app) as client:
        r = await client.get("/api/market")
    assert r.status_code == 200
    body: dict[str, object] = r.json()
    return body


async def test_market_route_reports_nse_by_default(tmp_path: Path) -> None:
    body = await market_body(tmp_path, "nse")
    assert profile(body) == ("nse", "upstox", 2, "Asia/Kolkata", "09:15", 375, "₹")


async def test_market_route_reports_the_forex_profile(tmp_path: Path) -> None:
    body = await market_body(tmp_path, "forex")
    assert profile(body) == ("forex", "ctrader", 5, "America/New_York", "17:00", 1439, "")
