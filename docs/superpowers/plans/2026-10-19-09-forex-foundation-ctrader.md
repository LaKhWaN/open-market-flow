# Forex Foundation + cTrader OAuth Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run the existing engine on forex: a self-hosted Open Market Flow instance that logs in to a customer's cTrader account with OAuth (read-only) and shows a live forex board end to end.

**Architecture:** A market is a config directory. `config/forex/` selects forex market time (New York + 7 h, so the forex day is 00:00–24:00 Monday–Friday and the existing per-date session model holds), 5-decimal prices, a 29-symbol universe and the new `ctrader` broker. A new `omf.adapters.ctrader` package speaks Spotware's Protobuf protocol over secure WebSocket, handles OAuth and token refresh, and implements the existing `MarketDataAdapter` protocol, so prepare, live, recording and replay are reused. NSE/Upstox behaviour is unchanged.

**Tech Stack:** Python 3.12, FastAPI, protobuf 7 + grpcio-tools, websockets, httpx, pydantic 2, DuckDB/Parquet; React 19 + TypeScript (frontend touches only formatting and settings).

**Spec:** `docs/superpowers/specs/2026-10-19-forex-launch.md`

## Global Constraints

- NSE behaviour must not change: the full existing backend suite (`uv run pytest`), frontend suite (`npm test`), Playwright e2e and `omf methodology --check` stay green after every task.
- cTrader OAuth scope is exactly `accounts` (read-only). No code path may send an order, position or trading message.
- cTrader endpoints: `wss://demo.ctraderapi.com:5035` and `wss://live.ctraderapi.com:5035`; authorization URL `https://id.ctrader.com/my/settings/openapi/grantingaccess/`; token URL `https://openapi.ctrader.com/apps/token`.
- Price scale: relative prices ÷ `100000`, then rounded to the symbol's `digits`.
- Rate limits: at most 50 requests/s per connection, 5/s for historical (trendbar) requests.
- Forex market time zone id: `"FX"` = America/New_York + 7 h. UI display time zone for forex: `America/New_York`.
- Forex universe (exact names, in this order): `EURUSD GBPUSD USDJPY USDCHF AUDUSD USDCAD NZDUSD EURGBP EURJPY EURCHF EURAUD EURCAD EURNZD GBPJPY GBPCHF GBPAUD GBPCAD GBPNZD AUDJPY AUDCHF AUDCAD AUDNZD NZDJPY NZDCHF NZDCAD CADJPY CADCHF CHFJPY XAUUSD`.
- Forex instrument keys are `FX|<SYMBOL>` (e.g. `FX|EURUSD`); `segment="FX"`, `instrument_type="SPOT"`.
- Secrets (client secret, access/refresh tokens) never appear in logs, errors or API responses; token file mode `0600`, written atomically.
- Spotware protos vendored unchanged from `spotware/openapi-proto-messages` at commit `3fd8bddfbe0c` (MIT); generated code is excluded from ruff/mypy like the Upstox proto.
- Wording guard rules apply to all new UI text (no buy/sell/target/recommend/sure-shot/institution).
- Commit after each task with the message given; end commit messages with the `Co-Authored-By` trailer in use on this repo.

## Review Focus

1. **US daylight-saving changes** (2026-03-08, 2026-11-01): the forex day must still start at 17:00 New York, i.e. 00:00 market time, on both sides of the change. → Task 1 test `test_fx_day_starts_at_new_york_close_across_dst`.
2. **Weekend:** from Friday 17:00 to Sunday 17:00 New York the feed is silent; the badge must read MARKET CLOSED with Friday's closing board, never STALE. → Task 2 test `test_forex_weekend_is_closed_not_stale`.
3. **Access token expired or revoked mid-session** (30-day expiry, or `ProtoOAAccountsTokenInvalidatedEvent`): refresh once with the refresh token and reconnect; if refresh fails, status says "log in again" and the stream reports `disconnected`, without crashing the session. → Task 8 tests `test_expired_token_is_refreshed_before_connect` and `test_token_invalidated_event_triggers_refresh_and_reconnect`.
4. **Spot events with only `bid` or only `ask`** (both fields are optional): keep the last known other side; never emit a tick whose price is computed from a missing side. → Task 8 test `test_spot_with_one_side_uses_last_known_other_side`.
5. **Broker without some symbols** (no XAUUSD, or suffixed names like `EURUSD.r`): build the universe from exact matches, warn listing the missing symbols, and keep running. → Task 4 test `test_fx_universe_warns_about_missing_symbols` and Task 8 test `test_instruments_match_exact_names_only`.

---

## File structure

| Path | Responsibility |
|---|---|
| `backend/src/omf/timeutil.py` (modify) | Market time zone state (`market_tz`, `set_market_tz`), `FX` tzinfo; helpers read it at call time |
| `backend/src/omf/market.py` (create) | `apply_market(app)`: sets time zone and price digits for the process |
| `backend/src/omf/config/schema.py`, `loader.py` (modify) | `MarketConfig.kind/symbols/price_digits/display_timezone`, `SessionConfig.timezone` + `prepare_lead_minutes`, `BrokerConfig` `ctrader` + `environment`, non-negative quality weights, cTrader env vars |
| `config/forex/{app,scoring,calendar}.yaml` (create) | The forex market |
| `backend/src/omf/engine/types.py`, `breadth.py`, `explain.py`, `flow.py`; `runtime/quotes.py`, `engine_host.py`, `live.py` (modify) | Price precision, session length, wake time |
| `backend/src/omf/recorder/arrow.py` (modify) | Store timestamps in UTC |
| `backend/src/omf/models.py`, `reference/universe.py`, `prepare.py` (modify) | `FX`/`SPOT` literals, `build_fx_universe`, forex branch of prepare |
| `backend/src/omf/adapters/ctrader/proto/` (create) | Vendored protos, generated `_pb2`, README |
| `backend/src/omf/adapters/ctrader/codec.py` | Frame encode/decode, price scaling, trendbar → `Candle` |
| `backend/src/omf/adapters/ctrader/connection.py` | WebSocket client: request/response by `clientMsgId`, events, heartbeat, rate limits, errors |
| `backend/src/omf/adapters/ctrader/auth.py`, `tokens.py` | OAuth URLs, code exchange, refresh; token store |
| `backend/src/omf/adapters/ctrader/adapter.py` | `CTraderAdapter` (protocol + `MinuteHistory`) |
| `backend/src/omf/adapters/factory.py`, `api/routes_broker.py`, `api/routes_meta.py`, `api/schemas.py` (modify) | Broker selection, OAuth routes per broker, `GET /api/market` |
| `backend/tests/adapters/ctrader/fake_server.py` (create) | In-process fake cTrader server for tests |
| `frontend/src/lib/format.ts`, `features/flow/theme.ts`, `features/flow/session.ts`, `App.tsx`, `pages/SettingsPage.tsx`, `api/*` (modify) | Display digits, time zone, session length; cTrader login button |
| `docs/setup/ctrader.md`, `compose.forex.yaml`, `README.md`, `NOTICE` | Setup and licences |

