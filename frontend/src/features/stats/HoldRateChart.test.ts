import { describe, expect, it, vi } from "vitest";

vi.mock("echarts", () => ({ init: vi.fn() }));

import type { ZoneStatsRow } from "../../api/types";
import { buildOption } from "./HoldRateChart";

const row = (key: string, rate: number, low: number, high: number): ZoneStatsRow => ({
  dimension: "direction", key, zones: 40, held: 20, invalidated: 15, untested: 5, resolved: 35,
  sufficient: true, hold_rate: rate, ci_low: low, ci_high: high, median_minutes_to_invalidation: 25,
});

describe("buildOption", () => {
  it("plots hold rate bars with 95% interval whiskers in percent", () => {
    const option = buildOption([row("bullish", 0.571, 0.41, 0.72), row("bearish", 0.5, 0.33, 0.67)]);
    const xAxis = option.xAxis as { data: string[] };
    const series = option.series as Array<{ type: string; data: unknown[] }>;
    expect(xAxis.data).toEqual(["Bullish", "Bearish"]);
    expect(series[0]).toMatchObject({ type: "bar", data: [57.1, 50] });
    expect(series[1]).toMatchObject({ type: "custom", data: [[0, 41, 72], [1, 33, 67]] });
  });
});
