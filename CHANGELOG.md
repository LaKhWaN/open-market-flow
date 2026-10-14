# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- Upstox market-data adapter (V3 feed, instruments, daily and intraday history), with analytics-token and OAuth login.
- Live 1-minute and 5-minute candle building, session recording (ticks and 1-minute candles) and minute-by-minute replay.
- Scoring engine with published rules: strength score, breadth, sector flow, swing points, order blocks, liquidity levels, reference and invalidation levels, VWAP, OI build-up labels and setup-quality score with component breakdown.
- Web UI: market strip (breadth bar, dot map, sector flow), bullish and bearish boards, stock detail chart with zones and levels, "why it's here" text, replay controls, methodology page, settings, freshness badge; responsive layout for phone browsers.
- Docker Compose stack bound to 127.0.0.1, fake-broker mode, Upstox setup guide, disclaimer, contributing and security docs.
