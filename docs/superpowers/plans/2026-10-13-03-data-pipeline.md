# Plan 03 — Data Pipeline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Get market data from Upstox (or the fake broker) into finished 1-minute candles. Record each session to disk and replay it through exactly the same code path. Build the pre-market inputs (universe, daily history, ADR, `DayContext`) with one command: `omf prepare`.

**Architecture:** The Upstox adapter is split into small modules:
- `ratelimit`: request rate limiting
- `token_store` / `auth`: token storage and login
- `client`: REST calls with retries
- `instruments`: instrument file parsing
- `history`: candle URLs and parsing
- `feed_decode`: protobuf decoding
- `feed`: websocket and reconnect
- `adapter`: puts the pieces together behind the `MarketDataAdapter` protocol

A `CandleBuilder` turns ticks into 1-minute candles. Its lateness rule is a pure function of each tick's effective receive time, so live and replay make the same decisions. Pre-market work lives in `omf.history` (DuckDB cache, ADR, `DayContext`) and `omf.prepare`. The recorder writes Parquet tick parts, a rolling `candles_1m.parquet`, `meta.json` and `snapshots.jsonl`. `ReplaySource` reads them back for the identical `CandleBuilder` path.

**Tech Stack:** Python 3.12, httpx, websockets (asyncio client), protobuf + grpcio-tools (compile only), DuckDB, PyArrow/Parquet, pydantic v2, Typer, pytest + pytest-asyncio + respx + hypothesis.

**Spec:** `open-market-flow.md` (repo root) and `docs/superpowers/plans/2026-10-13-00-contracts.md` (binding: §1 verified Upstox facts, §4 time rules, §5 models, §6.1 adapter, §6.2 candle builder, §6.4 recorder layout, §8 config, §11 resolutions). Plans 01 (foundation) and 02 (engine) are prerequisites. This plan imports their names exactly.

## Global Constraints

- Python **3.12**; package `omf`; src layout `backend/src/omf/`. Run commands from `backend/` unless a step says otherwise.
- Dependencies are added with `uv add` / `uv add --dev` and never hand-pinned. `backend/uv.lock` is committed.
- **Never invent Upstox fields.** Use only the endpoints and fields in contracts §1. Where this plan says **Verify**, check the official URL given before writing the code, and follow the decision rule in that step.
- **Never commit market data.** Test fixtures are synthetic. Instrument keys in tests are fake (`NSE_EQ|TEST0001`, `NSE_FO|900001`, or the Plan 01 fixture keys `NSE_EQ|TEST` / `NSE_EQ|{SYMBOL}`), never real ISINs (`NSE_EQ|INE…`). Recordings, DuckDB files and caches live under `var/` (gitignored).
- **Tokens:**
  - Tokens are never logged, never put into exception messages, and never written anywhere except `var/tokens.json` (mode `0600`).
  - Precedence: a token saved via Settings in `var/tokens.json` overrides the `UPSTOX_ANALYTICS_TOKEN` env var. The OAuth access token is used only when no valid analytics token works (contracts §11.5).
- **Time:** every datetime is IST-aware (`omf.timeutil.IST`). Candle `ts` is the bucket start. A 1-minute bucket is finished at `ts + 1 min`. Ticks outside `[session.open, session.close)` by exchange time are ignored, so pre-open 09:00–09:15 is ignored.
- **Live and replay share code:** both feed the same `CandleBuilder`. 5-minute candles come only from `omf.candles.aggregate.aggregate_5m` (owned by Plan 02). This plan never re-implements aggregation.
- **Rate limits:** Upstox allows 50/s, 500/min and 2000/30 min per user. The client limits itself below these, at `history.max_requests_per_second`.
- **Gates:** `ruff check`, `ruff format --check`, `mypy` (strict on `src/omf`) and `pytest` must pass at the end of every task.

## Review Focus

1. **Feed drops mid-session.** This includes a network blip, a server close, or an expired single-use URL. The stream must emit `disconnected` → `reconnecting` → `connected`, fetch a **fresh** authorize URL for each connection (they are single-use), resubscribe, and keep yielding ticks. It must never crash the caller and never reuse an old URL. Test: Task 7 `test_reconnects_with_fresh_authorize_url`.
2. **Ticks near a minute boundary, processed at different moments live vs replay.** A tick that arrives just after a timer-driven `advance()` must be judged late in both live and replay, so recorded sessions rebuild identical candles. Tests: Task 9 `test_returned_ticks_replay_identically`, `test_shuffle_within_minute_gives_identical_candles`.
3. **App started mid-session.** Backfilled minutes plus streamed minutes must equal a full-day build, with no double-counted volume in the first streamed minute and no duplicate candles for backfilled minutes. Test: Task 18 `test_mid_session_start_matches_full_day`.
4. **A split or bonus in the ADR window that `corporate_actions.csv` does not list, or a missing previous-session candle.** ADR must not be inflated by the price jump. Instead, the window is truncated with a warning. A missing yesterday candle must blank `prev_*` values rather than silently using an older close. Tests: Task 12 `test_unlisted_split_gap_truncates_window`, Task 13 `test_missing_previous_session_blanks_prev_values`.
5. **Crash or kill during recording.** Leftover `*.tmp` files, a half-written last line in `snapshots.jsonl`, or a restart that reopens the same day must still replay cleanly. Tests: Task 15 `test_restart_same_day_keeps_candles_and_cleans_tmp`, Task 16 `test_truncated_last_snapshot_line_is_skipped`, `test_tmp_parts_are_ignored`.

---

## File structure created by this plan

```
backend/src/omf/
├── adapters/
│   ├── factory.py                    # Task 8  build_adapter()
│   └── upstox/
│       ├── __init__.py
│       ├── ratelimit.py              # Task 1
│       ├── token_store.py  auth.py   # Task 2
│       ├── client.py                 # Task 3
│       ├── instruments.py            # Task 4
│       ├── history.py                # Task 5
│       ├── feed_decode.py            # Task 6
│       ├── proto/__init__.py  README.md  MarketDataFeed.proto  MarketDataFeed_pb2.py(.pyi)   # Task 6 (downloaded + generated)
│       ├── feed.py                   # Task 7
│       └── adapter.py                # Task 8
├── reference/universe.py             # Task 4
├── candles/builder.py  backfill.py   # Tasks 9, 10   (candles/aggregate.py is Plan 02's)
├── history/__init__.py  store.py  adr.py  day_context.py   # Tasks 11–13
├── recorder/__init__.py  records.py  arrow.py  layout.py  meta.py  writer.py  replay.py   # Tasks 14–16
├── prepare.py                        # Task 17
└── cli.py                            # Task 17 (adds `prepare`)
scripts/check_upstox_access.py        # Task 8 (manual verification)
docs/setup/upstox-verification.md     # Tasks 4, 5, 6, 8, 12 (findings from Verify steps)
backend/tests/
├── unit/upstox/ …  unit/candles/test_builder.py  test_backfill.py
├── unit/history/ …  unit/recorder/ …  unit/test_universe.py  unit/test_prepare.py
└── integration/__init__.py  test_record_replay.py
```

Each module has one job:
- `client` knows HTTP but not Upstox payload shapes.
- `instruments`, `history` and `feed_decode` know Upstox payload shapes but not HTTP.
- `adapter` wires them together.
- `CandleBuilder` knows nothing about brokers.
- The recorder knows files, not engines.

## Interfaces consumed (from Plans 01 and 02 — exact names)

```python
# omf.timeutil
IST; ONE_MINUTE; FIVE_MINUTES; now_ist(); ensure_ist(dt); at(d, t); parse_hhmm(s); floor_minute(dt); floor_5m(dt); from_epoch_ms(ms)
# omf.models
Instrument, Tick, Candle, UniverseMember, DayContext, Segment, InstrumentType
# omf.config.schema
ScoringConfig, AdrConfig, OiConfig, AppConfig, HistoryConfig, PathsConfig, RecordingConfig, BanListConfig
# omf.config.loader
ConfigError, EnvSettings (upstox_api_key, upstox_api_secret: SecretStr|None, upstox_redirect_uri,
  upstox_analytics_token: SecretStr|None, omf_broker), load_env(), load_config(config_dir=None, env=None) -> LoadedConfig,
LoadedConfig(config_dir, scoring, app, calendar, scoring_hash, app_hash, calendar_hash, resolve_path(p), reference_dir)
# omf.market_calendar.calendar
REGULAR, SessionWindow(session_date, open, close, pre_open_start, name=REGULAR) with contains(), minute_starts(),
TradingCalendar(calendar, session) with session_for(d), previous_trading_day(d), warnings_for(d)
# omf.market_calendar.clock
Clock (now()), WallClock, ManualClock(start) with set(dt), advance(delta)
# omf.reference.*
sectors: UNCLASSIFIED, load_sectors(sectors_path, overrides_path=None) -> dict[str,str], sector_for(symbol, mapping)
corporate_actions: CorporateAction(symbol, ex_date, kind, ratio, note)  # ratio = price divisor for days before ex_date
                   load_corporate_actions(path) -> dict[str, tuple[CorporateAction, ...]]
ban_list: BanList(trade_date, symbols: frozenset[str], source, warning), async fetch_ban_list(config, cache_dir, trade_date, *, client=None)
# omf.adapters.base
AuthStatus(ok, method, expires_at, message), MarketStatusEvent(received_ts, segment_status), ConnectionEvent(received_ts, state, detail),
FeedEvent, AdapterError, MarketDataAdapter (runtime-checkable Protocol)
# omf.adapters.fake
FakeAdapter(clock, *, seed=7, stocks=DEFAULT_STOCKS, session_open=time(9,15), session_close=time(15,30), realtime=False, stream_until=None)
  .sector_map(), .session_for(d); keys NSE_EQ|{SYMBOL}, NSE_FO|{SYMBOL}-{YYYYMMDD}; raises AdapterError for unknown keys
# omf.cli
app (Typer), ConfigDirOption
# omf.candles.aggregate (Plan 02 Task 2)
bucket_start_5m(ts), aggregate_5m(candles_1m, t) -> list[Candle]
# backend/tests/fixtures/synthetic.py (Plan 01 Task 9)
SESSION_DATE (= date(2026, 1, 5)), KEY (= "NSE_EQ|TEST"), FUT_KEY, ts(hhmm, d=SESSION_DATE), make_1m(...), make_1m_series(...),
make_instrument(...), make_member(...), make_day_context(...), make_tick(at_, ltp, *, key=KEY, volume_today=None, ltq=None, oi=None, prev_close=None, delay_ms=100)
```

## Interfaces produced (consumed by Plans 04, 06, 07)

```python
# omf.adapters.factory
def build_adapter(cfg: LoadedConfig, env: EnvSettings, clock: Clock, *, fake_realtime: bool = False) -> MarketDataAdapter
# omf.adapters.upstox
token_store: TokenKind, StoredToken(kind, token: SecretStr, saved_at, expires_at), TokenStore(path).load()/save()/clear(), TokenStoreError
auth: AUTHORIZE_URL, TOKEN_URL, access_token_expiry(issued_at), authorize_url(api_key, redirect_uri, state),
      async exchange_code(client, *, code, api_key, api_secret, redirect_uri, now) -> StoredToken,
      TokenResolver(store, env, clock).analytics_token()/access_token()/candidates()/status() -> AuthStatus
adapter: UpstoxAdapter.from_config(cfg, env, clock); .tokens (TokenResolver); .aclose()
# omf.reference.universe
select_current_future(futures, session_date, rollover) -> Instrument | None
build_universe(instruments, session_date, *, sectors, banned, rollover) -> UniverseBuild(members, warnings)
# omf.candles.builder
class CandleBuilder(session: SessionWindow, grace_seconds: float):
    on_tick(tick) -> Tick          # returns the tick with its EFFECTIVE received_ts; record this returned tick
    advance(now) -> list[Candle]   # newly finished 1m candles, sorted by (ts, instrument_key)
    seed(candles, until=None)      # backfill: sets volume baselines; minutes before `until` become late
    late_ticks, ignored_ticks, watermark
# Driver rule for runners (Plan 04): for each tick in arrival order: builder.advance(tick.received_ts); builder.on_tick(tick).
# At each evaluation minute t: builder.advance(t + grace) BEFORE running the engine for t.
# omf.candles.backfill
async backfill_intraday(adapter, instrument_keys, now, session, *, concurrency=5) -> Backfill(until, candles, failed, incomplete)
# omf.history
store: HistoryStore(db_path).upsert_daily/get_daily/latest_date/close; async sync_daily_history(...) -> SyncReport
adr: AdrResult(adr, sessions_used, warnings), adjust_for_corporate_actions(...), compute_adr(daily, session_date, config, actions=())
day_context: build_day_context(symbol, session_date, *, equity_daily, future_daily, adr_config, actions=(), expected_prev_date) -> DayContext
# omf.recorder
records: InstrumentRecord, MemberRecord, DayContextRecord (pydantic, .of(model) / .to_model())
layout: RecordingPaths(day_dir).for_date(recordings_dir, d), list_recordings(recordings_dir) -> list[date]
meta: RecordingMeta (pydantic; .members(), .contexts(), .session_window(), .scoring_config(),
      classmethod .from_prepared(prepared, cfg, *, broker, started_at, app_version=omf.__version__) — added in Task 17), read_meta, write_meta
writer: RecordingWriter(recordings_dir, meta, *, flush_interval_seconds=60.0)   # records ticks iff meta.record_ticks
        .write_ticks(ticks), .write_candles(candles), .update_meta(**changes), .maybe_flush(now), .flush(),
        .append_snapshot(snapshot_json: str), .close()
replay: ReplaySource(day_dir) / ReplaySource.for_date(recordings_dir, d): .paths, .meta, .ticks() -> Iterator[Tick], .seed_candles(),
        .recorded_candles(), .snapshots() -> Iterator[str] (raw JSON lines), .has_ticks(), .minutes();
        RecordingSummary(date, minutes, has_ticks); list_sessions(recordings_dir) -> list[RecordingSummary]
# omf.prepare
PreparedDay(session_date, session, universe, day_context, ban_list, warnings) with .instrument_keys
NotATradingDayError
async prepare_day(adapter, cfg, session_date, *, store, sectors=None, ban_list=None, refresh_history=False) -> PreparedDay
async run_prepare(cfg, env, session_date, *, refresh_history=False, clock=None) -> tuple[PreparedDay, Path]
prepared_path(cfg, d) -> Path; save_prepared(path, prepared, prepared_at); load_prepared(path) -> PreparedDay
# CLI: omf prepare [--date YYYY-MM-DD] [--config-dir DIR] [--refresh-history]
```

---
### Task 1: Dependencies and the request rate limiter

**Files:**
- Modify: `backend/pyproject.toml` (deps via `uv add`, plus mypy/ruff overrides)
- Create: `backend/src/omf/adapters/upstox/__init__.py`, `backend/src/omf/adapters/upstox/ratelimit.py`
- Create: `backend/tests/unit/upstox/__init__.py` (empty)
- Test: `backend/tests/unit/upstox/test_ratelimit.py`

**Interfaces:**
- Consumes: `omf.config.schema.HistoryConfig` (`max_requests_per_second`, `fetch_concurrency`).
- Produces: `UPSTOX_STANDARD_WINDOWS: tuple[tuple[int, float], ...]`; `RateLimiter(windows, *, monotonic=time.monotonic, sleep=asyncio.sleep)` with `async acquire()` and `windows`; `limiter_for(history: HistoryConfig, *, monotonic=..., sleep=...) -> RateLimiter`.

- [ ] **Step 1: Add dependencies**

```bash
uv add duckdb pyarrow websockets protobuf
uv add --dev grpcio-tools
```
Expected: `uv` resolves and installs. `pyproject.toml` and `uv.lock` change.

Append to `backend/pyproject.toml`. The generated protobuf code is excluded from lint, and pyarrow has no type stubs.

```toml
[tool.ruff]
extend-exclude = ["src/omf/adapters/upstox/proto/MarketDataFeed_pb2.py", "src/omf/adapters/upstox/proto/MarketDataFeed_pb2.pyi"]

[[tool.mypy.overrides]]
module = ["omf.adapters.upstox.proto.*"]
ignore_errors = true

[[tool.mypy.overrides]]
module = ["pyarrow", "pyarrow.*"]
ignore_missing_imports = true
```
If `[tool.ruff]` already exists (it does, from Plan 01), add the `extend-exclude` line inside the existing table instead of creating a second one.

- [ ] **Step 2: Write the failing test**

`backend/tests/unit/upstox/test_ratelimit.py`:

```python
import asyncio

import pytest

from omf.adapters.upstox.ratelimit import UPSTOX_STANDARD_WINDOWS, RateLimiter, limiter_for
from omf.config.schema import HistoryConfig


class FakeTime:
    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def monotonic(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def _limiter(windows: list[tuple[int, float]], ft: FakeTime) -> RateLimiter:
    return RateLimiter(windows, monotonic=ft.monotonic, sleep=ft.sleep)


async def test_burst_up_to_limit_then_waits_for_window() -> None:
    ft = FakeTime()
    limiter = _limiter([(2, 1.0)], ft)
    await limiter.acquire()
    await limiter.acquire()
    assert ft.sleeps == []
    await limiter.acquire()
    assert ft.sleeps == [1.0]
    assert ft.now == 1.0


async def test_longest_window_dominates() -> None:
    ft = FakeTime()
    limiter = _limiter([(10, 1.0), (12, 60.0)], ft)
    for _ in range(12):
        await limiter.acquire()
    assert ft.now == 1.0  # 10 at t=0, 2 more at t=1
    await limiter.acquire()
    assert ft.now == 60.0  # the 60 s window is full until the first call expires


async def test_concurrent_callers_never_exceed_limit() -> None:
    ft = FakeTime()
    limiter = _limiter([(2, 1.0)], ft)
    stamps: list[float] = []

    async def one() -> None:
        await limiter.acquire()
        stamps.append(ft.now)

    await asyncio.gather(*(one() for _ in range(5)))
    assert stamps == [0.0, 0.0, 1.0, 1.0, 2.0]


def test_limiter_for_uses_configured_per_second_and_upstox_long_windows() -> None:
    limiter = limiter_for(HistoryConfig(max_requests_per_second=20))
    assert limiter.windows[0] == (20, 1.0)
    assert limiter.windows[1:] == UPSTOX_STANDARD_WINDOWS[1:]
    assert UPSTOX_STANDARD_WINDOWS == ((50, 1.0), (500, 60.0), (2000, 1800.0))


@pytest.mark.parametrize("windows", [[], [(0, 1.0)], [(5, 0.0)]])
def test_invalid_windows_rejected(windows: list[tuple[int, float]]) -> None:
    with pytest.raises(ValueError):
        RateLimiter(windows)
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/unit/upstox/test_ratelimit.py -v`
Expected: collection error `ModuleNotFoundError: No module named 'omf.adapters.upstox'`.

- [ ] **Step 4: Implement**

`backend/src/omf/adapters/upstox/__init__.py`:

```python
"""Upstox market-data adapter (contracts section 1 lists the verified API facts)."""
```

`backend/src/omf/adapters/upstox/ratelimit.py`:

```python
"""Client-side rate limiting for Upstox REST calls.

Upstox limits standard APIs (historical candles included) to 50/s, 500/min and 2000/30 min per user.
We stay under all three windows at once; the per-second window is lowered to
`history.max_requests_per_second` from app.yaml.
"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from collections.abc import Awaitable, Callable, Sequence

from omf.config.schema import HistoryConfig

UPSTOX_STANDARD_WINDOWS: tuple[tuple[int, float], ...] = ((50, 1.0), (500, 60.0), (2000, 1800.0))

Monotonic = Callable[[], float]
Sleep = Callable[[float], Awaitable[None]]


class RateLimiter:
    """Sliding-window limiter over several windows. Safe to share between coroutines."""

    def __init__(
        self,
        windows: Sequence[tuple[int, float]],
        *,
        monotonic: Monotonic = time.monotonic,
        sleep: Sleep = asyncio.sleep,
    ) -> None:
        if not windows:
            raise ValueError("at least one (limit, period) window is required")
        for limit, period in windows:
            if limit < 1 or period <= 0:
                raise ValueError(f"invalid rate window ({limit}, {period})")
        self._windows = tuple((int(limit), float(period)) for limit, period in windows)
        self._calls: tuple[deque[float], ...] = tuple(deque() for _ in self._windows)
        self._monotonic = monotonic
        self._sleep = sleep
        self._lock = asyncio.Lock()

    @property
    def windows(self) -> tuple[tuple[int, float], ...]:
        return self._windows

    async def acquire(self) -> None:
        async with self._lock:
            while True:
                now = self._monotonic()
                wait = 0.0
                for (limit, period), calls in zip(self._windows, self._calls, strict=True):
                    while calls and calls[0] <= now - period:
                        calls.popleft()
                    if len(calls) >= limit:
                        wait = max(wait, calls[0] + period - now)
                if wait <= 0:
                    for calls in self._calls:
                        calls.append(now)
                    return
                await self._sleep(wait)


def limiter_for(
    history: HistoryConfig,
    *,
    monotonic: Monotonic = time.monotonic,
    sleep: Sleep = asyncio.sleep,
) -> RateLimiter:
    per_second = max(1, min(UPSTOX_STANDARD_WINDOWS[0][0], int(history.max_requests_per_second)))
    windows = ((per_second, 1.0), *UPSTOX_STANDARD_WINDOWS[1:])
    return RateLimiter(windows, monotonic=monotonic, sleep=sleep)
```

Create empty `backend/tests/unit/upstox/__init__.py`.

- [ ] **Step 5: Run tests and checks**

```bash
uv run pytest tests/unit/upstox/test_ratelimit.py -v
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
Expected: 7 passed; ruff and mypy clean.

- [ ] **Step 6: Commit**

```bash
git add backend/pyproject.toml backend/uv.lock backend/src/omf/adapters/upstox backend/tests/unit/upstox
git commit -m "feat(upstox): add data-pipeline dependencies and multi-window rate limiter"
```

---

### Task 2: Token store, OAuth helpers and token precedence

**Files:**
- Create: `backend/src/omf/adapters/upstox/token_store.py`, `backend/src/omf/adapters/upstox/auth.py`
- Test: `backend/tests/unit/upstox/test_token_store.py`, `backend/tests/unit/upstox/test_auth.py`

**Interfaces:**
- Consumes: `EnvSettings` (Plan 01 Task 3); `Clock`, `ManualClock`; `AuthStatus`, `AdapterError`; `ensure_ist`, `at`.
- Produces:
  - `token_store`: `TokenKind = Literal["analytics_token", "access_token"]`, `TOKEN_KINDS`, `StoredToken(kind, token: SecretStr, saved_at, expires_at)` with `is_valid(now)`, `TokenStoreError`, `TokenStore(path)` with `load() -> dict[TokenKind, StoredToken]`, `save(token)`, `clear(kind)`.
  - `auth`: `AUTHORIZE_URL`, `TOKEN_URL`, `NO_TOKEN_MESSAGE`, `access_token_expiry(issued_at) -> datetime`, `authorize_url(api_key, redirect_uri, state) -> str`, `async exchange_code(client, *, code, api_key, api_secret, redirect_uri, now) -> StoredToken`, `TokenResolver(store, env, clock)` with `analytics_token()`, `access_token()`, `candidates() -> list[tuple[AuthMethod, SecretStr]]`, `status() -> AuthStatus`.
  - For Plan 04's `POST /api/broker/token`: save `StoredToken("analytics_token", SecretStr(value), now, None)`. The expiry is unknown, because Upstox analytics tokens last 1 year from when the user generated them, not from when they were pasted.

- [ ] **Step 1: Verify the OAuth details**

Open https://upstox.com/developer/api-documentation/authentication/ and https://upstox.com/developer/api-documentation/get-token/. Confirm:
- (a) The authorize dialog query parameters are `response_type=code`, `client_id`, `redirect_uri` and optionally `state`.
- (b) The token endpoint takes form fields `code, client_id, client_secret, redirect_uri, grant_type=authorization_code`.
- (c) The token response has `access_token` either at the top level or under `data`. The code below accepts both.
- (d) The access token expires at 03:30 IST.

Decision rule: if a parameter name differs, change `authorize_url`/`exchange_code` and the matching assertions in `test_auth.py` together. Record what you saw in `docs/setup/upstox-verification.md` (create the file with a heading `# Upstox verification log` and a table: Item | Checked on | Result | Source URL).

- [ ] **Step 2: Write the failing tests**

`backend/tests/unit/upstox/test_token_store.py`:

```python
import stat
from datetime import date, time, timedelta
from pathlib import Path

import pytest
from pydantic import SecretStr

from omf.adapters.upstox.token_store import StoredToken, TokenStore, TokenStoreError
from omf.timeutil import at

NOW = at(date(2026, 1, 5), time(8, 0))


def _token(kind: str = "analytics_token", value: str = "secret-value-123", expires: object = None) -> StoredToken:
    return StoredToken(kind, SecretStr(value), NOW, expires)  # type: ignore[arg-type]


def test_missing_file_loads_empty(tmp_path: Path) -> None:
    assert TokenStore(tmp_path / "tokens.json").load() == {}


def test_save_load_round_trip_and_permissions(tmp_path: Path) -> None:
    store = TokenStore(tmp_path / "var" / "tokens.json")
    store.save(_token())
    store.save(_token("access_token", "daily-token", NOW + timedelta(hours=19, minutes=30)))
    loaded = store.load()
    assert loaded["analytics_token"].token.get_secret_value() == "secret-value-123"
    assert loaded["access_token"].expires_at == NOW + timedelta(hours=19, minutes=30)
    mode = stat.S_IMODE((tmp_path / "var" / "tokens.json").stat().st_mode)
    assert mode == 0o600
    assert not list((tmp_path / "var").glob("*.tmp"))


def test_clear_removes_only_that_kind(tmp_path: Path) -> None:
    store = TokenStore(tmp_path / "tokens.json")
    store.save(_token())
    store.save(_token("access_token", "daily-token"))
    store.clear("access_token")
    assert set(store.load()) == {"analytics_token"}


def test_repr_never_shows_token() -> None:
    assert "secret-value-123" not in repr(_token())


def test_corrupt_file_raises_without_leaking_contents(tmp_path: Path) -> None:
    path = tmp_path / "tokens.json"
    path.write_text('{"analytics_token": {"token": "leaky-secret"', encoding="utf-8")
    with pytest.raises(TokenStoreError) as excinfo:
        TokenStore(path).load()
    assert "leaky-secret" not in str(excinfo.value)


def test_is_valid() -> None:
    assert _token(expires=None).is_valid(NOW)
    assert _token(expires=NOW + timedelta(seconds=1)).is_valid(NOW)
    assert not _token(expires=NOW).is_valid(NOW)
```

`backend/tests/unit/upstox/test_auth.py`:

```python
import logging
from datetime import date, time, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
import respx
from pydantic import SecretStr

from omf.adapters.base import AdapterError
from omf.adapters.upstox.auth import (
    AUTHORIZE_URL,
    TOKEN_URL,
    TokenResolver,
    access_token_expiry,
    authorize_url,
    exchange_code,
)
from omf.adapters.upstox.token_store import StoredToken, TokenStore
from omf.config.loader import EnvSettings
from omf.market_calendar.clock import ManualClock
from omf.timeutil import at

D = date(2026, 1, 5)
NOW = at(D, time(8, 0))


def _env(analytics: str | None = None) -> EnvSettings:
    return EnvSettings(
        _env_file=None,  # type: ignore[call-arg]
        upstox_analytics_token=SecretStr(analytics) if analytics else None,
    )


def _resolver(tmp_path: Path, env: EnvSettings, now: object = NOW) -> tuple[TokenResolver, TokenStore]:
    store = TokenStore(tmp_path / "tokens.json")
    return TokenResolver(store, env, ManualClock(now)), store  # type: ignore[arg-type]


def test_access_token_expiry_is_next_0330() -> None:
    assert access_token_expiry(at(D, time(10, 0))) == at(D + timedelta(days=1), time(3, 30))
    assert access_token_expiry(at(D, time(2, 0))) == at(D, time(3, 30))
    assert access_token_expiry(at(D, time(3, 30))) == at(D + timedelta(days=1), time(3, 30))


def test_authorize_url_has_required_params() -> None:
    url = authorize_url("my-key", "http://127.0.0.1:8000/api/broker/callback", "state-xyz")
    parsed = urlparse(url)
    assert f"{parsed.scheme}://{parsed.netloc}{parsed.path}" == AUTHORIZE_URL
    query = parse_qs(parsed.query)
    assert query == {
        "response_type": ["code"],
        "client_id": ["my-key"],
        "redirect_uri": ["http://127.0.0.1:8000/api/broker/callback"],
        "state": ["state-xyz"],
    }


@respx.mock
async def test_exchange_code_posts_form_and_returns_access_token() -> None:
    route = respx.post(TOKEN_URL).mock(return_value=httpx.Response(200, json={"access_token": "daily-abc"}))
    async with httpx.AsyncClient() as client:
        token = await exchange_code(
            client, code="c0de", api_key="k", api_secret=SecretStr("s"), redirect_uri="http://r", now=NOW
        )
    sent = parse_qs(route.calls.last.request.content.decode())
    assert sent == {
        "code": ["c0de"],
        "client_id": ["k"],
        "client_secret": ["s"],
        "redirect_uri": ["http://r"],
        "grant_type": ["authorization_code"],
    }
    assert token.kind == "access_token"
    assert token.token.get_secret_value() == "daily-abc"
    assert token.expires_at == at(D + timedelta(days=1), time(3, 30))


@respx.mock
async def test_exchange_code_accepts_token_under_data() -> None:
    respx.post(TOKEN_URL).mock(return_value=httpx.Response(200, json={"data": {"access_token": "nested"}}))
    async with httpx.AsyncClient() as client:
        token = await exchange_code(
            client, code="c", api_key="k", api_secret=SecretStr("s"), redirect_uri="http://r", now=NOW
        )
    assert token.token.get_secret_value() == "nested"


@respx.mock
async def test_exchange_code_failure_does_not_leak_secret() -> None:
    respx.post(TOKEN_URL).mock(return_value=httpx.Response(401, json={"error": "bad"}))
    async with httpx.AsyncClient() as client:
        with pytest.raises(AdapterError) as excinfo:
            await exchange_code(
                client, code="c", api_key="k", api_secret=SecretStr("top-secret"), redirect_uri="http://r", now=NOW
            )
    assert "top-secret" not in str(excinfo.value)
    assert "401" in str(excinfo.value)


def test_saved_analytics_token_overrides_env(tmp_path: Path) -> None:
    resolver, store = _resolver(tmp_path, _env("from-env"))
    assert resolver.analytics_token() is not None
    assert resolver.analytics_token().get_secret_value() == "from-env"  # type: ignore[union-attr]
    store.save(StoredToken("analytics_token", SecretStr("from-settings"), NOW, None))
    assert resolver.analytics_token().get_secret_value() == "from-settings"  # type: ignore[union-attr]
    assert resolver.status().message.startswith("Analytics token saved in Settings")


def test_blank_env_token_is_ignored(tmp_path: Path) -> None:
    resolver, _ = _resolver(tmp_path, _env("   "))
    assert resolver.analytics_token() is None


def test_candidates_order_and_expired_access_token_ignored(tmp_path: Path) -> None:
    resolver, store = _resolver(tmp_path, _env("a-token"))
    store.save(StoredToken("access_token", SecretStr("d-token"), NOW, NOW + timedelta(hours=1)))
    assert [(m, t.get_secret_value()) for m, t in resolver.candidates()] == [
        ("analytics_token", "a-token"),
        ("access_token", "d-token"),
    ]
    expired, store2 = _resolver(tmp_path / "x", _env(None), now=NOW + timedelta(hours=2))
    store2.save(StoredToken("access_token", SecretStr("d-token"), NOW, NOW + timedelta(hours=1)))
    assert expired.candidates() == []
    status = expired.status()
    assert not status.ok and status.method == "none"


def test_status_with_access_token_only(tmp_path: Path) -> None:
    resolver, store = _resolver(tmp_path, _env(None))
    expires = at(D + timedelta(days=1), time(3, 30))
    store.save(StoredToken("access_token", SecretStr("d"), NOW, expires))
    status = resolver.status()
    assert status.ok and status.method == "access_token" and status.expires_at == expires


def test_tokens_never_logged(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    resolver, store = _resolver(tmp_path, _env("env-secret"))
    store.save(StoredToken("access_token", SecretStr("daily-secret"), NOW, NOW + timedelta(hours=1)))
    resolver.candidates()
    resolver.status()
    assert "env-secret" not in caplog.text
    assert "daily-secret" not in caplog.text
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `uv run pytest tests/unit/upstox/test_token_store.py tests/unit/upstox/test_auth.py -v`
Expected: collection errors: `ModuleNotFoundError: No module named 'omf.adapters.upstox.token_store'` (and `auth`).

- [ ] **Step 4: Implement**

`backend/src/omf/adapters/upstox/token_store.py`:

```python
"""Local broker token storage: <data_dir>/tokens.json, file mode 0600.

Tokens are wrapped in SecretStr so repr/str/logging never show them. Error messages never include
file contents.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import SecretStr

from omf.timeutil import ensure_ist

TokenKind = Literal["analytics_token", "access_token"]
TOKEN_KINDS: tuple[TokenKind, ...] = ("analytics_token", "access_token")


class TokenStoreError(Exception):
    """tokens.json is unreadable. The message never contains token values."""


@dataclass(frozen=True, slots=True)
class StoredToken:
    kind: TokenKind
    token: SecretStr
    saved_at: datetime
    expires_at: datetime | None

    def is_valid(self, now: datetime) -> bool:
        return self.expires_at is None or now < self.expires_at


class TokenStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> dict[TokenKind, StoredToken]:
        raw = self._read_raw()
        out: dict[TokenKind, StoredToken] = {}
        for kind in TOKEN_KINDS:
            item = raw.get(kind)
            if item is None:
                continue
            try:
                expires = item.get("expires_at")
                out[kind] = StoredToken(
                    kind=kind,
                    token=SecretStr(str(item["token"])),
                    saved_at=ensure_ist(datetime.fromisoformat(str(item["saved_at"]))),
                    expires_at=ensure_ist(datetime.fromisoformat(str(expires))) if expires else None,
                )
            except (KeyError, TypeError, ValueError, AttributeError):
                raise TokenStoreError(f"{self.path}: entry {kind!r} is malformed") from None
        return out

    def save(self, token: StoredToken) -> None:
        raw = self._read_raw()
        raw[token.kind] = {
            "token": token.token.get_secret_value(),
            "saved_at": ensure_ist(token.saved_at).isoformat(),
            "expires_at": ensure_ist(token.expires_at).isoformat() if token.expires_at else None,
        }
        self._write_raw(raw)

    def clear(self, kind: TokenKind) -> None:
        raw = self._read_raw()
        if raw.pop(kind, None) is not None:
            self._write_raw(raw)

    def _read_raw(self) -> dict[str, Any]:
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise TokenStoreError(f"cannot read {self.path}: {type(exc).__name__}") from None
        if not isinstance(data, dict):
            raise TokenStoreError(f"{self.path}: expected a JSON object")
        return data

    def _write_raw(self, data: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=self.path.parent, prefix=".tokens-", suffix=".tmp")
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2, sort_keys=True)
            os.replace(tmp_name, self.path)
            os.chmod(self.path, 0o600)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise
```

`backend/src/omf/adapters/upstox/auth.py`:

```python
"""Upstox authentication helpers and token precedence (contracts §1, §11.5).

