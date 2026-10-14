import os
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path

import pytest
import yaml
from fastapi import FastAPI, Request, Response
from httpx import ASGITransport, AsyncClient

from omf.api.routes_config import make_config_router
from omf.config.editor import render_scoring_yaml
from omf.config.live import ScoringConfigStore
from omf.config.schema import ScoringConfig
from omf.timeutil import IST

HEADERS = {"X-OMF-Request": "1"}
NOW = datetime(2026, 1, 5, 18, 30, tzinfo=IST)


def _setup(
    tmp_path: Path, *, lan_access: bool = False, behind_proxy: bool = False
) -> tuple[FastAPI, ScoringConfigStore, Path]:
    config_dir = tmp_path / "config"
    config_dir.mkdir(parents=True)
    scoring_path = config_dir / "scoring.yaml"
    scoring_path.write_text(render_scoring_yaml(ScoringConfig()), encoding="utf-8")
    store = ScoringConfigStore(ScoringConfig())
    app = FastAPI()

    @app.middleware("http")
    async def fake_lan_auth(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request.state.lan_authenticated = request.headers.get("authorization") == "Basic ok"
        return await call_next(request)

    app.include_router(
        make_config_router(
            store=store,
            scoring_path=scoring_path,
            backup_dir=tmp_path / "backups",
            lan_access=lan_access,
            behind_proxy=behind_proxy,
            now=lambda: NOW,
        )
    )
    return app, store, scoring_path


def _client(app: FastAPI, host: str = "127.0.0.1") -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app, client=(host, 50000)), base_url="http://test")


def _config(k: float = 3.0) -> dict[str, object]:
    raw = ScoringConfig().model_dump(mode="json")
    raw["strength"]["k"] = k
    return raw


async def test_get_describes_editor(tmp_path: Path) -> None:
    app, store, _ = _setup(tmp_path)
    async with _client(app) as client:
        body = (await client.get("/api/config/scoring")).json()
    assert body["editable"] is True and body["reason"] is None
    assert body["scoring_hash"] == store.current()[1]
    assert len(body["fields"]) == 28
    assert body["config"] == body["defaults"] == ScoringConfig().model_dump(mode="json")


async def test_validate_reports_errors_and_changes(tmp_path: Path) -> None:
    app, _, _ = _setup(tmp_path)
    bad = _config()
    bad["quality"]["weights"]["strength"] = 0.9  # type: ignore[index]
    async with _client(app) as client:
        invalid = (await client.post("/api/config/scoring/validate", json={"config": bad})).json()
        valid = (await client.post("/api/config/scoring/validate", json={"config": _config()})).json()
    assert invalid["valid"] is False and invalid["errors"][0]["path"] == "quality.weights"
    assert valid == {"valid": True, "errors": [], "changes": [{"path": "strength.k", "old": 2.0, "new": 3.0}]}


async def test_put_requires_csrf_header(tmp_path: Path) -> None:
    app, store, path = _setup(tmp_path)
    before = path.read_text(encoding="utf-8")
    async with _client(app) as client:
        res = await client.put(
            "/api/config/scoring", json={"config": _config(), "base_hash": store.current()[1]}
        )
    assert res.status_code == 403
    assert path.read_text(encoding="utf-8") == before


async def test_put_saves_notifies_and_backs_up(tmp_path: Path) -> None:
    app, store, path = _setup(tmp_path)
    seen: list[str] = []
    store.add_listener(lambda cfg, h: seen.append(h))
    async with _client(app) as client:
        res = await client.put(
            "/api/config/scoring",
            headers=HEADERS,
            json={"config": _config(), "base_hash": store.current()[1]},
        )
    assert res.status_code == 200
    body = res.json()
    assert body["scoring_hash"] == store.current()[1] == seen[0]
    assert body["changes"] == [{"path": "strength.k", "old": 2.0, "new": 3.0}]
    assert body["effective"] == "from the next minute"
    assert Path(body["backup"]).is_file()
    assert ScoringConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8"))).strength.k == 3.0


async def test_stale_base_hash_conflicts(tmp_path: Path) -> None:
    app, store, path = _setup(tmp_path)
    stale = store.current()[1]
    async with _client(app) as client:
        first = await client.put(
            "/api/config/scoring", headers=HEADERS, json={"config": _config(3.0), "base_hash": stale}
        )
        after_first = path.read_text(encoding="utf-8")
        second = await client.put(
            "/api/config/scoring", headers=HEADERS, json={"config": _config(4.0), "base_hash": stale}
        )
    assert (first.status_code, second.status_code) == (200, 409)
    assert path.read_text(encoding="utf-8") == after_first
    assert store.current()[0].strength.k == 3.0


async def test_put_invalid_is_422_with_errors(tmp_path: Path) -> None:
    app, store, _ = _setup(tmp_path)
    async with _client(app) as client:
        res = await client.put(
            "/api/config/scoring",
            headers=HEADERS,
            json={"config": _config(-1.0), "base_hash": store.current()[1]},
        )
    assert res.status_code == 422
    assert res.json()["detail"]["errors"][0]["path"] == "strength.k"


async def test_write_failure_is_503_and_store_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, store, path = _setup(tmp_path)
    before_hash = store.current()[1]

    def disk_full(*_: object, **__: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr("omf.api.routes_config.write_scoring_atomic", disk_full)
    async with _client(app) as client:
        res = await client.put(
            "/api/config/scoring", headers=HEADERS, json={"config": _config(), "base_hash": before_hash}
        )
    assert res.status_code == 503
    assert "No space left on device" in res.json()["detail"]
    assert store.current()[1] == before_hash


@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root ignores directory permissions")
async def test_read_only_config_dir(tmp_path: Path) -> None:
    app, store, path = _setup(tmp_path)
    path.parent.chmod(0o555)
    path.chmod(0o444)
    try:
        async with _client(app) as client:
            body = (await client.get("/api/config/scoring")).json()
            res = await client.put(
                "/api/config/scoring",
                headers=HEADERS,
                json={"config": _config(), "base_hash": store.current()[1]},
            )
    finally:
        path.parent.chmod(0o755)
        path.chmod(0o644)
    assert body["editable"] is False and "read-only" in body["reason"]
    assert res.status_code == 503


async def test_lan_access_requires_authentication(tmp_path: Path) -> None:
    app, store, _ = _setup(tmp_path, lan_access=True)
    payload = {"config": _config(), "base_hash": store.current()[1]}
    async with _client(app, host="192.168.1.20") as client:
        assert (await client.get("/api/config/scoring")).json()["editable"] is False
        assert (await client.put("/api/config/scoring", headers=HEADERS, json=payload)).status_code == 403
        authed = {**HEADERS, "Authorization": "Basic ok"}
        assert (await client.put("/api/config/scoring", headers=authed, json=payload)).status_code == 200


async def test_lan_access_loopback_allowed_unless_behind_proxy(tmp_path: Path) -> None:
    direct, store, _ = _setup(tmp_path / "a", lan_access=True)
    proxied, store2, _ = _setup(tmp_path / "b", lan_access=True, behind_proxy=True)
    async with _client(direct) as client:
        ok = await client.put(
            "/api/config/scoring",
            headers=HEADERS,
            json={"config": _config(), "base_hash": store.current()[1]},
        )
    async with _client(proxied) as client:
        blocked = await client.put(
            "/api/config/scoring",
            headers=HEADERS,
            json={"config": _config(), "base_hash": store2.current()[1]},
        )
    assert (ok.status_code, blocked.status_code) == (200, 403)
