import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("echarts", () => ({ init: vi.fn(() => ({ setOption: vi.fn(), resize: vi.fn(), dispose: vi.fn() })) }));

import type { ZoneStatsOut } from "../../api/types";
import { jsonResponse, mockFetch } from "../../test/mockFetch";
import { StatsPage } from "./StatsPage";

const BASE: ZoneStatsOut = {
  from_date: "2025-10-10", to_date: "2026-01-07", sessions: 2, zones: 3, config_hash: "h1", min_sample: 30,
  rows: [
    { dimension: "all", key: "all", zones: 3, held: 1, invalidated: 1, untested: 1, resolved: 2, sufficient: false,
      hold_rate: null, ci_low: null, ci_high: null, median_minutes_to_invalidation: null },
    { dimension: "direction", key: "bullish", zones: 40, held: 20, invalidated: 15, untested: 5, resolved: 35, sufficient: true,
      hold_rate: 0.571, ci_low: 0.41, ci_high: 0.72, median_minutes_to_invalidation: 25 },
  ],
  skipped: [{ session_date: "2026-01-08", reason: "session not complete yet; counted from the next day" }],
  note: "Counts describe order-block zones in your own recorded sessions.",
};

const renderPage = () => render(<MemoryRouter><StatsPage /></MemoryRouter>);

afterEach(() => vi.unstubAllGlobals());

describe("StatsPage", () => {
  it("shows totals, rates with intervals, insufficient groups and skipped days", async () => {
    mockFetch({ "/api/stats/zones": BASE });
    renderPage();
    expect(await screen.findByText("2 sessions · 3 zones")).toBeInTheDocument();
    expect(screen.getByText(BASE.note)).toBeInTheDocument();
    const all = screen.getByRole("table", { name: "All zones" });
    expect(within(all).getByText("Insufficient data (2 of 30)")).toBeInTheDocument();
    const direction = screen.getByRole("table", { name: "Direction" });
    expect(within(direction).getByText("57.1% (41.0%–72.0%)")).toBeInTheDocument();
    expect(screen.getByText(/2026-01-08: session not complete yet/)).toBeInTheDocument();
  });

  it("explains an empty range", async () => {
    mockFetch({ "/api/stats/zones": { ...BASE, sessions: 0, zones: 0, rows: [], skipped: [] } });
    renderPage();
    expect(await screen.findByText(/No complete recorded sessions in this range/)).toBeInTheDocument();
  });

  it("shows API errors", async () => {
    mockFetch({ "/api/stats/zones": () => jsonResponse({ detail: "the date range is limited to 366 days" }, 422) });
    renderPage();
    expect(await screen.findByRole("alert")).toHaveTextContent("the date range is limited to 366 days");
  });
});