Precedence:
  1. analytics token saved via Settings (tokens.json)
  2. analytics token from the UPSTOX_ANALYTICS_TOKEN env var
  3. OAuth access token from the daily login (tokens.json), until 03:30 IST
"""

from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import Literal
from urllib.parse import urlencode

import httpx
from pydantic import SecretStr

from omf.adapters.base import AdapterError, AuthStatus
from omf.adapters.upstox.token_store import StoredToken, TokenStore
from omf.config.loader import EnvSettings
from omf.market_calendar.clock import Clock
from omf.timeutil import at, ensure_ist

AUTHORIZE_URL = "https://api.upstox.com/v2/login/authorization/dialog"
TOKEN_URL = "https://api.upstox.com/v2/login/authorization/token"
ACCESS_TOKEN_EXPIRY = time(3, 30)
NO_TOKEN_MESSAGE = (
    "No Upstox token. Paste your analytics token in Settings (or set UPSTOX_ANALYTICS_TOKEN in .env), "
    "or log in with Upstox for a daily token."
)

AuthMethod = Literal["analytics_token", "access_token"]


def access_token_expiry(issued_at: datetime) -> datetime:
    """Upstox access tokens stop working at the next 03:30 IST."""
    issued = ensure_ist(issued_at)
    candidate = at(issued.date(), ACCESS_TOKEN_EXPIRY)
    if candidate <= issued:
        candidate = at(issued.date() + timedelta(days=1), ACCESS_TOKEN_EXPIRY)
    return candidate


def authorize_url(api_key: str, redirect_uri: str, state: str) -> str:
    query = urlencode(
        {"response_type": "code", "client_id": api_key, "redirect_uri": redirect_uri, "state": state}
    )
    return f"{AUTHORIZE_URL}?{query}"


async def exchange_code(
    client: httpx.AsyncClient,
    *,
    code: str,
    api_key: str,
    api_secret: SecretStr,
    redirect_uri: str,
    now: datetime,
) -> StoredToken:
    try:
        response = await client.post(
            TOKEN_URL,
            data={
                "code": code,
                "client_id": api_key,
                "client_secret": api_secret.get_secret_value(),
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
            headers={"Accept": "application/json"},
        )
    except httpx.TransportError as exc:
        raise AdapterError(f"Upstox token exchange failed: network error {type(exc).__name__}") from None
    if response.status_code != 200:
        raise AdapterError(f"Upstox token exchange failed: HTTP {response.status_code}")
    try:
        payload = response.json()
    except ValueError:
        raise AdapterError("Upstox token exchange failed: response is not JSON") from None
    token = payload.get("access_token") if isinstance(payload, dict) else None
    if token is None and isinstance(payload, dict) and isinstance(payload.get("data"), dict):
        token = payload["data"].get("access_token")
    if not isinstance(token, str) or not token:
        raise AdapterError("Upstox token exchange failed: no access_token in response")
    issued = ensure_ist(now)
    return StoredToken("access_token", SecretStr(token), issued, access_token_expiry(issued))


class TokenResolver:
    def __init__(self, store: TokenStore, env: EnvSettings, clock: Clock) -> None:
        self._store = store
        self._env = env
        self._clock = clock

    @property
    def store(self) -> TokenStore:
        return self._store

    def _env_analytics(self) -> SecretStr | None:
        token = self._env.upstox_analytics_token
        if token is None or not token.get_secret_value().strip():
            return None
        return SecretStr(token.get_secret_value().strip())

    def _stored_valid(self, kind: AuthMethod) -> StoredToken | None:
        stored = self._store.load().get(kind)
        if stored is None or not stored.is_valid(self._clock.now()):
            return None
        return stored

    def analytics_token(self) -> SecretStr | None:
        stored = self._stored_valid("analytics_token")
        return stored.token if stored is not None else self._env_analytics()

    def access_token(self) -> SecretStr | None:
        stored = self._stored_valid("access_token")
        return stored.token if stored is not None else None

    def candidates(self) -> list[tuple[AuthMethod, SecretStr]]:
        out: list[tuple[AuthMethod, SecretStr]] = []
        analytics = self.analytics_token()
        if analytics is not None:
            out.append(("analytics_token", analytics))
        access = self.access_token()
        if access is not None:
            out.append(("access_token", access))
        return out

    def status(self) -> AuthStatus:
        saved = self._stored_valid("analytics_token")
        if saved is not None:
            return AuthStatus(True, "analytics_token", saved.expires_at, "Analytics token saved in Settings")
        if self._env_analytics() is not None:
            return AuthStatus(True, "analytics_token", None, "Analytics token from UPSTOX_ANALYTICS_TOKEN")
        access = self._stored_valid("access_token")
        if access is not None:
            until = access.expires_at.strftime("%H:%M on %d %b") if access.expires_at else "unknown"
            return AuthStatus(True, "access_token", access.expires_at, f"Daily login token, valid until {until}")
        return AuthStatus(False, "none", None, NO_TOKEN_MESSAGE)
```

Note: `AuthStatus` is a frozen dataclass from Plan 01 with fields `(ok, method, expires_at, message)`. Positional construction matches that order.

- [ ] **Step 5: Run tests and checks**

```bash
uv run pytest tests/unit/upstox/test_token_store.py tests/unit/upstox/test_auth.py -v
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
Expected: all tests pass; ruff and mypy clean.

- [ ] **Step 6: Commit**

```bash
git add backend/src/omf/adapters/upstox/token_store.py backend/src/omf/adapters/upstox/auth.py \
  backend/tests/unit/upstox/test_token_store.py backend/tests/unit/upstox/test_auth.py docs/setup/upstox-verification.md
git commit -m "feat(upstox): local token store, OAuth helpers and token precedence"
```

---

### Task 3: Upstox HTTP client with retries and token fallback

**Files:**
- Create: `backend/src/omf/adapters/upstox/client.py`
- Test: `backend/tests/unit/upstox/test_client.py`

**Interfaces:**
- Consumes: `RateLimiter` (Task 1); `TokenResolver`, `NO_TOKEN_MESSAGE` (Task 2); `AdapterError`.
- Produces: `API_BASE = "https://api.upstox.com"`, `RETRY_STATUSES`, `UpstoxHttpError(AdapterError)` with `.status: int | None`, `UpstoxAuthError(UpstoxHttpError)`, `UpstoxHttp(tokens, limiter, *, client=None, base_url=API_BASE, max_retries=4, backoff_base=0.5, backoff_max=8.0, sleep=asyncio.sleep)` with `async get_json(path) -> dict[str, Any]`, `async get_bytes(url) -> bytes` (no auth header; for public files), `async aclose()`.

Behaviour:
- Every attempt waits on the limiter first.
- A 429 or 5xx response, or a transport error, is retried with exponential backoff. A numeric `Retry-After` header wins over the computed backoff.
- A 401 or 403 makes the client try the next token candidate (analytics first, then access). If every candidate is rejected, it raises `UpstoxAuthError`.
- Error messages contain only the method, path and status, never a token.

- [ ] **Step 1: Write the failing test**

`backend/tests/unit/upstox/test_client.py`:

```python
import logging
from datetime import date, time, timedelta
from pathlib import Path

import httpx
import pytest
import respx
from pydantic import SecretStr

from omf.adapters.upstox.auth import TokenResolver
from omf.adapters.upstox.client import API_BASE, UpstoxAuthError, UpstoxHttp, UpstoxHttpError
from omf.adapters.upstox.token_store import StoredToken, TokenStore
from omf.config.loader import EnvSettings
from omf.market_calendar.clock import ManualClock
from omf.timeutil import at

NOW = at(date(2026, 1, 5), time(8, 0))
PATH = "/v3/historical-candle/intraday/NSE_EQ%7CTEST0001/minutes/1"


class CountingLimiter:
    def __init__(self) -> None:
        self.calls = 0

    async def acquire(self) -> None:
        self.calls += 1


class Sleeps:
    def __init__(self) -> None:
        self.values: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.values.append(seconds)


def _http(tmp_path: Path, *, analytics: str | None = "a-token", access: str | None = None) -> tuple[UpstoxHttp, CountingLimiter, Sleeps]:
    store = TokenStore(tmp_path / "tokens.json")
    if access:
        store.save(StoredToken("access_token", SecretStr(access), NOW, NOW + timedelta(hours=10)))
    env = EnvSettings(_env_file=None, upstox_analytics_token=SecretStr(analytics) if analytics else None)  # type: ignore[call-arg]
    limiter, sleeps = CountingLimiter(), Sleeps()
    http = UpstoxHttp(TokenResolver(store, env, ManualClock(NOW)), limiter, sleep=sleeps)  # type: ignore[arg-type]
    return http, limiter, sleeps


@respx.mock
async def test_get_json_sends_bearer_and_returns_payload(tmp_path: Path) -> None:
    route = respx.get(f"{API_BASE}{PATH}").mock(return_value=httpx.Response(200, json={"status": "success", "data": {}}))
    http, limiter, _ = _http(tmp_path)
    assert await http.get_json(PATH) == {"status": "success", "data": {}}
    request = route.calls.last.request
    assert request.headers["Authorization"] == "Bearer a-token"
    assert request.url.raw_path.decode() == PATH  # %7C is preserved, not double-encoded
    assert limiter.calls == 1
    await http.aclose()


@respx.mock
async def test_retries_429_honouring_retry_after_then_succeeds(tmp_path: Path) -> None:
    respx.get(f"{API_BASE}{PATH}").mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "3"}),
            httpx.Response(503),
            httpx.Response(200, json={"ok": True}),
        ]
    )
    http, limiter, sleeps = _http(tmp_path)
    assert await http.get_json(PATH) == {"ok": True}
    assert sleeps.values == [3.0, 1.0]  # Retry-After, then 0.5 * 2**1
    assert limiter.calls == 3


@respx.mock
async def test_retries_exhausted_raises_with_status(tmp_path: Path) -> None:
    respx.get(f"{API_BASE}{PATH}").mock(return_value=httpx.Response(500))
    http, _, sleeps = _http(tmp_path)
    with pytest.raises(UpstoxHttpError) as excinfo:
        await http.get_json(PATH)
    assert excinfo.value.status == 500
    assert len(sleeps.values) == 4


@respx.mock
async def test_transport_error_is_retried(tmp_path: Path) -> None:
    respx.get(f"{API_BASE}{PATH}").mock(side_effect=[httpx.ConnectError("boom"), httpx.Response(200, json={})])
    http, _, sleeps = _http(tmp_path)
    assert await http.get_json(PATH) == {}
    assert sleeps.values == [0.5]


@respx.mock
async def test_401_falls_back_to_access_token(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.headers["Authorization"] == "Bearer a-token":
            return httpx.Response(401)
        return httpx.Response(200, json={"via": "access"})

    respx.get(f"{API_BASE}{PATH}").mock(side_effect=handler)
    http, _, _ = _http(tmp_path, access="d-token")
    assert await http.get_json(PATH) == {"via": "access"}


@respx.mock
async def test_all_tokens_rejected_raises_auth_error_without_token(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    respx.get(f"{API_BASE}{PATH}").mock(return_value=httpx.Response(403))
    http, _, _ = _http(tmp_path, access="d-token")
    with pytest.raises(UpstoxAuthError) as excinfo:
        await http.get_json(PATH)
    assert excinfo.value.status == 403
    for secret in ("a-token", "d-token"):
        assert secret not in str(excinfo.value)
        assert secret not in caplog.text


async def test_no_token_raises_auth_error(tmp_path: Path) -> None:
    http, _, _ = _http(tmp_path, analytics=None)
    with pytest.raises(UpstoxAuthError, match="No Upstox token"):
        await http.get_json(PATH)


@respx.mock
async def test_non_json_response_is_an_error(tmp_path: Path) -> None:
    respx.get(f"{API_BASE}{PATH}").mock(return_value=httpx.Response(200, text="<html>"))
    http, _, _ = _http(tmp_path)
    with pytest.raises(UpstoxHttpError, match="not JSON"):
        await http.get_json(PATH)


@respx.mock
async def test_get_bytes_has_no_auth_header(tmp_path: Path) -> None:
    route = respx.get("https://assets.example/file.gz").mock(return_value=httpx.Response(200, content=b"\x1f\x8b"))
    http, _, _ = _http(tmp_path)
    assert await http.get_bytes("https://assets.example/file.gz") == b"\x1f\x8b"
    assert "Authorization" not in route.calls.last.request.headers
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/upstox/test_client.py -v`
Expected: collection error `ModuleNotFoundError: No module named 'omf.adapters.upstox.client'`.

- [ ] **Step 3: Implement**

`backend/src/omf/adapters/upstox/client.py`:

```python
"""Thin HTTP layer for Upstox REST: rate limit, retries, token fallback. No payload knowledge."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
from pydantic import SecretStr

from omf.adapters.base import AdapterError
from omf.adapters.upstox.auth import NO_TOKEN_MESSAGE, TokenResolver
from omf.adapters.upstox.ratelimit import RateLimiter

log = logging.getLogger(__name__)

API_BASE = "https://api.upstox.com"
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})


class UpstoxHttpError(AdapterError):
    def __init__(self, message: str, status: int | None) -> None:
        super().__init__(message)
        self.status = status


class UpstoxAuthError(UpstoxHttpError):
    """Every available token was rejected (401/403), or there is no token at all."""


class UpstoxHttp:
    def __init__(
        self,
        tokens: TokenResolver,
        limiter: RateLimiter,
        *,
        client: httpx.AsyncClient | None = None,
        base_url: str = API_BASE,
        max_retries: int = 4,
        backoff_base: float = 0.5,
        backoff_max: float = 8.0,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._tokens = tokens
        self._limiter = limiter
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=10.0))
        self._base_url = base_url.rstrip("/")
        self._max_retries = max_retries
        self._backoff_base = backoff_base
        self._backoff_max = backoff_max
        self._sleep = sleep

    async def get_json(self, path: str) -> dict[str, Any]:
        candidates = self._tokens.candidates()
        if not candidates:
            raise UpstoxAuthError(NO_TOKEN_MESSAGE, None)
        last_error: UpstoxAuthError | None = None
        for method, token in candidates:
            try:
                return await self._get_with_retries(path, token)
            except UpstoxAuthError as exc:
                log.warning("Upstox rejected the %s for GET %s (HTTP %s)", method, path, exc.status)
                last_error = exc
        assert last_error is not None
        raise last_error

    async def get_bytes(self, url: str) -> bytes:
        for attempt in range(self._max_retries + 1):
            try:
                response = await self._client.get(url)
            except httpx.TransportError as exc:
                if attempt == self._max_retries:
                    raise UpstoxHttpError(f"GET {url}: network error {type(exc).__name__}", None) from None
                await self._sleep(self._backoff(attempt, None))
                continue
            if response.status_code in RETRY_STATUSES and attempt < self._max_retries:
                await self._sleep(self._backoff(attempt, response.headers.get("Retry-After")))
                continue
            if response.status_code != 200:
                raise UpstoxHttpError(f"GET {url}: HTTP {response.status_code}", response.status_code)
            return response.content
        raise AssertionError("unreachable")

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def _get_with_retries(self, path: str, token: SecretStr) -> dict[str, Any]:
        url = f"{self._base_url}{path}"
        headers = {"Authorization": f"Bearer {token.get_secret_value()}", "Accept": "application/json"}
        for attempt in range(self._max_retries + 1):
            await self._limiter.acquire()
            try:
                response = await self._client.get(url, headers=headers)
            except httpx.TransportError as exc:
                if attempt == self._max_retries:
                    raise UpstoxHttpError(f"GET {path}: network error {type(exc).__name__}", None) from None
                await self._sleep(self._backoff(attempt, None))
                continue
            status = response.status_code
            if status in (401, 403):
                raise UpstoxAuthError(f"GET {path}: HTTP {status} (token rejected or not permitted)", status)
            if status in RETRY_STATUSES and attempt < self._max_retries:
                await self._sleep(self._backoff(attempt, response.headers.get("Retry-After")))
                continue
            if status != 200:
                raise UpstoxHttpError(f"GET {path}: HTTP {status}", status)
            try:
                payload = response.json()
            except ValueError:
                raise UpstoxHttpError(f"GET {path}: response is not JSON", status) from None
            if not isinstance(payload, dict):
                raise UpstoxHttpError(f"GET {path}: expected a JSON object", status)
            return payload
        raise AssertionError("unreachable")

    def _backoff(self, attempt: int, retry_after: str | None) -> float:
        if retry_after is not None:
            try:
                return float(min(self._backoff_max, max(0.0, float(retry_after))))
            except ValueError:
                pass
        return float(min(self._backoff_max, self._backoff_base * 2**attempt))
```

- [ ] **Step 4: Run tests and checks**

```bash
uv run pytest tests/unit/upstox/test_client.py -v
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
Expected: 9 passed; clean.

- [ ] **Step 5: Commit**

```bash
git add backend/src/omf/adapters/upstox/client.py backend/tests/unit/upstox/test_client.py
git commit -m "feat(upstox): REST client with rate limiting, retries and token fallback"
```

---
### Task 4: Instrument file parsing and the F&O universe

**Files:**
- Create: `backend/src/omf/adapters/upstox/instruments.py`, `backend/src/omf/reference/universe.py`
- Test: `backend/tests/unit/upstox/test_instruments.py`, `backend/tests/unit/test_universe.py`

**Interfaces:**
- Consumes: `Instrument`, `UniverseMember` (Plan 01 Task 2); `from_epoch_ms`; `UNCLASSIFIED`, `sector_for` (Plan 01 Task 6); `AdapterError`.
- Produces:
  - `instruments`: `NSE_INSTRUMENTS_URL`, `TICK_SIZE_DIVISOR: float`, `ParsedInstruments(instruments: list[Instrument], skipped: int)`, `decode_instrument_file(raw: bytes) -> list[dict[str, Any]]`, `parse_instruments(rows: Iterable[Mapping[str, Any]]) -> ParsedInstruments`.
  - `universe`: `Rollover = Literal["on_expiry_day", "day_after_expiry"]`, `UniverseBuild(members: list[UniverseMember], warnings: list[str])`, `select_current_future(futures, session_date, rollover) -> Instrument | None`, `build_universe(instruments, session_date, *, sectors: Mapping[str, str], banned: frozenset[str], rollover: Rollover) -> UniverseBuild`.

Rules:
- An equity row has `segment == "NSE_EQ"` and `instrument_type == "EQ"`. Its symbol is `trading_symbol`, upper-cased.
- A stock-future row has `segment == "NSE_FO"`, `instrument_type == "FUT"` and `underlying_type == "EQUITY"`. Its symbol is `underlying_symbol`; its `underlying_key` is the equity `instrument_key`; its expiry is the IST date of `expiry` (epoch milliseconds).
- The universe is every equity that is the underlying of at least one unexpired stock future.
- Rollover:
  - `on_expiry_day`: on a contract's expiry day, use the next contract (`expiry > session_date`).
  - `day_after_expiry`: keep the expiring contract through its expiry day (`expiry >= session_date`).
- Members are sorted by symbol. Rows with missing or invalid fields are counted as `skipped`, never fatal.

- [ ] **Step 1: Verify the instrument file**

Download the file once (no token needed) and inspect two rows. Run this from `backend/`. The file stays in a temp directory and is never committed.

```bash
curl -fsSL -o /tmp/omf-NSE.json.gz https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz
uv run python - <<'PY'
import gzip, json
rows = json.loads(gzip.decompress(open("/tmp/omf-NSE.json.gz", "rb").read()))
eq = next(r for r in rows if r.get("segment") == "NSE_EQ" and r.get("instrument_type") == "EQ")
fut = next(r for r in rows if r.get("segment") == "NSE_FO" and r.get("instrument_type") == "FUT" and r.get("underlying_type") == "EQUITY")
print(sorted(eq)); print(sorted(fut))
print("eq tick_size", eq["tick_size"], "fut tick_size", fut["tick_size"], "expiry", fut["expiry"])
PY
```
Expected: the field names match contracts §1 (`instrument_key`, `trading_symbol`, `name`, `lot_size`, `tick_size`, `underlying_key`, `underlying_symbol`, `expiry`).

Decision rule for `tick_size` units: NSE stock tick sizes are rupee amounts such as 0.05, 0.10 or 1.00.
- If the file shows values like `5.0` or `10.0` for ordinary stocks, it is in paise. Set `TICK_SIZE_DIVISOR = 100.0` below.
- Otherwise leave it at `1.0`.

Decision rule for `expiry`: if it is not epoch milliseconds (for example an ISO string), change `_expiry()` and the fixture rows in the test together.

Record the results in `docs/setup/upstox-verification.md`. Delete `/tmp/omf-NSE.json.gz` afterwards.

- [ ] **Step 2: Write the failing tests**

`backend/tests/unit/upstox/test_instruments.py`:

```python
import gzip
import json
from datetime import date, time

import pytest

from omf.adapters.base import AdapterError
from omf.adapters.upstox.instruments import decode_instrument_file, parse_instruments
from omf.timeutil import at

# Invented rows shaped like the Upstox NSE file. Keys are fake (never real ISINs).
EXPIRY_MS = int(at(date(2026, 1, 27), time(15, 30)).timestamp() * 1000)
EQUITY_ROW = {
    "segment": "NSE_EQ", "name": "TEST ONE LTD", "exchange": "NSE", "isin": "TEST0001",
    "instrument_type": "EQ", "instrument_key": "NSE_EQ|TEST0001", "lot_size": 1,
    "freeze_quantity": 100000.0, "exchange_token": "1", "tick_size": 0.05, "trading_symbol": "testone",
    "short_name": "Test One", "security_type": "NORMAL",
}
FUTURE_ROW = {
    "weekly": False, "segment": "NSE_FO", "name": "TESTONE", "exchange": "NSE", "expiry": EXPIRY_MS,
    "instrument_type": "FUT", "underlying_symbol": "TESTONE", "instrument_key": "NSE_FO|900001",
    "lot_size": 500, "freeze_quantity": 10000.0, "exchange_token": "900001", "minimum_lot": 500,
    "underlying_key": "NSE_EQ|TEST0001", "tick_size": 0.1, "underlying_type": "EQUITY",
    "trading_symbol": "TESTONE FUT 27 JAN 26", "strike_price": 0.0,
}
INDEX_FUTURE_ROW = {**FUTURE_ROW, "instrument_key": "NSE_FO|900002", "underlying_type": "INDEX"}
OPTION_ROW = {**FUTURE_ROW, "instrument_key": "NSE_FO|900003", "instrument_type": "CE"}


def test_parses_equity_and_stock_future_only() -> None:
    parsed = parse_instruments([EQUITY_ROW, FUTURE_ROW, INDEX_FUTURE_ROW, OPTION_ROW])
    assert parsed.skipped == 0
    equity, future = sorted(parsed.instruments, key=lambda i: i.segment)
    assert (equity.instrument_key, equity.symbol, equity.name, equity.segment, equity.instrument_type) == (
        "NSE_EQ|TEST0001", "TESTONE", "TEST ONE LTD", "NSE_EQ", "EQ"
    )
    assert equity.expiry is None and equity.underlying_key is None
    assert future.symbol == "TESTONE"
    assert future.expiry == date(2026, 1, 27)
    assert future.underlying_key == "NSE_EQ|TEST0001"
    assert future.lot_size == 500
    assert future.trading_symbol == "TESTONE FUT 27 JAN 26"


def test_bad_rows_are_skipped_not_fatal() -> None:
    broken = {**FUTURE_ROW, "instrument_key": "NSE_FO|900009", "expiry": "soon"}
    missing = {k: v for k, v in EQUITY_ROW.items() if k != "lot_size"}
    parsed = parse_instruments([EQUITY_ROW, broken, missing])
    assert parsed.skipped == 2
    assert [i.instrument_key for i in parsed.instruments] == ["NSE_EQ|TEST0001"]


def test_decode_gzip_and_plain_json() -> None:
    payload = json.dumps([EQUITY_ROW, "junk"]).encode()
    assert decode_instrument_file(gzip.compress(payload)) == [EQUITY_ROW]
    assert decode_instrument_file(payload) == [EQUITY_ROW]


def test_decode_rejects_non_array() -> None:
    with pytest.raises(AdapterError, match="JSON array"):
        decode_instrument_file(gzip.compress(b'{"a": 1}'))
```

`backend/tests/unit/test_universe.py`:

```python
from datetime import date

from omf.reference.sectors import UNCLASSIFIED
from omf.reference.universe import build_universe, select_current_future
from tests.fixtures.synthetic import make_instrument

D = date(2026, 1, 27)  # an invented expiry day for these tests


def _fut(symbol: str, expiry: date, n: int) -> object:
    return make_instrument(
        symbol, segment="NSE_FO", key=f"NSE_FO|{symbol}-{n}", expiry=expiry, underlying_key=f"NSE_EQ|{symbol}"
    )


def test_select_current_future_rollover_rules() -> None:
    near, far = _fut("AAA", D, 1), _fut("AAA", date(2026, 2, 24), 2)
    assert select_current_future([far, near], date(2026, 1, 20), "on_expiry_day") is near
    assert select_current_future([far, near], D, "on_expiry_day") is far
    assert select_current_future([far, near], D, "day_after_expiry") is near
    assert select_current_future([near], date(2026, 1, 28), "day_after_expiry") is None


def test_build_universe_joins_sector_ban_and_future() -> None:
    instruments = [
        make_instrument("BBB"),
        make_instrument("AAA"),
        make_instrument("CASHONLY"),
        _fut("AAA", D, 1),
        _fut("AAA", date(2026, 2, 24), 2),
        _fut("BBB", date(2026, 2, 24), 3),
    ]
    build = build_universe(
        instruments, date(2026, 1, 20), sectors={"AAA": "Banks"}, banned=frozenset({"BBB"}), rollover="on_expiry_day"
    )
    assert [m.symbol for m in build.members] == ["AAA", "BBB"]  # CASHONLY has no future
    aaa, bbb = build.members
    assert aaa.sector == "Banks" and not aaa.banned
    assert aaa.future is not None and aaa.future.instrument_key == "NSE_FO|AAA-1"
    assert bbb.sector == UNCLASSIFIED and bbb.banned
    assert any("sectors.csv" in w and "BBB" in w for w in build.warnings)


def test_future_without_equity_or_live_contract_is_skipped_with_warning() -> None:
    orphan = make_instrument(
        "GHOST", segment="NSE_FO", key="NSE_FO|GHOST-1", expiry=D, underlying_key="NSE_EQ|GHOST"
    )
    expired = _fut("OLD", date(2026, 1, 1), 9)
    build = build_universe(
        [orphan, make_instrument("OLD"), expired], D, sectors={}, banned=frozenset(), rollover="on_expiry_day"
    )
    assert build.members == []
    assert any("NSE_EQ|GHOST" in w for w in build.warnings)
    assert any("OLD" in w and "no unexpired future" in w for w in build.warnings)
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `uv run pytest tests/unit/upstox/test_instruments.py tests/unit/test_universe.py -v`
Expected: collection errors: `No module named 'omf.adapters.upstox.instruments'` and `'omf.reference.universe'`.

- [ ] **Step 4: Implement**

`backend/src/omf/adapters/upstox/instruments.py`:

```python
"""Parse the Upstox NSE instrument file (gzipped JSON array, refreshed ~06:00 IST) into Instruments."""

from __future__ import annotations

import gzip
import json
import logging
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

from omf.adapters.base import AdapterError
from omf.models import Instrument
from omf.timeutil import from_epoch_ms

log = logging.getLogger(__name__)

NSE_INSTRUMENTS_URL = "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz"
TICK_SIZE_DIVISOR = 1.0  # set to 100.0 if the Task 4 Verify step shows tick_size in paise
_GZIP_MAGIC = b"\x1f\x8b"


@dataclass(frozen=True, slots=True)
class ParsedInstruments:
    instruments: list[Instrument]
    skipped: int


def decode_instrument_file(raw: bytes) -> list[dict[str, Any]]:
    try:
        text = gzip.decompress(raw) if raw[:2] == _GZIP_MAGIC else raw
        data = json.loads(text)
    except (OSError, ValueError) as exc:
        raise AdapterError(f"instrument file is not valid gzip/JSON: {type(exc).__name__}") from None
    if not isinstance(data, list):
        raise AdapterError("instrument file: expected a JSON array")
    return [row for row in data if isinstance(row, dict)]


