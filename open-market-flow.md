# Open Market Flow — Project Brief

> **For Claude Code:** This is the full brief for a new project. Please start in planning mode: read the whole document, propose an implementation plan and repo layout, list any assumptions or open questions, and confirm with me before writing code. Where this brief mentions broker API details (endpoints, limits, auth), **verify against the broker's current official docs** — those details may be outdated or wrong here. Never invent API fields.

---

## 1. What we are building

An **open-source, self-hosted intraday market dashboard for Indian F&O stocks** (the ~200 NSE stocks that have futures & options).

It turns the whole F&O universe into one glanceable page:

- Where the market is leaning (breadth, sectors).
- Which stocks are moving most strongly and cleanly, bullish and bearish (top 20 each side, refreshed every minute).
- For each of those stocks: a chart with a rule-based **order block zone**, **liquidity levels**, VWAP, and the levels where the chart idea is invalidated.
- A plain-English explanation of **why** each stock is on the board.

### The core idea: curation, not more data

Free tools already show everything (scanners, heatmaps, OI tables), but a normal trader can't tell what matters. This product makes opinionated choices for the user: one method, one shortlist, one page. Every number on screen has a documented, testable definition.

### Reference product

A paid product, **OrderBlock (order-block.com, ~₹7,999/year)**, does something similar. It has publicly disclosed its strength formula and most of its order-block rules (see §5). We implement the same *kind* of functionality with our own transparent rules.

**Do not** copy their name, branding, UI layouts/screenshots, or marketing text. Our product is called **Open Market Flow**.

### Our differentiators

1. **Fully open and documented** methodology, including the parts the paid product keeps hidden.
2. **Free**: users bring their own broker API (several Indian brokers offer free market-data APIs).
3. **Point-in-time correct**: nothing repaints; historical replay shows exactly what was knowable at that minute.
4. **Honest framing**: an analysis tool, not a tips service. Order blocks are a chart interpretation, not proof of institutional orders.
5. **(Post-v0.1)** A stats page showing how often zones actually held, from the user's own recorded sessions.

---

## 2. Scope

### In scope for v0.1

- Data pipeline from **one free broker API** (Upstox, primary), behind an adapter interface.
- Live candle building (1-min and 5-min) from the websocket stream.
- Session recording to local disk, and a **replay mode** for any recorded day.
- Engine: strength score, boards, breadth, sector flow, order blocks, liquidity, reference levels, VWAP, OI build-up labels, setup-quality score.
- Web UI: market overview, bullish/bearish boards, stock detail chart, methodology page, freshness indicators.
- **Mobile responsive** layout (works in a phone browser; boards stack vertically). No dedicated mobile app or PWA work in v0.1.
- One-command setup via Docker Compose.
- Docs: README, per-broker setup guide, full scoring spec.

### Explicitly out of scope for v0.1

- Order placement or any broker execution.
- Alerts/notifications, trading journal, community features, learning content.
- Native mobile app / PWA / offline support (responsive web only).
- A public hosted website (blocked on compliance, see §9).
- Index options analytics, AI/LLM features.

---

## 3. Users

**Primary (v0.1):** Developer-traders in India who are comfortable creating a broker API key and running Docker. Often trade the first hour of the session.

**Later:** Less technical traders, if a hosted version becomes legally possible.

---

## 4. Product: screens and behaviour

### 4.1 Home (single page)

**Market strip (top)**
- **Breadth bar:** count of F&O stocks up vs down vs previous close; colour follows the day's direction, but always labelled with numbers (never colour alone).
- **Market dot map:** every F&O stock as a dot. Suggested encoding: x-axis grouped by sector (with jitter), y-axis = % change from previous close (or signed strength — make this switchable). Bullish/bearish/choppy classification shown by colour **and** shape. Hover shows ticker and values; click opens detail.
- **Sector flow panel:** sectors ranked by average signed strength of their F&O stocks; leading and lagging sectors called out.

**Boards (main area)**
- Two side-by-side lists (stacked on narrow screens): **Bullish** and **Bearish**, top 20 each.
- Each row: rank, rank change since previous minute (▲/▼ n), ticker, company name, sector, LTP, % change, strength score, setup label (e.g. long build-up), small sparkline.
- New entries into the top 10 get a brief highlight.
- Board refreshes every minute without losing the user's scroll position or open detail panel.

