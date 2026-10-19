# Spec: Forex launch (OAuth, customer-owned data)

Date: 2026-10-19. Status: agreed direction; the exact pricing formula and hosting provider are open (see "Open questions").

## Decisions

1. **Forex first, for a US / global audience.** India launch is not planned in this model. US equities come later (Alpaca Connect), after Forex ships.
2. **$0 data cost.** We never buy or redistribute market data. Each customer connects **their own broker account through OAuth**, and the app uses *their* token to load *their* board. No customer ever sees data fetched with another customer's token.
3. **Broker: cTrader Open API (Spotware).** One OAuth integration covers every cTrader-affiliated broker (demo and live accounts). Scope **`accounts`** (read-only). The app never trades.
   - Authorization URL: `https://id.ctrader.com/my/settings/openapi/grantingaccess/?client_id=…&redirect_uri=…&scope=accounts&product=web`
   - Token endpoint: `https://openapi.ctrader.com/apps/token` (`grant_type=authorization_code` or `refresh_token`); access token lifetime 2,628,000 s (~30 days); refresh token does not expire; refreshing invalidates the old pair.
   - Transport: Protobuf `ProtoMessage` frames over secure WebSocket, `demo.ctraderapi.com:5035` / `live.ctraderapi.com:5035`; demo and live need separate connections.
   - Limits: 50 requests/s per connection, 5/s for historical data.
   - Protocol definitions: `spotware/openapi-proto-messages` (MIT), pinned at commit `3fd8bddfbe0c`.
4. **Forex market time = New York + 7 h** (the broker-standard "server time"). The forex day (17:00 New York rollover) runs **00:00–24:00 market time, Monday–Friday**, so the existing per-date session, recording and replay model applies unchanged. The UI shows times in **America/New_York**.
5. **Universe:** the 28 major/cross pairs of USD, EUR, GBP, JPY, CHF, AUD, NZD, CAD, plus XAUUSD. Sector = base currency (XAU → METALS) until a proper currency-strength meter replaces sectors.
6. **What forex lacks:** no exchange volume (cTrader gives tick volume; one tick = 1), no open interest, no ban list, no index strip. Engine features that need them are switched off by config (OI and sector weights may be 0), not deleted.
7. **NSE/Upstox keeps working unchanged.** A market is a **config directory** (`config/` for NSE, `config/forex/` for Forex) with its own `data_dir`, so recordings never collide.
8. **Prices keep 5 decimals for forex** (2 for NSE), set by the market config.
9. **Compliance posture (US):** impersonal analytics only (same output for every user, no signals tailored to a user's positions, no order placement, no copy trading, no performance claims) to stay within the CFTC Rule 4.14(a)(9) publisher exemption. Wording guard stays on. Legal review before charging.
10. **Pricing:** one subscription per market, all features included, the *n*th subscriber pays an escalating price (formula with a floor, settled in the billing plan). Payments through a merchant of record usable from India (Dodo Payments or Paddle).

## Roadmap (one plan each)

| Plan | Scope | Ships |
|---|---|---|
| **09 Forex foundation + cTrader OAuth** | Market time zone and profile config, 5-decimal prices, forex universe and prepare, cTrader protocol client, OAuth + tokens, adapter, broker wiring, market API, minimal UI (digits, time zone, session length), docs | A self-hosted forex board on a cTrader demo account, end to end |
| 10 Forex UI | Currency-strength meter replacing sectors, session bands (Asia/London/New York), pip-based levels, forex copy on landing/home, stats time buckets per market, replay across the market-time day | A forex board that reads like a forex product |
| 11 Hosted multi-tenant | User accounts and login, per-user cTrader tokens (encrypted at rest), one engine per subscriber, deployment and domain | The hosted product (each user sees only their own data) |
| 12 Billing | Merchant of record (Dodo/Paddle), nth-subscriber price ladder per market, entitlement gate, live price counter on the landing page, terms/privacy/refund pages | Paid launch |
| 13 US market | Alpaca Connect adapter (OAuth), US equity profile | Second market |

## Open questions

- Pricing formula (floor and step) and whether the early price is locked for life → Plan 12.
- Hosting provider and region → Plan 11.
- Whether cTrader echoes the OAuth `state` parameter (undocumented) → verified manually in Plan 09; a single-pending-login fallback is specified.
- cTrader app approval timing (Spotware reviews new apps) → the maintainer registers the app now.