def parse_instruments(rows: Iterable[Mapping[str, Any]]) -> ParsedInstruments:
    out: list[Instrument] = []
    skipped = 0
    for row in rows:
        segment, itype = row.get("segment"), row.get("instrument_type")
        try:
            if segment == "NSE_EQ" and itype == "EQ":
                out.append(_equity(row))
            elif segment == "NSE_FO" and itype == "FUT" and row.get("underlying_type") == "EQUITY":
                out.append(_future(row))
        except (KeyError, TypeError, ValueError):
            skipped += 1
    if skipped:
        log.warning("instrument file: skipped %d malformed rows", skipped)
    out.sort(key=lambda i: i.instrument_key)
    return ParsedInstruments(out, skipped)


def _tick(value: Any) -> float:
    tick = float(value) / TICK_SIZE_DIVISOR
    if tick <= 0:
        raise ValueError("tick_size must be positive")
    return tick


def _expiry(value: Any) -> date:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError("expiry must be epoch milliseconds")
    return from_epoch_ms(int(value)).date()


def _equity(row: Mapping[str, Any]) -> Instrument:
    trading_symbol = str(row["trading_symbol"]).strip()
    return Instrument(
        instrument_key=str(row["instrument_key"]),
        symbol=trading_symbol.upper(),
        trading_symbol=trading_symbol,
        name=str(row.get("name") or trading_symbol),
        segment="NSE_EQ",
        instrument_type="EQ",
        lot_size=int(row["lot_size"]),
        tick_size=_tick(row["tick_size"]),
        expiry=None,
        underlying_key=None,
    )


def _future(row: Mapping[str, Any]) -> Instrument:
    return Instrument(
        instrument_key=str(row["instrument_key"]),
        symbol=str(row["underlying_symbol"]).strip().upper(),
        trading_symbol=str(row["trading_symbol"]),
        name=str(row.get("name") or row["underlying_symbol"]),
        segment="NSE_FO",
        instrument_type="FUT",
        lot_size=int(row["lot_size"]),
        tick_size=_tick(row["tick_size"]),
        expiry=_expiry(row["expiry"]),
        underlying_key=str(row["underlying_key"]),
    )
```

`backend/src/omf/reference/universe.py`:

```python
"""Build the F&O universe: every NSE equity with an unexpired stock future (spec §5.1)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from omf.models import Instrument, UniverseMember
from omf.reference.sectors import UNCLASSIFIED, sector_for

Rollover = Literal["on_expiry_day", "day_after_expiry"]


@dataclass(frozen=True, slots=True)
class UniverseBuild:
    members: list[UniverseMember]
    warnings: list[str] = field(default_factory=list)


def select_current_future(
    futures: Sequence[Instrument], session_date: date, rollover: Rollover
) -> Instrument | None:
    def is_live(future: Instrument) -> bool:
        if future.expiry is None:
            return False
        if rollover == "on_expiry_day":
            return future.expiry > session_date
        return future.expiry >= session_date

    live = sorted((f for f in futures if is_live(f)), key=lambda f: (f.expiry, f.instrument_key))
    return live[0] if live else None


def build_universe(
    instruments: Sequence[Instrument],
    session_date: date,
    *,
    sectors: Mapping[str, str],
    banned: frozenset[str],
    rollover: Rollover,
) -> UniverseBuild:
    equities = {i.instrument_key: i for i in instruments if i.segment == "NSE_EQ"}
    futures_by_underlying: dict[str, list[Instrument]] = {}
    for inst in instruments:
        if inst.segment == "NSE_FO" and inst.underlying_key:
            futures_by_underlying.setdefault(inst.underlying_key, []).append(inst)

    members: list[UniverseMember] = []
    warnings: list[str] = []
    for underlying_key in sorted(futures_by_underlying):
        equity = equities.get(underlying_key)
        if equity is None:
            warnings.append(f"future underlying {underlying_key} not found among NSE equities; skipped")
            continue
        future = select_current_future(futures_by_underlying[underlying_key], session_date, rollover)
        if future is None:
            warnings.append(f"{equity.symbol}: no unexpired future on {session_date.isoformat()}; skipped")
            continue
        members.append(
            UniverseMember(
                symbol=equity.symbol,
                name=equity.name,
                sector=sector_for(equity.symbol, sectors),
                equity=equity,
                future=future,
                banned=equity.symbol in banned,
            )
        )
    members.sort(key=lambda m: m.symbol)
    unclassified = [m.symbol for m in members if m.sector == UNCLASSIFIED]
    if unclassified:
        warnings.append(
            f"{len(unclassified)} stocks missing from data/sectors.csv (shown as {UNCLASSIFIED}): "
            + ", ".join(unclassified)
        )
    return UniverseBuild(members, warnings)
```

Note: `make_instrument` (Plan 01 fixture) creates equities with key `NSE_EQ|{symbol}`, which matches the `underlying_key` used in `_fut`. If `sector_for` returns `UNCLASSIFIED` for symbols missing from the mapping (Plan 01 Task 6), the test passes as written.

- [ ] **Step 5: Run tests and checks**

```bash
uv run pytest tests/unit/upstox/test_instruments.py tests/unit/test_universe.py -v
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
Expected: all pass; clean.

- [ ] **Step 6: Commit**

```bash
git add backend/src/omf/adapters/upstox/instruments.py backend/src/omf/reference/universe.py \
  backend/tests/unit/upstox/test_instruments.py backend/tests/unit/test_universe.py docs/setup/upstox-verification.md
git commit -m "feat(universe): parse Upstox instrument file and build F&O universe with rollover"
```

---

### Task 5: Historical candle paths and parsing

**Files:**
- Create: `backend/src/omf/adapters/upstox/history.py`
- Test: `backend/tests/unit/upstox/test_history_parse.py`

**Interfaces:**
- Consumes: `Candle`; `ensure_ist`, `at`, `floor_minute`; `AdapterError`.
- Produces: `daily_candles_path(instrument_key, start: date, end: date) -> str`, `intraday_candles_path(instrument_key) -> str`, `parse_candles(payload: Mapping[str, Any], instrument_key: str, interval: Literal["1m", "1d"]) -> list[Candle]`.

Rules:
- The candle row is `[timestamp, open, high, low, close, volume, open_interest]`.
- The output is sorted ascending and duplicates are dropped (the first one wins).
- Daily `ts` is 00:00 IST of the session date; 1-minute `ts` is the minute start.
- OI is always `None` for `NSE_EQ|…` keys (cash equities have no OI).
- The `|` in an instrument key is percent-encoded as `%7C`.

- [ ] **Step 1: Verify the candle API**

Open https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/ and https://upstox.com/developer/api-documentation/v3/get-intra-day-candle-data/. Confirm:
- (a) The paths are `/v3/historical-candle/{key}/days/1/{to_date}/{from_date}` and `/v3/historical-candle/intraday/{key}/minutes/1`.
- (b) The response is `{"status": "success", "data": {"candles": [[ts, o, h, l, c, v, oi], ...]}}`.
- (c) Timestamps are ISO-8601 strings with an offset, for example `2026-01-05T09:15:00+05:30`.

Decision rules:
- If timestamps are epoch numbers, change the `_parse_ts` helper to call `from_epoch_ms`, and change the test rows too.
- If the path uses `day` or `minute` (singular), change the two path builders and their tests.

Record the results in `docs/setup/upstox-verification.md`.

- [ ] **Step 2: Write the failing test**

`backend/tests/unit/upstox/test_history_parse.py`:

```python
from datetime import date, time

import pytest

from omf.adapters.base import AdapterError
from omf.adapters.upstox.history import daily_candles_path, intraday_candles_path, parse_candles
from omf.timeutil import at

D = date(2026, 1, 5)


def test_paths_encode_key() -> None:
    assert daily_candles_path("NSE_EQ|TEST0001", date(2025, 11, 1), date(2026, 1, 2)) == (
        "/v3/historical-candle/NSE_EQ%7CTEST0001/days/1/2026-01-02/2025-11-01"
    )
    assert intraday_candles_path("NSE_FO|900001") == "/v3/historical-candle/intraday/NSE_FO%7C900001/minutes/1"


def test_intraday_sorted_and_equity_oi_none() -> None:
    payload = {
        "status": "success",
        "data": {
            "candles": [
                ["2026-01-05T09:16:00+05:30", 101.0, 102.0, 100.5, 101.5, 900, 0],
                ["2026-01-05T09:15:00+05:30", 100.0, 101.2, 99.8, 101.0, 1200, 0],
            ]
        },
    }
    candles = parse_candles(payload, "NSE_EQ|TEST0001", "1m")
    assert [c.ts for c in candles] == [at(D, time(9, 15)), at(D, time(9, 16))]
    first = candles[0]
    assert (first.open, first.high, first.low, first.close, first.volume, first.oi) == (100.0, 101.2, 99.8, 101.0, 1200, None)
    assert first.interval == "1m" and first.instrument_key == "NSE_EQ|TEST0001"


def test_future_oi_kept_and_daily_ts_is_midnight() -> None:
    payload = {"data": {"candles": [["2026-01-02T00:00:00+05:30", 10.0, 11.0, 9.0, 10.5, 50, 123456.0]]}}
    (candle,) = parse_candles(payload, "NSE_FO|900001", "1d")
    assert candle.ts == at(date(2026, 1, 2), time(0, 0))
    assert candle.oi == 123456.0 and candle.interval == "1d"


def test_duplicate_timestamps_keep_first() -> None:
    row = ["2026-01-05T09:15:00+05:30", 1.0, 1.0, 1.0, 1.0, 1, 0]
    dup = ["2026-01-05T09:15:00+05:30", 2.0, 2.0, 2.0, 2.0, 2, 0]
    candles = parse_candles({"data": {"candles": [row, dup]}}, "NSE_EQ|TEST0001", "1m")
    assert len(candles) == 1 and candles[0].open == 1.0


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"data": {}},
        {"data": {"candles": [["2026-01-05T09:15:00", 1, 1, 1, 1, 1]]}},  # naive timestamp
        {"data": {"candles": [["2026-01-05T09:15:00+05:30", 1, 1]]}},  # too short
    ],
)
def test_malformed_payloads_raise(payload: dict[str, object]) -> None:
    with pytest.raises(AdapterError):
        parse_candles(payload, "NSE_EQ|TEST0001", "1m")
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/unit/upstox/test_history_parse.py -v`
Expected: collection error `No module named 'omf.adapters.upstox.history'`.

- [ ] **Step 4: Implement**

`backend/src/omf/adapters/upstox/history.py`:

```python
"""Upstox V3 historical / intraday candle endpoints: path builders and response parsing."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime, time
from typing import Any, Literal
from urllib.parse import quote

from omf.adapters.base import AdapterError
from omf.models import Candle
from omf.timeutil import at, ensure_ist, floor_minute


def _key(instrument_key: str) -> str:
    return quote(instrument_key, safe="")


def daily_candles_path(instrument_key: str, start: date, end: date) -> str:
    return f"/v3/historical-candle/{_key(instrument_key)}/days/1/{end.isoformat()}/{start.isoformat()}"


def intraday_candles_path(instrument_key: str) -> str:
    return f"/v3/historical-candle/intraday/{_key(instrument_key)}/minutes/1"


def _parse_ts(raw: Any) -> datetime:
    return ensure_ist(datetime.fromisoformat(str(raw)))


def parse_candles(
    payload: Mapping[str, Any], instrument_key: str, interval: Literal["1m", "1d"]
) -> list[Candle]:
    data = payload.get("data")
    rows = data.get("candles") if isinstance(data, Mapping) else None
    if not isinstance(rows, list):
        raise AdapterError(f"candles for {instrument_key}: response has no data.candles list")
    is_equity = instrument_key.startswith("NSE_EQ|")
    by_ts: dict[datetime, Candle] = {}
    for index, row in enumerate(rows):
        try:
            if not isinstance(row, list) or len(row) < 6:
                raise ValueError("row too short")
            stamp = _parse_ts(row[0])
            ts = at(stamp.date(), time(0, 0)) if interval == "1d" else floor_minute(stamp)
            raw_oi = row[6] if len(row) > 6 else None
            candle = Candle(
                instrument_key=instrument_key,
                interval=interval,
                ts=ts,
                open=float(row[1]),
                high=float(row[2]),
                low=float(row[3]),
                close=float(row[4]),
                volume=int(row[5]),
                oi=None if is_equity or raw_oi is None else float(raw_oi),
            )
        except (TypeError, ValueError) as exc:
            raise AdapterError(f"candles for {instrument_key}: bad row {index} ({exc})") from None
        by_ts.setdefault(ts, candle)
    return [by_ts[ts] for ts in sorted(by_ts)]
```

- [ ] **Step 5: Run tests and checks**

```bash
uv run pytest tests/unit/upstox/test_history_parse.py -v
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
Expected: all pass; clean.

- [ ] **Step 6: Commit**

```bash
git add backend/src/omf/adapters/upstox/history.py backend/tests/unit/upstox/test_history_parse.py docs/setup/upstox-verification.md
git commit -m "feat(upstox): historical and intraday candle parsing"
```

---
### Task 6: Market-data feed protobuf decoding

**Files:**
- Create (downloaded): `backend/src/omf/adapters/upstox/proto/MarketDataFeed.proto`
- Create (generated, committed): `backend/src/omf/adapters/upstox/proto/MarketDataFeed_pb2.py`, `MarketDataFeed_pb2.pyi`
- Create: `backend/src/omf/adapters/upstox/proto/__init__.py`, `backend/src/omf/adapters/upstox/proto/README.md`
- Create: `backend/src/omf/adapters/upstox/feed_decode.py`
- Test: `backend/tests/unit/upstox/test_feed_decode.py`

**Interfaces:**
- Consumes: `Tick`; `MarketStatusEvent`, `FeedEvent`, `AdapterError`; `from_epoch_ms`.
- Produces: `FeedDecodeError(AdapterError)`, `decode_message(data: bytes, received_ts: datetime) -> list[FeedEvent]`, and the module `omf.adapters.upstox.proto.MarketDataFeed_pb2` (imported as `pb`).

Mapping, using full-mode fields from contracts §1:

| Tick field | Source |
|---|---|
| `exchange_ts` | `ltpc.ltt` (epoch ms) |
| `ltp` | `ltpc.ltp` |
| `ltq` | `ltpc.ltq` (`None` if 0) |
| `prev_close` | `ltpc.cp` (`None` if 0) |
| `volume_today` | `marketFF.vtt` (`None` if 0 or ltpc-only feed) |
| `oi` | `marketFF.oi` (`None` if 0 or the key is `NSE_EQ\|…`) |

- A feed with `ltt <= 0` or `ltp <= 0` is dropped, because it is incomplete.
- `marketInfo.segmentStatus` becomes a `MarketStatusEvent`, using the enum value **names**.
- Events are ordered: market status first, then ticks sorted by instrument key.

- [ ] **Step 1: Download, verify and compile the proto**

```bash
mkdir -p src/omf/adapters/upstox/proto
curl -fsSL -o src/omf/adapters/upstox/proto/MarketDataFeed.proto \
  https://assets.upstox.com/feed/market-data-feed/v3/MarketDataFeed.proto
grep -nE "^(message|enum) |^\s+(message|enum) " src/omf/adapters/upstox/proto/MarketDataFeed.proto
```

**Verify** that the proto declares these names. They are used below and in the test:
- `FeedResponse` with fields `type`, `feeds` (map<string, Feed>), `currentTs`, `marketInfo`
- `Feed` with oneof members `ltpc`, `fullFeed`, `firstLevelWithGreeks`
- `FullFeed` with oneof `marketFF` / `indexFF`
- `MarketFullFeed` with `ltpc`, `vtt`, `oi`
- `LTPC` with `ltp`, `ltt`, `ltq`, `cp`
- `MarketInfo` with `segmentStatus` (map<string, MarketStatus>)
- enum `MarketStatus`

Decision rule: if a name differs, change `feed_decode.py` **and** the `_full_feed` / `_ltpc_feed` builders in the test together. Record the actual names in `docs/setup/upstox-verification.md`.

Compile with Python stubs, then check that the generated runtime version check passes:

```bash
uv run python -m grpc_tools.protoc -I src/omf/adapters/upstox/proto \
  --python_out=src/omf/adapters/upstox/proto --pyi_out=src/omf/adapters/upstox/proto \
  src/omf/adapters/upstox/proto/MarketDataFeed.proto
uv run python -c "from omf.adapters.upstox.proto import MarketDataFeed_pb2 as pb; print(pb.FeedResponse.DESCRIPTOR.full_name)"
```
Expected: prints a full name ending in `.FeedResponse`. If it raises a protobuf runtime-version error, raise the runtime to at least the version named in `MarketDataFeed_pb2.py`'s header, e.g. `uv add "protobuf>=<that version>"`, and re-run.

`backend/src/omf/adapters/upstox/proto/__init__.py`:

```python
"""Generated protobuf classes for the Upstox V3 market-data feed. Do not edit generated files."""
```

`backend/src/omf/adapters/upstox/proto/README.md`:

```markdown
# Upstox market-data feed proto

- `MarketDataFeed.proto` is downloaded unchanged from
  https://assets.upstox.com/feed/market-data-feed/v3/MarketDataFeed.proto
- `MarketDataFeed_pb2.py` / `.pyi` are generated from it (do not edit):

      cd backend
      uv run python -m grpc_tools.protoc -I src/omf/adapters/upstox/proto \
        --python_out=src/omf/adapters/upstox/proto --pyi_out=src/omf/adapters/upstox/proto \
        src/omf/adapters/upstox/proto/MarketDataFeed.proto

Re-download and regenerate when Upstox publishes a new feed version, then run the feed tests.
```

- [ ] **Step 2: Write the failing test**

`backend/tests/unit/upstox/test_feed_decode.py`:

```python
from datetime import date, time, timedelta

import pytest

from omf.adapters.base import MarketStatusEvent
from omf.adapters.upstox.feed_decode import FeedDecodeError, decode_message
from omf.adapters.upstox.proto import MarketDataFeed_pb2 as pb
from omf.models import Tick
from omf.timeutil import at

D = date(2026, 1, 5)
LTT = at(D, time(9, 15, 5))
RECEIVED = LTT + timedelta(milliseconds=120)
LTT_MS = int(LTT.timestamp() * 1000)


def _full_feed(response: object, key: str, *, ltp: float, vtt: int, oi: float, ltq: int = 10, cp: float = 100.0) -> None:
    market = response.feeds[key].fullFeed.marketFF  # type: ignore[attr-defined]
    market.ltpc.ltp = ltp
    market.ltpc.ltt = LTT_MS
    market.ltpc.ltq = ltq
    market.ltpc.cp = cp
    market.vtt = vtt
    market.oi = oi


def _ltpc_feed(response: object, key: str, *, ltp: float, ltt_ms: int = LTT_MS) -> None:
    feed = response.feeds[key]  # type: ignore[attr-defined]
    feed.ltpc.ltp = ltp
    feed.ltpc.ltt = ltt_ms


def test_full_feed_equity_and_future() -> None:
    response = pb.FeedResponse()
    _full_feed(response, "NSE_FO|900001", ltp=101.5, vtt=5000, oi=250000.0)
    _full_feed(response, "NSE_EQ|TEST0001", ltp=100.25, vtt=12000, oi=0.0)
    events = decode_message(response.SerializeToString(), RECEIVED)
    assert events == [
        Tick("NSE_EQ|TEST0001", LTT, RECEIVED, 100.25, 10, 12000, None, 100.0),
        Tick("NSE_FO|900001", LTT, RECEIVED, 101.5, 10, 5000, 250000.0, 100.0),
    ]


def test_equity_oi_is_none_even_if_nonzero() -> None:
    response = pb.FeedResponse()
    _full_feed(response, "NSE_EQ|TEST0001", ltp=100.0, vtt=1, oi=7.0)
    (tick,) = decode_message(response.SerializeToString(), RECEIVED)
    assert isinstance(tick, Tick) and tick.oi is None


def test_ltpc_only_feed_has_no_volume() -> None:
    response = pb.FeedResponse()
    _ltpc_feed(response, "NSE_EQ|TEST0001", ltp=99.0)
    (tick,) = decode_message(response.SerializeToString(), RECEIVED)
    assert isinstance(tick, Tick)
    assert (tick.ltp, tick.volume_today, tick.ltq, tick.prev_close) == (99.0, None, None, None)


def test_incomplete_feed_dropped() -> None:
    response = pb.FeedResponse()
    _ltpc_feed(response, "NSE_EQ|TEST0001", ltp=99.0, ltt_ms=0)
    assert decode_message(response.SerializeToString(), RECEIVED) == []


def test_market_info_uses_enum_names() -> None:
    response = pb.FeedResponse()
    name = pb.MarketStatus.keys()[0]
    response.marketInfo.segmentStatus["NSE_EQ"] = pb.MarketStatus.Value(name)
    events = decode_message(response.SerializeToString(), RECEIVED)
    assert events == [MarketStatusEvent(received_ts=RECEIVED, segment_status={"NSE_EQ": name})]


def test_garbage_raises_decode_error() -> None:
    with pytest.raises(FeedDecodeError):
        decode_message(b"\xff\xff\xff\xff not protobuf", RECEIVED)
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/unit/upstox/test_feed_decode.py -v`
Expected: collection error `No module named 'omf.adapters.upstox.feed_decode'`.

- [ ] **Step 4: Implement**

`backend/src/omf/adapters/upstox/feed_decode.py`:

```python
"""Decode Upstox V3 market-data feed messages (protobuf) into Ticks and MarketStatusEvents."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from google.protobuf.message import DecodeError

from omf.adapters.base import AdapterError, FeedEvent, MarketStatusEvent
from omf.adapters.upstox.proto import MarketDataFeed_pb2 as pb
from omf.models import Tick
from omf.timeutil import from_epoch_ms


class FeedDecodeError(AdapterError):
    """A websocket message could not be parsed as a FeedResponse."""


def decode_message(data: bytes, received_ts: datetime) -> list[FeedEvent]:
    response = pb.FeedResponse()
    try:
        response.ParseFromString(data)
    except DecodeError:
        raise FeedDecodeError("malformed market-data feed message") from None
    events: list[FeedEvent] = []
    if response.HasField("marketInfo") and len(response.marketInfo.segmentStatus) > 0:
        status = {
            segment: pb.MarketStatus.Name(value) for segment, value in response.marketInfo.segmentStatus.items()
        }
        events.append(MarketStatusEvent(received_ts=received_ts, segment_status=dict(sorted(status.items()))))
    for key in sorted(response.feeds):
        tick = _tick(key, response.feeds[key], received_ts)
        if tick is not None:
            events.append(tick)
    return events


def _tick(key: str, feed: Any, received_ts: datetime) -> Tick | None:
    volume_today: int | None = None
    oi: float | None = None
    if feed.HasField("fullFeed") and feed.fullFeed.HasField("marketFF"):
        market = feed.fullFeed.marketFF
        ltpc = market.ltpc
        volume_today = int(market.vtt) if market.vtt > 0 else None
        if market.oi > 0 and not key.startswith("NSE_EQ|"):
            oi = float(market.oi)
    elif feed.HasField("ltpc"):
        ltpc = feed.ltpc
    else:
        return None
    if ltpc.ltt <= 0 or ltpc.ltp <= 0:
        return None
    return Tick(
        instrument_key=key,
        exchange_ts=from_epoch_ms(int(ltpc.ltt)),
        received_ts=received_ts,
        ltp=float(ltpc.ltp),
        ltq=int(ltpc.ltq) if ltpc.ltq > 0 else None,
        volume_today=volume_today,
        oi=oi,
        prev_close=float(ltpc.cp) if ltpc.cp > 0 else None,
    )
```

- [ ] **Step 5: Run tests and checks**

```bash
uv run pytest tests/unit/upstox/test_feed_decode.py -v
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
Expected: 6 passed; clean. The generated files are excluded from ruff and mypy (Task 1).

- [ ] **Step 6: Commit**

```bash
git add backend/src/omf/adapters/upstox/proto backend/src/omf/adapters/upstox/feed_decode.py \
  backend/tests/unit/upstox/test_feed_decode.py docs/setup/upstox-verification.md backend/pyproject.toml backend/uv.lock
git commit -m "feat(upstox): compile V3 feed proto and decode feed messages into ticks"
```

---

### Task 7: Feed connection: authorize, subscribe, reconnect

**Files:**
- Create: `backend/src/omf/adapters/upstox/feed.py`
- Test: `backend/tests/unit/upstox/test_feed.py`

**Interfaces:**
- Consumes: `UpstoxHttp`, `UpstoxAuthError` (Task 3); `decode_message`, `FeedDecodeError` (Task 6); `ConnectionEvent`, `FeedEvent`, `AdapterError`; `Clock`.
- Produces: `FEED_AUTHORIZE_PATH`, `FEED_MODE = "full"`, `MAX_KEYS_PER_CONNECTION = 1500`, `MAX_CONNECTIONS = 2`, `WebSocketLike` (Protocol: `send(bytes)`, `recv() -> bytes | str`, `close()`), `Connector = Callable[[str], Awaitable[WebSocketLike]]`, `websockets_connector(url)`, `subscribe_frame(keys, *, guid, mode=FEED_MODE) -> bytes`, `chunk_keys(keys) -> list[list[str]]`, `UpstoxFeed(http, clock, *, connector=websockets_connector, backoff_initial=1.0, backoff_max=30.0, sleep=asyncio.sleep, max_attempts=None, guid_factory=...)` with `async authorize() -> str`, `events(keys) -> AsyncIterator[FeedEvent]`, and the property `decode_errors: int`.

Behaviour:
- Each connection gets a **fresh** authorize URL, because the URLs are single-use. The connection then sends one binary subscribe frame `{"guid", "method": "sub", "data": {"mode": "full", "instrumentKeys": [...]}}`.
- Text frames are ignored, and malformed binary frames are counted and skipped.
- When the socket closes or errors, the feed yields `disconnected`, then `reconnecting` (with the backoff delay), then sleeps and starts over.
- An `UpstoxAuthError` during authorize is fatal and re-raised with a hint about the daily login.
- More than `MAX_KEYS_PER_CONNECTION` keys are split across connections; more than 3000 keys raise `AdapterError`.
- Consumers stop the stream by breaking out of the loop. The generator closes its sockets.

- [ ] **Step 1: Verify the authorize response and the websockets API**

Open https://upstox.com/developer/api-documentation/get-market-data-feed-authorize-v3/. Confirm that the response key holding the wss URL is `data.authorized_redirect_uri`. The code also accepts `authorizedRedirectUri`, the V2 spelling. Record it in `docs/setup/upstox-verification.md`.

Then confirm the installed `websockets` exposes the asyncio client:

```bash
uv run python -c "from websockets.asyncio.client import connect; print('ok')"
```
Expected: `ok`. If this import fails, the installed version is older than 13. Run `uv add "websockets>=13"`.

- [ ] **Step 2: Write the failing test**

`backend/tests/unit/upstox/test_feed.py`:

```python
import asyncio
import json
from contextlib import aclosing
from datetime import date, time

import pytest

from omf.adapters.base import AdapterError, ConnectionEvent
from omf.adapters.upstox.client import UpstoxAuthError
from omf.adapters.upstox.feed import (
    FEED_AUTHORIZE_PATH,
    MAX_KEYS_PER_CONNECTION,
    UpstoxFeed,
    chunk_keys,
    subscribe_frame,
)
from omf.adapters.upstox.proto import MarketDataFeed_pb2 as pb
from omf.market_calendar.clock import ManualClock
from omf.models import Tick
from omf.timeutil import at

NOW = at(date(2026, 1, 5), time(9, 20))


def _tick_bytes(key: str, ltp: float) -> bytes:
    response = pb.FeedResponse()
    market = response.feeds[key].fullFeed.marketFF
    market.ltpc.ltp = ltp
    market.ltpc.ltt = int(NOW.timestamp() * 1000)
    market.vtt = 100
    return response.SerializeToString()


class FakeSocket:
    def __init__(self, messages: list[bytes | str], *, then_block: bool = False) -> None:
        self.messages = list(messages)
        self.then_block = then_block  # True: stay open (idle) after the scripted messages
        self.sent: list[bytes] = []
        self.closed = False

    async def send(self, message: bytes) -> None:
        self.sent.append(message)

    async def recv(self) -> bytes | str:
        if not self.messages:
            if self.then_block:
                await asyncio.Event().wait()  # never set; cancelled when the stream closes
            raise ConnectionError("server closed the connection")
        return self.messages.pop(0)

    async def close(self) -> None:
        self.closed = True


class FakeHttp:
    def __init__(self, fail_with: Exception | None = None) -> None:
        self.calls = 0
        self.fail_with = fail_with

    async def get_json(self, path: str) -> dict[str, object]:
        assert path == FEED_AUTHORIZE_PATH
        if self.fail_with is not None:
            raise self.fail_with
        self.calls += 1
        return {"status": "success", "data": {"authorized_redirect_uri": f"wss://feed.example/{self.calls}"}}


class FakeConnector:
    def __init__(self, sockets: list[FakeSocket]) -> None:
        self.sockets = list(sockets)
        self.urls: list[str] = []
        self.opened: list[FakeSocket] = []

    async def __call__(self, url: str) -> FakeSocket:
        self.urls.append(url)
        socket = self.sockets.pop(0)
        self.opened.append(socket)
        return socket


class Sleeps:
    def __init__(self) -> None:
        self.values: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.values.append(seconds)


def _feed(http: FakeHttp, connector: FakeConnector, sleeps: Sleeps, **kwargs: object) -> UpstoxFeed:
    return UpstoxFeed(
        http,  # type: ignore[arg-type]
        ManualClock(NOW),
        connector=connector,  # type: ignore[arg-type]
        sleep=sleeps,
        guid_factory=lambda: "guid-1",
        **kwargs,  # type: ignore[arg-type]
    )


def test_subscribe_frame_is_binary_json() -> None:
    frame = subscribe_frame(["NSE_EQ|TEST0001"], guid="g")
    assert isinstance(frame, bytes)
    assert json.loads(frame) == {
        "guid": "g",
        "method": "sub",
        "data": {"mode": "full", "instrumentKeys": ["NSE_EQ|TEST0001"]},
    }


def test_chunk_keys_dedupes_and_splits() -> None:
    keys = [f"NSE_FO|{i}" for i in range(MAX_KEYS_PER_CONNECTION + 10)] + ["NSE_FO|0"]
    chunks = chunk_keys(keys)
    assert [len(c) for c in chunks] == [MAX_KEYS_PER_CONNECTION, 10]
    with pytest.raises(AdapterError, match="at most"):
        chunk_keys([f"K|{i}" for i in range(2 * MAX_KEYS_PER_CONNECTION + 1)])


async def test_reconnects_with_fresh_authorize_url() -> None:
    first = FakeSocket([_tick_bytes("NSE_EQ|TEST0001", 100.0), "text frame ignored", b"\xff\xff garbage"])
    second = FakeSocket([_tick_bytes("NSE_EQ|TEST0001", 101.0)])
    connector, http, sleeps = FakeConnector([first, second]), FakeHttp(), Sleeps()
    feed = _feed(http, connector, sleeps)
    seen: list[object] = []
    async with aclosing(feed.events(["NSE_EQ|TEST0001"])) as stream:
        async for event in stream:
            seen.append(event)
            if isinstance(event, Tick) and event.ltp == 101.0:
                break
    kinds = [e.state if isinstance(e, ConnectionEvent) else type(e).__name__ for e in seen]
    assert kinds == ["connected", "Tick", "disconnected", "reconnecting", "connected", "Tick"]
    assert connector.urls == ["wss://feed.example/1", "wss://feed.example/2"]
    assert http.calls == 2
    assert sleeps.values == [1.0]
    for socket in (first, second):
        assert socket.closed
        assert json.loads(socket.sent[0])["data"]["instrumentKeys"] == ["NSE_EQ|TEST0001"]
    assert feed.decode_errors == 1


