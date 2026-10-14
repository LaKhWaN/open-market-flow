from pathlib import Path
from typing import Any

import pytest
import uvicorn
from typer.testing import CliRunner

from omf.api.app import create_app
from omf.cli import app as cli
from tests.unit.api.conftest import Ctx, client_for


@pytest.fixture
def captured(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    seen: dict[str, Any] = {}

    def fake_run(application: object, **kwargs: Any) -> None:
        seen["app"] = application
        seen.update(kwargs)

    monkeypatch.setattr(uvicorn, "run", fake_run)
    monkeypatch.setenv("OMF_BROKER", "fake")
    monkeypatch.delenv("OMF_TRUST_PROXY", raising=False)
    return seen


def test_serve_defaults_to_loopback(captured: dict[str, Any]) -> None:
    result = CliRunner().invoke(cli, ["serve"])
    assert result.exit_code == 0, result.output
    assert captured["host"] == "127.0.0.1" and captured["port"] == 8000
    assert captured["proxy_headers"] is False


def test_serve_refuses_public_bind(captured: dict[str, Any]) -> None:
    result = CliRunner().invoke(cli, ["serve", "--host", "0.0.0.0"])
    assert result.exit_code == 2
    assert "Refusing to listen on 0.0.0.0" in result.output
    assert "app" not in captured


def test_serve_public_bind_behind_proxy(captured: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OMF_TRUST_PROXY", "1")
    result = CliRunner().invoke(cli, ["serve", "--host", "0.0.0.0", "--port", "8001"])
    assert result.exit_code == 0, result.output
    assert captured["host"] == "0.0.0.0" and captured["port"] == 8001
    assert captured["proxy_headers"] is True and captured["forwarded_allow_ips"] == "*"


async def test_frontend_mount_serves_spa(ctx: Ctx, tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text('<div id="root"></div>', encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (dist / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("nope", encoding="utf-8")
    app = create_app(ctx.live.cfg, ctx.live.env, live=ctx.live, start_live=False, frontend_dist=dist)
    async with client_for(app) as client:
        for path in ("/", "/settings", "/replay", "/methodology"):
            r = await client.get(path)
            assert r.status_code == 200 and 'id="root"' in r.text
        assert (await client.get("/assets/app.js")).text == "console.log(1)"
        assert (await client.get("/favicon.svg")).text == "<svg/>"
        missing_api = await client.get("/api/does-not-exist")
        assert missing_api.status_code == 404 and missing_api.json() == {"detail": "Not Found"}
        traversal = await client.get("/..%2fsecret.txt")
        assert "nope" not in traversal.text
        assert (await client.get("/api/health")).json()["ok"] is True


async def test_no_dist_no_mount(ctx: Ctx, tmp_path: Path) -> None:
    app = create_app(
        ctx.live.cfg, ctx.live.env, live=ctx.live, start_live=False, frontend_dist=tmp_path / "none"
    )
    async with client_for(app) as client:
        assert (await client.get("/settings")).status_code == 404
