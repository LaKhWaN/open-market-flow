# Forex with Yahoo Finance (dev only)

A way to see the forex dashboard on your own machine **without a broker account**. It reads Yahoo Finance's public chart endpoint (no key) and polls it. The production source for forex stays cTrader ([cTrader setup](ctrader.md)).

> **Development and personal use only.** Yahoo's terms do not allow redistributing its data or commercial use. Never ship this source to customers or put a board built from it in front of other people. The prices are unofficial and delayed.

## Run it

Set `OMF_FOREX_BROKER=yahoo` when you start the forex stack (the port comes from `OMF_PORT` in `.env`, default 8001):

```bash
OMF_FOREX_BROKER=yahoo docker compose -p omf-forex -f docker-compose.yml -f compose.forex.yaml up -d
```

Open the app and look at **Settings**: it shows "Data source: Yahoo Finance (dev only). No login needed." No `CTRADER_*` settings are needed. Without a Docker stack, `OMF_BROKER=yahoo OMF_CONFIG_DIR=config/forex uv run omf serve` does the same.

## Switch back to cTrader

Start the stack again without the variable (the default is cTrader):

```bash
docker compose -p omf-forex -f docker-compose.yml -f compose.forex.yaml up -d
```

Recordings made with Yahoo prices live in the same `var/forex` folder as cTrader ones, and their metadata records `broker: yahoo`.

## What to expect

- **Pairs** use Yahoo's `<PAIR>=X` tickers. **Gold** (`XAUUSD`) is the gold **futures** contract `GC=F`, because Yahoo has no spot gold pair, so it can differ from a broker's spot gold. A pair Yahoo does not know is left out and named in the prepare warnings.
- **Daily bars** are stamped at London midnight. The app maps each to its forex market date (the 17:00 New York day), drops weekend dates and today's unfinished bar. Previous close and ADR can therefore differ slightly from a broker's.
- **Prices** are delayed and unofficial. **Volume is 0** on Yahoo forex, so volume pace and relative volume stay blank.
- **Minute history** covers about the last seven days; Yahoo does not keep older 1-minute data.

## Limits

There is no push feed: the app asks Yahoo for one price per pair every 15 seconds, at most five requests at a time, and waits 1, 2 and 4 seconds before retrying after an HTTP 429 or 5xx answer. If Yahoo keeps refusing, the feed shows as disconnected and reconnects with the usual backoff. A new tick is only recorded when the price or Yahoo's quote time changed, so a closed market stays quiet.