async def test_backoff_grows_and_max_attempts_stops() -> None:
    sockets = [FakeSocket([]) for _ in range(3)]
    feed = _feed(FakeHttp(), FakeConnector(sockets), Sleeps(), max_attempts=2)
    sleeps = feed._sleep  # type: ignore[attr-defined]
    with pytest.raises(AdapterError, match="giving up"):
        async for _ in feed.events(["NSE_EQ|TEST0001"]):
            pass
    assert sleeps.values == [1.0, 2.0]


async def test_auth_error_is_fatal_with_login_hint() -> None:
    feed = _feed(FakeHttp(fail_with=UpstoxAuthError("GET x: HTTP 401", 401)), FakeConnector([]), Sleeps())
    with pytest.raises(UpstoxAuthError, match="daily login"):
        async for _ in feed.events(["NSE_EQ|TEST0001"]):
            pass


async def test_two_connections_when_keys_exceed_one_connection() -> None:
    keys = [f"NSE_FO|{i}" for i in range(MAX_KEYS_PER_CONNECTION + 1)]
    sockets = [
        FakeSocket([_tick_bytes(keys[0], 1.0)], then_block=True),
        FakeSocket([_tick_bytes(keys[-1], 2.0)], then_block=True),
    ]
    connector = FakeConnector(sockets)
    feed = _feed(FakeHttp(), connector, Sleeps())
    ticks: list[Tick] = []
    async with aclosing(feed.events(keys)) as stream:
        async for event in stream:
            if isinstance(event, Tick):
                ticks.append(event)
            if len(ticks) == 2:
                break
    assert sorted(t.instrument_key for t in ticks) == sorted([keys[0], keys[-1]])
    assert sorted(len(json.loads(s.sent[0])["data"]["instrumentKeys"]) for s in connector.opened) == [1, MAX_KEYS_PER_CONNECTION]
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/unit/upstox/test_feed.py -v`
Expected: collection error `No module named 'omf.adapters.upstox.feed'`.

- [ ] **Step 4: Implement**

`backend/src/omf/adapters/upstox/feed.py`:

```python
"""Upstox V3 market-data websocket: authorize → connect → subscribe → decode, with reconnect.

Authorize URLs are single-use, so every (re)connection fetches a new one.
"""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

from omf.adapters.base import AdapterError, ConnectionEvent, FeedEvent
from omf.adapters.upstox.client import UpstoxAuthError, UpstoxHttp
from omf.adapters.upstox.feed_decode import FeedDecodeError, decode_message
from omf.market_calendar.clock import Clock

log = logging.getLogger(__name__)

FEED_AUTHORIZE_PATH = "/v3/feed/market-data-feed/authorize"
FEED_MODE = "full"
MAX_KEYS_PER_CONNECTION = 1500  # "full" mode limit when modes are combined (contracts §1)
MAX_CONNECTIONS = 2


class WebSocketLike(Protocol):
    async def send(self, message: bytes) -> None: ...
    async def recv(self) -> bytes | str: ...
    async def close(self) -> None: ...


Connector = Callable[[str], Awaitable[WebSocketLike]]


async def websockets_connector(url: str) -> WebSocketLike:
    from websockets.asyncio.client import connect

    connection = await connect(url, max_size=None, open_timeout=15, ping_interval=20)
    return connection  # type: ignore[return-value]


def subscribe_frame(keys: Sequence[str], *, guid: str, mode: str = FEED_MODE) -> bytes:
    body = {"guid": guid, "method": "sub", "data": {"mode": mode, "instrumentKeys": list(keys)}}
    return json.dumps(body, separators=(",", ":")).encode("utf-8")


def chunk_keys(keys: Sequence[str]) -> list[list[str]]:
    unique = list(dict.fromkeys(keys))
    limit = MAX_KEYS_PER_CONNECTION * MAX_CONNECTIONS
    if len(unique) > limit:
        raise AdapterError(f"feed supports at most {limit} instruments ({len(unique)} requested)")
    return [unique[i : i + MAX_KEYS_PER_CONNECTION] for i in range(0, len(unique), MAX_KEYS_PER_CONNECTION)]


@dataclass(frozen=True, slots=True)
class _Done:
    error: BaseException | None


class UpstoxFeed:
    def __init__(
        self,
        http: UpstoxHttp,
        clock: Clock,
        *,
        connector: Connector = websockets_connector,
        backoff_initial: float = 1.0,
        backoff_max: float = 30.0,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        max_attempts: int | None = None,
        guid_factory: Callable[[], str] = lambda: uuid.uuid4().hex,
    ) -> None:
        self._http = http
        self._clock = clock
        self._connector = connector
        self._backoff_initial = backoff_initial
        self._backoff_max = backoff_max
        self._sleep = sleep
        self._max_attempts = max_attempts
        self._guid = guid_factory
        self._decode_errors = 0

    @property
    def decode_errors(self) -> int:
        return self._decode_errors

    async def authorize(self) -> str:
        try:
            payload = await self._http.get_json(FEED_AUTHORIZE_PATH)
        except UpstoxAuthError as exc:
            raise UpstoxAuthError(
                f"{exc}. The live feed may need the daily login token (Settings → Log in with Upstox).",
                exc.status,
            ) from None
        data = payload.get("data")
        url = None
        if isinstance(data, dict):
            url = data.get("authorized_redirect_uri") or data.get("authorizedRedirectUri")
        if not isinstance(url, str) or not url.startswith("wss://"):
            raise AdapterError("feed authorize: response has no wss:// URL")
        return url

    async def events(self, keys: Sequence[str]) -> AsyncIterator[FeedEvent]:
        chunks = chunk_keys(keys)
        if not chunks:
            return
        if len(chunks) == 1:
            async for event in self._connection_loop(chunks[0], 0):
                yield event
            return
        queue: asyncio.Queue[FeedEvent | _Done] = asyncio.Queue()

        async def pump(chunk: list[str], index: int) -> None:
            error: BaseException | None = None
            try:
                async for event in self._connection_loop(chunk, index):
                    await queue.put(event)
            except Exception as exc:  # forwarded to the consumer below
                error = exc
            finally:
                queue.put_nowait(_Done(error))

        tasks = [asyncio.create_task(pump(chunk, i)) for i, chunk in enumerate(chunks)]
        remaining = len(tasks)
        try:
            while remaining:
                item = await queue.get()
                if isinstance(item, _Done):
                    remaining -= 1
                    if item.error is not None:
                        raise item.error
                    continue
                yield item
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)

    async def _connection_loop(self, keys: list[str], index: int) -> AsyncIterator[FeedEvent]:
        label = f"connection {index + 1}"
        attempt = 0
        while True:
            detail = "connect failed"
            socket: WebSocketLike | None = None
            try:
                url = await self.authorize()
                socket = await self._connector(url)
            except UpstoxAuthError:
                raise
            except Exception as exc:  # network / handshake problems → retry
                detail = f"{label}: connect failed ({type(exc).__name__})"
            if socket is not None:
                yield ConnectionEvent(self._clock.now(), "connected", f"{label}: {len(keys)} instruments")
                try:
                    await socket.send(subscribe_frame(keys, guid=self._guid()))
                    while True:
                        message = await socket.recv()
                        attempt = 0  # consecutive-failure counter resets only once data flows
                        if isinstance(message, str):
                            continue
                        try:
                            decoded = decode_message(message, self._clock.now())
                        except FeedDecodeError:
                            self._decode_errors += 1
                            continue
                        for event in decoded:
                            yield event
                except Exception as exc:  # socket closed / errored → reconnect
                    detail = f"{label}: {type(exc).__name__}"
                finally:
                    await _close_quietly(socket)
                yield ConnectionEvent(self._clock.now(), "disconnected", detail)
            attempt += 1
            if self._max_attempts is not None and attempt > self._max_attempts:
                raise AdapterError(f"feed {label}: giving up after {self._max_attempts} reconnect attempts")
            delay = min(self._backoff_max, self._backoff_initial * 2 ** (attempt - 1))
            log.warning("market feed %s lost (%s); reconnecting in %.0fs", label, detail, delay)
            yield ConnectionEvent(self._clock.now(), "reconnecting", f"{label}: retry in {delay:.0f}s")
            await self._sleep(delay)


async def _close_quietly(socket: WebSocketLike) -> None:
    try:
        await socket.close()
    except Exception:  # noqa: BLE001 - closing a dead socket must never raise
        log.debug("ignored error while closing feed socket")
```

Note on `test_backoff_grows_and_max_attempts_stops`:
- Each `FakeSocket([])` connects and then closes before sending any message, so `attempt` is never reset.
- The sequence is: sleep 1.0, sleep 2.0, then on the third failure `attempt == 3 > max_attempts` raises `AdapterError("…giving up…")`.
- `attempt` resets only after a message arrives. A server that accepts connections but never sends data therefore still counts as failing.

- [ ] **Step 5: Run tests and checks**

```bash
uv run pytest tests/unit/upstox/test_feed.py -v
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
Expected: all pass; clean. In `test_reconnects_with_fresh_authorize_url`, `sleeps.values == [1.0]`. The first socket delivered messages, so the counter was reset and the first retry uses the initial backoff.

- [ ] **Step 6: Commit**

```bash
git add backend/src/omf/adapters/upstox/feed.py backend/tests/unit/upstox/test_feed.py docs/setup/upstox-verification.md
git commit -m "feat(upstox): market-data feed connection with fresh authorize per reconnect"
```

---
### Task 8: `UpstoxAdapter`, the adapter factory and the access check script

**Files:**
- Create: `backend/src/omf/adapters/upstox/adapter.py`, `backend/src/omf/adapters/factory.py`
- Create: `scripts/check_upstox_access.py`
- Test: `backend/tests/unit/upstox/test_adapter.py`, `backend/tests/unit/test_factory.py`

**Interfaces:**
- Consumes: Tasks 1–7; `MarketDataAdapter`, `AuthStatus`, `FeedEvent`, `AdapterError`; `FakeAdapter`; `LoadedConfig`, `EnvSettings`; `Clock`.
- Produces:
  - `UpstoxAdapter(http, tokens, feed, clock, *, cache_dir)`:
    - `name == "upstox"`, plus a `tokens` property
    - `from_config(cfg, env, clock)` classmethod
    - all `MarketDataAdapter` methods, plus `aclose()`
  - `build_adapter(cfg, env, clock, *, fake_realtime=False) -> MarketDataAdapter` in `omf.adapters.factory`.
  - Paths:
    - Token file: `cfg.resolve_path(cfg.app.paths.data_dir) / "tokens.json"`
    - Instrument cache: `<data_dir>/cache/instruments/NSE-YYYYMMDD.json.gz`, one per IST date, pruned after 7 days

Behaviour:
- `get_instruments` downloads the instrument file at most once per day, caches it atomically, and raises `AdapterError` if it parses to nothing.
- `get_daily_history(key, start, end)` makes one request and returns only candles with `start <= date <= end`. If `start > end`, it returns `[]` without any request.
- `get_intraday_history(key)` parses today's 1-minute candles.
- `stream(keys)` delegates to `UpstoxFeed.events`.
- `ensure_auth()` returns `TokenResolver.status()`.

- [ ] **Step 1: Write the failing tests**

`backend/tests/unit/upstox/test_adapter.py`:

```python
import gzip
import json
from datetime import date, time, timedelta
from pathlib import Path

import httpx
import pytest
import respx
from pydantic import SecretStr

from omf.adapters.base import AdapterError, MarketDataAdapter
from omf.adapters.upstox.adapter import UpstoxAdapter
from omf.adapters.upstox.auth import TokenResolver
from omf.adapters.upstox.client import API_BASE, UpstoxHttp
from omf.adapters.upstox.feed import UpstoxFeed
from omf.adapters.upstox.instruments import NSE_INSTRUMENTS_URL
from omf.adapters.upstox.token_store import TokenStore
from omf.config.loader import EnvSettings
from omf.market_calendar.clock import ManualClock
from omf.timeutil import at

D = date(2026, 1, 5)
NOW = at(D, time(8, 30))
EQ = {
    "segment": "NSE_EQ", "name": "TEST ONE LTD", "instrument_type": "EQ", "instrument_key": "NSE_EQ|TEST0001",
    "lot_size": 1, "tick_size": 0.05, "trading_symbol": "TESTONE",
}


class NoWait:
    async def acquire(self) -> None:
        return None


def _adapter(tmp_path: Path) -> UpstoxAdapter:
    clock = ManualClock(NOW)
    env = EnvSettings(_env_file=None, upstox_analytics_token=SecretStr("a-token"))  # type: ignore[call-arg]
    tokens = TokenResolver(TokenStore(tmp_path / "tokens.json"), env, clock)
    http = UpstoxHttp(tokens, NoWait())  # type: ignore[arg-type]
    return UpstoxAdapter(http, tokens, UpstoxFeed(http, clock), clock, cache_dir=tmp_path / "cache")


async def test_is_a_market_data_adapter(tmp_path: Path) -> None:
    adapter = _adapter(tmp_path)
    assert isinstance(adapter, MarketDataAdapter)
    status = await adapter.ensure_auth()
    assert status.ok and status.method == "analytics_token"


@respx.mock
async def test_instruments_downloaded_once_per_day_and_cached(tmp_path: Path) -> None:
    route = respx.get(NSE_INSTRUMENTS_URL).mock(
        return_value=httpx.Response(200, content=gzip.compress(json.dumps([EQ]).encode()))
    )
    adapter = _adapter(tmp_path)
    first = await adapter.get_instruments()
    second = await adapter.get_instruments()
    assert [i.instrument_key for i in first] == ["NSE_EQ|TEST0001"] == [i.instrument_key for i in second]
    assert route.call_count == 1
    assert (tmp_path / "cache" / "NSE-20260105.json.gz").exists()


@respx.mock
async def test_old_instrument_caches_are_pruned(tmp_path: Path) -> None:
    respx.get(NSE_INSTRUMENTS_URL).mock(return_value=httpx.Response(200, content=gzip.compress(json.dumps([EQ]).encode())))
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "NSE-20251201.json.gz").write_bytes(b"old")
    (cache / "NSE-20260103.json.gz").write_bytes(b"recent")
    await _adapter(tmp_path).get_instruments()
    assert sorted(p.name for p in cache.iterdir()) == ["NSE-20260103.json.gz", "NSE-20260105.json.gz"]


@respx.mock
async def test_empty_instrument_file_is_an_error(tmp_path: Path) -> None:
    respx.get(NSE_INSTRUMENTS_URL).mock(return_value=httpx.Response(200, content=gzip.compress(b"[]")))
    with pytest.raises(AdapterError, match="no NSE equities or stock futures"):
        await _adapter(tmp_path).get_instruments()


@respx.mock
async def test_daily_history_filters_to_range(tmp_path: Path) -> None:
    path = "/v3/historical-candle/NSE_EQ%7CTEST0001/days/1/2026-01-02/2025-12-31"
    respx.get(f"{API_BASE}{path}").mock(
        return_value=httpx.Response(
            200,
            json={
                "data": {
                    "candles": [
                        ["2026-01-02T00:00:00+05:30", 10, 11, 9, 10.5, 100, 0],
                        ["2025-12-30T00:00:00+05:30", 10, 11, 9, 10.5, 100, 0],
                        ["2025-12-31T00:00:00+05:30", 10, 12, 9, 11.0, 100, 0],
                    ]
                }
            },
        )
    )
    candles = await _adapter(tmp_path).get_daily_history("NSE_EQ|TEST0001", date(2025, 12, 31), date(2026, 1, 2))
    assert [c.ts.date() for c in candles] == [date(2025, 12, 31), date(2026, 1, 2)]


async def test_daily_history_empty_range_makes_no_request(tmp_path: Path) -> None:
    assert await _adapter(tmp_path).get_daily_history("NSE_EQ|TEST0001", D, D - timedelta(days=1)) == []


@respx.mock
async def test_intraday_history(tmp_path: Path) -> None:
    path = "/v3/historical-candle/intraday/NSE_EQ%7CTEST0001/minutes/1"
    respx.get(f"{API_BASE}{path}").mock(
        return_value=httpx.Response(200, json={"data": {"candles": [["2026-01-05T09:15:00+05:30", 1, 2, 0.5, 1.5, 10, 0]]}})
    )
    (candle,) = await _adapter(tmp_path).get_intraday_history("NSE_EQ|TEST0001")
    assert candle.ts == at(D, time(9, 15)) and candle.interval == "1m"
```

`backend/tests/unit/test_factory.py`:

```python
import shutil
from datetime import date, time
from pathlib import Path

from omf.adapters.factory import build_adapter
from omf.adapters.fake import FakeAdapter
from omf.adapters.upstox.adapter import UpstoxAdapter
from omf.config.loader import EnvSettings, load_config, repo_root
from omf.market_calendar.clock import ManualClock
from omf.timeutil import at


def _config_dir(tmp_path: Path) -> Path:
    shutil.copytree(repo_root() / "config", tmp_path / "config")
    return tmp_path / "config"


def test_fake_and_upstox(tmp_path: Path) -> None:
    clock = ManualClock(at(date(2026, 1, 5), time(8, 0)))
    fake_env = EnvSettings(_env_file=None, omf_broker="fake")  # type: ignore[call-arg]
    cfg = load_config(_config_dir(tmp_path), env=fake_env)
    assert isinstance(build_adapter(cfg, fake_env, clock), FakeAdapter)
    upstox_env = EnvSettings(_env_file=None, omf_broker="upstox")  # type: ignore[call-arg]
    cfg = load_config(tmp_path / "config", env=upstox_env)
    adapter = build_adapter(cfg, upstox_env, clock)
    assert isinstance(adapter, UpstoxAdapter)
    assert adapter.tokens.store.path == (tmp_path / "var" / "tokens.json").resolve()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/unit/upstox/test_adapter.py tests/unit/test_factory.py -v`
Expected: collection errors: `No module named 'omf.adapters.upstox.adapter'` / `'omf.adapters.factory'`.

- [ ] **Step 3: Implement**

`backend/src/omf/adapters/upstox/adapter.py`:

```python
"""UpstoxAdapter: the MarketDataAdapter implementation for Upstox (contracts §6.1)."""

from __future__ import annotations

import logging
import os
import tempfile
from collections.abc import AsyncIterator, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path

from omf.adapters.base import AdapterError, AuthStatus, FeedEvent
from omf.adapters.upstox.auth import TokenResolver
from omf.adapters.upstox.client import UpstoxHttp
from omf.adapters.upstox.feed import UpstoxFeed
from omf.adapters.upstox.history import daily_candles_path, intraday_candles_path, parse_candles
from omf.adapters.upstox.instruments import NSE_INSTRUMENTS_URL, decode_instrument_file, parse_instruments
from omf.adapters.upstox.ratelimit import limiter_for
from omf.adapters.upstox.token_store import TokenStore
from omf.config.loader import EnvSettings, LoadedConfig
from omf.market_calendar.clock import Clock
from omf.models import Candle, Instrument

log = logging.getLogger(__name__)

INSTRUMENT_CACHE_DAYS = 7


class UpstoxAdapter:
    name = "upstox"

    def __init__(
        self, http: UpstoxHttp, tokens: TokenResolver, feed: UpstoxFeed, clock: Clock, *, cache_dir: Path
    ) -> None:
        self._http = http
        self._tokens = tokens
        self._feed = feed
        self._clock = clock
        self._cache_dir = cache_dir

    @classmethod
    def from_config(cls, cfg: LoadedConfig, env: EnvSettings, clock: Clock) -> UpstoxAdapter:
        data_dir = cfg.resolve_path(cfg.app.paths.data_dir)
        tokens = TokenResolver(TokenStore(data_dir / "tokens.json"), env, clock)
        http = UpstoxHttp(tokens, limiter_for(cfg.app.history))
        return cls(http, tokens, UpstoxFeed(http, clock), clock, cache_dir=data_dir / "cache" / "instruments")

    @property
    def tokens(self) -> TokenResolver:
        return self._tokens

    async def ensure_auth(self) -> AuthStatus:
        return self._tokens.status()

    async def get_instruments(self) -> list[Instrument]:
        today = self._clock.now().date()
        cache = self._cache_dir / f"NSE-{today:%Y%m%d}.json.gz"
        if cache.exists():
            raw = cache.read_bytes()
        else:
            raw = await self._http.get_bytes(NSE_INSTRUMENTS_URL)
            _atomic_write(cache, raw)
            self._prune_cache(today)
        parsed = parse_instruments(decode_instrument_file(raw))
        if not parsed.instruments:
            raise AdapterError("instrument file contained no NSE equities or stock futures")
        return parsed.instruments

    async def get_daily_history(self, instrument_key: str, start: date, end: date) -> list[Candle]:
        if start > end:
            return []
        payload = await self._http.get_json(daily_candles_path(instrument_key, start, end))
        return [c for c in parse_candles(payload, instrument_key, "1d") if start <= c.ts.date() <= end]

    async def get_intraday_history(self, instrument_key: str) -> list[Candle]:
        payload = await self._http.get_json(intraday_candles_path(instrument_key))
        return parse_candles(payload, instrument_key, "1m")

    async def stream(self, instrument_keys: Sequence[str]) -> AsyncIterator[FeedEvent]:
        async for event in self._feed.events(instrument_keys):
            yield event

    async def aclose(self) -> None:
        await self._http.aclose()

    def _prune_cache(self, today: date) -> None:
        cutoff = today - timedelta(days=INSTRUMENT_CACHE_DAYS)
        for path in self._cache_dir.glob("NSE-*.json.gz"):
            try:
                stamp = datetime.strptime(path.name[4:12], "%Y%m%d").date()  # noqa: DTZ007 - date only
            except ValueError:
                continue
            if stamp < cutoff:
                path.unlink(missing_ok=True)


def _atomic_write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise
```

`backend/src/omf/adapters/factory.py`:

```python
"""Pick the market-data adapter named in app.yaml (or OMF_BROKER)."""

from __future__ import annotations

from omf.adapters.base import MarketDataAdapter
from omf.adapters.fake import FakeAdapter
from omf.adapters.upstox.adapter import UpstoxAdapter
from omf.config.loader import EnvSettings, LoadedConfig
from omf.market_calendar.clock import Clock


def build_adapter(
    cfg: LoadedConfig, env: EnvSettings, clock: Clock, *, fake_realtime: bool = False
) -> MarketDataAdapter:
    if cfg.app.broker.name == "fake":
        return FakeAdapter(
            clock, session_open=cfg.app.session.open, session_close=cfg.app.session.close, realtime=fake_realtime
        )
    return UpstoxAdapter.from_config(cfg, env, clock)
```

- [ ] **Step 4: Write the manual access-check script**

`scripts/check_upstox_access.py`:

```python
"""Manual check: which Upstox APIs accept your configured token. Never prints token values.

Usage (from backend/):  uv run python ../scripts/check_upstox_access.py
Run once during market hours to also confirm the live feed sends data.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta

from omf.adapters.base import AdapterError
from omf.adapters.upstox.adapter import UpstoxAdapter
from omf.config.loader import load_config, load_env
from omf.market_calendar.clock import WallClock
from omf.models import Tick


async def main() -> None:
    env = load_env()
    cfg = load_config(env=env)
    clock = WallClock()
    adapter = UpstoxAdapter.from_config(cfg, env, clock)
    status = await adapter.ensure_auth()
    print(f"auth: ok={status.ok} method={status.method} ({status.message})")
    try:
        instruments = await adapter.get_instruments()
        future = next(i for i in instruments if i.segment == "NSE_FO")
        equity_key = future.underlying_key or ""
        print(f"PASS instruments: {len(instruments)} rows")
        today = clock.now().date()
        for label, call in (
            ("daily history (equity)", adapter.get_daily_history(equity_key, today - timedelta(days=10), today)),
            ("daily history (future, OI)", adapter.get_daily_history(future.instrument_key, today - timedelta(days=10), today)),
            ("intraday 1m (equity)", adapter.get_intraday_history(equity_key)),
        ):
            try:
                candles = await call
                print(f"PASS {label}: {len(candles)} candles")
            except AdapterError as exc:
                print(f"FAIL {label}: {exc}")
        try:
            async with asyncio.timeout(15):
                async for event in adapter.stream([equity_key, future.instrument_key]):
                    print(f"     feed event: {type(event).__name__}")
                    if isinstance(event, Tick):
                        print("PASS live feed: received a tick")
                        break
        except TimeoutError:
            print("INFO live feed: connected but no tick within 15 s (market closed?)")
        except AdapterError as exc:
            print(f"FAIL live feed: {exc}")
    finally:
        await adapter.aclose()


if __name__ == "__main__":
    asyncio.run(main())
```

- [ ] **Step 5: Run tests and checks**

```bash
uv run pytest tests/unit/upstox/test_adapter.py tests/unit/test_factory.py -v
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
Expected: all pass; clean. If `load_config` copies hit a `ConfigError` for `lan_access`, the repo's `app.yaml` default is `lan_access: false`, so it should not. If it does, Plan 01 Task 3 changed the defaults; fix the copied file in the test, not the loader.

- [ ] **Step 6: Verify against your own account (manual, not CI)**

This step needs a real Upstox account. Use only your own data.
1. Put your analytics token in `.env` as `UPSTOX_ANALYTICS_TOKEN=…`. **Do not** have a daily access token saved in `var/tokens.json`. Delete the file if one exists.
2. During market hours, run `uv run python ../scripts/check_upstox_access.py`.

Decision rules:
- **The analytics token passes every line:** record "analytics token covers instruments, history, intraday and the V3 market feed". No code change is needed.
- **The live feed fails with HTTP 401/403 while history passes:** this is the open question from contracts §1. The code already handles it: `UpstoxFeed.authorize` raises an `UpstoxAuthError` whose message says the daily login is needed, and `UpstoxHttp` falls back to the access token once one is saved. Record "live feed requires daily login" so Plan 06's setup guide tells users to log in daily.
- **History fails with 401/403:** the analytics-token assumption is wrong for history. Record it and raise it with the plan owner before continuing. Do not work around it silently.

Record the outcome, with date and Upstox doc links, in `docs/setup/upstox-verification.md`.

- [ ] **Step 7: Commit**

```bash
git add backend/src/omf/adapters/upstox/adapter.py backend/src/omf/adapters/factory.py scripts/check_upstox_access.py \
  backend/tests/unit/upstox/test_adapter.py backend/tests/unit/test_factory.py docs/setup/upstox-verification.md
git commit -m "feat(upstox): UpstoxAdapter, adapter factory and manual access check"
```

---
### Task 9: `CandleBuilder` — ticks to finished 1-minute candles

**Files:**
- Create: `backend/src/omf/candles/builder.py` (`backend/src/omf/candles/__init__.py` exists from Plan 02 Task 2)
- Test: `backend/tests/unit/candles/test_builder.py` (`backend/tests/unit/candles/__init__.py` exists from Plan 02)

**Interfaces:**
- Consumes: `SessionWindow`; `Tick`, `Candle`; `ONE_MINUTE`, `ensure_ist`, `floor_minute`; fixtures `SESSION_DATE`, `KEY`, `FUT_KEY`, `ts`, `make_tick`, `make_1m_series`.
- Produces: `CandleBuilder(session: SessionWindow, grace_seconds: float)` with:
  - `on_tick(tick) -> Tick`: returns the tick with its **effective** `received_ts`
  - `advance(now) -> list[Candle]`
  - `seed(candles, until=None) -> None`
  - properties `late_ticks: int`, `ignored_ticks: int`, `watermark: datetime | None`, `seeded_until: datetime | None`

**The rules.** These make live and replay agree. Read them before coding.
1. **Watermark** = the latest time the builder has seen, from either `advance(now)` or a tick's `received_ts`.
2. **Effective receive time** of a tick = `max(tick.received_ts, watermark)`. `on_tick` returns the tick with `received_ts` replaced by this value. **Runners record the returned tick**, so replay sees exactly the times the live builder used.
3. A tick is **ignored** if its `exchange_ts` is outside `[session.open, session.close)`, which covers pre-open and after close.
4. A tick is **late** (dropped and counted) if its bucket `b = floor_minute(exchange_ts)` satisfies either:
   - `effective >= b + 1 min + grace`, or
   - `b < seeded_until` (that minute came from backfill).
5. `advance(now)` emits every open bucket with `b + 1 min + grace <= watermark`, sorted by `(ts, instrument_key)`. Each bucket is emitted exactly once.
6. **Open** = price of the tick with the earliest `exchange_ts`. **Close** = price of the tick with the latest `exchange_ts`; on a tie, the later-processed tick wins. **High/low** come from all accepted ticks. **OI** = the OI of the latest-`exchange_ts` tick that has OI.
7. **Volume** is computed per instrument key:
   - If the bucket saw `volume_today` (vtt): volume = `max_vtt − baseline`, clamped at ≥ 0.
   - With no baseline, the first bucket uses `max_vtt` if the bucket is the session-open minute (it includes the pre-open match), and otherwise the sum of `ltq`.
   - Without vtt, volume = the sum of `ltq`.
   - The baseline becomes `max(max_vtt, baseline)` after each emission, or grows by the sum of `ltq` when there is no vtt. `seed()` sets the baseline to the sum of the seeded volumes per key.
8. A minute with no accepted ticks produces no candle.

**Driver rule for runners (Plan 04):** for each tick in arrival order, call `advance(tick.received_ts)` and then `on_tick(tick)`. Before evaluating minute `t`, call `advance(t + grace)`. Replay uses the identical loop over recorded ticks.

- [ ] **Step 1: Write the failing test**

`backend/tests/unit/candles/test_builder.py`:

```python
import random
from datetime import datetime, timedelta

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from omf.candles.builder import CandleBuilder
from omf.market_calendar.calendar import SessionWindow
from omf.models import Candle, Tick
from tests.fixtures.synthetic import FUT_KEY, KEY, SESSION_DATE, make_1m_series, make_tick, ts

SESSION = SessionWindow(SESSION_DATE, ts("09:15"), ts("15:30"), ts("09:00"))
GRACE = 2.0


def t(hhmm: str, seconds: float = 0.0) -> datetime:
    return ts(hhmm) + timedelta(seconds=seconds)


def tick(
    hhmm: str, sec: float, ltp: float, *, vtt: int | None = None, ltq: int | None = None,
    oi: float | None = None, key: str = KEY, delay_ms: int = 100,
) -> Tick:
    return make_tick(t(hhmm, sec), ltp, key=key, volume_today=vtt, ltq=ltq, oi=oi, delay_ms=delay_ms)


def feed(builder: CandleBuilder, ticks: list[Tick]) -> tuple[list[Candle], list[Tick]]:
    """The runner driver rule: advance to each tick's receive time, then add the tick."""
    candles: list[Candle] = []
    returned: list[Tick] = []
    for item in ticks:
        candles += builder.advance(item.received_ts)
        returned.append(builder.on_tick(item))
    return candles, returned


def test_ohlc_and_session_open_bucket_volume() -> None:
    b = CandleBuilder(SESSION, GRACE)
    feed(b, [tick("09:15", 5, 100, vtt=100), tick("09:15", 20, 102, vtt=200),
             tick("09:15", 35, 99, vtt=300), tick("09:15", 50, 101, vtt=400)])
    assert b.advance(t("09:16", 1.9)) == []  # finished only at end + grace
    (c,) = b.advance(t("09:16", 2.0))
    assert (c.instrument_key, c.interval, c.ts) == (KEY, "1m", ts("09:15"))
    assert (c.open, c.high, c.low, c.close, c.volume, c.oi) == (100, 102, 99, 101, 400, None)


