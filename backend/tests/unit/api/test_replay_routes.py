import httpx

from tests.fixtures.synthetic import SESSION_DATE


async def test_sessions_lists_recorded_day(client: httpx.AsyncClient) -> None:
    rows = (await client.get("/api/replay/sessions")).json()
    assert rows[0]["date"] == SESSION_DATE.isoformat()
    assert rows[0]["has_ticks"] is True and rows[0]["minutes"] >= 6


async def test_start_seek_detail_stop(client: httpx.AsyncClient) -> None:
    r = await client.post("/api/replay/start", json={"date": SESSION_DATE.isoformat(), "speed": 4})
    assert r.status_code == 200
    state = r.json()
    assert state["minute"] == "10:00" and state["first_minute"] == "10:00" and state["last_minute"] == "10:05"
    assert state["speed"] == 4 and state["playing"] is False

    state = (await client.post("/api/replay/control", json={"action": "seek", "minute": "10:03"})).json()
    assert state["minute"] == "10:03"
    snap = (await client.get("/api/snapshot", params={"source": "replay"})).json()
    assert snap["mode"] == "replay" and snap["as_of"].startswith("2026-01-05T10:03")
    row = (snap["bullish"] or snap["bearish"])[0]
    detail = await client.get(f"/api/stocks/{row['symbol']}", params={"source": "replay"})
    assert detail.status_code == 200 and detail.json()["as_of"] == snap["as_of"]
    status = (await client.get("/api/status", params={"source": "replay"})).json()
    assert status["freshness"] == "REPLAY" and status["replay"]["minute"] == "10:03"

    stopped = await client.post("/api/replay/control", json={"action": "stop"})
    assert stopped.status_code == 200 and stopped.json()["playing"] is False
    status = (await client.get("/api/status", params={"source": "replay"})).json()
    assert status["replay"] is None
    assert (await client.get("/api/snapshot", params={"source": "replay"})).status_code == 404


async def test_errors(client: httpx.AsyncClient) -> None:
    assert (await client.post("/api/replay/control", json={"action": "play"})).status_code == 409
    assert (await client.post("/api/replay/start", json={"date": "2020-01-01"})).status_code == 404
    assert (
        await client.post("/api/replay/start", json={"date": SESSION_DATE.isoformat(), "speed": 500})
    ).status_code == 422
    await client.post("/api/replay/start", json={"date": SESSION_DATE.isoformat()})
    r = await client.post("/api/replay/control", json={"action": "seek", "minute": "15:00"})
    assert r.status_code == 400 and "between 10:00 and 10:05" in r.json()["detail"]
    assert (await client.post("/api/replay/control", json={"action": "seek"})).status_code == 400
    assert (await client.post("/api/replay/control", json={"action": "jump"})).status_code == 422
    await client.post("/api/replay/control", json={"action": "stop"})
