import { describe, expect, it } from "vitest";
import { generateMockMarket } from "./mock";

describe("generateMockMarket", () => {
  it("is deterministic for a seed", () => {
    expect(generateMockMarket(42).stocks[0]).toEqual(generateMockMarket(42).stocks[0]);
  });

  it("splits the universe into ranked bullish and bearish sides", () => {
    const m = generateMockMarket(1);
    expect(m.stocks).toHaveLength(213);
    expect(m.bullCount + m.bearCount).toBe(213);
    expect(m.bullCount).toBeGreaterThan(m.bearCount);
    expect(m.bullish).toHaveLength(20);
    expect(m.bullish.map((s) => s.rank)).toEqual(m.bullish.map((_, i) => i + 1));
    expect(m.bearish.every((s) => s.direction === "bearish")).toBe(true);
    for (let i = 1; i < m.bullish.length; i++) expect(m.bullish[i - 1].score ?? 0).toBeGreaterThanOrEqual(m.bullish[i].score ?? 0);
  });

  it("keeps each stock's numbers consistent", () => {
    for (const s of generateMockMarket(3).stocks) {
      expect(s.path).toHaveLength(376);
      expect(s.pct).toBeCloseTo(s.path[s.path.length - 1] ?? NaN, 6);
      expect(s.price).toBeCloseTo((s.prevClose ?? 0) * (1 + (s.pct ?? 0) / 100), 6);
      const [s1, s2, r1, r2] = [s.s1 ?? 0, s.s2 ?? 0, s.r1 ?? 0, s.r2 ?? 0];
      expect(s.zone?.[0]).toBeLessThan(s.zone?.[1] ?? 0);
      expect(s1).toBeLessThan(r1);
      expect(r1).toBeLessThan(r2);
      expect(s2).toBeLessThan(s1);
      const bullishOi = s.buildup === "LONG BUILD-UP" || s.buildup === "SHORT COVERING";
      expect(bullishOi).toBe((s.pct ?? 0) >= 0);
    }
  });

  it("orders sectors by average move", () => {
    const sectors = generateMockMarket(5).sectors;
    for (let i = 1; i < sectors.length; i++) expect(sectors[i - 1].pct).toBeGreaterThanOrEqual(sectors[i].pct);
  });
});