def test_volume_is_vtt_delta() -> None:
    b = CandleBuilder(SESSION, GRACE)
    candles, _ = feed(b, [tick("09:15", 5, 100, vtt=400), tick("09:16", 10, 101, vtt=450), tick("09:16", 40, 102, vtt=520)])
    candles += b.advance(t("09:17", 2))
    assert [c.volume for c in candles] == [400, 120]


def test_ltq_fallback_when_no_vtt() -> None:
    b = CandleBuilder(SESSION, GRACE)
    feed(b, [tick("09:15", 5, 100, ltq=10), tick("09:15", 6, 100, ltq=15)])
    (c,) = b.advance(t("09:16", 2))
    assert c.volume == 25


def test_first_bucket_mid_session_without_seed_uses_ltq() -> None:
    b = CandleBuilder(SESSION, GRACE)
    candles, _ = feed(b, [tick("10:00", 5, 100, vtt=50_000, ltq=7), tick("10:01", 5, 100, vtt=50_100, ltq=3)])
    candles += b.advance(t("10:02", 2))
    assert [c.volume for c in candles] == [7, 100]


def test_open_close_oi_by_exchange_time_with_out_of_order_arrival() -> None:
    b = CandleBuilder(SESSION, GRACE)
    late_arrival = make_tick(t("09:15", 20), 98.0, key=FUT_KEY, oi=5.0, delay_ms=31_000)  # received 09:15:51
    feed(b, [tick("09:15", 50, 103.0, oi=10.0, key=FUT_KEY), late_arrival])
    (c,) = b.advance(t("09:16", 2))
    assert (c.open, c.close, c.high, c.low, c.oi) == (98.0, 103.0, 103.0, 98.0, 10.0)


def test_pre_open_and_after_close_ignored() -> None:
    b = CandleBuilder(SESSION, GRACE)
    feed(b, [tick("09:10", 0, 100), tick("15:30", 0, 100), tick("15:29", 59, 100, vtt=5)])
    assert b.ignored_ticks == 2
    (c,) = b.advance(t("16:00"))
    assert c.ts == ts("15:29")


def test_grace_boundary() -> None:
    b = CandleBuilder(SESSION, GRACE)
    inside = make_tick(t("09:15", 59.5), 101.0, delay_ms=2499)   # received 09:16:01.999
    at_edge = make_tick(t("09:15", 59.6), 150.0, delay_ms=2400)  # received 09:16:02.000 -> late
    candles, _ = feed(b, [tick("09:15", 1, 100.0), inside, at_edge])  # advance(09:16:02) emits 09:15 first
    candles += b.advance(t("09:16", 3))
    assert b.late_ticks == 1
    (c,) = candles
    assert (c.close, c.high) == (101.0, 101.0)


def test_returned_ticks_replay_identically() -> None:
    live = CandleBuilder(SESSION, GRACE)
    recorded: list[Tick] = []
    live_candles: list[Candle] = []
    recorded.append(live.on_tick(tick("09:15", 30, 100.0, vtt=10)))
    live_candles += live.advance(t("09:16", 2.5))  # timer fires; 09:15 bucket is emitted
    # Received at 09:16:01 (inside grace) but only processed after the timer, e.g. queue delay.
    stale = make_tick(t("09:15", 59.9), 105.0, volume_today=20, delay_ms=1100)
    returned = live.on_tick(stale)
    assert returned.received_ts == t("09:16", 2.5)
    assert live.late_ticks == 1
    recorded.append(returned)
    recorded.append(live.on_tick(tick("09:16", 10, 101.0, vtt=30)))
    live_candles += live.advance(t("09:17", 2))

    replay = CandleBuilder(SESSION, GRACE)
    replay_candles, _ = feed(replay, recorded)
    replay_candles += replay.advance(t("09:17", 2))
    assert replay_candles == live_candles
    assert replay.late_ticks == 1
    assert live_candles[0].high == 100.0  # the stale tick is excluded in both
    assert live_candles[1].volume == 20  # vtt 30 - baseline 10 (cumulative volume is never lost)


def test_advance_emits_once_sorted_by_ts_then_key() -> None:
    b = CandleBuilder(SESSION, GRACE)
    feed(b, [tick("09:16", 1, 50, key=FUT_KEY, oi=1.0), tick("09:15", 1, 100), tick("09:15", 2, 51, key=FUT_KEY)])
    out = b.advance(t("09:17", 2))
    assert [(c.ts, c.instrument_key) for c in out] == [
        (ts("09:15"), KEY), (ts("09:15"), FUT_KEY), (ts("09:16"), FUT_KEY)  # "NSE_EQ|…" < "NSE_FO|…"
    ]
    assert b.advance(t("09:30")) == []


def test_seed_sets_baseline_and_marks_seeded_minutes_late() -> None:
    b = CandleBuilder(SESSION, GRACE)
    b.seed(make_1m_series([(100, 101, 99, 100.5)] * 3, start="09:15", volume=1000), until=ts("09:18"))
    assert b.seeded_until == ts("09:18")
    feed(b, [tick("09:17", 30, 100.0, vtt=3050), tick("09:18", 5, 101.0, vtt=3100)])
    assert b.late_ticks == 1
    (c,) = b.advance(t("09:19", 2))
    assert (c.ts, c.volume) == (ts("09:18"), 100)


def test_seed_after_tick_raises() -> None:
    b = CandleBuilder(SESSION, GRACE)
    b.on_tick(tick("09:15", 1, 100))
    with pytest.raises(RuntimeError, match="before any tick"):
        b.seed([])


def test_naive_times_rejected() -> None:
    b = CandleBuilder(SESSION, GRACE)
    with pytest.raises(ValueError, match="naive"):
        b.advance(datetime(2026, 1, 5, 9, 16))  # noqa: DTZ001


@settings(max_examples=60, deadline=None)
@given(
    minutes=st.lists(
        st.lists(st.tuples(st.integers(1, 58), st.integers(0, 200)), min_size=1, max_size=6, unique_by=lambda x: x[0]),
        min_size=1,
        max_size=5,
    ),
    seed=st.integers(0, 10_000),
)
def test_shuffle_within_minute_gives_identical_candles(minutes: list[list[tuple[int, int]]], seed: int) -> None:
    start = ts("09:20")
    groups: list[list[Tick]] = []
    vtt = 0
    for m, entries in enumerate(minutes):
        group: list[Tick] = []
        for sec, step in sorted(entries):
            vtt += 10
            group.append(make_tick(start + timedelta(minutes=m, seconds=sec), 100 + step / 10, volume_today=vtt, ltq=10, delay_ms=200))
        groups.append(group)
    rng = random.Random(seed)
    shuffled = [rng.sample(group, len(group)) for group in groups]

    def build(order: list[list[Tick]]) -> list[Candle]:
        b = CandleBuilder(SESSION, GRACE)
        out, _ = feed(b, [item for group in order for item in group])
        return out + b.advance(start + timedelta(minutes=len(order) + 1))

    assert build(shuffled) == build(groups)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/candles/test_builder.py -v`
Expected: collection error `No module named 'omf.candles.builder'`.

- [ ] **Step 3: Implement**

`backend/src/omf/candles/builder.py`:

```python
"""Ticks → finished 1-minute candles (contracts §4 and §6.2).

Lateness is decided from each tick's *effective* receive time = max(received_ts, watermark), where
the watermark is the latest time seen via ticks or advance(). on_tick() returns the tick carrying
that effective time; runners record the returned tick, so replaying a recording makes exactly the
same accept/late decisions as the live run, whatever moments the live timer happened to fire.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from omf.market_calendar.calendar import SessionWindow
from omf.models import Candle, Tick
from omf.timeutil import ONE_MINUTE, ensure_ist, floor_minute


@dataclass(slots=True)
class _Bucket:
    open: float
    high: float
    low: float
    close: float
    first_ts: datetime
    last_ts: datetime
    max_vtt: int | None
    ltq_sum: int
    oi: float | None
    oi_ts: datetime | None

    @classmethod
    def first(cls, tick: Tick, exchange_ts: datetime) -> _Bucket:
        return cls(
            open=tick.ltp,
            high=tick.ltp,
            low=tick.ltp,
            close=tick.ltp,
            first_ts=exchange_ts,
            last_ts=exchange_ts,
            max_vtt=tick.volume_today,
            ltq_sum=tick.ltq or 0,
            oi=tick.oi,
            oi_ts=exchange_ts if tick.oi is not None else None,
        )

    def add(self, tick: Tick, exchange_ts: datetime) -> None:
        if exchange_ts < self.first_ts:
            self.open, self.first_ts = tick.ltp, exchange_ts
        if exchange_ts >= self.last_ts:
            self.close, self.last_ts = tick.ltp, exchange_ts
        self.high = max(self.high, tick.ltp)
        self.low = min(self.low, tick.ltp)
        if tick.volume_today is not None:
            self.max_vtt = tick.volume_today if self.max_vtt is None else max(self.max_vtt, tick.volume_today)
        self.ltq_sum += tick.ltq or 0
        if tick.oi is not None and (self.oi_ts is None or exchange_ts >= self.oi_ts):
            self.oi, self.oi_ts = tick.oi, exchange_ts


class CandleBuilder:
    def __init__(self, session: SessionWindow, grace_seconds: float) -> None:
        if grace_seconds < 0:
            raise ValueError("grace_seconds must be >= 0")
        self._session = session
        self._grace = timedelta(seconds=grace_seconds)
        self._open: dict[str, dict[datetime, _Bucket]] = {}
        self._baseline: dict[str, int] = {}
        self._watermark: datetime | None = None
        self._seeded_until: datetime | None = None
        self._late = 0
        self._ignored = 0

    @property
    def late_ticks(self) -> int:
        return self._late

    @property
    def ignored_ticks(self) -> int:
        return self._ignored

    @property
    def watermark(self) -> datetime | None:
        return self._watermark

    @property
    def seeded_until(self) -> datetime | None:
        return self._seeded_until

    def seed(self, candles: Iterable[Candle], until: datetime | None = None) -> None:
        if self._watermark is not None or self._open:
            raise RuntimeError("seed() must be called before any tick or advance()")
        latest_end: datetime | None = None
        for candle in candles:
            if candle.interval != "1m":
                raise ValueError(f"seed() takes 1m candles, got {candle.interval}")
            self._baseline[candle.instrument_key] = self._baseline.get(candle.instrument_key, 0) + candle.volume
            end = ensure_ist(candle.ts) + ONE_MINUTE
            latest_end = end if latest_end is None or end > latest_end else latest_end
        boundary = until if until is not None else latest_end
        self._seeded_until = ensure_ist(boundary) if boundary is not None else None

    def on_tick(self, tick: Tick) -> Tick:
        received = ensure_ist(tick.received_ts)
        if self._watermark is not None and received < self._watermark:
            effective = self._watermark
        else:
            effective = received
            self._watermark = received
        if effective != tick.received_ts:
            tick = replace(tick, received_ts=effective)
        exchange_ts = ensure_ist(tick.exchange_ts)
        if not self._session.contains(exchange_ts):
            self._ignored += 1
            return tick
        bucket = floor_minute(exchange_ts)
        seeded = self._seeded_until is not None and bucket < self._seeded_until
        if seeded or effective >= bucket + ONE_MINUTE + self._grace:
            self._late += 1
            return tick
        buckets = self._open.setdefault(tick.instrument_key, {})
        existing = buckets.get(bucket)
        if existing is None:
            buckets[bucket] = _Bucket.first(tick, exchange_ts)
        else:
            existing.add(tick, exchange_ts)
        return tick

    def advance(self, now: datetime) -> list[Candle]:
        now = ensure_ist(now)
        if self._watermark is None or now > self._watermark:
            self._watermark = now
        cutoff = self._watermark
        out: list[Candle] = []
        for key, buckets in self._open.items():
            for start in sorted(b for b in buckets if b + ONE_MINUTE + self._grace <= cutoff):
                out.append(self._emit(key, start, buckets.pop(start)))
        out.sort(key=lambda c: (c.ts, c.instrument_key))
        return out

    def _emit(self, key: str, start: datetime, bucket: _Bucket) -> Candle:
        baseline = self._baseline.get(key)
        if bucket.max_vtt is not None:
            if baseline is not None:
                volume = bucket.max_vtt - baseline
            elif start == self._session.open:
                volume = bucket.max_vtt
            else:
                volume = bucket.ltq_sum
            self._baseline[key] = max(bucket.max_vtt, baseline or 0)
        else:
            volume = bucket.ltq_sum
            if baseline is not None:
                self._baseline[key] = baseline + bucket.ltq_sum
        return Candle(
            instrument_key=key,
            interval="1m",
            ts=start,
            open=bucket.open,
            high=bucket.high,
            low=bucket.low,
            close=bucket.close,
            volume=max(0, volume),
            oi=bucket.oi,
        )
```

- [ ] **Step 4: Run tests and checks**

```bash
uv run pytest tests/unit/candles/test_builder.py -v
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
Expected: all pass, including the hypothesis property; clean.

- [ ] **Step 5: Commit**

```bash
git add backend/src/omf/candles/builder.py backend/tests/unit/candles/test_builder.py
git commit -m "feat(candles): tick-to-1m CandleBuilder with replay-stable lateness rule"
```

---
### Task 10: Intraday backfill for mid-session starts

**Files:**
- Create: `backend/src/omf/candles/backfill.py`
- Test: `backend/tests/unit/candles/test_backfill.py`

**Interfaces:**
- Consumes: `MarketDataAdapter`, `AdapterError`; `SessionWindow`; `Candle`; `ONE_MINUTE`, `floor_minute`, `ensure_ist`; `FakeAdapter`, `ManualClock`.
- Produces:
  - `Backfill(until, candles: dict[str, list[Candle]], failed: dict[str, str], incomplete: list[str])` with `all_candles() -> list[Candle]`
  - `async backfill_intraday(adapter, instrument_keys, now, session, *, concurrency=5) -> Backfill`
- How Plan 04's `LiveSession` uses it: `builder.seed(backfill.all_candles(), until=backfill.until)`, `writer.write_candles(backfill.all_candles())`, and `writer.update_meta(backfilled_until=backfill.until)`.

Rules:
- `until = min(floor_minute(now), session.close)`.
- Only candles with `session.open <= ts` and `ts + 1 min <= until` are kept.
- The minute in progress at `now` is left to the stream. Its earlier trades are still counted in volume through the vtt baseline; its OHLC starts from the first streamed tick (documented limitation).
- A key whose fetch fails is listed in `failed`, which is not fatal.
- A key whose last candle ends before `until` is listed in `incomplete`. This means the broker lagged or the instrument is illiquid; the runtime only shows a warning.

- [ ] **Step 1: Write the failing test**

`backend/tests/unit/candles/test_backfill.py`:

```python
from datetime import time

from omf.adapters.base import AdapterError
from omf.adapters.fake import FakeAdapter
from omf.candles.backfill import backfill_intraday
from omf.market_calendar.calendar import SessionWindow
from omf.market_calendar.clock import ManualClock
from omf.models import Candle
from omf.timeutil import ONE_MINUTE, at
from tests.fixtures.synthetic import SESSION_DATE, make_1m_series, ts

SESSION = SessionWindow(SESSION_DATE, ts("09:15"), ts("15:30"), ts("09:00"))


async def test_backfill_from_fake_adapter_mid_session() -> None:
    clock = ManualClock(at(SESSION_DATE, time(10, 30, 20)))
    adapter = FakeAdapter(clock)
    key = f"NSE_EQ|{adapter.stocks[0].symbol}"
    result = await backfill_intraday(adapter, [key, key, "NSE_EQ|NOPE"], clock.now(), SESSION)
    assert result.until == ts("10:30")
    candles = result.candles[key]
    assert len(candles) == 75  # 09:15 .. 10:29
    assert candles[0].ts == ts("09:15") and candles[-1].ts == ts("10:29")
    assert all(c.ts + ONE_MINUTE <= result.until for c in candles)
    assert list(result.failed) == ["NSE_EQ|NOPE"]
    assert result.incomplete == []
    assert result.all_candles() == sorted(candles, key=lambda c: (c.ts, c.instrument_key))


class LaggingAdapter:
    async def get_intraday_history(self, instrument_key: str) -> list[Candle]:
        if instrument_key == "NSE_EQ|BAD":
            raise AdapterError("HTTP 500")
        # Broker has not published 10:29 yet, and also returns the in-progress 10:30 candle.
        return make_1m_series([(1.0, 1.0, 1.0, 1.0)] * 76, start="09:15", key=instrument_key)[:74] + make_1m_series(
            [(1.0, 1.0, 1.0, 1.0)], start="10:30", key=instrument_key
        )


async def test_lagging_broker_marks_incomplete_and_drops_unfinished_minute() -> None:
    result = await backfill_intraday(
        LaggingAdapter(), ["NSE_EQ|TEST", "NSE_EQ|BAD"], ts("10:30"), SESSION  # type: ignore[arg-type]
    )
    assert result.candles["NSE_EQ|TEST"][-1].ts == ts("10:28")
    assert result.incomplete == ["NSE_EQ|TEST"]
    assert result.failed == {"NSE_EQ|BAD": "HTTP 500"}


async def test_before_open_returns_empty_without_calls() -> None:
    result = await backfill_intraday(LaggingAdapter(), ["NSE_EQ|TEST"], ts("09:10"), SESSION)  # type: ignore[arg-type]
    assert result.until == SESSION.open and result.candles == {} and result.failed == {}
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/candles/test_backfill.py -v`
Expected: collection error `No module named 'omf.candles.backfill'`.

- [ ] **Step 3: Implement**

`backend/src/omf/candles/backfill.py`:

```python
"""Fetch today's finished 1-minute candles when the app starts mid-session."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime

from omf.adapters.base import AdapterError, MarketDataAdapter
from omf.market_calendar.calendar import SessionWindow
from omf.models import Candle
from omf.timeutil import ONE_MINUTE, ensure_ist, floor_minute


@dataclass(frozen=True, slots=True)
class Backfill:
    until: datetime
    candles: dict[str, list[Candle]] = field(default_factory=dict)
    failed: dict[str, str] = field(default_factory=dict)
    incomplete: list[str] = field(default_factory=list)

    def all_candles(self) -> list[Candle]:
        out = [c for candles in self.candles.values() for c in candles]
        out.sort(key=lambda c: (c.ts, c.instrument_key))
        return out


async def backfill_intraday(
    adapter: MarketDataAdapter,
    instrument_keys: Sequence[str],
    now: datetime,
    session: SessionWindow,
    *,
    concurrency: int = 5,
) -> Backfill:
    until = min(floor_minute(ensure_ist(now)), session.close)
    if until <= session.open:
        return Backfill(until=session.open)
    semaphore = asyncio.Semaphore(concurrency)

    async def fetch(key: str) -> tuple[str, list[Candle] | str]:
        async with semaphore:
            try:
                candles = await adapter.get_intraday_history(key)
            except AdapterError as exc:
                return key, str(exc)
        kept = [c for c in candles if session.open <= c.ts and c.ts + ONE_MINUTE <= until]
        kept.sort(key=lambda c: c.ts)
        return key, kept

    results = await asyncio.gather(*(fetch(key) for key in dict.fromkeys(instrument_keys)))
    candles: dict[str, list[Candle]] = {}
    failed: dict[str, str] = {}
    incomplete: list[str] = []
    for key, outcome in results:
        if isinstance(outcome, str):
            failed[key] = outcome
            continue
        candles[key] = outcome
        if not outcome or outcome[-1].ts + ONE_MINUTE < until:
            incomplete.append(key)
    return Backfill(until=until, candles=candles, failed=failed, incomplete=sorted(incomplete))
```

- [ ] **Step 4: Run tests and checks**

```bash
uv run pytest tests/unit/candles/test_backfill.py -v
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
Expected: 3 passed; clean.

- [ ] **Step 5: Commit**

```bash
git add backend/src/omf/candles/backfill.py backend/tests/unit/candles/test_backfill.py
git commit -m "feat(candles): intraday backfill for mid-session starts"
```

---

### Task 11: Daily-history store (DuckDB) and incremental sync

**Files:**
- Create: `backend/src/omf/history/__init__.py`, `backend/src/omf/history/store.py`
- Create: `backend/tests/unit/history/__init__.py` (empty)
- Test: `backend/tests/unit/history/test_store.py`

**Interfaces:**
- Consumes: `Candle`; `at`; `MarketDataAdapter`, `AdapterError`; `FakeAdapter`, `ManualClock`.
- Produces:
  - `HistoryStore(db_path: Path)` with:
    - `upsert_daily(candles) -> int`
    - `get_daily(instrument_key, start, end) -> list[Candle]` (inclusive dates, ascending)
    - `latest_date(instrument_key) -> date | None`
    - `delete(instrument_key) -> None`
    - `close()`, plus context-manager support
  - `SyncReport(requested: int, fetched_candles: int, failed: dict[str, str])`
  - `async sync_daily_history(store, adapter, instrument_keys, start, end, *, concurrency=5, refresh=False) -> SyncReport`

Rules:
- The table is `daily_candles(instrument_key, day, open, high, low, close, volume, oi)` with primary key `(instrument_key, day)`.
- Sync fetches from `max(start, latest_date)` to `end`. It re-fetches the latest stored day in case that row was written mid-session or corrected.
- `refresh=True` deletes the key's rows and fetches the whole range. Use it after a broker re-adjusts history.
- Failures are collected, never raised.

- [ ] **Step 1: Write the failing test**

`backend/tests/unit/history/test_store.py`:

```python
from datetime import date, time
from pathlib import Path

import pytest

from omf.adapters.fake import FakeAdapter
from omf.history.store import HistoryStore, sync_daily_history
from omf.market_calendar.clock import ManualClock
from omf.models import Candle
from omf.timeutil import at

D = date(2026, 1, 5)


def _daily(key: str, day: date, close: float, oi: float | None = None) -> Candle:
    return Candle(key, "1d", at(day, time(0, 0)), close - 1, close + 1, close - 2, close, 1000, oi)


def test_upsert_get_latest_and_replace(tmp_path: Path) -> None:
    with HistoryStore(tmp_path / "db" / "omf.duckdb") as store:
        assert store.latest_date("NSE_EQ|TEST") is None
        assert store.upsert_daily([_daily("NSE_EQ|TEST", date(2026, 1, 1), 100), _daily("NSE_EQ|TEST", date(2026, 1, 2), 101)]) == 2
        store.upsert_daily([_daily("NSE_EQ|TEST", date(2026, 1, 2), 105)])
        got = store.get_daily("NSE_EQ|TEST", date(2026, 1, 1), date(2026, 1, 2))
        assert [c.close for c in got] == [100, 105]
        assert got[0] == _daily("NSE_EQ|TEST", date(2026, 1, 1), 100)
        assert store.latest_date("NSE_EQ|TEST") == date(2026, 1, 2)
        store.upsert_daily([_daily("NSE_FO|TEST-FUT", date(2026, 1, 2), 102, oi=5000.0)])
        assert store.get_daily("NSE_FO|TEST-FUT", D, D) == []
        assert store.get_daily("NSE_FO|TEST-FUT", date(2026, 1, 2), D)[0].oi == 5000.0
        store.delete("NSE_EQ|TEST")
        assert store.latest_date("NSE_EQ|TEST") is None


def test_rejects_non_daily(tmp_path: Path) -> None:
    with HistoryStore(tmp_path / "omf.duckdb") as store, pytest.raises(ValueError, match="1d"):
        store.upsert_daily([Candle("K", "1m", at(D, time(9, 15)), 1, 1, 1, 1, 1, None)])


class CountingAdapter:
    def __init__(self, inner: FakeAdapter) -> None:
        self.inner = inner
        self.calls: list[tuple[str, date, date]] = []

    async def get_daily_history(self, key: str, start: date, end: date) -> list[Candle]:
        self.calls.append((key, start, end))
        return await self.inner.get_daily_history(key, start, end)


async def test_sync_is_incremental_and_collects_failures(tmp_path: Path) -> None:
    fake = FakeAdapter(ManualClock(at(D, time(8, 0))))
    adapter = CountingAdapter(fake)
    key = f"NSE_EQ|{fake.stocks[0].symbol}"
    start, end = date(2025, 11, 1), date(2026, 1, 2)
    with HistoryStore(tmp_path / "omf.duckdb") as store:
        report = await sync_daily_history(store, adapter, [key, "NSE_EQ|NOPE"], start, end)  # type: ignore[arg-type]
        assert report.requested == 2
        assert report.fetched_candles > 40
        assert set(report.failed) == {"NSE_EQ|NOPE"}
        assert store.latest_date(key) == end
        adapter.calls.clear()
        await sync_daily_history(store, adapter, [key], start, end)  # type: ignore[arg-type]
        assert adapter.calls == [(key, end, end)]
        adapter.calls.clear()
        await sync_daily_history(store, adapter, [key], start, end, refresh=True)  # type: ignore[arg-type]
        assert adapter.calls == [(key, start, end)]
```

Note: the `FakeAdapter` raises `AdapterError` for unknown keys (Plan 01 Task 10, `test_unknown_key_raises`). That is how `"NSE_EQ|NOPE"` lands in `failed`.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/history/test_store.py -v`
Expected: collection error `No module named 'omf.history'`.

- [ ] **Step 3: Implement**

`backend/src/omf/history/__init__.py`:

```python
"""Pre-market history: daily candle cache, ADR and DayContext."""
```

`backend/src/omf/history/store.py`:

```python
"""DuckDB cache of daily candles (equities and futures), filled incrementally from the broker."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, time
from pathlib import Path
from types import TracebackType

import duckdb

from omf.adapters.base import AdapterError, MarketDataAdapter
from omf.models import Candle
from omf.timeutil import at

_SCHEMA = """
CREATE TABLE IF NOT EXISTS daily_candles (
    instrument_key VARCHAR NOT NULL,
    day DATE NOT NULL,
    open DOUBLE NOT NULL,
    high DOUBLE NOT NULL,
    low DOUBLE NOT NULL,
    close DOUBLE NOT NULL,
    volume BIGINT NOT NULL,
    oi DOUBLE,
    PRIMARY KEY (instrument_key, day)
)
"""


class HistoryStore:
    def __init__(self, db_path: Path) -> None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._con = duckdb.connect(str(db_path))
        self._con.execute(_SCHEMA)

    def __enter__(self) -> HistoryStore:
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        self.close()

    def close(self) -> None:
        self._con.close()

    def upsert_daily(self, candles: Sequence[Candle]) -> int:
        rows = []
        for c in candles:
            if c.interval != "1d":
                raise ValueError(f"HistoryStore holds 1d candles only, got {c.interval}")
            rows.append((c.instrument_key, c.ts.date(), c.open, c.high, c.low, c.close, c.volume, c.oi))
        if rows:
            self._con.executemany("INSERT OR REPLACE INTO daily_candles VALUES (?, ?, ?, ?, ?, ?, ?, ?)", rows)
        return len(rows)

    def get_daily(self, instrument_key: str, start: date, end: date) -> list[Candle]:
        rows = self._con.execute(
            "SELECT day, open, high, low, close, volume, oi FROM daily_candles "
            "WHERE instrument_key = ? AND day BETWEEN ? AND ? ORDER BY day",
            [instrument_key, start, end],
        ).fetchall()
        return [
            Candle(
                instrument_key,
                "1d",
                at(day, time(0, 0)),
                float(o),
                float(h),
                float(lo),
                float(c),
                int(v),
                None if oi is None else float(oi),
            )
            for day, o, h, lo, c, v, oi in rows
        ]

    def latest_date(self, instrument_key: str) -> date | None:
        row = self._con.execute(
            "SELECT max(day) FROM daily_candles WHERE instrument_key = ?", [instrument_key]
        ).fetchone()
        value = row[0] if row else None
        return value if isinstance(value, date) else None

    def delete(self, instrument_key: str) -> None:
        self._con.execute("DELETE FROM daily_candles WHERE instrument_key = ?", [instrument_key])


@dataclass(frozen=True, slots=True)
class SyncReport:
    requested: int
    fetched_candles: int
    failed: dict[str, str] = field(default_factory=dict)


async def sync_daily_history(
    store: HistoryStore,
    adapter: MarketDataAdapter,
    instrument_keys: Sequence[str],
    start: date,
    end: date,
    *,
    concurrency: int = 5,
    refresh: bool = False,
) -> SyncReport:
    keys = list(dict.fromkeys(instrument_keys))
    semaphore = asyncio.Semaphore(concurrency)

    async def fetch(key: str) -> tuple[str, list[Candle] | str]:
        if refresh:
            store.delete(key)
            begin = start
        else:
            latest = store.latest_date(key)
            begin = start if latest is None or latest < start else latest
        if begin > end:
            return key, []
        async with semaphore:
            try:
                return key, await adapter.get_daily_history(key, begin, end)
            except AdapterError as exc:
                return key, str(exc)

    fetched = 0
    failed: dict[str, str] = {}
    for key, outcome in await asyncio.gather(*(fetch(k) for k in keys)):
        if isinstance(outcome, str):
            failed[key] = outcome
        else:
            fetched += store.upsert_daily(outcome)
    return SyncReport(requested=len(keys), fetched_candles=fetched, failed=failed)
```

- [ ] **Step 4: Run tests and checks**

```bash
uv run pytest tests/unit/history/test_store.py -v
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
Expected: 3 passed; clean.

- [ ] **Step 5: Commit**

```bash
git add backend/src/omf/history backend/tests/unit/history
git commit -m "feat(history): DuckDB daily-candle store with incremental sync"
```

---
### Task 12: ADR with corporate-action adjustment and gap guard

**Files:**
- Create: `backend/src/omf/history/adr.py`
- Test: `backend/tests/unit/history/test_adr.py`

**Interfaces:**
- Consumes: `Candle`; `AdrConfig` (`window_calendar_days`, `method`, `min_sessions`, `gap_threshold`); `CorporateAction(symbol, ex_date, kind, ratio, note)`. `ratio` is the price divisor for days before `ex_date` (Plan 01 Task 7).
- Produces:
  - Constants: `GAP_WARNING = "corporate_action_gap_truncated"`, `INSUFFICIENT_WARNING = "insufficient_history"`, `ZERO_RANGE_WARNING = "zero_range"`
  - `AdrResult(adr: float | None, sessions_used: int, warnings: tuple[str, ...])`
  - `adjust_for_corporate_actions(daily, actions, session_date) -> list[Candle]`
  - `compute_adr(daily, session_date, config, actions=()) -> AdrResult`

Rules (spec §5.2, contracts §8 `adr`):
- **Adjustment:** every action with `ex_date <= session_date` divides open, high, low and close of each earlier daily candle by `ratio`, and multiplies volume and OI by `ratio`. Several actions compound.
- **Window:** daily candles with `session_date − window_calendar_days <= date < session_date`. This means completed sessions only; today is never included.
- **Gap guard:** after adjustment, if any candle's `|open / previous close − 1| > gap_threshold` and its date is not a listed `ex_date`, the window is cut to start at the **latest** such candle, and a warning `corporate_action_gap_truncated:<date>` is added.
- **Method:** `high_low` = mean(high − low); `close_open` = mean(|close − open|).
- **Exclusions:**
  - Fewer than `min_sessions` candles → `adr = None` with the warning `insufficient_history:<n>`.
  - An ADR `<= 0` → `None` with the warning `zero_range`.

- [ ] **Step 1: Verify whether Upstox daily candles are already adjusted**

This uses your own account and is a manual check. Pick a stock that had a split or bonus in the last year; NSE lists them at https://www.nseindia.com/companies-listing/corporate-filings-actions. Then, from `backend/`:

```bash
uv run python - <<'PY'
import asyncio
from datetime import date
from omf.adapters.upstox.adapter import UpstoxAdapter
from omf.config.loader import load_config, load_env
from omf.market_calendar.clock import WallClock
KEY = "NSE_EQ|<the stock's instrument_key from the instrument file>"
START, END = date(2026, 1, 1), date(2026, 1, 31)   # a range spanning the ex-date
async def main() -> None:
    env = load_env(); adapter = UpstoxAdapter.from_config(load_config(env=env), env, WallClock())
    for c in await adapter.get_daily_history(KEY, START, END):
        print(c.ts.date(), c.open, c.close)
    await adapter.aclose()
asyncio.run(main())
PY
```

Decision rules:
- **Closes before the ex-date are at the pre-split level** (roughly `ratio`× the post-split level): the history is unadjusted. Users must list splits and bonuses in `data/corporate_actions.csv`. The gap guard catches any they miss.
- **Closes before the ex-date are already near the post-split level:** the history is adjusted. Listing the same action again would adjust twice. Record "Upstox history is adjusted. List only actions you can see are unadjusted" in `docs/setup/upstox-verification.md`, and make sure Plan 06's setup guide says so.

Either way, record the stock, dates and result (no prices) in the verification log. Do not commit the printed prices.

- [ ] **Step 2: Write the failing test**

`backend/tests/unit/history/test_adr.py`:

```python
from datetime import date, time, timedelta

import pytest

from omf.config.schema import AdrConfig
from omf.history.adr import adjust_for_corporate_actions, compute_adr
from omf.models import Candle
from omf.reference.corporate_actions import CorporateAction
from omf.timeutil import at

SESSION = date(2026, 1, 5)
KEY = "NSE_EQ|TEST"
EX = date(2025, 12, 15)


def _weekdays(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _candle(d: date, o: float, h: float, lo: float, c: float, volume: int = 1000) -> Candle:
    return Candle(KEY, "1d", at(d, time(0, 0)), o, h, lo, c, volume, None)


def _flat_days(days: list[date], price: float, rng: float) -> list[Candle]:
    return [_candle(d, price, price + rng / 2, price - rng / 2, price) for d in days]


WINDOW_DAYS = _weekdays(SESSION - timedelta(days=50), SESSION - timedelta(days=1))


def test_high_low_mean_over_completed_sessions_in_window() -> None:
    before_window = _flat_days(_weekdays(date(2025, 10, 1), SESSION - timedelta(days=51)), 100, 50)
    today = _flat_days([SESSION], 100, 50)
    result = compute_adr(before_window + _flat_days(WINDOW_DAYS, 100, 4) + today, SESSION, AdrConfig())
    assert result.adr == pytest.approx(4.0)
    assert result.sessions_used == len(WINDOW_DAYS)
    assert result.warnings == ()


def test_close_open_method() -> None:
    candles = [_candle(d, 100, 103, 97, 101) for d in WINDOW_DAYS]
    assert compute_adr(candles, SESSION, AdrConfig(method="close_open")).adr == pytest.approx(1.0)


def _split_series() -> list[Candle]:
    before = _flat_days([d for d in WINDOW_DAYS if d < EX], 1000, 20)  # pre-split price level, range 20
    after = _flat_days([d for d in WINDOW_DAYS if d >= EX], 200, 4)  # 1:5 split
    return before + after


def test_listed_split_is_adjusted_without_truncation() -> None:
    action = CorporateAction("TEST", EX, "split", 5.0, "1:5 split")
    result = compute_adr(_split_series(), SESSION, AdrConfig(), (action,))
    assert result.adr == pytest.approx(4.0)
    assert result.sessions_used == len(WINDOW_DAYS)
    assert result.warnings == ()


def test_unlisted_split_gap_truncates_window() -> None:
    result = compute_adr(_split_series(), SESSION, AdrConfig())
    assert result.adr == pytest.approx(4.0)  # NOT inflated by the 1000 -> 200 jump
    assert result.sessions_used == len([d for d in WINDOW_DAYS if d >= EX])
    assert result.warnings == (f"corporate_action_gap_truncated:{EX.isoformat()}",)


def test_insufficient_history_after_truncation() -> None:
    late_ex = date(2025, 12, 29)
    candles = _flat_days([d for d in WINDOW_DAYS if d < late_ex], 1000, 20) + _flat_days(
        [d for d in WINDOW_DAYS if d >= late_ex], 200, 4
    )
    result = compute_adr(candles, SESSION, AdrConfig())
    assert result.adr is None
    assert result.sessions_used == 5
    assert result.warnings == (f"corporate_action_gap_truncated:{late_ex.isoformat()}", "insufficient_history:5")


def test_zero_range_is_excluded() -> None:
    result = compute_adr(_flat_days(WINDOW_DAYS, 100, 0), SESSION, AdrConfig())
    assert result.adr is None and result.warnings == ("zero_range",)


def test_adjustment_rules() -> None:
    split = CorporateAction("TEST", EX, "split", 5.0, "")
    bonus = CorporateAction("TEST", date(2025, 12, 22), "bonus", 2.0, "")
    future = CorporateAction("TEST", date(2026, 2, 1), "split", 10.0, "")  # after session date: ignored
    candles = [_candle(date(2025, 12, 1), 1000, 1010, 990, 1000, 100), _candle(date(2025, 12, 16), 200, 202, 198, 200, 500)]
    first, second = adjust_for_corporate_actions(candles, (split, bonus, future), SESSION)
    assert (first.open, first.high, first.low, first.close, first.volume) == (100.0, 101.0, 99.0, 100.0, 1000)
    assert (second.open, second.close, second.volume) == (100.0, 100.0, 1000)
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/unit/history/test_adr.py -v`
Expected: collection error `No module named 'omf.history.adr'`.

- [ ] **Step 4: Implement**

`backend/src/omf/history/adr.py`:

```python
"""Average daily range (spec §5.2): computed once before the open from corporate-action-adjusted
daily candles of completed sessions."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta

