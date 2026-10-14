# Second broker adapter: research

Researched on: 2026-10-14 by an AI research agent (not yet reviewed by a maintainer). Sources are official documentation, official SDK source, and the OpenAlgo docs and repository. The Angel One and Fyers documentation sites are JavaScript apps that did not render for the research tooling, so many cells read "Not documented" (meaning: not found in a readable official source), not "does not exist". A maintainer must re-check those cells in a browser before an adapter plan is written.

## Candidates

| Candidate | Official docs (verify the URL is current) |
|---|---|
| Angel One SmartAPI | https://smartapi.angelbroking.com/docs |
| Fyers API v3 | https://myapi.fyers.in/docsv3 |
| OpenAlgo (multi-broker bridge, AGPL-3.0) | https://docs.openalgo.in |

## Requirements (from Open Market Flow's adapter contract)

R1 Free market-data access for account holders.
R2 Instrument master that identifies NSE stock futures and their underlying equities.
R3 Daily candles for ~50 calendar days per equity (and whether they are corporate-action adjusted).
R4 Today's 1-minute candles for backfill, with OI for futures.
R5 Streaming of ~400 instruments (≈200 equities + ≈200 futures) on one user account, with LTP, exchange
   timestamp, cumulative day volume, OI, previous close.
R6 Rate limits that allow the pre-market fetch (≈200 daily-history calls) within a few minutes.
R7 Auth: how long a token lasts; whether a daily interactive login (or TOTP) is required.
R8 Terms: personal-use restrictions, static-IP requirements, and anything else affecting self-hosting.
R9 Licence of any SDK we would depend on (compatible with Apache-2.0?).

## Findings

