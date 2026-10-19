# cTrader setup guide (forex)

The forex profile reads prices from **your own** cTrader account through Spotware's cTrader Open API. Nothing is placed, modified or cancelled: the login asks for the read-only `accounts` scope and the app never sends a trading message. A free **demo** account is enough.

> **Verify before you rely on this guide.** Broker and Spotware portals change. If a screen looks different, the official docs win: https://help.ctrader.com/open-api/

## 1. Get a cTrader ID and a demo account

1. Create a **cTrader ID** (one login for all cTrader brokers) when you register with any cTrader broker. Most offer a free demo account.
2. Open a **demo** account with that broker. Note it is a demo account: the app uses the demo environment by default.

## 2. Register an Open API app

1. Sign in at https://openapi.ctrader.com with your cTrader ID and create an application.
2. When asked for a **Redirect URI**, enter exactly:

   ```
   http://127.0.0.1:8001/api/broker/callback
   ```

   It must match character for character: `127.0.0.1`, not `localhost`. If you set `OMF_PORT` to something other than `8001`, use that port instead.
3. Spotware **reviews new apps** before they can be used. Until yours is approved, the login page will not accept it. This can take a while.
4. Copy the app's **Client ID** and **Secret** into `.env` (create it with `cp .env.example .env` if needed):

   ```dotenv
   CTRADER_CLIENT_ID=your-client-id
   CTRADER_CLIENT_SECRET=your-client-secret
   CTRADER_REDIRECT_URI=http://127.0.0.1:8001/api/broker/callback
   ```

   The forex stack serves on port 8001. If your `.env` sets `OMF_PORT`, set it to `8001` or remove it, so the stack and the redirect URI agree.

## 3. Start the forex stack and log in

```bash
docker compose -p omf-forex -f docker-compose.yml -f compose.forex.yaml up -d --build
```

This runs the app with `config/forex` on http://127.0.0.1:8001, with its data in `./var/forex`. The NSE stack and its data in `./var` are untouched, and `-p omf-forex` keeps the two stacks separate.

1. Open http://127.0.0.1:8001/settings and choose **Log in with cTrader**.
2. Sign in at cTrader and allow access. You are sent back to the Settings page.
3. The Settings page should now show `cTrader demo account <id>`. The token is stored locally in `var/forex/` and refreshed automatically.

The market runs from Sunday 17:00 to Friday 17:00 New York time. The app shows it on a "FX" clock where the 17:00 New York rollover is 00:00, so a trading day runs 00:00 to 23:59 FX time, Monday to Friday. The last minute (23:59 to 24:00 FX, which is 16:59 to 17:00 New York) is not evaluated, and the badge can read MARKET CLOSED or STALE briefly around 23:59 to 00:02 while the day rolls over. On weekends the badge shows MARKET CLOSED.

## Which pairs

`market.symbols` in `config/forex/app.yaml` lists 29 pairs: the majors, the cross pairs and `XAUUSD`. Names must match your broker's symbol names exactly. The day's pairs are fixed when the day is prepared and saved to `var/forex/prepared/<date>.json` (the FX date, for example `2026-10-19.json`). After editing the list, delete that day's file, then restart with `docker compose -p omf-forex -f docker-compose.yml -f compose.forex.yaml restart backend`. Without deleting it, the old list stays until the next FX day. If none of the listed pairs exists at your broker, the day is not saved and the app retries every 30 seconds, with the missing names in the logs.

## Demo or live

`broker.environment` in `config/forex/app.yaml` is `demo` or `live`. The default is `demo`. Use `live` only if your login should read a live account's prices. The app still only reads.

## Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| The cTrader login page shows a 400 or "invalid redirect" message | The Redirect URI in your Open API app doesn't exactly match `CTRADER_REDIRECT_URI`, or the app isn't approved yet | Make both exactly `http://127.0.0.1:8001/api/broker/callback` (or your `OMF_PORT`). Check Spotware has approved the app. |
| Settings says "Set CTRADER_CLIENT_ID and CTRADER_CLIENT_SECRET in .env" | The two values are missing in `.env`, or the stack was started before you added them | Add them, then run the `up -d` command again |
| Status starts with `cTrader login failed: cTrader token request failed: <errorCode>` (or the feed says `token invalid: log in again`) | The refresh token lapsed, or access was removed in your cTrader ID settings | Log in again from Settings |
| The login button returns 400 with `Set CTRADER_CLIENT_ID and CTRADER_REDIRECT_URI in .env, then restart` | Those values are missing, or were added after the stack started | Add them to `.env`, then run the `up -d` command again. A plain `restart` does not reload `.env`. |
| A pair is missing from the boards | The symbol name isn't on your account, or differs in spelling (`XAUUSD` vs `GOLD`) | Names must match your broker's exactly. Check `docker compose logs backend` for "cTrader symbol ... not found" and fix `market.symbols`. |
| Badge shows MARKET CLOSED | It is Saturday, or Sunday before 17:00 New York | Wait for the weekly open |
| Badge shows `STALE` during market hours | Feed disconnected, or your network dropped | `docker compose -p omf-forex logs -f backend`; the app reconnects automatically |
| "this cTrader login has no demo account" | The cTrader ID has only live accounts | Open a demo account, or set `broker.environment: live` |

## First live check (maintainer)

The code was built against Spotware's documented API and a fake server. Before calling the forex profile done, check these once against a real account:

- [ ] Settings shows `cTrader demo account <id>`.
- [ ] Confirm cTrader D1 bars open at 17:00 New York. The adapter maps each bar to its FX date; if the bars are UTC-aligned instead, Sunday-evening data would be dropped and the previous close and daily range would shift by a few hours.
- [ ] During market hours `/flow` fills within two minutes, and prices show 5 decimals.
- [ ] Note whether the OAuth callback URL carried a `state` parameter. If it did, remove the single-pending-login fallback in Plan 11.
- [ ] Verify the direction of `hasMore` in `GetTrendbars`. The adapter assumes a response holds the newest chunk and pages backward. If the real server sends the oldest chunk, newer bars would be dropped: page both ways.
- [ ] Check the per-request trendbar range caps for long D1 ranges (prepare asks for about 50 days).
- [ ] The login scope is read-only (`accounts`) and the app never sends trading messages. Confirm no order or position requests appear in the logs.