from omf.config.schema import AdrConfig
from omf.models import Candle
from omf.reference.corporate_actions import CorporateAction

GAP_WARNING = "corporate_action_gap_truncated"
INSUFFICIENT_WARNING = "insufficient_history"
ZERO_RANGE_WARNING = "zero_range"


@dataclass(frozen=True, slots=True)
class AdrResult:
    adr: float | None
    sessions_used: int
    warnings: tuple[str, ...]


def adjust_for_corporate_actions(
    daily: Sequence[Candle], actions: Sequence[CorporateAction], session_date: date
) -> list[Candle]:
    applicable = [a for a in actions if a.ex_date <= session_date and a.ratio > 0 and a.ratio != 1.0]
    out: list[Candle] = []
    for candle in sorted(daily, key=lambda c: c.ts):
        day = candle.ts.date()
        factor = 1.0
        for action in applicable:
            if day < action.ex_date:
                factor *= action.ratio
        if factor == 1.0:
            out.append(candle)
            continue
        out.append(
            replace(
                candle,
                open=candle.open / factor,
                high=candle.high / factor,
                low=candle.low / factor,
                close=candle.close / factor,
                volume=round(candle.volume * factor),
                oi=None if candle.oi is None else candle.oi * factor,
            )
        )
    return out


def compute_adr(
    daily: Sequence[Candle],
    session_date: date,
    config: AdrConfig,
    actions: Sequence[CorporateAction] = (),
) -> AdrResult:
    window_start = session_date - timedelta(days=config.window_calendar_days)
    adjusted = adjust_for_corporate_actions(daily, actions, session_date)
    window = [c for c in adjusted if window_start <= c.ts.date() < session_date]
    warnings: list[str] = []
    ex_dates = {a.ex_date for a in actions}
    cut, gap_day = 0, None
    for i in range(1, len(window)):
        prev_close = window[i - 1].close
        if prev_close <= 0:
            continue
        day = window[i].ts.date()
        if abs(window[i].open / prev_close - 1.0) > config.gap_threshold and day not in ex_dates:
            cut, gap_day = i, day
    if gap_day is not None:
        window = window[cut:]
        warnings.append(f"{GAP_WARNING}:{gap_day.isoformat()}")
    sessions = len(window)
    if sessions < config.min_sessions:
        warnings.append(f"{INSUFFICIENT_WARNING}:{sessions}")
        return AdrResult(None, sessions, tuple(warnings))
    if config.method == "high_low":
        ranges = [c.high - c.low for c in window]
    else:
        ranges = [abs(c.close - c.open) for c in window]
    adr = sum(ranges) / sessions
    if adr <= 0:
        warnings.append(ZERO_RANGE_WARNING)
        return AdrResult(None, sessions, tuple(warnings))
    return AdrResult(adr, sessions, tuple(warnings))
```

- [ ] **Step 5: Run tests and checks**

```bash
uv run pytest tests/unit/history/test_adr.py -v
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
Expected: 7 passed; clean.

- [ ] **Step 6: Commit**

```bash
git add backend/src/omf/history/adr.py backend/tests/unit/history/test_adr.py docs/setup/upstox-verification.md
git commit -m "feat(history): ADR with corporate-action adjustment and unlisted-gap guard"
```

---

### Task 13: `DayContext` builder

**Files:**
- Create: `backend/src/omf/history/day_context.py`
- Test: `backend/tests/unit/history/test_day_context.py`

**Interfaces:**
- Consumes: `compute_adr`, `adjust_for_corporate_actions` (Task 12); `DayContext`, `Candle`; `AdrConfig`; `CorporateAction`.
- Produces: `PREV_MISSING_WARNING = "prev_session_missing"`, `PREV_FUTURE_MISSING_WARNING = "prev_future_session_missing"`, and `build_day_context(symbol, session_date, *, equity_daily, future_daily, adr_config, actions=(), expected_prev_date) -> DayContext`.

Rules:
- `prev_close`, `prev_high` and `prev_low` come from the last adjusted equity daily candle before `session_date`. An action whose ex-date is the session date counts, so today's % change is measured against the adjusted previous close.
- If `expected_prev_date` is given and that candle's date differs, or there is no candle, the `prev_*` values are `None` and the warning `prev_session_missing:<expected>` is added. A stale close would mislabel the whole day.
- `prev_fut_close` and `prev_fut_oi` come from the current future's last daily candle before `session_date`, with the same rule and the warning `prev_future_session_missing:<expected>`.
- `warnings` = the ADR warnings followed by these warnings, in that order.

- [ ] **Step 1: Write the failing test**

`backend/tests/unit/history/test_day_context.py`:

```python
from datetime import date, time, timedelta

import pytest

from omf.config.schema import AdrConfig
from omf.history.day_context import build_day_context
from omf.models import Candle
from omf.reference.corporate_actions import CorporateAction
from omf.timeutil import at

SESSION = date(2026, 1, 5)
PREV = date(2026, 1, 2)


def _days(n: int, last: date) -> list[date]:
    out, d = [], last
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= timedelta(days=1)
    return sorted(out)


def _series(key: str, last: date, *, oi: float | None = None) -> list[Candle]:
    return [
        Candle(key, "1d", at(d, time(0, 0)), 100.0 + i, 103.0 + i, 99.0 + i, 101.0 + i, 1000, oi)
        for i, d in enumerate(_days(30, last))
    ]


def test_builds_prev_values_adr_and_future_oi() -> None:
    eq = _series("NSE_EQ|TEST", PREV)
    fut = _series("NSE_FO|TEST-FUT", PREV, oi=250_000.0)
    ctx = build_day_context(
        "TEST", SESSION, equity_daily=eq, future_daily=fut, adr_config=AdrConfig(), expected_prev_date=PREV
    )
    assert (ctx.symbol, ctx.session_date) == ("TEST", SESSION)
    assert ctx.adr == pytest.approx(4.0)
    assert (ctx.prev_close, ctx.prev_high, ctx.prev_low) == (eq[-1].close, eq[-1].high, eq[-1].low)
    assert (ctx.prev_fut_close, ctx.prev_fut_oi) == (fut[-1].close, 250_000.0)
    assert ctx.warnings == ()


def test_missing_previous_session_blanks_prev_values() -> None:
    eq = _series("NSE_EQ|TEST", date(2025, 12, 31))  # broker is missing 2026-01-01 and 2026-01-02
    ctx = build_day_context(
        "TEST", SESSION, equity_daily=eq, future_daily=[], adr_config=AdrConfig(), expected_prev_date=PREV
    )
    assert ctx.adr is not None  # ADR still uses what exists
    assert (ctx.prev_close, ctx.prev_high, ctx.prev_low) == (None, None, None)
    assert (ctx.prev_fut_close, ctx.prev_fut_oi) == (None, None)
    assert ctx.warnings == ("prev_session_missing:2026-01-02", "prev_future_session_missing:2026-01-02")


def test_split_effective_today_adjusts_prev_close() -> None:
    eq = _series("NSE_EQ|TEST", PREV)
    action = CorporateAction("TEST", SESSION, "split", 2.0, "1:2 split effective today")
    ctx = build_day_context(
        "TEST", SESSION, equity_daily=eq, future_daily=[], adr_config=AdrConfig(), actions=(action,),
        expected_prev_date=None,
    )
    assert ctx.prev_close == pytest.approx(eq[-1].close / 2)
    assert ctx.adr == pytest.approx(2.0)


def test_today_candle_is_never_used_as_previous() -> None:
    eq = _series("NSE_EQ|TEST", SESSION)  # includes a (partial) candle for the session date itself
    ctx = build_day_context(
        "TEST", SESSION, equity_daily=eq, future_daily=[], adr_config=AdrConfig(), expected_prev_date=PREV
    )
    assert ctx.prev_close == eq[-2].close
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/history/test_day_context.py -v`
Expected: collection error `No module named 'omf.history.day_context'`.

- [ ] **Step 3: Implement**

`backend/src/omf/history/day_context.py`:

```python
"""Pre-market per-stock context (contracts §5 DayContext), fixed for the whole session."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date

from omf.config.schema import AdrConfig
from omf.history.adr import adjust_for_corporate_actions, compute_adr
from omf.models import Candle, DayContext
from omf.reference.corporate_actions import CorporateAction

PREV_MISSING_WARNING = "prev_session_missing"
PREV_FUTURE_MISSING_WARNING = "prev_future_session_missing"


def _previous(
    daily: Sequence[Candle],
    actions: Sequence[CorporateAction],
    session_date: date,
    expected_prev_date: date | None,
) -> Candle | None:
    before = [c for c in adjust_for_corporate_actions(daily, actions, session_date) if c.ts.date() < session_date]
    if not before:
        return None
    last = before[-1]
    if expected_prev_date is not None and last.ts.date() != expected_prev_date:
        return None
    return last


def build_day_context(
    symbol: str,
    session_date: date,
    *,
    equity_daily: Sequence[Candle],
    future_daily: Sequence[Candle],
    adr_config: AdrConfig,
    actions: Sequence[CorporateAction] = (),
    expected_prev_date: date | None,
) -> DayContext:
    adr = compute_adr(equity_daily, session_date, adr_config, actions)
    warnings = list(adr.warnings)
    prev = _previous(equity_daily, actions, session_date, expected_prev_date)
    if prev is None and expected_prev_date is not None:
        warnings.append(f"{PREV_MISSING_WARNING}:{expected_prev_date.isoformat()}")
    prev_fut = _previous(future_daily, actions, session_date, expected_prev_date)
    if prev_fut is None and expected_prev_date is not None:
        warnings.append(f"{PREV_FUTURE_MISSING_WARNING}:{expected_prev_date.isoformat()}")
    return DayContext(
        symbol=symbol,
        session_date=session_date,
        adr=adr.adr,
        adr_sessions_used=adr.sessions_used,
        prev_close=prev.close if prev else None,
        prev_high=prev.high if prev else None,
        prev_low=prev.low if prev else None,
        prev_fut_close=prev_fut.close if prev_fut else None,
        prev_fut_oi=prev_fut.oi if prev_fut else None,
        warnings=tuple(warnings),
    )
```

- [ ] **Step 4: Run tests and checks**

```bash
uv run pytest tests/unit/history/test_day_context.py -v
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
Expected: 4 passed; clean.

- [ ] **Step 5: Commit**

```bash
git add backend/src/omf/history/day_context.py backend/tests/unit/history/test_day_context.py
git commit -m "feat(history): DayContext builder with stale-previous-session guard"
```

---
### Task 14: Serializable records and Arrow conversion

**Files:**
- Create: `backend/src/omf/recorder/__init__.py`, `backend/src/omf/recorder/records.py`, `backend/src/omf/recorder/arrow.py`
- Create: `backend/tests/unit/recorder/__init__.py` (empty)
- Test: `backend/tests/unit/recorder/test_records.py`, `backend/tests/unit/recorder/test_arrow.py`

**Interfaces:**
- Consumes: `Instrument`, `UniverseMember`, `DayContext`, `Tick`, `Candle`; `IST`, `ensure_ist`; fixtures `make_member`, `make_day_context`, `make_tick`, `make_1m_series`.
- Produces:
  - `records`: these pydantic models are frozen and `extra="forbid"`; they mirror the dataclasses so that `meta.json` and prepared-day files are plain JSON.
    - `InstrumentRecord`, with `of(instrument)` and `to_model()`
    - `MemberRecord`, with `of(member)` and `to_model()`
    - `DayContextRecord`, with `of(ctx)` and `to_model()`
  - `arrow`:
    - `TICK_SCHEMA`, `CANDLE_SCHEMA`
    - `ticks_to_table(ticks) -> pa.Table`, `table_to_ticks(table) -> list[Tick]`
    - `candles_to_table(candles) -> pa.Table`, `table_to_candles(table) -> list[Candle]`
    - Timestamps are stored as `timestamp[us, tz=Asia/Kolkata]`. They are converted through integer epoch microseconds, so round trips are exact and tz-aware without needing pytz.

- [ ] **Step 1: Write the failing tests**

`backend/tests/unit/recorder/test_records.py`:

```python
import json

from omf.recorder.records import DayContextRecord, MemberRecord
from tests.fixtures.synthetic import make_day_context, make_member


def test_member_round_trip_through_json() -> None:
    member = make_member("AAA", sector="Banks", banned=True)
    record = MemberRecord.of(member)
    again = MemberRecord.model_validate(json.loads(record.model_dump_json()))
    assert again.to_model() == member


def test_member_without_future_round_trip() -> None:
    member = make_member("BBB", with_future=False)
    assert MemberRecord.model_validate_json(MemberRecord.of(member).model_dump_json()).to_model() == member


def test_day_context_round_trip() -> None:
    ctx = make_day_context("AAA", adr=12.5, prev_fut_oi=1000.0, warnings=("prev_session_missing:2026-01-02",))
    assert DayContextRecord.model_validate_json(DayContextRecord.of(ctx).model_dump_json()).to_model() == ctx
```

`backend/tests/unit/recorder/test_arrow.py`:

```python
from datetime import timedelta

import pyarrow as pa

from omf.recorder.arrow import (
    CANDLE_SCHEMA,
    TICK_SCHEMA,
    candles_to_table,
    table_to_candles,
    table_to_ticks,
    ticks_to_table,
)
from omf.timeutil import IST
from tests.fixtures.synthetic import FUT_KEY, make_1m_series, make_tick, ts


def test_ticks_round_trip_exactly_with_nulls_and_microseconds() -> None:
    ticks = [
        make_tick(ts("09:15") + timedelta(seconds=5, microseconds=123_456), 100.05, volume_today=10, ltq=10, prev_close=99.0),
        make_tick(ts("09:15") + timedelta(seconds=6), 101.0, key=FUT_KEY, oi=12_345.0),
    ]
    table = ticks_to_table(ticks)
    assert table.schema == TICK_SCHEMA
    assert table.schema.field("exchange_ts").type == pa.timestamp("us", tz="Asia/Kolkata")
    back = table_to_ticks(table)
    assert back == ticks
    assert all(t.exchange_ts.tzinfo == IST for t in back)


def test_candles_round_trip() -> None:
    candles = make_1m_series([(100, 101, 99, 100.5), (100.5, 102, 100, 101)], start="09:15", oi=[None, 5.0])
    table = candles_to_table(candles)
    assert table.schema == CANDLE_SCHEMA
    assert table_to_candles(table) == candles


def test_empty_round_trip() -> None:
    assert table_to_ticks(ticks_to_table([])) == []
    assert table_to_candles(candles_to_table([])) == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/unit/recorder -v`
Expected: collection errors: `No module named 'omf.recorder'`.

- [ ] **Step 3: Implement**

`backend/src/omf/recorder/__init__.py`:

```python
"""Session recording (Parquet + JSON) and replay (contracts §6.4)."""
```

`backend/src/omf/recorder/records.py`:

```python
"""Pydantic mirrors of the domain dataclasses, used for meta.json and prepared-day files."""

from __future__ import annotations

from dataclasses import fields
from datetime import date

from pydantic import BaseModel, ConfigDict

from omf.models import DayContext, Instrument, InstrumentType, Segment, UniverseMember


class _Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class InstrumentRecord(_Record):
    instrument_key: str
    symbol: str
    trading_symbol: str
    name: str
    segment: Segment
    instrument_type: InstrumentType
    lot_size: int
    tick_size: float
    expiry: date | None
    underlying_key: str | None

    @classmethod
    def of(cls, instrument: Instrument) -> InstrumentRecord:
        return cls.model_validate({f.name: getattr(instrument, f.name) for f in fields(instrument)})

    def to_model(self) -> Instrument:
        return Instrument(**self.model_dump())


class MemberRecord(_Record):
    symbol: str
    name: str
    sector: str
    equity: InstrumentRecord
    future: InstrumentRecord | None
    banned: bool

    @classmethod
    def of(cls, member: UniverseMember) -> MemberRecord:
        return cls(
            symbol=member.symbol,
            name=member.name,
            sector=member.sector,
            equity=InstrumentRecord.of(member.equity),
            future=InstrumentRecord.of(member.future) if member.future is not None else None,
            banned=member.banned,
        )

    def to_model(self) -> UniverseMember:
        return UniverseMember(
            symbol=self.symbol,
            name=self.name,
            sector=self.sector,
            equity=self.equity.to_model(),
            future=self.future.to_model() if self.future is not None else None,
            banned=self.banned,
        )


class DayContextRecord(_Record):
    symbol: str
    session_date: date
    adr: float | None
    adr_sessions_used: int
    prev_close: float | None
    prev_high: float | None
    prev_low: float | None
    prev_fut_close: float | None
    prev_fut_oi: float | None
    warnings: tuple[str, ...]

    @classmethod
    def of(cls, ctx: DayContext) -> DayContextRecord:
        return cls.model_validate({f.name: getattr(ctx, f.name) for f in fields(ctx)})

    def to_model(self) -> DayContext:
        return DayContext(**self.model_dump())
```

`backend/src/omf/recorder/arrow.py`:

```python
"""Tick/Candle <-> Arrow tables. Timestamps go through integer epoch microseconds so round trips are
exact and always come back as IST-aware datetimes."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import pyarrow as pa

from omf.models import Candle, Tick
from omf.timeutil import IST, ensure_ist

IST_TIMESTAMP = pa.timestamp("us", tz="Asia/Kolkata")
TICK_SCHEMA = pa.schema(
    [
        ("instrument_key", pa.string()),
        ("exchange_ts", IST_TIMESTAMP),
        ("received_ts", IST_TIMESTAMP),
        ("ltp", pa.float64()),
        ("ltq", pa.int64()),
        ("volume_today", pa.int64()),
        ("oi", pa.float64()),
        ("prev_close", pa.float64()),
    ]
)
CANDLE_SCHEMA = pa.schema(
    [
        ("instrument_key", pa.string()),
        ("interval", pa.string()),
        ("ts", IST_TIMESTAMP),
        ("open", pa.float64()),
        ("high", pa.float64()),
        ("low", pa.float64()),
        ("close", pa.float64()),
        ("volume", pa.int64()),
        ("oi", pa.float64()),
    ]
)
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_MICRO = timedelta(microseconds=1)


def _ts_array(values: Sequence[datetime]) -> Any:
    micros = [(ensure_ist(v) - _EPOCH) // _MICRO for v in values]
    return pa.array(micros, type=pa.int64()).cast(IST_TIMESTAMP)


def _ts_values(column: Any) -> list[datetime]:
    return [(_EPOCH + timedelta(microseconds=us)).astimezone(IST) for us in column.cast(pa.int64()).to_pylist()]


def ticks_to_table(ticks: Sequence[Tick]) -> Any:
    return pa.Table.from_arrays(
        [
            pa.array([t.instrument_key for t in ticks], pa.string()),
            _ts_array([t.exchange_ts for t in ticks]),
            _ts_array([t.received_ts for t in ticks]),
            pa.array([t.ltp for t in ticks], pa.float64()),
            pa.array([t.ltq for t in ticks], pa.int64()),
            pa.array([t.volume_today for t in ticks], pa.int64()),
            pa.array([t.oi for t in ticks], pa.float64()),
            pa.array([t.prev_close for t in ticks], pa.float64()),
        ],
        schema=TICK_SCHEMA,
    )


def table_to_ticks(table: Any) -> list[Tick]:
    table = table.select(TICK_SCHEMA.names)
    keys = table.column("instrument_key").to_pylist()
    exchange = _ts_values(table.column("exchange_ts"))
    received = _ts_values(table.column("received_ts"))
    ltp = table.column("ltp").to_pylist()
    ltq = table.column("ltq").to_pylist()
    vtt = table.column("volume_today").to_pylist()
    oi = table.column("oi").to_pylist()
    prev = table.column("prev_close").to_pylist()
    return [
        Tick(keys[i], exchange[i], received[i], float(ltp[i]), ltq[i], vtt[i], oi[i], prev[i])
        for i in range(table.num_rows)
    ]


def candles_to_table(candles: Sequence[Candle]) -> Any:
    return pa.Table.from_arrays(
        [
            pa.array([c.instrument_key for c in candles], pa.string()),
            pa.array([c.interval for c in candles], pa.string()),
            _ts_array([c.ts for c in candles]),
            pa.array([c.open for c in candles], pa.float64()),
            pa.array([c.high for c in candles], pa.float64()),
            pa.array([c.low for c in candles], pa.float64()),
            pa.array([c.close for c in candles], pa.float64()),
            pa.array([c.volume for c in candles], pa.int64()),
            pa.array([c.oi for c in candles], pa.float64()),
        ],
        schema=CANDLE_SCHEMA,
    )


def table_to_candles(table: Any) -> list[Candle]:
    table = table.select(CANDLE_SCHEMA.names)
    cols = {name: table.column(name).to_pylist() for name in CANDLE_SCHEMA.names if name != "ts"}
    stamps = _ts_values(table.column("ts"))
    return [
        Candle(
            cols["instrument_key"][i],
            cols["interval"][i],
            stamps[i],
            float(cols["open"][i]),
            float(cols["high"][i]),
            float(cols["low"][i]),
            float(cols["close"][i]),
            int(cols["volume"][i]),
            cols["oi"][i],
        )
        for i in range(table.num_rows)
    ]
```

- [ ] **Step 4: Run tests and checks**

```bash
uv run pytest tests/unit/recorder -v
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
Expected: 6 passed; clean. Equality of `Tick`/`Candle` holds because aware datetimes compare by instant, and the conversion is exact to the microsecond.

- [ ] **Step 5: Commit**

```bash
git add backend/src/omf/recorder backend/tests/unit/recorder
git commit -m "feat(recorder): JSON records for universe/day context and exact Arrow conversion"
```

---
### Task 15: Recording layout, `RecordingMeta` and `RecordingWriter`

**Files:**
- Create: `backend/src/omf/recorder/layout.py`, `backend/src/omf/recorder/meta.py`, `backend/src/omf/recorder/writer.py`
- Create: `backend/tests/fixtures/recording.py` (test helper)
- Test: `backend/tests/unit/recorder/test_writer.py`

**Interfaces:**
- Consumes: Task 14; `SessionWindow`, `REGULAR`; `ScoringConfig`; `ensure_ist`, `at`.
- Produces:
  - `layout`:
    - constants `META_FILE`, `TICKS_DIR`, `CANDLES_FILE`, `SNAPSHOTS_FILE`, `TMP_SUFFIX = ".tmp"`
    - `RecordingError`
    - `RecordingPaths(day_dir)` with:
      - `for_date(recordings_dir, d)` classmethod
      - properties `meta`, `ticks_dir`, `candles_1m`, `snapshots`
      - `tick_parts() -> list[Path]`
    - `next_part_path(ticks_dir, first_received) -> Path`
    - `list_recordings(recordings_dir) -> list[date]`
  - `meta`:
    - `RecordingMeta`, a frozen pydantic model with fields: `format_version`, `session_date`, `session_open`, `session_close`, `session_name`, `grace_seconds`, `broker`, `app_version`, `scoring_hash`, `app_hash`, `scoring`, `universe`, `day_context`, `ban_list_source`, `started_at`, `backfilled_until`, `record_ticks`, `warnings`.
    - Methods: `members()`, `contexts()`, `session_window()`, `scoring_config()`.
    - Module functions: `write_meta(path, meta)`, `read_meta(path) -> RecordingMeta`.
  - `writer`: `RecordingWriter(recordings_dir, meta, *, flush_interval_seconds=60.0)` with:
    - `paths`, `meta`
    - `write_ticks`, `write_candles`, `update_meta(**changes) -> RecordingMeta`
    - `maybe_flush(now) -> bool`, `flush()`
    - `append_snapshot(snapshot_json: str)`
    - `close()`, and context-manager support
    - It records ticks only if `meta.record_ticks`.
  - Test helper `tests.fixtures.recording.make_meta(session_date=SESSION_DATE, *, symbols=("AAA", "BBB"), backfilled_until=None, record_ticks=True) -> RecordingMeta`.

Rules:
- Every file is written as `<name>.tmp` and then renamed with `os.replace`. When a writer opens a day directory it deletes leftover `*.tmp` files, so a crash leaves at most one stale temp file and never a half-written Parquet file.
- Tick parts are named `ticks/part-HHMMSS.parquet` from the first tick's `received_ts`. On a name collision the writer adds `-01`, `-02` and so on.
- `candles_1m.parquet` is rewritten in full on each flush, sorted by `(ts, instrument_key)`. Candles are merged by `(instrument_key, ts)` and the latest write wins.
- When the app restarts on the same day, a new writer loads the existing candles and **replaces** `meta.json` with the new meta. Earlier tick parts stay, and the new parts follow them in time.
- `append_snapshot` appends one line, then flushes and `fsync`s. A string containing a newline is rejected.
- `maybe_flush(now)`: the first call only starts the timer. After that it flushes whenever `now − last_flush >= flush_interval_seconds`.

- [ ] **Step 1: Write the test helper and the failing test**

`backend/tests/fixtures/recording.py`:

```python
"""Synthetic RecordingMeta for recorder tests (no market data)."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, time

from omf.config.schema import ScoringConfig
from omf.recorder.meta import RecordingMeta
from omf.recorder.records import DayContextRecord, MemberRecord
from omf.timeutil import at
from tests.fixtures.synthetic import SESSION_DATE, make_day_context, make_member


def make_meta(
    session_date: date = SESSION_DATE,
    *,
    symbols: Sequence[str] = ("AAA", "BBB"),
    backfilled_until: datetime | None = None,
    record_ticks: bool = True,
) -> RecordingMeta:
    members = [make_member(s) for s in symbols]
    return RecordingMeta(
        session_date=session_date,
        session_open=at(session_date, time(9, 15)),
        session_close=at(session_date, time(15, 30)),
        grace_seconds=2.0,
        broker="fake",
        app_version="0.1.0",
        scoring_hash="0" * 16,
        app_hash="1" * 16,
        scoring=ScoringConfig().model_dump(mode="json"),
        universe=[MemberRecord.of(m) for m in members],
        day_context=[DayContextRecord.of(make_day_context(s, session_date=session_date)) for s in symbols],
        ban_list_source="disabled",
        started_at=at(session_date, time(9, 0)),
        backfilled_until=backfilled_until,
        record_ticks=record_ticks,
    )
```

`backend/tests/unit/recorder/test_writer.py`:

```python
import json
from datetime import timedelta
from pathlib import Path

import pyarrow.parquet as pq
import pytest