| Requirement | Angel One SmartAPI | Fyers API v3 | OpenAlgo |
|---|---|---|---|
| R1 | Not documented. | Page meta text says "for absolutely free" (marketing text, not a terms page) [https://myapi.fyers.in/docsv3] | Free and open source; data access depends on the connected broker [https://docs.openalgo.in/api-documentation/v1/data-api/history.md] |
| R2 | Not documented. The old scrip-master URL returned 404 and the current one was not confirmed; the SDK has no master loader [https://github.com/angel-one/smartapi-python] | CSV files `NSE_FO.csv` and `NSE_CM.csv` (HTTP 200); futures have an underlying-name column and instrument type code 11; no header row, official field list not read [https://public.fyers.in/sym_details/NSE_FO.csv] | `GET /api/v1/instruments?exchange=NFO` returns symbol, name, expiry, lotsize, instrumenttype, tick_size and more; `name` holds the underlying, with no key linking a future to its equity row [https://docs.openalgo.in/api-documentation/v1/data-api/instruments.md] |
| R3 | Endpoint `/rest/secure/angelbroking/historical/v1/getCandleData`; per-request cap and adjustment not documented [https://github.com/angel-one/smartapi-python/blob/main/SmartApi/smartConnect.py] | `history()` supports resolution `1D`; range caps and adjustment not documented [https://pypi.org/project/fyers-apiv3/] | `POST /api/v1/history` with interval `D`; adjustment not documented, depends on the broker [https://docs.openalgo.in/api-documentation/v1/data-api/history.md] |
| R4 | `getCandleData` plus a separate `getOIData` endpoint; official limits not documented; a forum user reports a 500-candle cap (unverified) [https://smartapi.angelone.in/smartapi/forum/post/16438] | Resolution `1` exists; the only `include_oi` option found is on the expired-F&O endpoint; OI on live history not documented [https://pypi.org/project/fyers-apiv3/] | Same history endpoint with `1m`; `oi` field always present (0 when none); intraday "typically available for the last 30-90 days" [https://docs.openalgo.in/api-documentation/v1/data-api/history.md] |
| R5 | WebSocketV2 fields: exchange_timestamp, last_traded_price, volume_trade_for_the_day, closed_price, open_interest (OI only in snap-quote mode); a forum answer gives 1000 tokens per session and a moderator says 3 connections per client code (forum-sourced) [https://github.com/angel-one/smartapi-python/blob/main/SmartApi/smartWebSocketV2.py] | Tick fields include ltp, vol_traded_today, last_traded_time, exch_feed_time, OI, prev_close_price; capacity is stated as 200 symbols in the README but 5000 in a code constant (conflict) [https://pypi.org/project/fyers-apiv3/] | Separate websocket proxy with LTP, Quote and Depth modes; sample has ltp, open, high, low, close, volume, but no exchange timestamp or OI; limits not documented on that page [https://docs.openalgo.in/api-documentation/v1/websockets.md] |
| R6 | getCandleData 3/s, 180/min, 5000/hour (moderator table); about 200 daily calls take roughly 70 s on paper; users report false denials, so budget retries [https://smartapi.angelone.in/smartapi/forum/post/16438] | Not documented in official pages read; unofficial posts mention a daily cap and 429 errors [https://fyers.in/community/fyers-api-rha0riqv/post/rate-limit---v3-U6UAB9DjULwdnae] | General API 50/s per `.sample.env` (code fallback 10/s), per IP; broker limits still apply [https://docs.openalgo.in/api-documentation/v1/rate-limiting.md] |
| R7 | Programmatic login with client code, PIN and TOTP (`generateSession`); no browser step but the TOTP secret is needed; token lifetime not documented [https://github.com/angel-one/smartapi-python/blob/main/README.md] | Browser login flow (`generate_authcode`, `generate_token`); token lifetime and whether a daily login is forced not documented [https://pypi.org/project/fyers-apiv3/] | Session expires by default at 03:00 IST, then a broker re-login is needed [https://docs.openalgo.in/developers/design-documentation/40-logout-and-session-expiry.md] |
| R8 | Not documented; the SDK accepts client IP/MAC parameters but no static-IP statement was found [https://github.com/angel-one/smartapi-python/blob/main/SmartApi/smartConnect.py] | Not documented. | Docs say "Free (Open Source, AGPL License)" and mention commercial use "with compliance"; running it as a separate server versus copying code is not discussed [https://docs.openalgo.in/] |
| R9 | The repository has no LICENSE file and no licence in setup or README, so compatibility with Apache-2.0 is unknown [https://github.com/angel-one/smartapi-python] | MIT (sdist LICENSE.txt, "Copyright (c) 2019 FYERS"); compatible with Apache-2.0 [https://pypi.org/project/fyers-apiv3/] | AGPL-3.0; not compatible with copying code into an Apache-2.0 project [https://github.com/marketcalls/openalgo/blob/main/License.md] |

Each cell: the fact, then the source URL in brackets. "Not documented" is a valid answer.

## OpenAlgo licence note

OpenAlgo is AGPL-3.0. Open Market Flow is Apache-2.0, so we must not copy OpenAlgo code. Using a separately
running OpenAlgo server over its HTTP/WebSocket API is a different question; record what OpenAlgo's own
docs and licence text say about it, and flag it for the maintainer. This note is not legal advice.

## Decision

Chosen: **none yet; the final choice is deferred** until the open questions below are checked in a browser and with a live smoke test. No candidate meets R1, R2, R4 and R5 with fully documented evidence.

- Fyers API v3 is closest on documented streaming fields (OI, previous close, exchange feed time, cumulative volume) and has an MIT SDK. Its streaming capacity statements conflict (200 vs 5000), and OI on live history is undocumented.
- Angel One SmartAPI has a programmatic login with no browser step (a TOTP secret is needed) and clear rate-limit figures from a moderator post, but its SDK repository has no visible licence, its master-file URL is unconfirmed, and several facts are forum-sourced.
- OpenAlgo documents R2 and R4 well, but its normalised ticks may lack exchange timestamp and OI, its limits depend on the connected broker, it needs a daily re-login, and its AGPL-3.0 licence rules out copying its code. Running it as a separate process and calling its HTTP/WebSocket API is a legal question for the maintainer (not legal advice).

Rejected for now: none outright. OpenAlgo is last in line because it adds a second moving part and a licence question.

Open questions to resolve during implementation:

1. Fyers streaming: 200 or 5000 symbols, connection and user limits, and does it carry OI for futures?
2. Fyers live `history()`: OI for futures, range caps, adjusted data?
3. Fyers token lifetime: is a daily browser login forced?
4. Angel master file: current URL and schema, and does it link a stock future to its equity?
5. Angel official pages: free-data statement, token lifetime, per-request candle caps, static-IP policy.
6. Angel SDK licence: why does the repository have no LICENSE file?
7. OpenAlgo: do normalised ticks carry exchange timestamp, OI and previous close?
8. OpenAlgo legal check: does a separately running server keep this project clear of AGPL obligations?
