# Open Market Flow

**A self-hosted intraday dashboard for Indian F&O stocks. Every number is explained, and nothing repaints.**

> Open Market Flow is an analytics tool, **not investment advice**. Read [DISCLAIMER.md](DISCLAIMER.md) before use.

## What it is

Open Market Flow puts the ~200 NSE stocks that have futures & options on one glanceable page, refreshed every minute:

- **Where the market is leaning.** A breadth bar shows stocks up vs down. A dot map shows every F&O stock by sector, and a sector-flow ranking sits beside it.
- **Which stocks are moving most strongly and cleanly.** Two boards show the top 20 *bullish* and the top 20 *bearish* stocks, ranked by a published strength score.
- **For each stock on a board:**
  - a 5-minute chart with a rule-based **order block zone**, **liquidity levels**, VWAP, the previous day's high/low, and the level where the chart idea is **invalidated**;
  - a **setup-quality score**, always shown with its component breakdown;
  - a plain-English **"why it's here"**.

Every metric has a written, testable definition. The in-app **Methodology** page (also at [docs/methodology.md](docs/methodology.md)) is generated from the same config the engine uses, so the documentation cannot drift from the code.

It is built around three promises:

1. **Open.** The whole methodology is documented, including the parts paid tools keep hidden.
2. **Free.** You bring your own broker API. Upstox offers free market-data APIs to account holders.
3. **Point-in-time correct.** At any minute the app uses only data that existed at that minute. Replays of recorded days show exactly what was knowable then.

## What it is not

