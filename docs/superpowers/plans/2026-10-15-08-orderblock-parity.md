# Plan 08: order-block.com feature parity

**Goal:** close the gaps found when comparing Open Market Flow with order-block.com's terminal (landing page, `/updates`, `/blog`, checked 2026-10-15), except the content and SaaS pieces (learning videos, community, accounts, payments), which don't fit a self-hosted open-source tool.

**Constraints (unchanged from the brief):** neutral wording (no buy/sell/target/pick/R:R/recommendation); data stays local; nothing committed from `var/`; every change test-first; backend `ruff`/`mypy --strict`/`pytest`, frontend `oxlint`/`tsc`/`vitest`/Playwright green before each commit.

## Tasks

### 1. Charts show the whole day's zones and liquidity
- View model gains `zones[]` (low, high, side, state, formed minute, end minute, active) and `levels[]` (price, kind, side, created minute, swept minute) from `StockDetail.order_blocks` / `.liquidity`.
- `MiniChart` draws every zone as a box from the minute it formed until it was invalidated (or now), and liquidity as lines from creation until swept (or now). Labels only for the active zone and its levels. Up to three more unswept liquidity levels beyond the setup on each side are drawn and labelled faintly.
- Tests: adapter mapping (formed/invalidated minutes, swept levels), level selection (nearest three beyond R1/S1).

### 2. Flow cards: rank change, new-in-top, search
- `FlowStock.rankChange` / `newInTop` from `BoardRow`. Cards show ▲n / ▼n and briefly flash when new to the top 10.
- Search box in the `/flow` header: type a symbol, Enter opens its popup (any stock in the universe); matching card is highlighted.
- Tests: adapter mapping; search picks exact then prefix match.

### 3. Choppy group
- `FlowMarket.choppy` (stocks whose direction is choppy/none, sorted by |% move|) and `choppyCount`. Shown as a third count in the `/flow` header, as a list on Home and as a tab on mobile. Score shown as 0.
- Tests: adapter.

### 4. Phone layout for `/flow`
- Below 900 px: stacked layout — status bar, breadth, compact dot strip, sectors (collapsible), Bullish/Bearish/Choppy tabs with rows (symbol, %, rank change, OI tag, sparkline), search.
- Tapping a row opens a bottom sheet with the chart and stats; Previous/Next move through the current list. Minute refreshes keep the scroll position and the open sheet.
- Tests: component tests for tabs, sheet navigation; Playwright phone check.

### 5. Home (landing) page at `/`
- Market status and as-of, breadth bar, counts, leading/lagging sectors, top three per side as cards (hover on desktop / tap on phone opens the popup), the choppy list, and links to Flow, Board, Journal and Replay.
- The current dashboard moves to `/board`; nav and e2e updated.
- Tests: component test with fixtures; e2e smoke updated.

### 6. Trading journal
- Backend: `var/journal.duckdb`, table `journal_trades` (id, trade_date, symbol, side long/short, qty, entry, exit nullable, setup tag, note, created_at, updated_at). API `GET /api/journal?from=&to=&tag=`, `POST /api/journal`, `PUT /api/journal/{id}`, `DELETE /api/journal/{id}`; writes need the `X-OMF-Request` CSRF header like the scoring editor. P&L = (exit − entry) × qty × (+1 long / −1 short), null while open.
- Frontend `/journal`: add/edit form, trade list with From/To and tag filters, totals (trades, closed, win rate, net P&L), P&L calendar heatmap by day.
- Tests: store round-trip and P&L; API validation, CSRF, 404s; frontend form and heatmap.

### 7. Light/dark on every page
- One theme preference (`omf.theme`, System/Light/Dark) shared by all pages; applied as `data-theme` on `<html>`.
- Old pages keep their Tailwind classes; light mode remaps the slate scale and the 200–400 accent shades through Tailwind's colour variables, so no per-component rewrite.
- Theme toggle in the app header; `/flow` uses the same preference.
- Tests: preference resolution (existing tests move), a render check that `data-theme` follows the toggle.

### 8. Replay on `/flow`
- `/flow?source=replay` runs on the replay stream with the existing `ReplayControls` (session picker, play/pause/step/seek/speed) in the header.
- Tests: page renders replay controls and uses `source=replay` URLs.

## Out of scope
Learning videos, community, accounts/payments (self-hosted), R:R / "pick" / "rule" labels (wording rules; the engine's room-to-risk stays available under that name).