from omf.recorder.arrow import table_to_candles, table_to_ticks
from omf.recorder.layout import RecordingPaths, list_recordings, next_part_path
from omf.recorder.meta import read_meta
from omf.recorder.writer import RecordingWriter
from tests.fixtures.recording import make_meta
from tests.fixtures.synthetic import SESSION_DATE, make_1m_series, make_tick, ts


def test_meta_written_and_round_trips(tmp_path: Path) -> None:
    meta = make_meta()
    with RecordingWriter(tmp_path, meta) as writer:
        assert writer.paths.day_dir == tmp_path / "2026-01-05"
    loaded = read_meta(RecordingPaths.for_date(tmp_path, SESSION_DATE).meta)
    assert loaded == meta
    assert [m.symbol for m in loaded.members()] == ["AAA", "BBB"]
    assert set(loaded.contexts()) == {"AAA", "BBB"}
    window = loaded.session_window()
    assert (window.open, window.close) == (ts("09:15"), ts("15:30"))
    assert loaded.scoring_config().strength.k == 2.0
    assert list_recordings(tmp_path) == [SESSION_DATE]


def test_ticks_flush_on_interval_into_parts(tmp_path: Path) -> None:
    writer = RecordingWriter(tmp_path, make_meta(), flush_interval_seconds=60)
    first = [make_tick(ts("09:15") + timedelta(seconds=s), 100 + s) for s in (5, 20)]
    writer.write_ticks(first)
    assert writer.maybe_flush(ts("09:15") + timedelta(seconds=20)) is False  # starts the timer
    writer.write_ticks([make_tick(ts("09:16") + timedelta(seconds=5), 130.0)])
    assert writer.maybe_flush(ts("09:16") + timedelta(seconds=20)) is True
    writer.write_ticks([make_tick(ts("09:17"), 140.0)])
    writer.close()
    parts = writer.paths.tick_parts()
    assert [p.name for p in parts] == ["part-091505.parquet", "part-091700.parquet"]
    assert [t.ltp for t in table_to_ticks(pq.read_table(parts[0]))] == [105.0, 120.0, 130.0]


def test_part_name_collision_gets_suffix(tmp_path: Path) -> None:
    ticks_dir = tmp_path / "ticks"
    ticks_dir.mkdir()
    first = next_part_path(ticks_dir, ts("09:15"))
    first.write_bytes(b"x")
    assert next_part_path(ticks_dir, ts("09:15")).name == "part-091500-01.parquet"


def test_candles_merge_latest_wins_and_sorted(tmp_path: Path) -> None:
    writer = RecordingWriter(tmp_path, make_meta())
    writer.write_candles(make_1m_series([(1, 2, 0.5, 1.5)] * 2, start="09:15", key="NSE_EQ|BBB"))
    writer.write_candles(make_1m_series([(9, 9, 9, 9)], start="09:15", key="NSE_EQ|AAA"))
    writer.write_candles(make_1m_series([(3, 3, 3, 3)], start="09:16", key="NSE_EQ|BBB"))  # replaces 09:16
    writer.close()
    candles = table_to_candles(pq.read_table(writer.paths.candles_1m))
    assert [(c.ts, c.instrument_key, c.open) for c in candles] == [
        (ts("09:15"), "NSE_EQ|AAA", 9), (ts("09:15"), "NSE_EQ|BBB", 1), (ts("09:16"), "NSE_EQ|BBB", 3)
    ]


def test_append_snapshot(tmp_path: Path) -> None:
    writer = RecordingWriter(tmp_path, make_meta())
    writer.append_snapshot(json.dumps({"as_of": "09:16"}))
    writer.append_snapshot(json.dumps({"as_of": "09:17"}))
    with pytest.raises(ValueError, match="newline"):
        writer.append_snapshot('{"a":\n1}')
    writer.close()
    assert writer.paths.snapshots.read_text().splitlines() == ['{"as_of": "09:16"}', '{"as_of": "09:17"}']


def test_restart_same_day_keeps_candles_and_cleans_tmp(tmp_path: Path) -> None:
    with RecordingWriter(tmp_path, make_meta()) as first:
        first.write_candles(make_1m_series([(1, 1, 1, 1)], start="09:15", key="NSE_EQ|AAA"))
        first.write_ticks([make_tick(ts("09:15"), 1.0)])
    paths = first.paths
    (paths.ticks_dir / "part-091600.parquet.tmp").write_bytes(b"half written")
    (paths.day_dir / "candles_1m.parquet.tmp").write_bytes(b"half written")
    restarted_meta = make_meta(backfilled_until=ts("10:30"))
    with RecordingWriter(tmp_path, restarted_meta) as second:
        second.write_candles(make_1m_series([(2, 2, 2, 2)], start="10:30", key="NSE_EQ|AAA"))
    assert not list(paths.day_dir.rglob("*.tmp"))
    candles = table_to_candles(pq.read_table(paths.candles_1m))
    assert [c.ts for c in candles] == [ts("09:15"), ts("10:30")]
    assert read_meta(paths.meta).backfilled_until == ts("10:30")
    assert len(paths.tick_parts()) == 1


def test_update_meta_and_ticks_disabled(tmp_path: Path) -> None:
    writer = RecordingWriter(tmp_path, make_meta(record_ticks=False))
    writer.write_ticks([make_tick(ts("09:15"), 1.0)])
    updated = writer.update_meta(backfilled_until=ts("09:45"), warnings=["feed reconnected 1 time"])
    writer.close()
    assert writer.paths.tick_parts() == []
    assert read_meta(writer.paths.meta) == updated
    assert updated.backfilled_until == ts("09:45")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/unit/recorder/test_writer.py -v`
Expected: collection error `No module named 'omf.recorder.layout'` (or `meta`).

- [ ] **Step 3: Implement**

`backend/src/omf/recorder/layout.py`:

```python
"""On-disk layout of a recorded session (contracts §6.4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

META_FILE = "meta.json"
TICKS_DIR = "ticks"
CANDLES_FILE = "candles_1m.parquet"
SNAPSHOTS_FILE = "snapshots.jsonl"
TMP_SUFFIX = ".tmp"


class RecordingError(Exception):
    """A recording on disk is missing or inconsistent."""


@dataclass(frozen=True, slots=True)
class RecordingPaths:
    day_dir: Path

    @classmethod
    def for_date(cls, recordings_dir: Path, d: date) -> RecordingPaths:
        return cls(recordings_dir / d.isoformat())

    @property
    def meta(self) -> Path:
        return self.day_dir / META_FILE

    @property
    def ticks_dir(self) -> Path:
        return self.day_dir / TICKS_DIR

    @property
    def candles_1m(self) -> Path:
        return self.day_dir / CANDLES_FILE

    @property
    def snapshots(self) -> Path:
        return self.day_dir / SNAPSHOTS_FILE

    def tick_parts(self) -> list[Path]:
        if not self.ticks_dir.exists():
            return []
        return sorted(p for p in self.ticks_dir.glob("part-*.parquet") if p.is_file())


def next_part_path(ticks_dir: Path, first_received: datetime) -> Path:
    base = f"part-{first_received:%H%M%S}"
    candidate = ticks_dir / f"{base}.parquet"
    n = 0
    while candidate.exists():
        n += 1
        candidate = ticks_dir / f"{base}-{n:02d}.parquet"
    return candidate


def list_recordings(recordings_dir: Path) -> list[date]:
    if not recordings_dir.exists():
        return []
    out: list[date] = []
    for child in recordings_dir.iterdir():
        if not (child / META_FILE).is_file():
            continue
        try:
            out.append(date.fromisoformat(child.name))
        except ValueError:
            continue
    return sorted(out)
```

`backend/src/omf/recorder/meta.py`:

```python
"""meta.json: everything replay needs to reproduce a session exactly (universe, day context,
scoring config, session window, grace, backfill boundary)."""

from __future__ import annotations

import os
from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from omf.config.schema import ScoringConfig
from omf.market_calendar.calendar import REGULAR, SessionWindow
from omf.models import DayContext, UniverseMember
from omf.recorder.layout import TMP_SUFFIX, RecordingError
from omf.recorder.records import DayContextRecord, MemberRecord
from omf.timeutil import ensure_ist


class RecordingMeta(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    format_version: Literal[1] = 1
    session_date: date
    session_open: datetime
    session_close: datetime
    session_name: str = REGULAR
    grace_seconds: float
    broker: str
    app_version: str
    scoring_hash: str
    app_hash: str
    scoring: dict[str, Any]
    universe: list[MemberRecord]
    day_context: list[DayContextRecord]
    ban_list_source: str
    started_at: datetime
    backfilled_until: datetime | None = None
    record_ticks: bool = True
    warnings: list[str] = Field(default_factory=list)

    def members(self) -> list[UniverseMember]:
        return [record.to_model() for record in self.universe]

    def contexts(self) -> dict[str, DayContext]:
        return {record.symbol: record.to_model() for record in self.day_context}

    def session_window(self) -> SessionWindow:
        return SessionWindow(
            self.session_date, ensure_ist(self.session_open), ensure_ist(self.session_close), None, self.session_name
        )

    def scoring_config(self) -> ScoringConfig:
        return ScoringConfig.model_validate(self.scoring)


def write_meta(path: Path, meta: RecordingMeta) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + TMP_SUFFIX)
    tmp.write_text(meta.model_dump_json(indent=2), encoding="utf-8")
    os.replace(tmp, path)


def read_meta(path: Path) -> RecordingMeta:
    try:
        return RecordingMeta.model_validate_json(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise RecordingError(f"no recording metadata at {path}") from None
    except ValidationError as exc:
        raise RecordingError(f"{path} is not a valid recording meta: {exc.error_count()} problem(s)") from None
```

Note: `read_meta` returns datetimes parsed from ISO strings with a fixed `+05:30` offset. `RecordingMeta` equality still holds, because aware datetimes compare by instant. `session_window()` normalizes them to `ZoneInfo` with `ensure_ist`.

`backend/src/omf/recorder/writer.py`:

```python
"""Write a session to var/recordings/YYYY-MM-DD/ (contracts §6.4). Crash-safe: temp file + rename."""

from __future__ import annotations

import os
from collections.abc import Iterable
from datetime import datetime, timedelta
from pathlib import Path
from types import TracebackType
from typing import Any

import pyarrow.parquet as pq

from omf.models import Candle, Tick
from omf.recorder.arrow import candles_to_table, table_to_candles, ticks_to_table
from omf.recorder.layout import TMP_SUFFIX, RecordingPaths, next_part_path
from omf.recorder.meta import RecordingMeta, write_meta


def _atomic_parquet(table: Any, path: Path) -> None:
    tmp = path.with_name(path.name + TMP_SUFFIX)
    pq.write_table(table, tmp, compression="zstd")
    os.replace(tmp, path)


class RecordingWriter:
    def __init__(self, recordings_dir: Path, meta: RecordingMeta, *, flush_interval_seconds: float = 60.0) -> None:
        self.paths = RecordingPaths.for_date(recordings_dir, meta.session_date)
        self.paths.ticks_dir.mkdir(parents=True, exist_ok=True)
        for stale in self.paths.day_dir.rglob(f"*{TMP_SUFFIX}"):
            stale.unlink(missing_ok=True)
        self._meta = meta
        self._interval = timedelta(seconds=flush_interval_seconds)
        self._ticks: list[Tick] = []
        self._candles: dict[tuple[str, datetime], Candle] = {}
        if self.paths.candles_1m.exists():
            for candle in table_to_candles(pq.read_table(self.paths.candles_1m)):
                self._candles[(candle.instrument_key, candle.ts)] = candle
        self._candles_dirty = False
        self._last_flush: datetime | None = None
        write_meta(self.paths.meta, meta)

    def __enter__(self) -> RecordingWriter:
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, tb: TracebackType | None
    ) -> None:
        self.close()

    @property
    def meta(self) -> RecordingMeta:
        return self._meta

    def write_ticks(self, ticks: Iterable[Tick]) -> None:
        if self._meta.record_ticks:
            self._ticks.extend(ticks)

    def write_candles(self, candles: Iterable[Candle]) -> None:
        for candle in candles:
            if candle.interval != "1m":
                raise ValueError(f"only 1m candles are recorded, got {candle.interval}")
            self._candles[(candle.instrument_key, candle.ts)] = candle
            self._candles_dirty = True

    def update_meta(self, **changes: Any) -> RecordingMeta:
        self._meta = self._meta.model_copy(update=changes)
        write_meta(self.paths.meta, self._meta)
        return self._meta

    def maybe_flush(self, now: datetime) -> bool:
        if self._last_flush is None:
            self._last_flush = now
            return False
        if now - self._last_flush < self._interval:
            return False
        self.flush()
        self._last_flush = now
        return True

    def flush(self) -> None:
        if self._ticks:
            path = next_part_path(self.paths.ticks_dir, self._ticks[0].received_ts)
            _atomic_parquet(ticks_to_table(self._ticks), path)
            self._ticks = []
        if self._candles_dirty:
            ordered = sorted(self._candles.values(), key=lambda c: (c.ts, c.instrument_key))
            _atomic_parquet(candles_to_table(ordered), self.paths.candles_1m)
            self._candles_dirty = False

    def append_snapshot(self, snapshot_json: str) -> None:
        if "\n" in snapshot_json:
            raise ValueError("snapshot JSON must be a single line (no newline)")
        with self.paths.snapshots.open("a", encoding="utf-8") as handle:
            handle.write(snapshot_json + "\n")
            handle.flush()
            os.fsync(handle.fileno())

    def close(self) -> None:
        self.flush()
```

`RecordingWriter` no longer takes a `record_ticks` argument. It reads `meta.record_ticks` instead, which is set from `app.yaml` `recording.ticks` when the meta is built (Task 17). This keeps replay aware of whether ticks exist. Make the produced-interface list at the top of this plan match: `RecordingWriter(recordings_dir, meta, *, flush_interval_seconds=60.0)`.

- [ ] **Step 4: Run tests and checks**

```bash
uv run pytest tests/unit/recorder -v
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
Expected: all recorder tests pass; clean.

- [ ] **Step 5: Commit**

```bash
git add backend/src/omf/recorder backend/tests/fixtures/recording.py backend/tests/unit/recorder/test_writer.py
git commit -m "feat(recorder): session layout, meta.json and crash-safe RecordingWriter"
```

---
### Task 16: `ReplaySource` — read a recorded session back

**Files:**
- Create: `backend/src/omf/recorder/replay.py`
- Test: `backend/tests/unit/recorder/test_replay.py`

**Interfaces:**
- Consumes: Task 14 (`table_to_ticks`, `table_to_candles`); Task 15 (`RecordingPaths`, `RecordingError`, `list_recordings`, `RecordingMeta`, `read_meta`, `RecordingWriter`, test helper `make_meta`); `ONE_MINUTE`; fixtures `SESSION_DATE`, `ts`, `make_tick`, `make_1m_series`.
- Produces (Plan 04 `ReplaySession`, Plan 04 `/api/replay/sessions`, Plan 07 zone stats):
  - `ReplaySource(day_dir: Path)`. It raises `RecordingError` when `meta.json` is missing or invalid.
    - `ReplaySource.for_date(recordings_dir, d)` classmethod
    - attributes `paths: RecordingPaths`, `meta: RecordingMeta`
    - `ticks() -> Iterator[Tick]`: every recorded tick in `received_ts` order (that is, the order the live builder processed them in)
    - `seed_candles() -> list[Candle]`: the 1-minute candles with `ts + 1 min <= meta.backfilled_until`; `[]` when nothing was backfilled
    - `recorded_candles() -> list[Candle]`: all of `candles_1m.parquet`, sorted by `(ts, instrument_key)`
    - `snapshots() -> Iterator[str]`: raw JSON lines from `snapshots.jsonl`. The recorder knows files, not engines, so Plan 04 parses them into `MarketSnapshot`.
    - `has_ticks() -> bool`, `minutes() -> int` (distinct 1-minute candle timestamps)
  - `RecordingSummary(date: date, minutes: int, has_ticks: bool)`, a frozen dataclass
  - `list_sessions(recordings_dir) -> list[RecordingSummary]`: ascending by date. Day directories whose meta is unreadable are skipped.

Rules:
- Tick parts are read in **write order**: sort by `(HHMMSS, collision suffix)`. A plain name sort would put `part-091500-01.parquet` before `part-091500.parquet`, because `-` sorts before `.`.
- Within one part, ticks are stable-sorted by `received_ts`, so ties keep their arrival order. Across parts, `received_ts` must never go backwards. If it does, the recording was tampered with or two processes wrote the same day, and `ticks()` raises `RecordingError` rather than replaying a different session.
- Files ending in `.tmp` are never read: `RecordingPaths.tick_parts()` only matches `part-*.parquet`.
- `snapshots.jsonl`: complete lines are yielded. A last line with no trailing newline is a write cut off by a crash, so it is skipped silently. An invalid line **in the middle** raises `RecordingError` with its line number.
- Replay reads `meta.record_ticks`. If ticks were not recorded, `has_ticks()` is `False` and `ticks()` yields nothing. Plan 04 then replays from `recorded_candles()` at 1-minute granularity.

- [ ] **Step 1: Write the failing tests**

`backend/tests/unit/recorder/test_replay.py`:

```python
from datetime import date, timedelta
from pathlib import Path

import pytest

from omf.recorder.layout import RecordingError
from omf.recorder.replay import RecordingSummary, ReplaySource, list_sessions
from omf.recorder.writer import RecordingWriter
from tests.fixtures.recording import make_meta
from tests.fixtures.synthetic import SESSION_DATE, make_1m_series, make_tick, ts


def test_ticks_come_back_in_received_order_across_parts(tmp_path: Path) -> None:
    writer = RecordingWriter(tmp_path, make_meta())
    first = [make_tick(ts("09:15") + timedelta(seconds=s), 100.0 + s) for s in (5, 20, 35)]
    writer.write_ticks(first)
    writer.flush()
    second = [make_tick(ts("09:16") + timedelta(seconds=s), 200.0 + s) for s in (5, 20)]
    writer.write_ticks(second)
    writer.close()
    source = ReplaySource.for_date(tmp_path, SESSION_DATE)
    assert list(source.ticks()) == first + second
    assert source.has_ticks() is True


def test_collision_suffixed_part_is_read_after_its_base(tmp_path: Path) -> None:
    writer = RecordingWriter(tmp_path, make_meta())
    writer.write_ticks([make_tick(ts("09:15"), 1.0, delay_ms=100)])
    writer.flush()
    writer.write_ticks([make_tick(ts("09:15"), 2.0, delay_ms=700)])  # same HH:MM:SS -> "-01" part
    writer.close()
    assert sorted(p.name for p in writer.paths.tick_parts()) == ["part-091500-01.parquet", "part-091500.parquet"]
    assert [t.ltp for t in ReplaySource.for_date(tmp_path, SESSION_DATE).ticks()] == [1.0, 2.0]


def test_ticks_going_backwards_across_parts_is_an_error(tmp_path: Path) -> None:
    writer = RecordingWriter(tmp_path, make_meta())
    writer.write_ticks([make_tick(ts("09:15"), 1.0), make_tick(ts("09:30"), 2.0)])
    writer.flush()
    writer.write_ticks([make_tick(ts("09:20"), 3.0)])  # part-092000 starts before part-091500 ended
    writer.close()
    with pytest.raises(RecordingError, match="earlier"):
        list(ReplaySource.for_date(tmp_path, SESSION_DATE).ticks())


def test_tmp_parts_are_ignored(tmp_path: Path) -> None:
    with RecordingWriter(tmp_path, make_meta()) as writer:
        writer.write_ticks([make_tick(ts("09:15"), 1.0)])
    (writer.paths.ticks_dir / "part-091600.parquet.tmp").write_bytes(b"half written")
    assert [t.ltp for t in ReplaySource.for_date(tmp_path, SESSION_DATE).ticks()] == [1.0]


def test_seed_candles_stop_at_backfill_boundary(tmp_path: Path) -> None:
    bars = [(10.0, 11.0, 9.0, 10.5)] * 5
    with RecordingWriter(tmp_path, make_meta(backfilled_until=ts("09:17"))) as writer:
        writer.write_candles(make_1m_series(bars, start="09:15", key="NSE_EQ|AAA"))
    source = ReplaySource.for_date(tmp_path, SESSION_DATE)
    assert [c.ts for c in source.seed_candles()] == [ts("09:15"), ts("09:16")]
    assert [c.ts for c in source.recorded_candles()] == [ts(f"09:1{m}") for m in range(5, 10)]


def test_no_backfill_means_no_seed(tmp_path: Path) -> None:
    with RecordingWriter(tmp_path, make_meta()) as writer:
        writer.write_candles(make_1m_series([(1.0, 1.0, 1.0, 1.0)], start="09:15", key="NSE_EQ|AAA"))
    assert ReplaySource.for_date(tmp_path, SESSION_DATE).seed_candles() == []


def test_truncated_last_snapshot_line_is_skipped(tmp_path: Path) -> None:
    with RecordingWriter(tmp_path, make_meta()) as writer:
        writer.append_snapshot('{"as_of": "09:16"}')
        writer.append_snapshot('{"as_of": "09:17"}')
    with writer.paths.snapshots.open("a", encoding="utf-8") as handle:
        handle.write('{"as_of": "09:1')  # process killed mid-write
    assert list(ReplaySource.for_date(tmp_path, SESSION_DATE).snapshots()) == ['{"as_of": "09:16"}', '{"as_of": "09:17"}']


def test_corrupt_middle_snapshot_line_is_an_error(tmp_path: Path) -> None:
    with RecordingWriter(tmp_path, make_meta()) as writer:
        pass
    writer.paths.snapshots.write_text('{"as_of": "09:16"}\nnot json\n{"as_of": "09:18"}\n', encoding="utf-8")
    with pytest.raises(RecordingError, match="line 2"):
        list(ReplaySource.for_date(tmp_path, SESSION_DATE).snapshots())


def test_list_sessions_and_minutes(tmp_path: Path) -> None:
    with RecordingWriter(tmp_path, make_meta()) as writer:
        writer.write_ticks([make_tick(ts("09:15"), 1.0)])
        writer.write_candles(make_1m_series([(1.0, 1.0, 1.0, 1.0)] * 3, start="09:15", key="NSE_EQ|AAA"))
        writer.write_candles(make_1m_series([(2.0, 2.0, 2.0, 2.0)] * 3, start="09:15", key="NSE_EQ|BBB"))
    second_day = date(2026, 1, 6)
    with RecordingWriter(tmp_path, make_meta(second_day, record_ticks=False)):
        pass
    (tmp_path / "2026-01-07").mkdir()  # no meta.json -> not a recording
    assert list_sessions(tmp_path) == [
        RecordingSummary(SESSION_DATE, 3, True),
        RecordingSummary(second_day, 0, False),
    ]


def test_missing_meta_raises(tmp_path: Path) -> None:
    with pytest.raises(RecordingError, match="no recording metadata"):
        ReplaySource(tmp_path / "2026-01-05")


def test_ticks_not_recorded(tmp_path: Path) -> None:
    with RecordingWriter(tmp_path, make_meta(record_ticks=False)) as writer:
        writer.write_ticks([make_tick(ts("09:15"), 1.0)])
    source = ReplaySource.for_date(tmp_path, SESSION_DATE)
    assert source.has_ticks() is False
    assert list(source.ticks()) == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/unit/recorder/test_replay.py -v`
Expected: collection error `ModuleNotFoundError: No module named 'omf.recorder.replay'`.

- [ ] **Step 3: Implement**

`backend/src/omf/recorder/replay.py`:

```python
"""Read a recorded session back (contracts §6.4). Replay feeds these ticks through the same
CandleBuilder loop as live, so the rebuilt candles are identical."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from omf.models import Candle, Tick
from omf.recorder.arrow import table_to_candles, table_to_ticks
from omf.recorder.layout import RecordingError, RecordingPaths, list_recordings
from omf.recorder.meta import RecordingMeta, read_meta
from omf.timeutil import ONE_MINUTE

_PART = re.compile(r"^part-(\d{6})(?:-(\d+))?\.parquet$")


def _part_order(path: Path) -> tuple[str, int]:
    match = _PART.match(path.name)
    if match is None:
        raise RecordingError(f"unexpected file in ticks/: {path.name}")
    return match.group(1), int(match.group(2) or 0)


@dataclass(frozen=True, slots=True)
class RecordingSummary:
    date: date
    minutes: int
    has_ticks: bool


class ReplaySource:
    def __init__(self, day_dir: Path) -> None:
        self.paths = RecordingPaths(day_dir)
        self.meta: RecordingMeta = read_meta(self.paths.meta)

    @classmethod
    def for_date(cls, recordings_dir: Path, d: date) -> ReplaySource:
        return cls(RecordingPaths.for_date(recordings_dir, d).day_dir)

    def has_ticks(self) -> bool:
        return self.meta.record_ticks and bool(self.paths.tick_parts())

    def ticks(self) -> Iterator[Tick]:
        last: datetime | None = None
        for part in sorted(self.paths.tick_parts(), key=_part_order):
            ticks = table_to_ticks(pq.read_table(part))
            ticks.sort(key=lambda t: t.received_ts)  # stable: ties keep arrival order
            for tick in ticks:
                if last is not None and tick.received_ts < last:
                    raise RecordingError(
                        f"{part.name}: tick received at {tick.received_ts.isoformat()} is earlier than "
                        f"the previous tick at {last.isoformat()}"
                    )
                last = tick.received_ts
                yield tick

    def recorded_candles(self) -> list[Candle]:
        if not self.paths.candles_1m.exists():
            return []
        candles = table_to_candles(pq.read_table(self.paths.candles_1m))
        candles.sort(key=lambda c: (c.ts, c.instrument_key))
        return candles

    def seed_candles(self) -> list[Candle]:
        until = self.meta.backfilled_until
        if until is None:
            return []
        return [c for c in self.recorded_candles() if c.ts + ONE_MINUTE <= until]

    def minutes(self) -> int:
        if not self.paths.candles_1m.exists():
            return 0
        column = pq.read_table(self.paths.candles_1m, columns=["ts"]).column("ts")
        return len(set(column.cast(pa.int64()).to_pylist()))

    def snapshots(self) -> Iterator[str]:
        path = self.paths.snapshots
        if not path.exists():
            return
        lines = path.read_text(encoding="utf-8").split("\n")
        # lines[-1] is "" when the file ends with a newline; otherwise it is a write cut off by a crash.
        for number, line in enumerate(lines[:-1], start=1):
            if not line:
                continue
            try:
                json.loads(line)
            except json.JSONDecodeError:
                raise RecordingError(f"{path}: line {number} is not valid JSON") from None
            yield line


def list_sessions(recordings_dir: Path) -> list[RecordingSummary]:
    out: list[RecordingSummary] = []
    for d in list_recordings(recordings_dir):
        try:
            source = ReplaySource.for_date(recordings_dir, d)
        except RecordingError:
            continue
        out.append(RecordingSummary(d, source.minutes(), source.has_ticks()))
    return out
```

- [ ] **Step 4: Run tests and checks**

```bash
uv run pytest tests/unit/recorder -v
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
Expected: 11 new tests pass, plus the Task 14–15 tests; ruff and mypy clean.

- [ ] **Step 5: Commit**

```bash
git add backend/src/omf/recorder/replay.py backend/tests/unit/recorder/test_replay.py
git commit -m "feat(recorder): ReplaySource reads ticks, candles and snapshots back in write order"
```

---
### Task 17: Pre-market job — `omf.prepare` and the `omf prepare` CLI

**Files:**
- Create: `backend/src/omf/prepare.py`
- Modify: `backend/src/omf/recorder/meta.py` (add `RecordingMeta.from_prepared`)
- Modify: `backend/src/omf/cli.py` (add the `prepare` command)
- Test: `backend/tests/unit/test_prepare.py`

**Interfaces:**
- Consumes:
  - Plan 01:
    - `LoadedConfig`, `EnvSettings`, `ConfigError`, `load_config`, `load_env`, `default_config_dir`, `PathsConfig`
    - `TradingCalendar`, `SessionWindow`, `Clock`, `WallClock`, `ManualClock`
    - `load_sectors`, `load_corporate_actions`, `CorporateAction`, `BanList`, `BanSource`, `fetch_ban_list`
    - `FakeAdapter`, `AdapterError`, `MarketDataAdapter`, `omf.cli.app`, `ConfigDirOption`, `now_ist`, `at`, `ensure_ist`
  - This plan: `build_adapter` (Task 8), `build_universe` (Task 4), `HistoryStore`, `sync_daily_history` (Task 11), `build_day_context` (Task 13), `MemberRecord`, `DayContextRecord` (Task 14), `RecordingMeta` (Task 15).
- Produces (Plan 04 `LiveSession`; Plan 06 compose `prepare` one-shot):
  - `NotATradingDayError`
  - `PreparedDay(session_date, session: SessionWindow, universe: tuple[UniverseMember, ...], day_context: Mapping[str, DayContext], ban_list: BanList, warnings: tuple[str, ...])`, with `.instrument_keys -> list[str]` (equity then current future, per member, in universe order)
  - `previous_session_date(session_for, d) -> date | None`
  - `async prepare_day(adapter, cfg, session_date, *, store, sectors=None, ban_list=None, refresh_history=False) -> PreparedDay`
  - `async run_prepare(cfg, env, session_date, *, refresh_history=False, clock=None) -> tuple[PreparedDay, Path]`
  - `prepared_path(cfg, d) -> Path` (`<data_dir>/prepared/YYYY-MM-DD.json`), `save_prepared(path, prepared, prepared_at)`, `load_prepared(path) -> PreparedDay`
  - `RecordingMeta.from_prepared(prepared, cfg, *, broker, started_at, app_version=omf.__version__) -> RecordingMeta`
  - CLI `omf prepare [--date YYYY-MM-DD] [--config-dir DIR] [--refresh-history]`. Exit 0 prints one summary line. Exit 1 on a config error, a non-trading day, or a broker/auth error.

Rules:
- **Session lookup:**
  - Real broker: the calendar (`TradingCalendar.session_for`), and its `warnings_for(d)` go into `warnings`.
  - `FakeAdapter`: its own `session_for`, because fake data ignores holidays (contracts §11.3).
  - No session → `NotATradingDayError`.
- **Sectors:** `data/sectors.csv` + `data/sector_overrides.csv` under `cfg.reference_dir`. The fake broker uses `FakeAdapter.sector_map()`.
- **Ban list:**
  - `fetch_ban_list(cfg.app.ban_list, <data_dir>/cache/ban_list, d)`. It never raises; its `warning` is copied as `ban_list:<warning>`.
  - The fake broker never touches the network and uses `BanList(d, frozenset(), "disabled", None)`.
- **Corporate actions:** `data/corporate_actions.csv`. If the file is missing → `{}` plus the warning `corporate_actions_missing`, so ADR still computes and the gap guard still protects it.
- **History window:** from `d − (adr.window_calendar_days + 7)` to `d − 1`. Fetch equities and current futures in one `sync_daily_history` call with `history.fetch_concurrency`. Each failed key adds `history_fetch_failed:<instrument_key>`. The broker's error text is not copied, since it could echo a URL.
- **`expected_prev_date`:** the previous day that has a session, found by stepping back at most 15 days. This lets Task 13 detect a missing yesterday candle.
- **`run_prepare`:**
  - Builds the adapter with `build_adapter(cfg, env, clock)`; default clock `WallClock()`.
  - Checks `ensure_auth()`; a failure raises `AdapterError("broker login needed: …")`.
  - Opens `HistoryStore(cfg.resolve_path(paths.db_path))`.
  - Always closes the adapter (`aclose` if present), then saves the prepared file.

- [ ] **Step 1: Write the failing tests**

`backend/tests/unit/test_prepare.py`:

