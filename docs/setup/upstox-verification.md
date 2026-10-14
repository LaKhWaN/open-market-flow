# Upstox verification log

Facts checked against the official Upstox developer documentation while building the adapter.
Re-check before relying on them; the docs change.

| Item | Checked on | Result | Source URL |
|---|---|---|---|
| Authorize dialog query params: `client_id`, `redirect_uri`, `response_type=code`, optional `state` | 2026-10-14 | Confirmed | https://upstox.com/developer/api-documentation/authentication/ |
| Token endpoint form fields: `code`, `client_id`, `client_secret`, `redirect_uri`, `grant_type=authorization_code` | 2026-10-14 | Confirmed | https://upstox.com/developer/api-documentation/get-token/ |
| Token response: `access_token` (and `extended_token`) shown at top level of the sample; code accepts top level or under `data` | 2026-10-14 | Confirmed (top level in sample) | https://upstox.com/developer/api-documentation/get-token/ |
| Access token validity: until 03:30 IST the following day | 2026-10-14 | Confirmed | https://upstox.com/developer/api-documentation/get-token/ |
| Instrument file NSE.json.gz: equity fields `instrument_key, trading_symbol, name, lot_size, tick_size, isin, segment, instrument_type`; stock-future fields `underlying_key, underlying_symbol, underlying_type, expiry, lot_size, tick_size, trading_symbol`; `expiry` is epoch milliseconds (int) | 2026-10-14 | Confirmed from the real file | https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz |
| `tick_size` units | 2026-10-14 | **Paise** (equities: 1.0 ×1523, 5.0 ×727, 10.0 ×382, ...), so `TICK_SIZE_DIVISOR = 100.0` | same file |
| Candle APIs: `/v3/historical-candle/{key}/{unit}/{interval}/{to_date}/{from_date}` and `/v3/historical-candle/intraday/{key}/minutes/1`; `|` percent-encoded as `%7C` | 2026-10-14 | Confirmed | https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/ , .../v3/get-intra-day-candle-data/ |
| Candle response `data.candles = [[ts, o, h, l, c, v, oi], ...]` with ISO-8601 timestamps with offset (`2025-01-01T00:00:00+05:30`); intraday sample is newest-first, so the parser sorts | 2026-10-14 | Confirmed | same pages |
| Daily candles adjusted for corporate actions? | 2026-10-14 | **Not stated in the docs** — handled via `data/corporate_actions.csv` + gap guard (Task 12) | same pages |
| Feed V3 proto (`MarketDataFeed.proto`): `FeedResponse{type, feeds map<string,Feed>, currentTs, marketInfo}`, `Feed` oneof `ltpc / fullFeed / firstLevelWithGreeks`, `FullFeed` oneof `marketFF / indexFF`, `MarketFullFeed{ltpc, vtt, oi}`, `LTPC{ltp, ltt, ltq, cp}`, `MarketInfo.segmentStatus map<string,MarketStatus>`, enum `MarketStatus` (PRE_OPEN_START, PRE_OPEN_END, NORMAL_OPEN, NORMAL_CLOSE, CLOSING_START, CLOSING_END); generated with protobuf runtime 7.35.1 | 2026-10-14 | Confirmed from the real file | https://assets.upstox.com/feed/market-data-feed/v3/MarketDataFeed.proto |
| Feed authorize response: `data.authorized_redirect_uri` (wss URL, single-use); docs page title shows `GET /feed/market-data-feed/authorize` under the V3 section (code uses `/v3/feed/market-data-feed/authorize`) | 2026-10-14 | Confirmed (`authorizedRedirectUri` V2 spelling also accepted by code) | https://upstox.com/developer/api-documentation/get-market-data-feed-authorize-v3/ |
