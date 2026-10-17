import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import type { Page, Route } from "@playwright/test";

function fixture<T = unknown>(name: string): T {
  const path = fileURLToPath(new URL(`../src/test/fixtures/${name}`, import.meta.url));
  return JSON.parse(readFileSync(path, "utf8")) as T;
}

const snapshot = fixture<Record<string, unknown>>("snapshot.json");
const detailAlpha = fixture("detail-ALPHA.json");
const statusLive = fixture<Record<string, unknown>>("status-live.json");
const statusReplay = fixture<Record<string, unknown>>("status-replay.json");
const universe = fixture("universe.json");
const sessions = fixture("sessions.json");
const methodology = fixture("methodology.json");

/** A /api/flow body for the fixture snapshot: a short straight path per stock to its % change. */
function flowFor(snap: Record<string, unknown>): unknown {
  const points = snap.map as Array<{ symbol: string; sector: string; pct_change: number | null }>;
  return {
    as_of: snap.as_of,
    mode: "live",
    session_open: "2026-10-13T09:15:00+05:30",
    minutes: 50,
    stocks: points.map((p) => ({
      symbol: p.symbol,
      sector: p.sector,
      direction: null,
      signed_strength: null,
      banned: false,
      pct_change: p.pct_change,
      path: Array.from({ length: 50 }, (_, i) => (p.pct_change == null ? null : Math.round(((p.pct_change * (i + 1)) / 50) * 100) / 100)),
      open: 100,
      high: 103,
      low: 98,
      last: 101,
      volume: 1000,
      vol_pace: 1.1,
      rel_volume: 1.4,
    })),
    profiles: {},
  };
}

export interface MockOptions {
  /** false → /api/snapshot answers 404 and the stream sends no snapshot (before 09:16). */
  snapshot?: boolean;
}

function json(route: Route, body: unknown, status = 200): Promise<void> {
  return route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
}

function sse(events: Array<[string, unknown]>): string {
  const lines = ["retry: 600000", ""];
  for (const [type, data] of events) lines.push(`event: ${type}`, `data: ${JSON.stringify(data)}`, "");
  return `${lines.join("\n")}\n`;
}

export async function mockApi(page: Page, options: MockOptions = {}): Promise<void> {
  const withSnapshot = options.snapshot ?? true;
  const replayStatus = { ...statusReplay, replay: null, as_of: null };

  await page.route("**/api/**", async (route) => {
    const url = new URL(route.request().url());
    const source = url.searchParams.get("source") ?? "live";
    const live = source === "live";

    switch (url.pathname) {
      case "/api/stream": {
        const events: Array<[string, unknown]> = [["status", live ? statusLive : replayStatus]];
        if (live && withSnapshot) events.push(["snapshot", snapshot]);
        if (live && withSnapshot)
          events.push([
            "quotes",
            {
              as_of: snapshot.as_of,
              indices: [{ key: "NSE_INDEX|Nifty 50", label: "NIFTY 50", ltp: 22777.85, prev_close: 22622.7, change: 155.15, pct: 0.69 }],
              prices: {},
            },
          ]);
        return route.fulfill({
          status: 200,
          headers: { "Content-Type": "text/event-stream", "Cache-Control": "no-cache" },
          body: sse(events),
        });
      }
      case "/api/status":
        return json(route, live ? statusLive : replayStatus);
      case "/api/snapshot":
        return live && withSnapshot ? json(route, snapshot) : json(route, { detail: "No snapshot yet" }, 404);
      case "/api/journal":
        return json(route, { trades: [], summary: { trades: 0, closed: 0, wins: 0, losses: 0, win_rate: null, net_pnl: 0 }, by_day: [], tags: [] });
      case "/api/flow":
        return live && withSnapshot ? json(route, flowFor(snapshot)) : json(route, { detail: "no snapshot yet" }, 404);
      case "/api/stocks/ALPHA":
        return json(route, detailAlpha);
      case "/api/universe":
        return json(route, universe);
      case "/api/methodology":
        return json(route, methodology);
      case "/api/replay/sessions":
        return json(route, sessions);
      case "/api/broker/status":
        return json(route, statusLive.broker);
      default:
        return json(route, { detail: "Not Found" }, 404);
    }
  });
}