```python
import shutil
from dataclasses import replace
from datetime import date, time
from pathlib import Path

import pytest
from typer.testing import CliRunner

from omf.adapters.fake import FakeAdapter
from omf.cli import app
from omf.config.loader import EnvSettings, LoadedConfig, default_config_dir, load_config
from omf.config.schema import PathsConfig
from omf.history.store import HistoryStore
from omf.market_calendar.clock import ManualClock
from omf.prepare import (
    NotATradingDayError,
    PreparedDay,
    load_prepared,
    prepare_day,
    prepared_path,
    previous_session_date,
    save_prepared,
)
from omf.recorder.meta import RecordingMeta
from omf.timeutil import at

D = date(2026, 1, 5)  # Monday; fake data ignores holidays


def fake_config(tmp_path: Path) -> LoadedConfig:
    base = load_config(default_config_dir(), env=EnvSettings(omf_broker="fake"))
    var = tmp_path / "var"
    paths = PathsConfig(data_dir=var, recordings_dir=var / "recordings", db_path=var / "omf.duckdb")
    return replace(base, app=base.app.model_copy(update={"paths": paths}))


async def _prepare(tmp_path: Path) -> tuple[LoadedConfig, FakeAdapter, PreparedDay]:
    cfg = fake_config(tmp_path)
    adapter = FakeAdapter(ManualClock(at(D, time(8, 30))))
    with HistoryStore(tmp_path / "history.duckdb") as store:
        prepared = await prepare_day(adapter, cfg, D, store=store)
    return cfg, adapter, prepared


async def test_prepare_day_builds_universe_and_contexts(tmp_path: Path) -> None:
    _, adapter, prepared = await _prepare(tmp_path)
    symbols = [m.symbol for m in prepared.universe]
    assert symbols == sorted(s.symbol for s in adapter.stocks)
    assert all(m.future is not None and m.future.expiry is not None and m.future.expiry > D for m in prepared.universe)
    assert [m.sector for m in prepared.universe] == [adapter.sector_map()[s] for s in symbols]
    assert set(prepared.day_context) == set(symbols)
    first = prepared.universe[0]
    ctx = prepared.day_context[first.symbol]
    assert ctx.adr is not None and ctx.adr > 0
    friday = await adapter.get_daily_history(first.equity.instrument_key, date(2026, 1, 2), date(2026, 1, 2))
    assert ctx.prev_close == friday[-1].close
    assert ctx.prev_fut_oi is not None
    assert prepared.ban_list.source == "disabled"
    assert prepared.session.open == at(D, time(9, 15))
    assert first.future is not None
    assert prepared.instrument_keys[:2] == [first.equity.instrument_key, first.future.instrument_key]
    assert len(prepared.instrument_keys) == 2 * len(symbols)


async def test_weekend_is_not_a_trading_day(tmp_path: Path) -> None:
    cfg = fake_config(tmp_path)
    adapter = FakeAdapter(ManualClock(at(date(2026, 1, 10), time(8, 30))))
    with HistoryStore(tmp_path / "history.duckdb") as store, pytest.raises(NotATradingDayError):
        await prepare_day(adapter, cfg, date(2026, 1, 10), store=store)


def test_previous_session_date_skips_weekend() -> None:
    adapter = FakeAdapter(ManualClock(at(D, time(8, 30))))
    assert previous_session_date(adapter.session_for, D) == date(2026, 1, 2)
    assert previous_session_date(lambda d: None, D) is None


async def test_save_load_round_trip(tmp_path: Path) -> None:
    cfg, _, prepared = await _prepare(tmp_path)
    path = prepared_path(cfg, D)
    assert path == tmp_path / "var" / "prepared" / "2026-01-05.json"
    save_prepared(path, prepared, at(D, time(8, 31)))
    assert load_prepared(path) == prepared
    assert not list(path.parent.glob("*.tmp"))


async def test_meta_from_prepared(tmp_path: Path) -> None:
    cfg, _, prepared = await _prepare(tmp_path)
    meta = RecordingMeta.from_prepared(prepared, cfg, broker="fake", started_at=at(D, time(9, 0)))
    assert [m.symbol for m in meta.members()] == [m.symbol for m in prepared.universe]
    assert meta.contexts() == dict(prepared.day_context)
    assert meta.grace_seconds == cfg.app.session.engine_delay_seconds
    assert meta.record_ticks is cfg.app.recording.ticks
    assert meta.scoring_config() == cfg.scoring
    assert meta.session_window().open == prepared.session.open
    assert meta.backfilled_until is None


def _copy_config(tmp_path: Path) -> Path:
    config_dir = tmp_path / "config"
    shutil.copytree(default_config_dir(), config_dir)
    return config_dir  # app.yaml paths (../var) now resolve to tmp_path/var; tmp_path/data does not exist


def test_cli_prepare_with_fake_broker(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OMF_BROKER", "fake")
    config_dir = _copy_config(tmp_path)
    result = CliRunner().invoke(app, ["prepare", "--date", "2026-01-05", "--config-dir", str(config_dir)])
    assert result.exit_code == 0, result.output
    assert "Prepared 2026-01-05: 12 stocks" in result.output
    assert (tmp_path / "var" / "prepared" / "2026-01-05.json").is_file()


def test_cli_prepare_rejects_weekend(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OMF_BROKER", "fake")
    config_dir = _copy_config(tmp_path)
    result = CliRunner().invoke(app, ["prepare", "--date", "2026-01-10", "--config-dir", str(config_dir)])
    assert result.exit_code == 1
    assert not (tmp_path / "var" / "prepared" / "2026-01-10.json").exists()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/unit/test_prepare.py -v`
Expected: collection error `ModuleNotFoundError: No module named 'omf.prepare'`.

- [ ] **Step 3: Implement `omf/prepare.py`**

`backend/src/omf/prepare.py`:

```python
"""Pre-market job (spec §5.1, §5.2, §6.1): instruments -> F&O universe -> daily history -> DayContext.

The result is saved to <data_dir>/prepared/YYYY-MM-DD.json. The live session loads it and copies it
into the recording's meta.json, so replay never needs the broker or the history store."""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from omf.adapters.base import AdapterError, MarketDataAdapter
from omf.adapters.factory import build_adapter
from omf.adapters.fake import FakeAdapter
from omf.config.loader import EnvSettings, LoadedConfig
from omf.history.day_context import build_day_context
from omf.history.store import HistoryStore, sync_daily_history
from omf.market_calendar.calendar import SessionWindow, TradingCalendar
from omf.market_calendar.clock import Clock, WallClock
from omf.models import DayContext, UniverseMember
from omf.recorder.records import DayContextRecord, MemberRecord
from omf.reference.ban_list import BanList, BanSource, fetch_ban_list
from omf.reference.corporate_actions import CorporateAction, load_corporate_actions
from omf.reference.sectors import load_sectors
from omf.reference.universe import build_universe
from omf.timeutil import ensure_ist

HISTORY_BUFFER_DAYS = 7
MAX_LOOKBACK_DAYS = 15

SessionLookup = Callable[[date], SessionWindow | None]


class NotATradingDayError(Exception):
    """The requested date has no session (weekend, holiday, or a date the calendar rules out)."""


@dataclass(frozen=True, slots=True)
class PreparedDay:
    session_date: date
    session: SessionWindow
    universe: tuple[UniverseMember, ...]
    day_context: Mapping[str, DayContext]
    ban_list: BanList
    warnings: tuple[str, ...]

    @property
    def instrument_keys(self) -> list[str]:
        keys: list[str] = []
        for member in self.universe:
            keys.append(member.equity.instrument_key)
            if member.future is not None:
                keys.append(member.future.instrument_key)
        return keys


def previous_session_date(session_for: SessionLookup, d: date) -> date | None:
    day = d
    for _ in range(MAX_LOOKBACK_DAYS):
        day -= timedelta(days=1)
        if session_for(day) is not None:
            return day
    return None


def _session_lookup(adapter: MarketDataAdapter, cfg: LoadedConfig) -> SessionLookup:
    if isinstance(adapter, FakeAdapter):
        return adapter.session_for  # fake data ignores holidays (contracts §11.3)
    return TradingCalendar(cfg.calendar, cfg.app.session).session_for


def _data_dir(cfg: LoadedConfig) -> Path:
    return cfg.resolve_path(cfg.app.paths.data_dir)


def _load_actions(cfg: LoadedConfig, warnings: list[str]) -> dict[str, tuple[CorporateAction, ...]]:
    path = cfg.reference_dir / "corporate_actions.csv"
    if not path.is_file():
        warnings.append("corporate_actions_missing")
        return {}
    return load_corporate_actions(path)


async def prepare_day(
    adapter: MarketDataAdapter,
    cfg: LoadedConfig,
    session_date: date,
    *,
    store: HistoryStore,
    sectors: Mapping[str, str] | None = None,
    ban_list: BanList | None = None,
    refresh_history: bool = False,
) -> PreparedDay:
    session_for = _session_lookup(adapter, cfg)
    session = session_for(session_date)
    if session is None:
        raise NotATradingDayError(f"{session_date.isoformat()} is not a trading day")
    fake = isinstance(adapter, FakeAdapter)
    warnings: list[str] = []
    if not fake:
        warnings.extend(TradingCalendar(cfg.calendar, cfg.app.session).warnings_for(session_date))

    if sectors is None:
        if isinstance(adapter, FakeAdapter):
            sectors = adapter.sector_map()
        else:
            ref = cfg.reference_dir
            sectors = load_sectors(ref / "sectors.csv", ref / "sector_overrides.csv")
    if ban_list is None:
        if fake:
            ban_list = BanList(session_date, frozenset(), "disabled", None)
        else:
            ban_list = await fetch_ban_list(cfg.app.ban_list, _data_dir(cfg) / "cache" / "ban_list", session_date)
    if ban_list.warning:
        warnings.append(f"ban_list:{ban_list.warning}")

    built = build_universe(
        await adapter.get_instruments(),
        session_date,
        sectors=sectors,
        banned=ban_list.symbols,
        rollover=cfg.scoring.oi.rollover,
    )
    warnings.extend(built.warnings)
    actions = _load_actions(cfg, warnings)

    start = session_date - timedelta(days=cfg.scoring.adr.window_calendar_days + HISTORY_BUFFER_DAYS)
    end = session_date - timedelta(days=1)
    keys: list[str] = []
    for member in built.members:
        keys.append(member.equity.instrument_key)
        if member.future is not None:
            keys.append(member.future.instrument_key)
    report = await sync_daily_history(
        store, adapter, keys, start, end, concurrency=cfg.app.history.fetch_concurrency, refresh=refresh_history
    )
    warnings.extend(f"history_fetch_failed:{key}" for key in sorted(report.failed))

    expected_prev = previous_session_date(session_for, session_date)
    contexts: dict[str, DayContext] = {}
    for member in built.members:
        future_daily = (
            store.get_daily(member.future.instrument_key, start, end) if member.future is not None else []
        )
        contexts[member.symbol] = build_day_context(
            member.symbol,
            session_date,
            equity_daily=store.get_daily(member.equity.instrument_key, start, end),
            future_daily=future_daily,
            adr_config=cfg.scoring.adr,
            actions=actions.get(member.symbol, ()),
            expected_prev_date=expected_prev,
        )
    return PreparedDay(
        session_date=session_date,
        session=session,
        universe=tuple(built.members),
        day_context=contexts,
        ban_list=ban_list,
        warnings=tuple(warnings),
    )


# --------------------------------------------------------------------------- persistence


class PreparedDayFile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    format_version: Literal[1] = 1
    prepared_at: datetime
    session_date: date
    session_open: datetime
    session_close: datetime
    session_pre_open: datetime | None
    session_name: str
    universe: list[MemberRecord]
    day_context: list[DayContextRecord]
    ban_trade_date: date
    ban_symbols: list[str]
    ban_source: BanSource
    ban_warning: str | None
    warnings: list[str]


def prepared_path(cfg: LoadedConfig, d: date) -> Path:
    return _data_dir(cfg) / "prepared" / f"{d.isoformat()}.json"


def save_prepared(path: Path, prepared: PreparedDay, prepared_at: datetime) -> None:
    session = prepared.session
    record = PreparedDayFile(
        prepared_at=prepared_at,
        session_date=prepared.session_date,
        session_open=session.open,
        session_close=session.close,
        session_pre_open=session.pre_open_start,
        session_name=session.name,
        universe=[MemberRecord.of(m) for m in prepared.universe],
        day_context=[DayContextRecord.of(prepared.day_context[m.symbol]) for m in prepared.universe],
        ban_trade_date=prepared.ban_list.trade_date,
        ban_symbols=sorted(prepared.ban_list.symbols),
        ban_source=prepared.ban_list.source,
        ban_warning=prepared.ban_list.warning,
        warnings=list(prepared.warnings),
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(record.model_dump_json(indent=2), encoding="utf-8")
    os.replace(tmp, path)


def load_prepared(path: Path) -> PreparedDay:
    record = PreparedDayFile.model_validate_json(path.read_text(encoding="utf-8"))
    pre_open = ensure_ist(record.session_pre_open) if record.session_pre_open is not None else None
    session = SessionWindow(
        record.session_date, ensure_ist(record.session_open), ensure_ist(record.session_close), pre_open,
        record.session_name,
    )
    return PreparedDay(
        session_date=record.session_date,
        session=session,
        universe=tuple(m.to_model() for m in record.universe),
        day_context={c.symbol: c.to_model() for c in record.day_context},
        ban_list=BanList(record.ban_trade_date, frozenset(record.ban_symbols), record.ban_source, record.ban_warning),
        warnings=tuple(record.warnings),
    )


# --------------------------------------------------------------------------- entry point


async def run_prepare(
    cfg: LoadedConfig,
    env: EnvSettings,
    session_date: date,
    *,
    refresh_history: bool = False,
    clock: Clock | None = None,
) -> tuple[PreparedDay, Path]:
    clock = clock if clock is not None else WallClock()
    adapter = build_adapter(cfg, env, clock)
    db_path = cfg.resolve_path(cfg.app.paths.db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        status = await adapter.ensure_auth()
        if not status.ok:
            raise AdapterError(f"broker login needed: {status.message}")
        with HistoryStore(db_path) as store:
            prepared = await prepare_day(adapter, cfg, session_date, store=store, refresh_history=refresh_history)
    finally:
        aclose = getattr(adapter, "aclose", None)
        if aclose is not None:
            await aclose()
    path = prepared_path(cfg, session_date)
    save_prepared(path, prepared, clock.now())
    return prepared, path
```

- [ ] **Step 4: Add `RecordingMeta.from_prepared`**

In `backend/src/omf/recorder/meta.py`, add these imports below the existing ones:

```python
from typing import TYPE_CHECKING

from omf import __version__

if TYPE_CHECKING:
    from omf.config.loader import LoadedConfig
    from omf.prepare import PreparedDay
```

Add this method to `RecordingMeta`, after `scoring_config`. The imports are type-only because `omf.prepare` imports the recorder package, so a runtime import here would be circular:

```python
    @classmethod
    def from_prepared(
        cls,
        prepared: PreparedDay,
        cfg: LoadedConfig,
        *,
        broker: str,
        started_at: datetime,
        app_version: str = __version__,
    ) -> RecordingMeta:
        session = prepared.session
        return cls(
            session_date=prepared.session_date,
            session_open=session.open,
            session_close=session.close,
            session_name=session.name,
            grace_seconds=cfg.app.session.engine_delay_seconds,
            broker=broker,
            app_version=app_version,
            scoring_hash=cfg.scoring_hash,
            app_hash=cfg.app_hash,
            scoring=cfg.scoring.model_dump(mode="json"),
            universe=[MemberRecord.of(m) for m in prepared.universe],
            day_context=[DayContextRecord.of(prepared.day_context[m.symbol]) for m in prepared.universe],
            ban_list_source=prepared.ban_list.source,
            started_at=started_at,
            record_ticks=cfg.app.recording.ticks,
            warnings=list(prepared.warnings),
        )
```

- [ ] **Step 5: Add the `prepare` CLI command**

In `backend/src/omf/cli.py`, add these imports alongside the existing ones (keep ruff's import sorting):

```python
import asyncio
from datetime import date

from omf.adapters.base import AdapterError
from omf.config.loader import load_env
from omf.prepare import NotATradingDayError, run_prepare
from omf.timeutil import now_ist
```

Then add the command after the existing ones:

```python
@app.command()
def prepare(
    config_dir: ConfigDirOption = None,
    session_date: Annotated[
        str | None, typer.Option("--date", help="Session date YYYY-MM-DD (default: today, IST).")
    ] = None,
    refresh_history: Annotated[
        bool, typer.Option("--refresh-history", help="Re-download the whole daily-history window.")
    ] = False,
) -> None:
    """Pre-market job: F&O universe, daily history, ADR and day context for one session."""
    try:
        d = date.fromisoformat(session_date) if session_date else now_ist().date()
    except ValueError:
        raise typer.BadParameter("--date must be YYYY-MM-DD") from None
    try:
        env = load_env()
        cfg = load_config(config_dir, env)
        prepared, path = asyncio.run(run_prepare(cfg, env, d, refresh_history=refresh_history))
    except (ConfigError, NotATradingDayError, AdapterError) as exc:
        typer.echo(f"ERROR: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    no_adr = sum(1 for ctx in prepared.day_context.values() if ctx.adr is None)
    typer.echo(f"Prepared {d.isoformat()}: {len(prepared.universe)} stocks, {no_adr} without ADR, wrote {path}")
    for warning in prepared.warnings:
        typer.echo(f"WARNING: {warning}", err=True)
```

`Annotated` is already imported in `cli.py` for `ConfigDirOption` (Plan 01 Task 3). If ruff reports it missing, add `from typing import Annotated`.

- [ ] **Step 6: Run tests and checks**

```bash
uv run pytest tests/unit/test_prepare.py tests/unit/recorder -v
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
Expected: 7 tests in `test_prepare.py` pass, the recorder tests still pass, and the full suite is green. ruff and mypy are clean.

- [ ] **Step 7: Manual check (real broker, optional, market data stays local)**

With `UPSTOX_ANALYTICS_TOKEN` set (see `docs/setup/upstox.md`), run from `backend/`:

```bash
uv run omf prepare
```
Expected:
- A line like `Prepared 2026-10-15: <n> stocks, <k> without ADR, wrote …/var/prepared/2026-10-15.json`.
- `<n>` is the current NSE F&O stock count (roughly 180–230).
- `<k>` should be small; it covers newly listed names with fewer than `min_sessions` sessions.
- Any `WARNING:` lines name the ban list, the calendar year, or failed history keys.

Never commit `var/`.

- [ ] **Step 8: Commit**

```bash
git add backend/src/omf/prepare.py backend/src/omf/recorder/meta.py backend/src/omf/cli.py backend/tests/unit/test_prepare.py
git commit -m "feat(prepare): pre-market job building universe, history and DayContext; omf prepare CLI"
```

---
### Task 18: Record → replay integration tests (spec Phase 1 done-criterion)

**Files:**
- Create: `backend/tests/integration/__init__.py` (empty), `backend/tests/integration/test_record_replay.py`

**Interfaces:**
- Consumes:
  - This plan: `CandleBuilder` (Task 9), `backfill_intraday`/`Backfill` (Task 10), `HistoryStore` (Task 11), `RecordingMeta.from_prepared` (Task 17), `RecordingWriter` (Task 15), `ReplaySource` (Task 16), `prepare_day`/`PreparedDay` (Task 17).
  - Plan 02: `aggregate_5m`.
  - Plan 01: `FakeAdapter`, `ManualClock`, `load_config`, `default_config_dir`, `EnvSettings`, `PathsConfig`, `at`, `SESSION_DATE`.
- Produces: no new code. These tests pin the contract Plan 04's runners rely on. The loop in `_record_live` / `_replay` **is** the driver rule from this plan's interface list (`advance(tick.received_ts)` → `on_tick(tick)` → record the returned tick; finish with `advance(end + grace)`), which Plan 04 implements inside `SessionRunner`.

What these tests prove:
1. A recorded session replays to **byte-identical** 1-minute candles, and to identical 5-minute candles via `aggregate_5m`. This is spec Phase 1: "replaying it reproduces identical 1m/5m candles".
2. Streamed ticks rebuild the broker's own 1-minute candles. This checks the volume and open/close rules end to end.
3. Review Focus 3: starting at 09:47:30, backfilling 09:15–09:46 and streaming from 09:47 gives exactly the full-day candles. It produces no duplicate `(key, ts)` and no double-counted volume in the first streamed minute, and the mid-session recording also replays identically.
4. With `recording.ticks: false`, replay has no ticks, and `recorded_candles()` still equals the live candles (Plan 04's 1-minute fallback).

- [ ] **Step 1: Write the tests**

`backend/tests/integration/test_record_replay.py`:

```python
"""Phase 1 acceptance: record a synthetic session, replay it, get identical candles."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from pathlib import Path

from omf.adapters.fake import FakeAdapter
from omf.candles.aggregate import aggregate_5m
from omf.candles.backfill import Backfill, backfill_intraday
from omf.candles.builder import CandleBuilder
from omf.config.loader import EnvSettings, LoadedConfig, default_config_dir, load_config
from omf.config.schema import PathsConfig
from omf.history.store import HistoryStore
from omf.market_calendar.clock import ManualClock
from omf.models import Candle, Tick
from omf.prepare import PreparedDay, prepare_day
from omf.recorder.meta import RecordingMeta
from omf.recorder.replay import ReplaySource
from omf.recorder.writer import RecordingWriter
from omf.timeutil import at
from tests.fixtures.synthetic import SESSION_DATE

D = SESSION_DATE
END = at(D, time(10, 15))  # stream_until: one hour of session keeps the test fast


def _key(c: Candle) -> tuple[datetime, str]:
    return (c.ts, c.instrument_key)


def _config(tmp_path: Path) -> LoadedConfig:
    base = load_config(default_config_dir(), env=EnvSettings(omf_broker="fake"))
    var = tmp_path / "var"
    paths = PathsConfig(data_dir=var, recordings_dir=var / "recordings", db_path=var / "omf.duckdb")
    return replace(base, app=base.app.model_copy(update={"paths": paths}))


async def _prepare(tmp_path: Path, adapter: FakeAdapter, cfg: LoadedConfig) -> PreparedDay:
    with HistoryStore(tmp_path / "history.duckdb") as store:
        return await prepare_day(adapter, cfg, D, store=store)


async def _record_live(
    adapter: FakeAdapter,
    prepared: PreparedDay,
    cfg: LoadedConfig,
    recordings_dir: Path,
    *,
    started_at: datetime,
    backfill: Backfill | None = None,
) -> list[Candle]:
    """What Plan 04's LiveSession does, minus the engine: seed, stream, build, record."""
    meta = RecordingMeta.from_prepared(prepared, cfg, broker="fake", started_at=started_at)
    builder = CandleBuilder(prepared.session, meta.grace_seconds)
    candles: list[Candle] = []
    with RecordingWriter(recordings_dir, meta, flush_interval_seconds=60) as writer:
        if backfill is not None:
            seeded = backfill.all_candles()
            builder.seed(seeded, until=backfill.until)
            writer.update_meta(backfilled_until=backfill.until)
            candles.extend(seeded)
        async for event in adapter.stream(prepared.instrument_keys):
            if not isinstance(event, Tick):
                continue
            candles.extend(builder.advance(event.received_ts))
            accepted = builder.on_tick(event)
            writer.write_ticks([accepted])
            writer.maybe_flush(accepted.received_ts)
        candles.extend(builder.advance(END + timedelta(seconds=meta.grace_seconds)))
        writer.write_candles(candles)
    return sorted(candles, key=_key)


def _replay(recordings_dir: Path) -> list[Candle]:
    """What Plan 04's ReplaySession does, minus the engine."""
    source = ReplaySource.for_date(recordings_dir, D)
    builder = CandleBuilder(source.meta.session_window(), source.meta.grace_seconds)
    seeded = source.seed_candles()
    builder.seed(seeded, until=source.meta.backfilled_until)
    candles = list(seeded)
    for tick in source.ticks():
        candles.extend(builder.advance(tick.received_ts))
        builder.on_tick(tick)
    candles.extend(builder.advance(END + timedelta(seconds=source.meta.grace_seconds)))
    return sorted(candles, key=_key)


def _five_minute(candles: Sequence[Candle]) -> dict[str, list[Candle]]:
    by_key: dict[str, list[Candle]] = defaultdict(list)
    for candle in candles:
        by_key[candle.instrument_key].append(candle)
    return {key: aggregate_5m(series, END) for key, series in sorted(by_key.items())}


def _ohlcv(candles: Sequence[Candle]) -> list[tuple[datetime, float, float, float, float, int]]:
    return [(c.ts, c.open, c.high, c.low, c.close, c.volume) for c in candles]


async def test_recorded_session_replays_to_identical_candles(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    clock = ManualClock(at(D, time(9, 15)))
    adapter = FakeAdapter(clock, stream_until=time(10, 15))
    prepared = await _prepare(tmp_path, adapter, cfg)
    recordings = tmp_path / "recordings"

    live = await _record_live(adapter, prepared, cfg, recordings, started_at=clock.now())
    assert len(live) == 60 * len(prepared.instrument_keys)  # every key, every minute 09:15..10:14

    replayed = _replay(recordings)
    assert replayed == live
    assert ReplaySource.for_date(recordings, D).recorded_candles() == live
    assert _five_minute(replayed) == _five_minute(live)
    assert all(len(series) == 12 for series in _five_minute(live).values())  # 09:15..10:10 buckets

    clock.set(END)  # the broker's own 1m candles for the same hour
    for key in prepared.instrument_keys[:4]:  # two equities and their futures
        ours = [c for c in live if c.instrument_key == key]
        broker = [c for c in await adapter.get_intraday_history(key) if c.ts < END]
        assert _ohlcv(ours) == _ohlcv(broker)


async def test_mid_session_start_matches_full_day(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    full_clock = ManualClock(at(D, time(9, 15)))
    full_adapter = FakeAdapter(full_clock, stream_until=time(10, 15))
    prepared = await _prepare(tmp_path, full_adapter, cfg)
    full = await _record_live(full_adapter, prepared, cfg, tmp_path / "full", started_at=full_clock.now())

    mid_clock = ManualClock(at(D, time(9, 47, 30)))
    mid_adapter = FakeAdapter(mid_clock, stream_until=time(10, 15))
    backfill = await backfill_intraday(mid_adapter, prepared.instrument_keys, mid_clock.now(), prepared.session)
    assert backfill.until == at(D, time(9, 47))
    assert backfill.failed == {}
    mid = await _record_live(
        mid_adapter, prepared, cfg, tmp_path / "mid", started_at=mid_clock.now(), backfill=backfill
    )

    assert len({_key(c) for c in mid}) == len(mid)  # no duplicate (key, minute)
    assert mid == full  # includes volume of 09:47, the first streamed minute

    source = ReplaySource.for_date(tmp_path / "mid", D)
    assert source.meta.backfilled_until == at(D, time(9, 47))
    assert len(source.seed_candles()) == 32 * len(prepared.instrument_keys)  # 09:15..09:46
    assert _replay(tmp_path / "mid") == full


async def test_replay_without_ticks_falls_back_to_recorded_candles(tmp_path: Path) -> None:
    cfg = _config(tmp_path)
    cfg = replace(cfg, app=cfg.app.model_copy(update={"recording": cfg.app.recording.model_copy(update={"ticks": False})}))
    clock = ManualClock(at(D, time(9, 15)))
    adapter = FakeAdapter(clock, stream_until=time(9, 30))
    prepared = await _prepare(tmp_path, adapter, cfg)
    recordings = tmp_path / "recordings"
    live = await _record_live(adapter, prepared, cfg, recordings, started_at=clock.now())
    live = [c for c in live if c.ts < at(D, time(9, 30))]

    source = ReplaySource.for_date(recordings, D)
    assert source.has_ticks() is False
    assert list(source.ticks()) == []
    assert source.recorded_candles() == live
    assert source.minutes() == 15


def test_session_date_is_a_fake_trading_day() -> None:
    assert D == date(2026, 1, 5) and D.weekday() == 0  # guards the fixture assumption used above
```

`_record_live` in the third test advances to `END` (10:15) while the stream stops at 09:30. Only buckets that received ticks become candles (Task 9 rule 8), so `live` already holds just 09:15–09:29. The filter is a no-op kept for clarity.

- [ ] **Step 2: Run the tests**

Run: `uv run pytest tests/integration -v`
Expected: 4 passed. They should pass straight away, because Tasks 9–17 already implement the behaviour; this task adds acceptance coverage, not new code.

If `test_mid_session_start_matches_full_day` fails only on the 09:47 volume, the vtt baseline from `seed()` is wrong (Task 9 rule 7). If it fails on duplicates, `seed(until=…)` is not marking backfilled minutes late (Task 9 rule 4). Fix those in Task 9's code and add a unit test there. Do not loosen this test.

- [ ] **Step 3: Full gate**

```bash
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run mypy
```
Expected: the whole suite is green; ruff and mypy are clean.

- [ ] **Step 4: Commit**

```bash
git add backend/tests/integration
git commit -m "test(pipeline): record/replay and mid-session backfill produce identical candles"
```

---

## Self-review

**Spec coverage:**

| Spec / contract item | Task |
|---|---|
| §6.1 Upstox: auth, analytics token, OAuth, 03:30 expiry, token precedence (§11.5) | 2, 3, 8 |
| Instruments, F&O universe, current-month future, rollover, ban flag, sector join (§5.1) | 4, 17 |
| Daily history (≈50 calendar days), intraday backfill, rate limits + retries | 1, 3, 5, 10, 11 |
| V3 feed: authorize, binary subscribe, protobuf, reconnect with a fresh URL, >1500-key split | 6, 7 |
| Candle builder: grace, late ticks, pre-open ignored, vtt volume, OI, backfill seed (§6.2, §4) | 9, 10 |
| ADR: window, method, min_sessions, corporate actions, gap guard (§5.2) | 12 |
| DayContext: prev close/high/low, prev future close/OI | 13 |
| Recorder: tick parts, candles_1m, meta.json, snapshots.jsonl, crash safety (§6.4) | 14, 15 |
| Replay source through the identical builder path | 16, 18 |
| `omf prepare` (contracts §11.1) | 17 |
| Phase 1 done-criteria: identical 1m/5m candles on replay; mid-session backfill | 18 |
| Edge cases §9.4: holidays (calendar warnings), pre-open, rollover, universe refresh, ban list, corporate actions, feed gaps, token expiry | 4, 7, 9, 12, 17 |

**Unverified Upstox facts.** Each has a Verify step with its decision rule:
- whether the analytics token authorizes the V3 market feed (Task 8 script)
- the proto message names (Task 6)
- whether daily candles are adjusted for corporate actions (Task 12)
- the instrument-file fields (Task 4)
- the NSE ban-list URL (Plan 01 Task 8)

**Placeholders:** none. Every code step has complete code. Two Manual steps (Task 8 script, Task 17 Step 7) need a real token and are optional.

**Type consistency:** the header's "Interfaces produced" was corrected in Task 15/16/17 to match the code:
- `RecordingWriter` has no `record_ticks` argument.
- `ReplaySource` adds `.paths` and `.minutes()`.
- `run_prepare` takes an optional `clock`.
- `RecordingMeta.from_prepared` exists.

`PreparedDay.universe` is a `tuple[UniverseMember, ...]` and `day_context` a `Mapping[str, DayContext]`. Plan 04 should treat them as read-only.

**Review Focus coverage:**
1. Task 7 `test_reconnects_with_fresh_authorize_url`
2. Task 9 `test_returned_ticks_replay_identically`, `test_shuffle_within_minute_gives_identical_candles`
3. Task 18 `test_mid_session_start_matches_full_day`
4. Task 12 `test_unlisted_split_gap_truncates_window`, Task 13 `test_missing_previous_session_blanks_prev_values`
5. Task 15 `test_restart_same_day_keeps_candles_and_cleans_tmp`, Task 16 `test_truncated_last_snapshot_line_is_skipped`, `test_tmp_parts_are_ignored`
