# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- Upstox market-data adapter (V3 feed, instruments, daily and intraday history), with analytics-token and OAuth login.
- Live 1-minute and 5-minute candle building, session recording (ticks and 1-minute candles) and minute-by-minute replay.
- Scoring engine with published rules: strength score, breadth, sector flow, swing points, order blocks, liquidity levels, reference and invalidation levels, VWAP, OI build-up labels and setup-quality score with component breakdown.
- Web UI: market strip (breadth bar, dot map, sector flow), bullish and bearish boards, stock detail chart with zones and levels, "why it's here" text, replay controls, methodology page, settings, freshness badge; responsive layout for phone browsers.
- Home page with today's market, the three strongest stocks per side (chart preview on hover), the choppy list and links to every section; the classic dashboard moves to `/board`.
- Flow board (`/flow`): every F&O stock's intraday path flowing into a ranked volume-pace column and the top 20 cards per side in five sizes, with animated flow, all zones and liquidity of the day on charts, rank-change markers, search, a choppy count, live and replay modes, and a stacked phone layout with a bottom sheet and previous/next.
- `GET /api/flow`: per-minute % paths, day range, volume pace and board volume profiles.
- `omf backfill-day`: rebuild a finished session from 1-minute broker history into a replayable recording.
- Trading journal (`/journal`): log trades locally, P&L by trade, summary and a monthly P&L calendar.
- Light and dark theme on every page (System / Light / Dark).
- Docker Compose stack bound to 127.0.0.1, fake-broker mode, Upstox setup guide, disclaimer, contributing and security docs.
- Forex profile (`config/forex`) on a cTrader account: read-only Open API login, spot-tick feed, M1/D1 history, 5-digit prices and a 24-hour FX session; `compose.forex.yaml` and the [cTrader setup guide](docs/setup/ctrader.md). NSE is unchanged.
- Dev-only Yahoo Finance data source for the forex profile (`OMF_FOREX_BROKER=yahoo`) to view the dashboard locally without a broker account; polled, unofficial and delayed, see [docs/setup/forex-yahoo-dev.md](docs/setup/forex-yahoo-dev.md). Production data stays cTrader.