- **Not a tips service.** It never tells you to trade. It shows *reference levels* and *invalidation levels* and calls them nothing more.
- **Not proof of institutional activity.** An "order block" here is a chart interpretation built from fixed rules. It is not evidence that anyone placed orders there.
- **Not a predictor.** The setup-quality score is a transparent v0 heuristic. It makes no claim of predictive power.
- **Not a hosted website.** It runs on your machine with your broker account. See [Data, privacy and redistribution](#data-privacy-and-redistribution).

## Quick start

You need:

- [Docker](https://docs.docker.com/get-docker/) with **Docker Compose v2.24 or newer** (`docker compose version`).
- An internet connection.
- For live data: an Upstox account with API access (free). See the [Upstox setup guide](docs/setup/upstox.md).

### 1. Try it with synthetic data (no broker account needed)

```bash
git clone <this repository's URL> open-market-flow
cd open-market-flow
mkdir -p var var-fake
docker compose -f docker-compose.yml -f compose.fake.yaml up --build
```

Open **http://127.0.0.1:8000**. The boards fill with deterministic synthetic data within about two minutes. Nothing here is real market data. Stop with `Ctrl+C`.

**Linux only:** if the backend logs `/app/var ... is not writable`, run this once and start again:

```bash
printf 'OMF_UID=%s\nOMF_GID=%s\n' "$(id -u)" "$(id -g)" >> .env
```

### 2. Connect your Upstox account

1. Create your settings file: `cp .env.example .env` (skip this if `.env` already exists).
2. Follow [docs/setup/upstox.md](docs/setup/upstox.md) to create an Upstox app and generate an **analytics token**.
3. Put the token in `.env` (`UPSTOX_ANALYTICS_TOKEN=...`), or paste it later on the **Settings** page.
4. Start the stack in the background:

   ```bash
   docker compose up -d --build
   ```

5. Open **http://127.0.0.1:8000**, go to **Settings**, and check that the broker status shows connected.
6. Prepare today's data (instruments, F&O ban list, ~50 days of daily history, average daily ranges):

   ```bash
   docker compose run --rm backend omf prepare
   ```

During market hours the boards appear about two seconds after each minute closes, starting 09:16 IST.

## Daily use

- **Leave it running.** `docker compose up -d` keeps the stack up across reboots (`restart: unless-stopped`). The backend records every trading session to `var/recordings/`.
- **Before 09:15 IST**, check that the day is prepared. If the status badge or logs say data is missing, run `docker compose run --rm backend omf prepare`.
- **Starting mid-session is fine.** The app backfills today's 1-minute candles from the broker, then continues from the live feed.
- **Status badge:**

  | Badge | Meaning |
  |---|---|
  | `LIVE` | A tick arrived within the last 15 seconds during market hours |
  | `STALE` | The market is open but no tick for longer than that; the numbers on screen are frozen at the time shown |
  | `REPLAY <date time>` | You are watching a recorded session |
  | `MARKET CLOSED` | Outside session hours; the last session's closing board is shown |
  | `HOLIDAY` | NSE trading holiday per `config/calendar.yaml` |

- **If you log in with OAuth instead of the analytics token**, the Upstox access token expires at **03:30 IST every day**. Log in again from **Settings** each morning.
- **Logs:** `docker compose logs -f backend`
- **Stop:** `docker compose down` (your recordings in `var/` are kept).
- **Update:** `git pull && docker compose up -d --build`

## Replay

Every recorded day lives in `var/recordings/YYYY-MM-DD/` (raw ticks plus 1-minute candles). Open **Replay** in the app, pick a date, then play, pause, step one minute at a time, or change the speed. The board, map and charts rebuild exactly as they looked live at each minute. Live and replay run through the same engine code.

### Recording a demo GIF

If you want to show the app to someone, record a **replay of your own session**:

1. Start a replay of one of your recorded days and play it at 10×–30×.
2. Screen-record the browser window (on macOS, `Cmd+Shift+5`; on Linux, any screen recorder).
3. Convert it to a GIF: `ffmpeg -i demo.mov -vf "fps=12,scale=1200:-1:flags=lanczos" -loop 0 demo.gif`
4. Crop out anything personal (Settings page, token fields, account names).

Never record someone else's data, or screens from a paid product. Never publish a live, continuously updating view of broker data (see below).

## Configuration

| File | What it controls |
|---|---|
| `config/scoring.yaml` | Every engine parameter: ADR window, strength `K`, swing size, order-block rules, liquidity tolerance, OI threshold, quality weights |
| `config/app.yaml` | Server address, session timings, freshness threshold, recording, paths, F&O ban-list source |
| `config/calendar.yaml` | NSE holidays and special sessions (Muhurat). Refresh yearly with `docker compose run --rm backend python scripts/sync_calendar.py --help` |
| `data/sectors.csv`, `data/sector_overrides.csv` | Stock → sector mapping |
| `data/corporate_actions.csv` | Splits/bonuses used to keep the average daily range honest |
| `.env` | Broker keys and tokens, and Docker overrides. **Never commit this file.** |

After editing a config file, run `docker compose restart backend`. The Methodology page always shows the values the engine is using.

## Accessing from your phone (optional, LAN)

By default the app listens on `127.0.0.1` only, so nothing on your network can reach it. To open it from a phone on the **same trusted network**:

1. Set a password in `.env`: `OMF_LAN_PASSWORD=<a long random password>`.
2. In `config/app.yaml`, set `server.lan_access: true`.
3. In `.env`, set `OMF_BIND=0.0.0.0`.
4. Run `docker compose up -d`, then browse to `http://<your computer's LAN IP>:8000`.

The connection is plain HTTP, so anyone on the same network can see the traffic. Don't use this on public Wi-Fi, and don't forward the port to the internet.

## Data, privacy and redistribution

- **Your data stays on your machine.** Broker keys and tokens live in `.env` and `var/tokens.json`. They are sent only to your broker.
- **No telemetry.** The app does not report anything to anyone.
- **Broker market data is licensed for your personal use.** Exchange data-vending rules forbid showing it to other people. Brokers state this, and we assume it for all of them. So:
  - Don't host this app for others, and don't put it on the public internet.
  - Don't share `var/recordings/` or exports of them.
  - Never commit market data to a repository. CI blocks recordings, Parquet/DuckDB files and real instrument keys in fixtures.

## FAQ

**Does it tell me what to trade?**
No. It ranks stocks by a published formula and draws rule-based zones and levels. What you do with that is your decision. See [DISCLAIMER.md](DISCLAIMER.md).

**Does anything repaint?**
No. At minute *t* the engine sees only data up to *t*. Swing points exist only after the candles that confirm them have closed. Zones keep their full history, including when they formed and when they were invalidated. Automated no-lookahead and determinism tests enforce this.

**Why did a stock drop off the board?**
It became *choppy*: the move is no longer one-sided enough under the strength rule. Or it moved below the top 20, or it is in the F&O ban list (banned stocks are shown greyed out). A stock with too little daily history has no average daily range and is listed as excluded.

**The badge says STALE during market hours.**
The feed stopped delivering ticks. Check `docker compose logs backend` for disconnects or token errors. See the troubleshooting table in [docs/setup/upstox.md](docs/setup/upstox.md).

**Which brokers are supported?**
Upstox in v0.1. The broker layer is an adapter interface, so other brokers can be added. See [CONTRIBUTING.md](CONTRIBUTING.md).

**How much disk does recording use?**
It depends on market activity. Check with `du -sh var/recordings`. Delete old days you no longer want to replay.

**Where is each rule defined?**
On the in-app Methodology page and in [docs/methodology.md](docs/methodology.md). The architecture is described in [docs/architecture.md](docs/architecture.md).

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md) for local setup without Docker, tests, coding rules and how to add a broker adapter. Report security issues as described in [SECURITY.md](SECURITY.md).

## Disclaimer

Open Market Flow is an analytics and visualisation tool. It is not investment advice, research, or a recommendation to trade any security, and its authors are not SEBI-registered investment advisers or research analysts. Order blocks and liquidity levels are chart interpretations, not evidence of institutional orders. Trading derivatives carries substantial risk of loss. Full text: [DISCLAIMER.md](DISCLAIMER.md).

## License

[Apache License 2.0](LICENSE). Third-party notices, including the TradingView Lightweight Charts™ attribution, are in [NOTICE](NOTICE).
