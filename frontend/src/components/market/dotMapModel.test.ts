import { describe, expect, it } from "vitest";
import { snapshotFixture } from "../../test/fixtures";
import { buildDotMapOption, dotData, hashUnit, sectorOrder, tooltipHtml } from "./dotMapModel";

const order = sectorOrder(snapshotFixture.map, snapshotFixture.sectors);

describe("dotMapModel", () => {
  it("hashes symbols deterministically into [0, 1)", () => {
    expect(hashUnit("ALPHA")).toBe(hashUnit("ALPHA"));
    expect(hashUnit("ALPHA")).not.toBe(hashUnit("BRAVO"));
    for (const s of ["A", "ALPHA", "M&M", "ZZZZZZZZ"]) {
      expect(hashUnit(s)).toBeGreaterThanOrEqual(0);
      expect(hashUnit(s)).toBeLessThan(1);
    }
  });

  it("orders sectors by flow rank, then unknown sectors alphabetically", () => {
    expect(order).toEqual(["Information Technology", "Automobiles", "Metals", "Banks"]);
    const extra = sectorOrder([...snapshotFixture.map, { ...snapshotFixture.map[0]!, symbol: "ZED", sector: "Unclassified" }], []);
    expect(extra).toEqual(["Automobiles", "Banks", "Information Technology", "Metals", "Unclassified"]);
  });

  it("places each stock in its sector band with bounded jitter", () => {
    const data = dotData(snapshotFixture.map, order, "pct");
    expect(data).toHaveLength(7);
    for (const d of data) {
      const band = order.indexOf(d.sector);
      expect(Math.abs(d.x - band)).toBeLessThanOrEqual(0.35);
    }
    expect(data.find((d) => d.symbol === "DELTA")?.y).toBe(-1.62);
    expect(dotData(snapshotFixture.map, order, "strength").find((d) => d.symbol === "DELTA")?.y).toBe(-1.44);
  });

  it("skips stocks without a value for the chosen axis", () => {
    const points = [{ ...snapshotFixture.map[0]!, pct_change: null, signed_strength: null }];
    expect(dotData(points, order, "pct")).toEqual([]);
  });

  it("builds four shape-coded series with banned stocks kept separate", () => {
    const option = buildDotMapOption(dotData(snapshotFixture.map, order, "pct"), order, "pct") as {
      series: Array<{ name: string; symbol: string; symbolRotate: number; data: Array<{ name: string }> }>;
      xAxis: Array<{ data?: string[] }>;
      yAxis: { name: string };
    };
    expect(option.series.map((s) => s.name)).toEqual(["Bullish", "Bearish", "Choppy", "F&O ban"]);
    expect(option.series.map((s) => s.symbol)).toEqual(["triangle", "triangle", "circle", "rect"]);
    expect(option.series[1]?.symbolRotate).toBe(180);
    expect(option.series[2]?.data.map((d) => d.name)).toEqual(["FOXTROT"]);
    expect(option.series[3]?.data.map((d) => d.name)).toEqual(["GOLF"]);
    expect(option.xAxis[0]?.data).toEqual(order);
    expect(option.yAxis.name).toBe("% change");
    expect((buildDotMapOption([], order, "strength") as { yAxis: { name: string } }).yAxis.name).toBe("Signed strength (× ADR)");
  });

  it("escapes HTML in tooltips", () => {
    const [d] = dotData([{ ...snapshotFixture.map[0]!, symbol: "<b>X</b>" }], order, "pct");
    expect(tooltipHtml(d!)).toContain("&lt;b&gt;X&lt;/b&gt;");
    expect(tooltipHtml(d!)).toContain("▲ Bullish");
  });
});
