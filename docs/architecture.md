# Architecture

Open Market Flow is one Python backend process plus a static React frontend. The design rule that matters most: **live and replay go through the identical engine path.** Replay is just a different source of ticks.

## Data pipeline

```
                ┌──────────────────────────── live ────────────────────────────┐
 broker adapter │ ticks ─▶ candle builder (1m) ─▶ recorder (Parquet: ticks + 1m)│
 (Upstox V3)    └───────────────────────┬──────────────────────────────────────┘
                                        │ finished 1m candles
 replay source ── recorded ticks ───────┤ (same candle builder, clock = recorded receive time)
 (Parquet)                              ▼
                     engine — runs ~2 s after each minute closes
                     5m candles aggregated from finished 1m candles
                     strength · breadth · sectors · swings · order blocks ·
                     liquidity · reference levels · VWAP · OI · quality · "why"
                                        │ MarketSnapshot / StockDetail
                                        ▼
                     runtime state (per source: live | replay)
                                        │
                                        ▼
                     FastAPI  ── REST /api/* ── SSE /api/stream ──▶ React UI
```

Before the market opens, `omf prepare` builds the fixed inputs for the day. These are saved into the recording's `meta.json`, so replay uses exactly the same inputs:

- the instrument list;
- the current-month futures (with the expiry rollover rule);
- the F&O ban list;
- ~50 calendar days of daily candles → average daily range (ADR) per stock;
- the previous day's high/low/close and futures OI.

## Module map (`backend/src/omf/`)

| Module | Responsibility |
|---|---|
| `models.py` | Hot-path domain types: `Instrument`, `Tick`, `Candle`, `UniverseMember`, `DayContext` |
| `config/` | Pydantic schemas and loaders for `scoring.yaml`, `app.yaml`, `calendar.yaml` |
| `market_calendar/` | Trading days, holidays, special sessions, session window, live/replay clocks |
| `reference/` | Sector mapping, corporate actions, F&O ban list, universe construction |
| `adapters/` | `MarketDataAdapter` protocol; `upstox/` (auth, instruments, history, V3 feed); `fake.py` for synthetic data |
| `candles/` | Tick → 1m candle builder with finalisation grace; pure 1m → 5m aggregation |
| `history/` | DuckDB store for daily history; ADR; `DayContext` construction |
| `recorder/` | Session recording (ticks, 1m candles, per-minute snapshots, meta) and the replay source |
| `engine/` | Every scoring rule as a pure function; `build_snapshot` / `build_stock_detail` |
| `runtime/` | Session runners (live, replay), minute scheduling, freshness, state and event fan-out |
| `api/` | FastAPI app: REST routes, SSE stream, broker auth routes, localhost/LAN security |
| `methodology/` | Generates the methodology document from the live config |
| `stats/` | (post-v0.1) zone statistics from the user's own recordings |

The frontend (`frontend/src/`) is a React + TypeScript app. Its API types are generated from the backend's OpenAPI schema, so the two sides cannot disagree silently.

## Time rules (why nothing repaints)

- Every timestamp is timezone-aware IST (`Asia/Kolkata`).
- A candle's `ts` is its **bucket start**. The 1-minute candle `09:15` covers `[09:15, 09:16)` and is finished at `09:16:00`.
- At evaluation minute *t*, the engine sees only 1-minute candles finished by *t*, and 5-minute candles aggregated from them that are also finished by *t*.
- A swing point exists only after the *N* candles to its right have closed.
- The engine **recomputes everything from scratch each minute** from data truncated at *t*. There is no hidden incremental state, so a replay at minute *t* equals what was shown live at *t*. Tests enforce both properties: the no-lookahead test (recompute with truncated data and compare) and the determinism test (live run vs replay of the same recording).

## Deployment topology (Docker Compose)

```
 browser ──▶ 127.0.0.1:8000 ──▶ frontend (nginx, :8080)
                                  ├── /            static SPA (deep links → index.html)
                                  ├── /api/stream  SSE, unbuffered, 1 h idle timeout
                                  └── /api/*  ──▶ backend (uvicorn, :8000, compose network only)
                                                    ├── ./config  (rw)  ./data (ro)  ./var (rw)
                                                    └──▶ Upstox APIs (HTTPS / WSS)
```

- Only the frontend publishes a port, and it is bound to `127.0.0.1`. The backend is reachable only on the private compose network. LAN access is opt-in (see README).
- Both containers run as non-root users. All runtime state (`var/`) lives on the host and is never committed.
- `compose.fake.yaml` swaps in the synthetic data adapter and a separate `var-fake/` directory.

## Further reading

- Scoring rules and parameters: [methodology.md](methodology.md)
- Upstox setup: [setup/upstox.md](setup/upstox.md)