**Status**
- Always-visible freshness badge: `LIVE` / `STALE` (no tick for > N seconds) / `REPLAY <date time>` / `MARKET CLOSED` / `HOLIDAY`.
- Last update time.

### 4.2 Stock detail (drawer or modal, keeps place in overview)

- 5-min candlestick chart for the session (with option to see 1-min).
- Overlays: active order block zone (box), earlier zones of the day drawn only over the part of the day when they were active, liquidity levels (lines), VWAP, previous day high/low, invalidation level, next reference levels.
- Only the current setup carries labels, to keep the chart clean.
- Stats panel: strength, % change, ADR, VWAP relation, OI change and build-up label, setup-quality score **with its component breakdown**.
- **"Why it's here"** text generated from the rules, e.g. *"Up 2.1% from open, 1.8× its average daily range, move is one-sided (up-excursion 5× down-excursion). Bullish order block 836.20–838.40 formed 10:15 after a break above 841.90. Invalidated on a 5-min close below 836.20."*
- Data timestamp and freshness.
- Next/previous stock navigation; search any F&O stock.

### 4.3 Replay

- Pick a recorded date; play/pause/step by minute; speed control.
- The board, map, and charts rebuild exactly as they would have looked live at each minute.

### 4.4 Methodology page (in-app)

- Human-readable explanation of every metric and rule, with current parameter values. Generated from the same config the engine uses so docs never drift from code.

### 4.5 Settings

- Broker connection (enter keys, daily login flow if required).
- View parameters (editable via config file in v0.1; UI editing optional).

### 4.6 Language and tone (important — see §9)

- Neutral, analytical wording. Use "reference level", "invalidation level", "zone", "setup". **Avoid** "buy", "sell", "target", "sure-shot", "recommendation", "institutional money is here".
- Persistent disclaimer: analytics tool, not investment advice.

---

## 5. Scoring specification (v0)

All parameters live in one config file (e.g. `config/scoring.yaml`) with defaults below. Every rule must be implemented as a pure function with unit tests. All computations are **point-in-time**: at minute *t*, only data up to *t* is used.

### 5.1 Universe

- All NSE equity stocks with active F&O contracts, from the broker's instrument master.
- For each stock also track its **current-month future** (for OI). Handle expiry rollover (switch to next month on/after expiry day — rule configurable).
- Exclude stocks in the NSE F&O ban list from boards (show them greyed with a label) — configurable.

### 5.2 Average daily range (ADR)

- `ADR = mean(high − low)` of daily candles over completed sessions in the last **50 calendar days** (≈35 trading days). Configurable: window, and whether to use high−low range or |close − open|.
- Computed once before market open; fixed for the day.
- Must use **corporate-action-adjusted** prices (splits/bonuses distort the range otherwise).

### 5.3 Strength score (matches the reference product's published formula)

At each minute, from the day's open (O), session high (H), session low (L), last price (P):

```
up_excursion   = H − O
down_excursion = O − L

if up_excursion > K × down_excursion and P > O:   direction = bullish, move = P − O
elif down_excursion > K × up_excursion and P < O: direction = bearish, move = O − P
else:                                             direction = choppy,  strength = 0

strength = move / ADR
```

- Default `K = 2`.
- Recomputed every minute from 1-minute data.
- Board ranking: by strength descending within each direction; tiebreak by absolute % change.
- Rank change = rank now vs rank at previous minute.

### 5.4 Breadth

- Up count / down count / unchanged vs previous close across the universe.
- Also bullish / bearish / choppy counts from §5.3.

### 5.5 Sector flow

- Sector mapping from a maintained CSV in the repo (`data/sectors.csv`: symbol → sector).
- Sector score = mean signed strength (bullish +, bearish −, choppy 0) of its F&O stocks. Also show % change average and constituent count.

### 5.6 Swing points (5-min, finished candles only)

- Swing high: a candle whose high is greater than the highs of the `N` candles on each side. Swing low mirrored. Default `N = 2`.
- **A swing is only confirmed after its N right-side candles have closed.** It must not exist in the data before that moment (no lookahead).

### 5.7 Order blocks (5-min, finished candles only)

Computed for all stocks (cheap) but displayed for the top 20 on each board.

