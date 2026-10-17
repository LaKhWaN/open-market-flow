"""App-level wiring of Plan 07: stats and scoring-editor routes share one live scoring store."""

from pathlib import Path

from tests.unit.api.conftest import client_for, make_ctx


async def test_stats_and_config_routes_and_methodology_follow_the_store(tmp_path: Path) -> None:
    ctx = await make_ctx(tmp_path, copy_config=True)
    async with client_for(ctx.app) as client:
        stats = await client.get("/api/stats/zones")
        assert stats.status_code == 200 and stats.json()["sessions"] == 0

        editor = await client.get("/api/config/scoring")
        assert editor.status_code == 200
        body = editor.json()
        assert len(body["fields"]) == 28
        assert "K = 2.0" in (await client.get("/api/methodology")).json()["markdown"]

        edited = {**body["config"], "strength": {**body["config"]["strength"], "k": 3.0}}
        put = await client.put(
            "/api/config/scoring",
            json={"config": edited, "base_hash": body["scoring_hash"]},
            headers={"X-OMF-Request": "1"},
        )
        assert put.status_code == 200, put.text
        assert "K = 3.0" in (await client.get("/api/methodology")).json()["markdown"]
        assert (await client.get("/api/methodology")).json()["config"]["strength"]["k"] == 3.0
        assert "k: 3.0" in (ctx.live.cfg.config_dir / "scoring.yaml").read_text()


async def test_journal_is_served_and_stored_under_the_data_dir(tmp_path: Path) -> None:
    ctx = await make_ctx(tmp_path)
    async with client_for(ctx.app) as client:
        trade = {
            "trade_date": "2026-01-05",
            "symbol": "FAKEIT",
            "side": "short",
            "qty": 5,
            "entry": 100,
            "exit": 98,
        }
        created = await client.post("/api/journal", json=trade, headers={"X-OMF-Request": "1"})
        assert created.status_code == 201, created.text
        assert (await client.get("/api/journal")).json()["summary"]["net_pnl"] == 10.0
    data_dir = ctx.live.cfg.resolve_path(ctx.live.cfg.app.paths.data_dir)
    assert (data_dir / "journal.duckdb").is_file()
