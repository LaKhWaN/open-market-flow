# Upstox setup guide

Open Market Flow reads market data from **your own** Upstox account through Upstox's free developer APIs. Nothing is placed, modified or cancelled. The app only reads data.

> **Verify before you rely on this guide.** Broker portals and APIs change. Everything below was checked against the official Upstox developer documentation on 2026-10-13. If a screen or limit looks different, the official docs win:
> - Authentication: https://upstox.com/developer/api-documentation/authentication/
> - Analytics token: https://upstox.com/developer/api-documentation/analytics-token/
> - Market data feed (V3): https://upstox.com/developer/api-documentation/v3/get-market-data-feed/
> - Instruments: https://upstox.com/developer/api-documentation/instruments/
> - Rate limits: https://upstox.com/developer/api-documentation/rate-limiting/

## 1. Create an Upstox app

1. Log in to Upstox and open the developer **Apps** page. It is linked from the [authentication docs](https://upstox.com/developer/api-documentation/authentication/).
2. Create a new app. When asked for a **Redirect URL**, enter exactly:

   ```
   http://127.0.0.1:8000/api/broker/callback
   ```

   It must match character for character: `127.0.0.1`, not `localhost`. If you changed `OMF_PORT` in `.env`, use that port here instead of `8000`.
3. Copy the app's **API key** and **API secret** into `.env`:

   ```dotenv
   UPSTOX_API_KEY=your-api-key
   UPSTOX_API_SECRET=your-api-secret
   UPSTOX_REDIRECT_URI=http://127.0.0.1:8000/api/broker/callback
   ```

## 2. Generate an analytics token (recommended)

The analytics token is a **read-only** token valid for **one year**. It avoids the daily login. Per the [analytics token docs](https://upstox.com/developer/api-documentation/analytics-token/), it can call market quotes, historical data, market information and the websocket, and it needs no static IP for these.

1. In Upstox Developer Apps, open the **Analytics** tab and choose **Generate Token**.
2. Copy the token. Upstox allows **one analytics token per account at a time**, so generating a new one replaces the old one.
3. Use it in **one** of these places:
   - **Settings page:** open http://127.0.0.1:8000/settings and paste it into the analytics-token field. It is stored locally in `var/tokens.json`.
   - **`.env` file:** `UPSTOX_ANALYTICS_TOKEN=your-token`, then `docker compose up -d` to restart with it.
4. On the Settings page, check that the broker status shows connected with method `analytics_token` and an expiry about a year away.

The token gives read access to your account's market data APIs. Treat it like a password: never paste it into issues, chats or screenshots.

> **Live feed:** confirmed on 2026-10-14 against a real account: the analytics token authorises the V3 market data feed as well as historical data, so no daily login is needed. If that ever changes (the feed fails with an authorisation error while historical data works), use the OAuth login below for the live feed.

> **Common mistake:** the analytics token is a long string starting with `eyJ`. It goes in `UPSTOX_ANALYTICS_TOKEN`, not `UPSTOX_API_KEY`. `omf config validate`, `omf prepare` and `omf serve` warn if they find a token in the API-key field. With an analytics token you don't need the API key or secret at all.

## 3. OAuth login (fallback)

If you don't use an analytics token, or the live feed rejects it:

1. Make sure `UPSTOX_API_KEY`, `UPSTOX_API_SECRET` and `UPSTOX_REDIRECT_URI` are set in `.env`, then run `docker compose up -d`.
2. Open **Settings** and choose **Log in with Upstox**. You are sent to Upstox's login page, then back to `http://127.0.0.1:8000/api/broker/callback`, and finally to the Settings page.
3. The resulting access token is stored locally in `var/tokens.json`.

**The access token expires at 03:30 IST the next day, whenever it was created.** With OAuth you must log in again every trading morning, before 09:15 IST.

## 4. Prepare and start

```bash
docker compose run --rm backend omf prepare
```

This downloads the instrument list (Upstox refreshes it daily around 06:00 IST), the NSE F&O ban list, and about 50 days of daily candles per F&O stock and its current-month future. It is throttled to stay well inside Upstox's rate limits (50 requests/second, 500/minute, 2000 per 30 minutes per user), so expect it to take a few minutes.

The live feed subscribes about 400 instruments (each F&O stock plus its current-month future) in `full` mode. Upstox allows up to 2000 instruments per connection in that mode, with 2 connections per user.

## 5. Look at a day the app wasn't running for

```bash
docker compose run --rm backend omf backfill-day             # latest finished session
docker compose run --rm backend omf backfill-day 2026-10-13  # a specific day
docker compose restart backend
```

This rebuilds a finished session from Upstox's 1-minute history (about 430 requests, under a minute) and saves it as a normal recording. The newest one becomes the closing board on `/` and `/flow`, and every one is listed under **Replay**. Two differences from a live recording: there are no ticks, so `omf verify-recording` has nothing to check, and each minute's candle is Upstox's rather than built from ticks. The command never overwrites a live recording; pass `--force` to rebuild a day that was already backfilled.

## Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| Upstox login page says the redirect URI is invalid | The Redirect URL in your Upstox app doesn't exactly match `UPSTOX_REDIRECT_URI` | Make both exactly `http://127.0.0.1:8000/api/broker/callback` (or your `OMF_PORT`). `localhost` ≠ `127.0.0.1`. |
| Broker status: not connected / `401` in logs | Token missing, expired (OAuth: after 03:30 IST), or replaced by a newer analytics token | Generate a new analytics token, or log in again from Settings |
| Warning: `UPSTOX_API_KEY holds a token, not an API key` | The analytics token was pasted into the API-key line of `.env` | Move it to `UPSTOX_ANALYTICS_TOKEN=` and leave `UPSTOX_API_KEY` empty |
| Historical data works but the live feed fails to authorise | The analytics token isn't accepted by the market data feed (see "Known gap" above) | Use the OAuth login for the session |
| Badge shows `STALE` during market hours | Feed disconnected, or your network dropped | `docker compose logs -f backend`; the app reconnects automatically. If it keeps failing, restart with `docker compose restart backend` |
| `429` / "too many requests" during prepare | Another tool is using the same account's API quota | Stop other tools and re-run `omf prepare`; it resumes from what is already stored |
| Prepare warns that the F&O ban list could not be fetched | The NSE website blocked or changed the download | The boards still work; banned stocks just aren't greyed out today. Try again later. The URL is `ban_list.url` in `config/app.yaml`. |
| A stock is listed as excluded with `no_adr` | Fewer than the minimum completed daily sessions (new listing), or a split/bonus gap was detected | See `data/corporate_actions.csv` and the warnings in `docker compose logs backend` |
| Board is empty at 09:15 | The first 1-minute candle finishes at 09:16 | Wait one minute |
| `HOLIDAY` badge on a trading day | `config/calendar.yaml` is out of date | `docker compose run --rm backend python scripts/sync_calendar.py --help` and sync the current year |