**Bullish order block:**
1. **Break of structure (BOS):** a 5-min candle **closes** above the most recent confirmed swing high (wicks don't count).
2. **Order block candle:** the last bearish candle (close < open) before the impulse leg that produced the BOS (search back from the BOS candle to the swing low where the leg began).
3. **Displacement check (validity):** the impulse leg must either contain a fair value gap (for some candle i in the leg, `high[i−1] < low[i+1]`), **or** the BOS candle's close must exceed the order block's high by at least the average 5-min candle range (mean of last 20 five-min ranges). Otherwise discard.
4. **Zone:** order block candle's low to high (configurable: full range vs body only).
5. **States:** `untested` → `tested` (price trades into zone) → `invalid` (any later 5-min candle **closes** below zone low). Invalid zones stop being active but remain in history.

**Bearish order block:** mirror image (BOS on close below swing low; last bullish candle before the down leg; invalidated on 5-min close above zone high).

**Active zone for a stock:** the most recent valid, non-invalidated zone matching the stock's board direction.

**History:** keep every zone formed during the day with its formation time and invalidation time, so charts can draw each zone only over the period it was active.

### 5.8 Liquidity levels

- **Unswept swing levels:** confirmed swing highs/lows that no later 5-min candle has **closed** beyond.
- **Equal highs/lows:** two or more swing highs (or lows) within a tolerance (default `0.1 × ADR` — configurable) form one liquidity level.
- **Previous day high and low** are always liquidity levels until closed beyond.
- When a level is closed beyond, mark it swept (keep in history).

### 5.9 Reference levels (shown on detail panel)

For an active bullish zone (bearish mirrored):
- **Invalidation level:** zone low.
- **Next level 1, Next level 2:** the nearest unswept liquidity levels above current price; if none in range, the nearest swing highs; if none, leave blank.
- **Room-to-risk ratio:** `(Next level 1 − current price) / (current price − invalidation level)`. Shown as a number only, no advice.

### 5.10 VWAP

- Session VWAP from 1-min candles (typical price × volume). Show price above/below VWAP and distance in % and in ADR units.

### 5.11 OI build-up labels (F&O futures)

Using current-month future: change in OI vs previous day close OI, and change in futures price.

| Price | OI | Label |
|---|---|---|
| ↑ | ↑ | Long build-up |
| ↓ | ↑ | Short build-up |
| ↑ | ↓ | Short covering |
| ↓ | ↓ | Long unwinding |

Only show a label when |OI change| exceeds a configurable threshold; otherwise "No clear OI signal". Hide entirely if OI data is unavailable.

### 5.12 Setup-quality score (our transparent replacement for the reference product's undisclosed "liquidity score")

A documented composite in 0–100. Each component is 0–1, weights in config, and **the UI always shows the component breakdown**.

| Component | Default definition | Default weight |
|---|---|---|
| Strength | percentile of strength within today's universe | 0.30 |
| Market alignment | 1 if board direction matches breadth majority, 0.5 if mixed, 0 if against | 0.15 |
| Sector alignment | 1 if stock's sector score has same sign, scaled by magnitude | 0.15 |
| Zone proximity | 1 when price is inside/near active zone, decaying with distance in ADR units; 0 if no active zone | 0.15 |
| Room-to-risk | scaled from ratio (e.g. ≥2 → 1, ≤0.5 → 0) | 0.15 |
| OI confirmation | 1 if OI label agrees with direction (long build-up / short covering for bullish), 0 otherwise or unavailable | 0.10 |

This is a v0 heuristic. The point is transparency and later evaluation with recorded data, not claims of predictive power.

### 5.13 Freshness

- `LIVE`: last tick within 15 s (configurable) during market hours.
- `STALE`: market open but no tick beyond threshold.
- `REPLAY`: running a recorded session.
- `MARKET CLOSED` / `HOLIDAY`: show last session's closing board with a clear label.

---

## 6. Data sources

### 6.1 Primary: Upstox API (free)

Reported (verify all of this against current docs):
- Free API access for account holders.
- Websocket feed with high instrument limits (reported up to thousands of instruments), protobuf-encoded.
- Historical candles, including intraday minute data with open interest.
- A separate read-only analytics/data token that may avoid the daily OAuth login — **verify**; this would remove major friction.

Requirements from the feed:
- ~200 equities + ~200 current-month futures ≈ 400 instruments streaming.
- Daily candles for ~50 calendar days for each equity (fetched once pre-market; respect rate limits with throttling and retries).
- Today's 1-min intraday candles for **backfill** when the app starts mid-session.

### 6.2 Broker adapter interface

Design so other brokers plug in later (Angel One SmartAPI and Fyers are also reportedly free for data; Zerodha charges; Dhan pricing to be checked; OpenAlgo can act as a multi-broker bridge).

```
class MarketDataAdapter:
    def login(...)                          # handle broker auth / token refresh
    def get_instruments() -> list[Instrument]  # equities + F&O futures, lot sizes, expiries
    def get_daily_history(symbols, days) -> candles
    def get_intraday_history(symbols, date, interval) -> candles   # for backfill
    def stream(instruments) -> async iterator[Tick]                # normalized ticks
```

All adapters output the same normalized `Instrument`, `Tick`, `Candle` models.

### 6.3 Reference data maintained in repo

- `data/sectors.csv` — symbol → sector.
- `config/calendar.yaml` — NSE trading holidays and special sessions (e.g. Muhurat) per year, with session timings. Update yearly.

---

## 7. Tech stack

| Layer | Choice |
|---|---|
| Language (backend) | Python 3.11+ |
| Web framework | FastAPI (REST + WebSocket or Server-Sent Events for live pushes) |
| Data processing | pandas / numpy (vectorized where possible) |
| SMC reference | `smartmoneyconcepts` library may be used as a reference or starting point, but our rules in §5 are the source of truth; reimplement where it differs |
| Storage | DuckDB (or SQLite) for daily history and metadata; Parquet files for recorded sessions (ticks or 1-min candles) |
| Frontend | React + TypeScript + Vite + Tailwind CSS |
| Charts | TradingView Lightweight Charts (open-source; keep its attribution notice) for candles, zones, lines; ECharts or D3 for the market dot map |
| Packaging | Docker Compose (single command to start) |
| Tests | pytest (backend), Vitest (frontend), Playwright optional for UI smoke tests |
| CI | GitHub Actions (lint, type-check, tests) |
| License | Proposed MIT or Apache-2.0 (to be confirmed; AGPL considered). Do not copy AGPL code from OpenAlgo unless we adopt AGPL. |

### Suggested architecture (v0.1: one backend process, clear modules)

```
broker adapter ──ticks──▶ candle builder (1m, 5m) ──▶ recorder (Parquet)
                                   │
                                   ▼
                        engine (runs ~2 s after each minute closes)
                                   │  snapshot: boards, map, sectors, per-stock detail
                                   ▼
                     state store (in-memory + DuckDB) ──▶ FastAPI ──SSE/WS──▶ React UI
replay source (Parquet) ──────────────▲  (same engine, same outputs)
```

Key design rule: **live and replay go through the identical engine path.** Replay is just a different tick/candle source.

### Suggested repo layout (Claude Code may refine)

```
open-market-flow/
├── backend/
│   ├── adapters/        # upstox/, base.py (MarketDataAdapter)
│   ├── candles/         # tick → 1m/5m aggregation
│   ├── engine/          # strength, breadth, sectors, swings, order_blocks, liquidity, levels, vwap, oi, quality
│   ├── recorder/        # session recording + replay source
│   ├── api/             # FastAPI routes, SSE/WS
│   ├── calendar/        # holidays, session timings
│   └── config/          # loaders for scoring.yaml etc.
├── frontend/            # React app
├── config/              # scoring.yaml, calendar.yaml, app.yaml
├── data/                # sectors.csv (NO market data committed)
├── docs/                # methodology.md (scoring spec), setup guides
├── tests/               # unit, replay/determinism tests, synthetic fixtures
├── docker-compose.yml
└── README.md
```

---

## 8. Build phases and acceptance criteria

Rough estimate: 8–10 weeks part-time for v0.1.

### Phase 0 — Spec and setup (≈1 week)
- Repo scaffold, CI, config loaders, `docs/methodology.md` generated from §5.
- **Done when:** CI runs, config validates, methodology doc renders.

### Phase 1 — Data pipeline (≈2 weeks)
- Upstox adapter: auth, instruments, daily history, intraday backfill, websocket stream.
- Candle builder (1m, 5m), session clock, holiday calendar, pre-open handling (09:00–09:15 ignored for intraday candles; session 09:15–15:30 IST, configurable).
- Recorder writing each session to Parquet; replay source reading it back.
- **Done when:** a full live session is recorded; replaying it reproduces identical 1m/5m candles; app started mid-session backfills correctly.

### Phase 2 — Engine (≈2–3 weeks)
- All of §5 as pure, tested functions.
- **Done when:**
  - Unit tests pass for each rule using **synthetic** candle sequences (hand-built cases for BOS, OB, FVG validity, invalidation, equal highs, etc.).
  - **No-lookahead test:** for every minute *t* of a replayed session, recomputing with data truncated at *t* equals the stored output at *t*.
  - **Determinism test:** live run and replay of the same recording produce identical snapshots.

### Phase 3 — UI (≈2–3 weeks)
- Home (market strip, boards), detail drawer, replay controls, methodology page, settings, freshness badge.
- Mobile responsive (boards stack; detail becomes full-screen sheet).
- Accessibility: colour never the only signal; keyboard navigation for boards.
- **Done when:** a replayed session can be watched end-to-end in desktop and phone-width browsers; card, board, and detail values always agree.

### Phase 4 — Release v0.1 (≈1 week)
- Docker Compose one-command start; README with GIF; Upstox setup guide; disclaimer; CONTRIBUTING.md.
- **Done when:** a fresh machine goes from clone to live board following only the README.

### Phase 5 — Post-launch
- Zone statistics page from the user's own recordings (how often zones held / were invalidated, by sector and time of day).
- Second broker adapter (Angel One or Fyers), and/or OpenAlgo bridge.
- Optional UI editing of parameters.

### Phase 6 — Later
- Hosted website only if compliance allows (see §9), or via a licensed data vendor.

---

## 9. Constraints and risks (must respect)

### 9.1 Market data redistribution
- Broker APIs are for **personal use**. Displaying broker API data to other people on a website violates exchange data-vending policies (Zerodha states this explicitly; assume the same for others until confirmed).
- Therefore v0.1 is **self-hosted only**: each user's data comes from their own broker account and stays on their machine.
- **Never commit market data to the repo.** Test fixtures must be synthetic. Users' recordings stay local and are gitignored.
- No public live demo; use a screen recording for marketing.

### 9.2 SEBI / investment-advice risk
- The product must remain an analytics tool. No buy/sell recommendations, no "targets", no profit claims.
- Neutral wording throughout (§4.6) and a visible disclaimer.

### 9.3 Security
- Broker API keys/tokens stored only locally (`.env` or an encrypted local store), never sent anywhere except the broker.
- Server binds to `localhost` by default; LAN access is opt-in and password-protected.
- No telemetry by default; any future telemetry is opt-in.

### 9.4 Market edge cases to handle
- Trading holidays and special sessions (Muhurat), half-days.
- Pre-open session 09:00–09:15.
- Futures expiry rollover for OI.
- F&O universe changes (stocks added/removed by NSE); refresh instrument list daily.
- F&O ban list.
- Corporate actions (adjusted history for ADR).
- Bad ticks / feed gaps (mark stale; don't crash; optional outlier filter).
- Daily broker token expiry and re-login UX.

---

## 10. Open questions (please raise these during planning)

1. Does Upstox's analytics/data token avoid the daily login? What are the exact websocket instrument limits and historical-data rate limits today?
2. Strength: use `P − O` (current) or the max excursion as `move`? (Brief defaults to `P − O`.)
3. ADR: high−low range vs |close − open|? (Brief defaults to high−low.)
4. Dot map y-axis default: % change or signed strength?
5. Record raw ticks or only 1-min candles? (Ticks allow more, cost more disk.)
6. License: MIT/Apache-2.0 vs AGPL.
7. Where does the sector mapping come from, and how is it kept current?

---

## 11. Context only (not engineering tasks): go-to-market

- First audience: developer-traders. Channels: OpenAlgo/marketcalls community, Zerodha's TradingQnA forum, r/algotrading, Show HN, Product Hunt, build-in-public posts on X/LinkedIn, one YouTube walkthrough of a replayed session.
- Lead with transparency ("every number explained, nothing repaints"), not "free clone of X".
- Honest data content (e.g. measured zone hold-rates) as marketing.
- Never post daily stock picks.
- Success signals: GitHub stars, Docker pulls, users returning on consecutive trading days.