---

### Task 1: Market time zone and FX time

**Files:**
- Modify: `backend/src/omf/timeutil.py`
- Modify: `backend/src/omf/recorder/arrow.py` (timestamps stored as UTC)
- Modify: `backend/tests/adapters/conformance.py:38-40` (`_aware_ist` → `_aware_market`)
- Modify: `backend/tests/conftest.py` (autouse reset of market time zone)
- Test: `backend/tests/unit/test_market_time.py`

**Interfaces:**
- Produces: `FX: tzinfo` (singleton of `FxTime`), `market_tz() -> tzinfo`, `set_market_tz(tz: tzinfo) -> None` in `omf.timeutil`. Existing helpers `now_ist`, `ensure_ist`, `at`, `floor_minute`, `floor_5m`, `from_epoch_ms` keep their names and now use `market_tz()`. `IST` stays the literal Asia/Kolkata zone (Upstox's 03:30 expiry still uses it).

- [ ] **Step 1: Write the failing tests** in `backend/tests/unit/test_market_time.py`

```python
from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from omf.timeutil import FX, IST, at, ensure_ist, market_tz, set_market_tz


def test_fx_day_starts_at_new_york_close_across_dst() -> None:
    # 17:00 New York = 00:00 FX on both sides of the US DST changes (EDT = UTC-4, EST = UTC-5).
    assert datetime(2026, 7, 15, 21, 0, tzinfo=UTC).astimezone(FX) == datetime(2026, 7, 16, 0, 0, tzinfo=FX)
    assert datetime(2026, 1, 15, 22, 0, tzinfo=UTC).astimezone(FX) == datetime(2026, 1, 16, 0, 0, tzinfo=FX)
    for d in (date(2026, 3, 6), date(2026, 3, 9), date(2026, 10, 30), date(2026, 11, 2)):
        ny = datetime.combine(d, time(0, 0), tzinfo=FX).astimezone(ZoneInfo("America/New_York"))
        assert (ny.hour, ny.minute) == (17, 0)


def test_fx_round_trips_through_utc() -> None:
    dt = datetime(2026, 11, 2, 9, 30, tzinfo=FX)
    assert dt.astimezone(UTC).astimezone(FX) == dt
    assert FX.tzname(dt) == "FX"


def test_helpers_follow_the_market_time_zone() -> None:
    assert market_tz() is IST
    set_market_tz(FX)
    try:
        assert at(date(2026, 7, 16), time(0, 0)).utcoffset() == datetime(2026, 7, 16, tzinfo=FX).utcoffset()
        assert ensure_ist(datetime(2026, 7, 15, 21, 0, tzinfo=UTC)).hour == 0
    finally:
        set_market_tz(IST)


def test_naive_datetimes_are_still_rejected() -> None:
    with pytest.raises(ValueError):
        ensure_ist(datetime(2026, 1, 1))
```

- [ ] **Step 2: Run** `cd backend && uv run pytest tests/unit/test_market_time.py -v` — Expected: FAIL with `ImportError: cannot import name 'FX'`.

- [ ] **Step 3: Implement in `backend/src/omf/timeutil.py`**: module state `_market_tz: tzinfo = IST`; `market_tz()`, `set_market_tz(tz)`; helpers use `market_tz()`; module docstring says "market time (IST for NSE, FX for forex)". `FxTime` is the one algorithm the signature doesn't determine:

```python
class FxTime(tzinfo):
    """Forex market time: New York + 7 h, so the 17:00 New York rollover is 00:00."""

    _NY = ZoneInfo("America/New_York")
    _SHIFT = timedelta(hours=7)

    def utcoffset(self, dt: datetime | None) -> timedelta | None:
        if dt is None:
            return None
        ny_wall = dt.replace(tzinfo=None) - self._SHIFT
        return self._NY.utcoffset(ny_wall) + self._SHIFT  # type: ignore[operator]

    def dst(self, dt: datetime | None) -> timedelta | None:
        return None if dt is None else self._NY.dst(dt.replace(tzinfo=None) - self._SHIFT)

    def tzname(self, dt: datetime | None) -> str:
        return "FX"

    def fromutc(self, dt: datetime) -> datetime:
        ny = dt.replace(tzinfo=UTC).astimezone(self._NY)
        return (ny.replace(tzinfo=None) + self._SHIFT).replace(tzinfo=self)


FX = FxTime()
```

- [ ] **Step 4: Store Parquet timestamps as UTC** in `backend/src/omf/recorder/arrow.py`: `pa.timestamp("us", tz="UTC")`; values read back go through `ensure_ist` (market time). Old recordings written with `tz="Asia/Kolkata"` still read correctly because instants convert. Add test `test_old_kolkata_recordings_still_read` in `backend/tests/unit/recorder/` that writes a table with the old Kolkata schema and reads it back equal.

- [ ] **Step 5: Conformance + test isolation.** Rename `_aware_ist` → `_aware_market`, asserting `value.utcoffset() == value.astimezone(market_tz()).utcoffset()` and `value.tzinfo is not None`. In `backend/tests/conftest.py` add an autouse fixture that calls `set_market_tz(IST)` after each test.

- [ ] **Step 6: Run** `uv run pytest -q` — Expected: all pass (NSE unchanged).

- [ ] **Step 7: Commit** `feat(time): configurable market time zone with forex FX time (New York + 7h); store Parquet timestamps as UTC`

---

### Task 2: Market profile config and the forex market

**Files:**
- Modify: `backend/src/omf/config/schema.py` (`SessionConfig`, `CalendarConfig`, `BrokerConfig`, `MarketConfig`, `QualityWeights`)
- Modify: `backend/src/omf/config/loader.py` (`EnvSettings`, `_cross_check`, call `apply_market`)
- Create: `backend/src/omf/market.py`
- Modify: `backend/src/omf/runtime/live.py:47,221` (wake time from `prepare_lead_minutes`)
- Create: `config/forex/app.yaml`, `config/forex/scoring.yaml`, `config/forex/calendar.yaml`
- Test: `backend/tests/unit/test_market_config.py`

**Interfaces:**
- Consumes: `FX`, `set_market_tz` (Task 1).
- Produces:
  - `SessionConfig.timezone: Literal["Asia/Kolkata", "FX"]`, `SessionConfig.prepare_lead_minutes: int` (default 30, range −15..120; wake = session open − lead).
  - `CalendarConfig.timezone: Literal["Asia/Kolkata", "FX"]`; `_cross_check` also requires `app.session.timezone == calendar.timezone`.
  - `BrokerConfig.name: Literal["upstox", "fake", "ctrader"]`, `BrokerConfig.environment: Literal["demo", "live"] = "demo"`.
  - `MarketConfig.kind: Literal["nse", "forex"] = "nse"`, `symbols: tuple[str, ...] = ()`, `price_digits: int = 2` (0..8), `display_timezone: str = "Asia/Kolkata"` (validated with `ZoneInfo`).
  - `QualityWeights` fields become `NonNegativeFloat` (sum still 1.0).
  - `EnvSettings.ctrader_client_id: str | None`, `ctrader_client_secret: SecretStr | None`, `ctrader_redirect_uri: str | None`; `omf_broker` Literal adds `"ctrader"`.
  - `omf.market.apply_market(app: AppConfig) -> None` — sets `market_tz()` (`IST` or `FX`) and price digits (`omf.engine.types.set_price_digits`, Task 3). Called at the end of `load_config`.

- [ ] **Step 1: Write the failing tests** in `backend/tests/unit/test_market_config.py`

```python
from datetime import date, datetime, timedelta
from pathlib import Path

from omf.config.loader import EnvSettings, default_config_dir, load_config
from omf.market_calendar.calendar import TradingCalendar
from omf.timeutil import FX, IST, at, market_tz

FOREX = default_config_dir() / "forex"


def test_forex_config_loads_and_switches_market_time() -> None:
    cfg = load_config(FOREX, env=EnvSettings())
    assert cfg.app.market.kind == "forex" and cfg.app.broker.name == "ctrader"
    assert cfg.app.market.price_digits == 5 and len(cfg.app.market.symbols) == 29
    assert cfg.scoring.quality.weights.oi_confirmation == 0
    assert market_tz() is FX
    load_config(default_config_dir(), env=EnvSettings())
    assert market_tz() is IST


def test_forex_sessions_are_weekdays_midnight_to_midnight() -> None:
    cfg = load_config(FOREX, env=EnvSettings())
    cal = TradingCalendar(cfg.calendar, cfg.app.session)
    monday = cal.session_for(date(2026, 10, 19))
    assert monday is not None and monday.open == at(date(2026, 10, 19), monday.open.timetz())
    assert (monday.open.hour, monday.open.minute, monday.close.hour, monday.close.minute) == (0, 0, 23, 59)
    assert cal.session_for(date(2026, 10, 24)) is None  # Saturday
    assert cal.session_for(date(2026, 12, 25)) is None  # Christmas


def test_forex_weekend_is_closed_not_stale() -> None:
    from omf.runtime.freshness import compute_freshness
    cfg = load_config(FOREX, env=EnvSettings())
    cal = TradingCalendar(cfg.calendar, cfg.app.session)
    saturday_noon = datetime(2026, 10, 24, 12, 0, tzinfo=FX)
    assert cal.session_for(saturday_noon.date()) is None
    assert compute_freshness(now=saturday_noon, replay=False, session=None, is_holiday=False, last_tick_at=saturday_noon - timedelta(hours=19), stale_after_seconds=15.0) == "MARKET_CLOSED"


def test_zero_quality_weights_are_allowed_but_must_sum_to_one() -> None:
    from omf.config.schema import QualityWeights
    QualityWeights(strength=0.4, market_alignment=0.2, sector_alignment=0.0, zone_proximity=0.2, room_to_risk=0.2, oi_confirmation=0.0)


def test_session_and_calendar_time_zones_must_match(tmp_path: Path) -> None:
    ...  # copy config/forex into tmp_path, set calendar timezone to Asia/Kolkata, expect ConfigError naming both files
```

Complete the last test with `shutil.copytree` and `pytest.raises(ConfigError, match="timezone")`.

- [ ] **Step 2: Run** `uv run pytest tests/unit/test_market_config.py -v` — Expected: FAIL (`config/forex` missing).

- [ ] **Step 3: Implement schema, loader, `omf.market`, and the wake time.** In `live.py`, replace `PREPARE_AT` with `at(next_day, session_open) - timedelta(minutes=cfg.app.session.prepare_lead_minutes)`. NSE's 09:15 − 30 = 08:45, as before.

- [ ] **Step 4: Create the forex config.**
  - `config/forex/app.yaml`:
    - `session`: `timezone: FX`, `open: "00:00"`, `close: "23:59"`, `pre_open_start: "00:00"`, `engine_delay_seconds: 2`, `prepare_lead_minutes: -2` (prepare at 00:02, after the previous day's bar closes; the first minutes are backfilled).
    - `broker`: `name: ctrader`, `environment: demo`.
    - `paths` under `../../var/forex/`.
    - `ban_list: {enabled: false}`.
    - `market`: `kind: forex`, `symbols` (the 29 from Global Constraints), `price_digits: 5`, `display_timezone: America/New_York`, `indices: []`.
  - `config/forex/scoring.yaml`: copy of `config/scoring.yaml` with `quality.weights`: `strength 0.35`, `market_alignment 0.15`, `sector_alignment 0.10`, `zone_proximity 0.20`, `room_to_risk 0.20`, `oi_confirmation 0.0`.
  - `config/forex/calendar.yaml`: `timezone: FX`, `default_session 00:00–23:59`, years 2026 and 2027 with holidays Dec 25 and Jan 1.
  - Comment the shortcut: `# shortcut: last minute 23:59-24:00 is not evaluated (session close must be < 24:00); upgrade when SessionWindow supports end-of-day close`.

- [ ] **Step 5: Run** `uv run pytest -q && uv run omf config validate --config-dir ../config/forex` — Expected: all pass; validate prints `OK`.

- [ ] **Step 6: Commit** `feat(config): market profiles; forex market config (FX time, 29 symbols, 5-digit prices, ctrader broker)`

---

### Task 3: Price precision follows the market

**Files:**
- Modify: `backend/src/omf/engine/types.py:22` (`Price` rounding), `backend/src/omf/engine/breadth.py:36`, `backend/src/omf/engine/explain.py:30-80`, `backend/src/omf/runtime/quotes.py:107-108`
- Test: `backend/tests/unit/engine/test_price_precision.py`

**Interfaces:**
- Produces: `set_price_digits(n: int) -> None`, `price_digits() -> int` in `omf.engine.types`; `Price` rounds to `price_digits()` at validation time; `fmt_price(value: float) -> str` in `omf.engine.explain` (fixed `price_digits()` decimals). `Pct`, `Ratio`, `Score` and `Total` keep their precision.

- [ ] **Step 1: Write the failing tests**

```python
from omf.engine.breadth import compute_breadth
from omf.engine.types import CandleOut, price_digits, set_price_digits


def test_prices_keep_market_precision() -> None:
    set_price_digits(5)
    try:
        c = CandleOut(ts="2026-10-19T00:00:00+03:00", open=1.085432, high=1.08561, low=1.0849, close=1.08551, volume=10, oi=None)
        assert (c.open, c.high) == (1.08543, 1.08561)
    finally:
        set_price_digits(2)
    assert price_digits() == 2


def test_breadth_counts_small_forex_moves() -> None:
    set_price_digits(5)
    try:
        ...  # one item last=1.08551 prev_close=1.08543 must count as "up", not "unchanged"
    finally:
        set_price_digits(2)


def test_explain_prints_market_precision() -> None:
    ...  # an order-block sentence for zone 1.08401–1.08432 contains "1.08401–1.08432"
```

Fill the two `...` with the existing breadth and explain call shapes (see `tests/unit/engine/test_breadth.py`, `test_explain.py`).

- [ ] **Step 2: Run** — Expected: FAIL (`set_price_digits` missing).
- [ ] **Step 3: Implement.** `Price`'s validator reads `price_digits()`. Breadth compares `round(x, price_digits())`. Explain uses `fmt_price`. Quotes use `price_digits()` for `change`.
- [ ] **Step 4: Run** `uv run pytest -q && uv run omf methodology --check` — Expected: pass (NSE output unchanged at 2 digits).
- [ ] **Step 5: Commit** `feat(engine): price precision from the market (5 digits for forex)`

---

### Task 4: Forex universe, prepare and session length

**Files:**
- Modify: `backend/src/omf/models.py:12-13` (`Segment` += `"FX"`, `InstrumentType` += `"SPOT"`)
- Modify: `backend/src/omf/reference/universe.py` (add `build_fx_universe`)
- Modify: `backend/src/omf/prepare.py:143-180` (forex branch)
- Modify: `backend/src/omf/engine/flow.py:14,45`, `backend/src/omf/runtime/engine_host.py:172-181` (session minutes)
- Test: `backend/tests/unit/test_fx_universe.py`, `backend/tests/unit/engine/test_flow.py` (add a case)

**Interfaces:**
- Consumes: `MarketConfig.kind/symbols` (Task 2).
- Produces:
  - `build_fx_universe(instruments: Sequence[Instrument], symbols: Sequence[str]) -> UniverseBuild` — one member per symbol found by exact `Instrument.symbol` match, `future=None`, `banned=False`, `sector = "METALS" if symbol starts with "XAU" or "XAG" else symbol[:3]`; members in the configured order; a warning `"symbols not offered by this broker: A, B"` when any are missing.
  - `prepare_day` (signature unchanged) for `cfg.app.market.kind == "forex"`: no ban-list fetch (`BanList(session_date, frozenset(), "disabled", None)`), no `sectors.csv`, universe from `build_fx_universe`, daily history for the pair keys only.
  - `build_flow(..., session_minutes: int)` — new keyword parameter replacing the `SESSION_MINUTES` constant in `_relative_volume`; `EngineHost.flow_at` passes `len(session.evaluation_minutes())`.

- [ ] **Step 1: Write the failing tests** in `backend/tests/unit/test_fx_universe.py`

```python
from omf.models import Instrument
from omf.reference.universe import build_fx_universe


def fx(symbol: str) -> Instrument:
    return Instrument(f"FX|{symbol}", symbol, symbol, symbol, "FX", "SPOT", 1, 0.00001, None, None)


def test_fx_universe_follows_configured_order_with_base_currency_sector() -> None:
    built = build_fx_universe([fx("GBPUSD"), fx("EURUSD"), fx("XAUUSD")], ["EURUSD", "GBPUSD", "XAUUSD"])
    assert [(m.symbol, m.sector, m.future, m.banned) for m in built.members] == [
        ("EURUSD", "EUR", None, False), ("GBPUSD", "GBP", None, False), ("XAUUSD", "METALS", None, False),
    ]
    assert built.warnings == []


def test_fx_universe_warns_about_missing_symbols() -> None:
    built = build_fx_universe([fx("EURUSD"), fx("GBPUSD.r")], ["EURUSD", "GBPUSD", "XAUUSD"])
    assert [m.symbol for m in built.members] == ["EURUSD"]
    assert built.warnings == ["symbols not offered by this broker: GBPUSD, XAUUSD"]
```

Plus in `tests/unit/engine/test_flow.py`: `test_relative_volume_uses_the_session_length` — the same bars as the existing relative-volume test with `session_minutes=1439` give `rel_volume == pytest.approx(1439 / 375 * 1.0)` against the existing NSE expectation of `1.0`. Plus a prepare test in `backend/tests/unit/test_prepare.py`: `test_forex_prepare_needs_no_sectors_or_ban_list`, using a stub adapter returning the `fx()` instruments and daily candles; assert universe symbols and `ban_list.source == "disabled"`.

- [ ] **Step 2: Run** — Expected: FAIL (`build_fx_universe` missing).
- [ ] **Step 3: Implement** `build_fx_universe`, the forex branch in `prepare_day` (keyed on `cfg.app.market.kind`, leaving the `FakeAdapter` branches untouched), and `session_minutes`.
- [ ] **Step 4: Run** `uv run pytest -q` — Expected: pass.
- [ ] **Step 5: Commit** `feat(forex): FX/SPOT instruments, forex universe and prepare; flow uses the real session length`

---

### Task 5: cTrader protocol layer (vendored protos + codec)

**Files:**
- Create: `backend/src/omf/adapters/ctrader/__init__.py`, `backend/src/omf/adapters/ctrader/proto/{OpenApiCommonMessages,OpenApiCommonModelMessages,OpenApiMessages,OpenApiModelMessages}.proto` (downloaded unchanged at commit `3fd8bddfbe0c`), generated `*_pb2.py`/`*_pb2.pyi`, `proto/README.md`, `proto/__init__.py`
- Create: `scripts/gen_ctrader_proto.py` (runs `grpc_tools.protoc`, then rewrites `^import (OpenApi\w+_pb2) as` → `from . import \1 as` in generated files so they import inside the package)
- Create: `backend/src/omf/adapters/ctrader/codec.py`
- Modify: `backend/pyproject.toml` (ruff `extend-exclude` and mypy exclusion for the generated files)
- Test: `backend/tests/unit/ctrader/test_codec.py`

**Interfaces:**
- Produces in `omf.adapters.ctrader.codec`:
  - `PRICE_SCALE = 100_000`
  - `encode(message: Message, client_msg_id: str | None = None) -> bytes` — wraps in `ProtoMessage(payloadType=message.payloadType, payload=message.SerializeToString(), clientMsgId=...)`.
  - `decode(frame: bytes) -> tuple[int, bytes, str | None]` — (payloadType, payload, clientMsgId).
  - `parse(payload_type: int, payload: bytes) -> Message` — via a `PAYLOAD_TYPES: dict[int, type[Message]]` covering every message type used in Tasks 6–8.
  - `price(raw: int, digits: int) -> float` — `round(raw / PRICE_SCALE, digits)`.
  - `trendbar_candle(bar: ProtoOATrendbar, *, key: str, interval: Interval, digits: int) -> Candle` — `low = price(bar.low)`; `open/high/close = price(bar.low + delta…)`; `ts = from_epoch_ms(bar.utcTimestampInMinutes * 60_000)`; `volume = bar.volume`; `oi = None`.

- [ ] **Step 1: Download protos and generate.** `curl` the 4 files from `https://raw.githubusercontent.com/spotware/openapi-proto-messages/3fd8bddfbe0c/<file>` into `proto/`, then `cd backend && uv run python ../scripts/gen_ctrader_proto.py`. `proto/README.md` records the source URL, commit, MIT licence and the regenerate command. Expected: `uv run python -c "from omf.adapters.ctrader.proto import OpenApiMessages_pb2"` exits 0.
- [ ] **Step 2: Write the failing tests** in `backend/tests/unit/ctrader/test_codec.py`

```python
from omf.adapters.ctrader import codec
from omf.adapters.ctrader.proto import OpenApiMessages_pb2 as m, OpenApiModelMessages_pb2 as mm


def test_frame_round_trip_keeps_type_payload_and_client_id() -> None:
    req = m.ProtoOAApplicationAuthReq(clientId="id", clientSecret="s")
    payload_type, payload, cid = codec.decode(codec.encode(req, "c-1"))
    assert (payload_type, cid) == (2100, "c-1")
    assert codec.parse(payload_type, payload) == req


def test_prices_are_scaled_and_rounded_to_symbol_digits() -> None:
    assert codec.price(108543, 5) == 1.08543
    assert codec.price(15012345, 3) == 150.123


def test_trendbar_becomes_a_candle_in_market_time() -> None:
    bar = mm.ProtoOATrendbar(volume=42, period=mm.M1, low=108500, deltaOpen=10, deltaHigh=50, deltaClose=30, utcTimestampInMinutes=29_000_000)
    c = codec.trendbar_candle(bar, key="FX|EURUSD", interval="1m", digits=5)
    assert (c.open, c.high, c.low, c.close, c.volume, c.oi) == (1.0851, 1.0855, 1.085, 1.0853, 42, None)
    assert c.ts.timestamp() == 29_000_000 * 60
```

- [ ] **Step 3: Run** — Expected: FAIL (`codec` missing). **Step 4: Implement.** **Step 5: Run** `uv run pytest tests/unit/ctrader -v && uv run ruff check src && uv run mypy` — Expected: pass.
- [ ] **Step 6: Commit** `feat(ctrader): vendor Spotware Open API protos (MIT) and the frame/price codec`

---

### Task 6: cTrader connection (WebSocket client) and the fake server

**Files:**
- Create: `backend/src/omf/adapters/ctrader/connection.py`
- Create: `backend/tests/adapters/ctrader/__init__.py`, `backend/tests/adapters/ctrader/fake_server.py`
- Test: `backend/tests/unit/ctrader/test_connection.py`

**Interfaces:**
- Consumes: `codec` (Task 5), `omf.adapters.upstox.ratelimit.RateLimiter` (reuse the class).
- Produces:
  - `class CTraderError(AdapterError)` with `.code: str`.
  - `class CTraderConnection(url: str, *, heartbeat_seconds: float = 10.0, timeout_seconds: float = 15.0)` with:
    - `async open() -> None`
    - `async request[M: Message](message: Message, response: type[M], *, historical: bool = False) -> M` — assigns a unique `clientMsgId`, waits for the matching response. `ProtoOAErrorRes`/`ProtoErrorRes` raise `CTraderError(code)`. Rate-limited 50/s, plus 5/s when `historical`.
    - `events() -> AsyncIterator[Message]` — unsolicited messages (spot events, token-invalidated, client-disconnect).
    - `async close() -> None`
    - A heartbeat (`ProtoHeartbeatEvent`) sent every `heartbeat_seconds`; incoming heartbeats are ignored.
    - On socket close, `events()` ends and pending requests raise `CTraderError("DISCONNECTED")`.
  - `tests/adapters/ctrader/fake_server.py`: `FakeCTrader` (an async context manager running `websockets.serve` on `127.0.0.1`, random port) with a `.url` (`ws://…`). It holds configurable state (`symbols`, `bars`, `access_tokens`, `accounts`), answers application auth, account list, account auth, symbols list/by-id, trendbars and subscribe-spots; `push_spot(symbol_id, bid, ask, ts_ms)` and `invalidate_token()` send events; it records `received: list[int]` payload types.

- [ ] **Step 1: Write the failing tests**

```python
import pytest

from omf.adapters.ctrader.connection import CTraderConnection, CTraderError
from omf.adapters.ctrader.proto import OpenApiMessages_pb2 as m
from tests.adapters.ctrader.fake_server import FakeCTrader


async def test_requests_match_responses_and_errors_raise() -> None:
    async with FakeCTrader(client_id="id", client_secret="s") as server:
        conn = CTraderConnection(server.url)
        await conn.open()
        assert await conn.request(m.ProtoOAApplicationAuthReq(clientId="id", clientSecret="s"), m.ProtoOAApplicationAuthRes)
        with pytest.raises(CTraderError) as err:
            await conn.request(m.ProtoOAApplicationAuthReq(clientId="id", clientSecret="wrong"), m.ProtoOAApplicationAuthRes)
        assert err.value.code == "CH_CLIENT_AUTH_FAILURE"
        await conn.close()


async def test_spot_events_arrive_on_the_event_stream() -> None:
    ...  # subscribe, server.push_spot(1, 108543, 108547, ts), first event from conn.events() is ProtoOASpotEvent with bid 108543


async def test_heartbeats_are_sent_while_idle() -> None:
    ...  # heartbeat_seconds=0.05; after 0.2 s server.received contains 51 at least twice


async def test_disconnect_fails_pending_requests() -> None:
    ...  # server.drop() during a request → CTraderError with code "DISCONNECTED"
```

- [ ] **Step 2: Run** — Expected: FAIL (module missing). **Step 3: Implement** the connection and the fake server. **Step 4: Run** — Expected: PASS, no warnings about un-awaited tasks.
- [ ] **Step 5: Commit** `feat(ctrader): Open API WebSocket connection with request matching, events, heartbeat and rate limits`

---

### Task 7: cTrader OAuth and token store

**Files:**
- Create: `backend/src/omf/adapters/ctrader/auth.py`, `backend/src/omf/adapters/ctrader/tokens.py`
- Test: `backend/tests/unit/ctrader/test_auth.py`

**Interfaces:**
- Produces:
  - `AUTH_URL = "https://id.ctrader.com/my/settings/openapi/grantingaccess/"`, `TOKEN_URL = "https://openapi.ctrader.com/apps/token"`.
  - `authorize_url(client_id: str, redirect_uri: str, state: str) -> str` — query `client_id`, `redirect_uri`, `scope=accounts`, `product=web`, `state`.
  - `async exchange_code(http: httpx.AsyncClient, *, code: str, client_id: str, client_secret: SecretStr, redirect_uri: str, now: datetime) -> CTraderToken` (GET with `grant_type=authorization_code`).
  - `async refresh_token(http: httpx.AsyncClient, *, token: CTraderToken, client_id: str, client_secret: SecretStr, now: datetime) -> CTraderToken` (`grant_type=refresh_token`; keeps `account_id`).
  - A response with non-null `errorCode` raises `AdapterError(f"cTrader token request failed: {errorCode}")` with no secrets in the message.
  - `@dataclass(frozen=True) CTraderToken(access_token: SecretStr, refresh_token: SecretStr, expires_at: datetime, account_id: int | None = None)`.
  - `CTraderTokenStore(path: Path)` with `load() -> CTraderToken | None`, `save(token) -> None` (atomic write, mode 0600), `set_account(account_id: int) -> None`. Path: `<data_dir>/ctrader_tokens.json`.

- [ ] **Step 1: Write the failing tests** (respx for HTTP)

```python
import httpx
import respx
from pydantic import SecretStr

from omf.adapters.ctrader.auth import TOKEN_URL, authorize_url, exchange_code


def test_authorize_url_is_read_only_scope() -> None:
    url = authorize_url("cid", "http://127.0.0.1:8000/api/broker/callback", "st")
    q = httpx.URL(url).params
    assert (q["client_id"], q["scope"], q["product"], q["state"]) == ("cid", "accounts", "web", "st")


@respx.mock
async def test_code_exchange_returns_token_with_expiry(now) -> None:  # `now` fixture: a fixed FX datetime
    respx.get(TOKEN_URL).mock(return_value=httpx.Response(200, json={"accessToken": "a", "refreshToken": "r", "expiresIn": 2628000, "tokenType": "bearer", "errorCode": None, "description": None}))
    async with httpx.AsyncClient() as http:
        t = await exchange_code(http, code="c", client_id="cid", client_secret=SecretStr("s"), redirect_uri="u", now=now)
    assert t.access_token.get_secret_value() == "a" and (t.expires_at - now).total_seconds() == 2628000
```

Add `test_token_errors_never_echo_secrets` (errorCode `ACCESS_DENIED` → `AdapterError` whose `str` contains neither `"s"` nor `"c"`) and `test_store_round_trip_is_private` (`save` then `load` equal, `stat().st_mode & 0o777 == 0o600`, `set_account(42)` persists).

- [ ] **Step 2: Run** — FAIL. **Step 3: Implement.** **Step 4: Run** — PASS.
- [ ] **Step 5: Commit** `feat(ctrader): OAuth URLs, code exchange and refresh, private token store`

---

### Task 8: `CTraderAdapter`

**Files:**
- Create: `backend/src/omf/adapters/ctrader/adapter.py`
- Test: `backend/tests/unit/ctrader/test_adapter.py`, `backend/tests/adapters/test_ctrader_conformance.py`

**Interfaces:**
- Consumes: Tasks 5–7, `MarketDataAdapter`/`MinuteHistory` from `omf.adapters.base`.
- Produces: `class CTraderAdapter` with:
  - `name = "ctrader"`
  - `__init__(self, *, client_id: str, client_secret: SecretStr, store: CTraderTokenStore, clock: Clock, environment: Literal["demo","live"], symbols: Sequence[str], url: str | None = None, http: httpx.AsyncClient | None = None)`
  - `from_config(cls, cfg: LoadedConfig, env: EnvSettings, clock: Clock) -> CTraderAdapter`
  - The protocol methods plus `get_minute_history` and `aclose`.

Behaviour:
- **`ensure_auth()`:**
  - no token → `AuthStatus(False, "none", None, "Log in with cTrader in Settings")`;
  - token expiring within 1 day → refresh first (save the new pair);
  - then open the connection, send application auth, fetch the account list and pick `account_id` (stored, else the first account whose `isLive` matches `environment`, then store it), and send account auth;
  - returns `AuthStatus(True, "access_token", expires_at, "cTrader <demo|live> account <id>")`.
- **`get_instruments()`:** symbols list, then exact-name match against `symbols`, then symbol-by-id for `digits`. Returns `Instrument(f"FX|{name}", name, name, description or name, "FX", "SPOT", 1, 10 ** -digits, None, None)`. Keeps `symbolId`/`digits` maps internally.
- **`get_daily_history`:** D1 trendbars over `[start, end]`, each candle stamped `at(bar_day, 00:00)` market time.
- **`get_intraday_history`:** finished M1 bars of today's market-time session.
- **`get_minute_history(day)`:** M1 bars of that day.
- **`stream(keys)`:**
  - yields `ConnectionEvent("connected")`, then subscribes spots with `subscribeToSpotTimestamp=True`;
  - for each spot event: update the last bid/ask, and once both sides are known yield `Tick(key, ts, received, ltp=round((bid+ask)/2, digits), ltq=1, volume_today=None, oi=None, prev_close=None)`;
  - on `ProtoOAAccountsTokenInvalidatedEvent`: refresh, reconnect, resubscribe; if the refresh fails, yield `ConnectionEvent("disconnected", "token invalid: log in again")` and end.
- **Unknown key:** `AdapterError`.

- [ ] **Step 1: Write the failing tests** (all against `FakeCTrader` and a temporary token store)

```python
async def test_instruments_match_exact_names_only(adapter_and_server) -> None:
    adapter, server = adapter_and_server(symbols=["EURUSD", "GBPUSD"], server_symbols={1: ("EURUSD", 5), 2: ("GBPUSD.r", 5)})
    await adapter.ensure_auth()
    assert [i.instrument_key for i in await adapter.get_instruments()] == ["FX|EURUSD"]


async def test_spot_with_one_side_uses_last_known_other_side(adapter_and_server) -> None:
    ...  # push (bid=108543, ask=108547) then (bid=108551, ask=None): ticks ltp 1.08545 then 1.08549; a first event with only bid yields no tick


async def test_expired_token_is_refreshed_before_connect(adapter_and_server, respx_mock) -> None:
    ...  # stored token expires in 1 hour → TOKEN_URL called with grant_type=refresh_token; store holds the new access token


async def test_token_invalidated_event_triggers_refresh_and_reconnect(adapter_and_server, respx_mock) -> None:
    ...  # server.invalidate_token() mid-stream → refresh, then ticks resume; failing refresh → ConnectionEvent("disconnected", ...) and the stream ends


async def test_daily_bars_are_stamped_at_market_midnight(adapter_and_server) -> None:
    ...  # D1 bar at 21:00 UTC (17:00 New York, summer) → candle ts == at(next date, 00:00) in FX
```

`backend/tests/adapters/test_ctrader_conformance.py` runs `ALL_CHECKS` from `tests/adapters/conformance.py` against the adapter on the fake server. For that, generalise the conformance `check_instruments` so a case may set `future_key=None` and `expected_segments=("FX",)`; the NSE cases keep their current expectations.

- [ ] **Step 2: Run** — FAIL. **Step 3: Implement.** **Step 4: Run** `uv run pytest -q` — PASS.
- [ ] **Step 5: Commit** `feat(ctrader): market-data adapter (read-only OAuth, spot ticks, M1/D1 bars, token refresh)`

---

### Task 9: Broker wiring (factory, OAuth routes, status)

**Files:**
- Modify: `backend/src/omf/adapters/factory.py`, `backend/src/omf/api/routes_broker.py`, `backend/src/omf/api/app.py:63-68` (redactor seeds cTrader secrets and tokens), `.env.example`
- Test: `backend/tests/unit/api/test_ctrader_broker_routes.py`

**Interfaces:**
- Consumes: Tasks 7–8.
- Produces:
  - `build_adapter` returns `CTraderAdapter.from_config(...)` for `broker.name == "ctrader"`.
  - `GET /api/broker/login` and `/callback` dispatch on the configured broker. For cTrader:
    - login requires `CTRADER_CLIENT_ID` and `CTRADER_REDIRECT_URI`, else 400 `"Set CTRADER_CLIENT_ID and CTRADER_REDIRECT_URI in .env, then restart"`;
    - the callback exchanges the code and saves the token. If `state` is absent and exactly one login is pending (less than 10 minutes old), it is accepted. Comment: `# shortcut: cTrader may not echo state; single pending login fallback, upgrade with a cookie-bound nonce for hosted mode (Plan 11)`.
    - Redirects are the same as for Upstox: `/settings?broker=connected` / `broker=error&reason=…`.
  - `POST /api/broker/token` returns 409 `"cTrader uses OAuth login; paste-token is Upstox only"` for cTrader.

- [ ] **Step 1: Write the failing tests** (reuse `tests/unit/api/conftest.py` helpers with `cfg` pointed at a copy of `config/forex`):
  - `test_login_redirects_to_ctrader_with_read_only_scope`: 307, `Location` starts with `AUTH_URL`, `scope=accounts`.
  - `test_callback_saves_token_and_redirects_to_settings`: respx `TOKEN_URL`; 303 to `/settings?broker=connected`; the token file exists.
  - `test_callback_without_state_uses_the_single_pending_login`.
  - `test_login_without_client_id_explains_the_env_vars`: 400 with the exact message.
  - `test_secrets_never_logged`: caplog contains neither the client secret nor the tokens.
- [ ] **Step 2: Run** — FAIL. **Step 3: Implement.** **Step 4: Run** `uv run pytest -q` — PASS.
- [ ] **Step 5: Commit** `feat(api): cTrader OAuth login and callback; broker factory selects ctrader`

---

### Task 10: Market API and display in the frontend

**Files:**
- Modify: `backend/src/omf/api/schemas.py`, `backend/src/omf/api/routes_meta.py` (add `GET /api/market`), `scripts/export_openapi.py` run, `frontend/openapi.json`, `frontend/src/api/{schema.d.ts,types.ts,client.ts}`
- Modify: `frontend/src/lib/format.ts`, `frontend/src/features/flow/theme.ts`, `frontend/src/features/flow/session.ts`, `frontend/src/App.tsx`, `frontend/src/pages/SettingsPage.tsx`, `frontend/src/features/quotes/IndexStrip.tsx`
- Test: `backend/tests/unit/api/test_market_route.py`, `frontend/src/lib/display.test.ts`, `frontend/src/pages/SettingsPage.test.tsx` (add cases)

**Interfaces:**
- Produces:
  - `GET /api/market` → `MarketOut{kind: "nse"|"forex", broker: str, price_digits: int, display_timezone: str, session_open_display: str ("HH:MM" in display tz), session_minutes: int, currency_symbol: str ("₹" | "")}`.
    - NSE: `("nse","upstox",2,"Asia/Kolkata","09:15",375,"₹")`.
    - Forex: `("forex","ctrader",5,"America/New_York","17:00",1439,"")`. FX time is New York + 7 h, so the open is always 17:00 New York.
  - Frontend `configureDisplay(m: MarketOut) -> void` in `frontend/src/lib/format.ts`. Module state read by `fmtPrice`, `fmtTimeIST`, the flow `fmtPrice`/`fmtSigned`, `minuteLabel` (base = `session_open_display`, wrapping at 24 h) and `SESSION_MINUTES` (becomes `sessionMinutes()`).
  - `App` loads `/api/market` once before rendering the routes; NSE defaults apply until it arrives.
  - `IndexStrip` renders nothing when `quotes.indices` is empty.
  - Settings shows a "Log in with cTrader" link and the account status when `broker == "ctrader"`; the Upstox token form is hidden in that case.

- [ ] **Step 1: Write the failing tests**
  - backend: `test_market_route_reports_the_forex_profile` and `test_market_route_reports_nse_by_default`, with exact tuples as above;
  - frontend `display.test.ts`:

```ts
import { afterEach, expect, it } from "vitest";
import { configureDisplay, fmtPrice, resetDisplay } from "./format";
import { minuteLabel } from "../features/flow/theme";
import { sessionMinutes } from "../features/flow/session";

afterEach(() => resetDisplay());

it("formats forex prices and minutes from the market profile", () => {
  configureDisplay({ kind: "forex", broker: "ctrader", price_digits: 5, display_timezone: "America/New_York", session_open_display: "17:00", session_minutes: 1439, currency_symbol: "" });
  expect(fmtPrice(1.085432)).toBe("1.08543");
  expect(minuteLabel(0)).toBe("17:00");
  expect(minuteLabel(7 * 60)).toBe("00:00");
  expect(sessionMinutes()).toBe(1439);
});

it("keeps NSE formatting by default", () => {
  expect(fmtPrice(838.9)).toBe("838.90");
  expect(minuteLabel(0)).toBe("09:15");
  expect(sessionMinutes()).toBe(375);
});
```

  - Settings: `shows the cTrader login when the broker is ctrader`, asserting the link `href="/api/broker/login"` and the text `Log in with cTrader`.
- [ ] **Step 2: Run** `uv run pytest tests/unit/api/test_market_route.py` and `npx vitest run src/lib/display.test.ts` — FAIL.
- [ ] **Step 3: Implement**; regenerate OpenAPI types (`uv run python ../scripts/export_openapi.py && npm run gen:api`).
- [ ] **Step 4: Run** the full backend and frontend suites plus `npx playwright test` — PASS (NSE pages unchanged).
- [ ] **Step 5: Commit** `feat: /api/market and market-driven display (digits, time zone, session length); cTrader login in Settings`

---

### Task 11: End-to-end on the fake server, docs and compose

**Files:**
- Test: `backend/tests/integration/test_forex_live_fake_ctrader.py`
- Create: `docs/setup/ctrader.md`, `compose.forex.yaml`
- Modify: `README.md` (a "Forex (cTrader)" section), `NOTICE` (Spotware protos, MIT), `CHANGELOG.md`

**Interfaces:**
- Consumes: everything above.

- [ ] **Step 1: Write the failing integration test.**
  - Setup: a `LiveSession` on a tmp copy of `config/forex`, a `ManualClock` at Monday 00:05 FX, and `FakeCTrader` serving 3 symbols with D1 history and pushing spots.
  - Run: `live.run(stop_at=00:20 + 2 s)`.
  - Assert: `/api/snapshot` `as_of` is 00:20 FX; the board ranks the trending pair first; `/api/flow` returns 3 stocks with 5-decimal prices; the recording directory `var/forex/recordings/<date>` exists; replay of that date opens at 00:01.
- [ ] **Step 2: Run** — FAIL until the wiring holds; fix what it finds (no new features).
- [ ] **Step 3: Docs.**
  - `docs/setup/ctrader.md`: get a cTrader ID; open a free demo account with any cTrader broker; register an app at `https://openapi.ctrader.com` (redirect `http://127.0.0.1:8001/api/broker/callback`; Spotware reviews apps); put `CTRADER_CLIENT_ID`, `CTRADER_CLIENT_SECRET`, `CTRADER_REDIRECT_URI` in `.env`; start with `docker compose -p omf-forex -f docker-compose.yml -f compose.forex.yaml up -d`; log in from Settings; troubleshooting table.
  - `compose.forex.yaml`: `OMF_CONFIG_DIR=/app/config/forex`, `OMF_PORT` default `8001`, `./var/forex` volume.
- [ ] **Step 4: Run** the full suites, `bash scripts/guard_repo.sh`, and `bash scripts/smoke_compose.sh` (NSE). Expected: all green.
- [ ] **Step 5: Commit** `feat(forex): end-to-end forex session on cTrader (fake-server integration test), setup guide and compose override`

---

## Manual acceptance (maintainer, after Task 11)

1. Register the cTrader Open API app and wait for Spotware's approval.
2. Open a demo account with a cTrader broker.
3. Start the forex stack, log in from Settings, and confirm the status shows `cTrader demo account <id>`.
4. During market hours, `/flow` fills within two minutes and prices show 5 decimals.
5. Note whether the callback URL carried `state`. If it did, remove the single-pending-login fallback in Plan 11.
