import { describe, expect, it } from "vitest";
import { generateMockMarket } from "./mock";

describe("generateMockMarket", () => {
  it("is deterministic for a seed", () => {
    expect(generateMockMarket(42).stocks[0]).toEqual(generateMockMarket(42).stocks[0]);
  });

  it("splits the universe into ranked bullish and bearish sides", () => {
    const m = generateMockMarket(1);
    expect(m.stocks).toHaveLength(213);
    expect(m.bullish.length + m.bearish.length).toBe(213);
    expect(m.bullish.length).toBeGreaterThan(m.bearish.length);
    expect(m.bullish.map((s) => s.rank)).toEqual(m.bullish.map((_, i) => i + 1));
    expect(m.bearish.every((s) => s.direction === "bearish")).toBe(true);
    for (let i = 1; i < m.bullish.length; i++) expect(m.bullish[i - 1].score).toBeGreaterThanOrEqual(m.bullish[i].score);
  });

  it("keeps each stock's numbers consistent", () => {
    for (const s of generateMockMarket(3).stocks) {
      expect(s.path).toHaveLength(376);
      expect(s.pct).toBeCloseTo(s.path[s.path.length - 1], 6);
      expect(s.price).toBeCloseTo(s.prevClose * (1 + s.pct / 100), 6);
      expect(s.zone[0]).toBeLessThan(s.zone[1]);
      expect(s.s1).toBeLessThan(s.r1);
      expect(s.r1).toBeLessThan(s.r2);
      expect(s.s2).toBeLessThan(s.s1);
      const bullishOi = s.buildup === "LONG BUILD-UP" || s.buildup === "SHORT COVERING";
      expect(bullishOi).toBe(s.pct >= 0);
    }
  });

  it("orders sectors by average move", () => {
    const sectors = generateMockMarket(5).sectors;
    for (let i = 1; i < sectors.length; i++) expect(sectors[i - 1].pct).toBeGreaterThanOrEqual(sectors[i].pct);
  });
});
