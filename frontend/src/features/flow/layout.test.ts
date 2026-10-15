import { describe, expect, it } from "vitest";
import { cardSlots, COLUMN_RANKS, collectorRowY, DESIGN } from "./layout";

describe("cardSlots", () => {
  it("places each of the 20 ranked stocks exactly once, in four columns growing from small to big", () => {
    const slots = cardSlots(DESIGN.bullTop);
    expect(slots).toHaveLength(20);
    expect(COLUMN_RANKS.map((c) => c.length)).toEqual([8, 5, 4, 3]);
    expect([...new Set(slots.map((s) => s.size))]).toEqual(["xs", "s", "m", "xl"]);
    expect(slots.map((s) => s.rank).sort((a, b) => a - b)).toEqual(Array.from({ length: 20 }, (_, i) => i + 1));
    const xl = slots.filter((s) => s.size === "xl");
    expect(xl.map((s) => s.rank)).toEqual([1, 2, 3]);
    expect(Math.min(...xl.map((s) => s.w))).toBeGreaterThan(600); // profile + details + chart side by side
  });

  it("keeps every column inside the block and left of the next column", () => {
    const slots = cardSlots(DESIGN.bullTop);
    for (const s of slots) {
      expect(s.y).toBeGreaterThanOrEqual(DESIGN.bullTop);
      expect(s.y + s.h).toBeLessThanOrEqual(DESIGN.bullTop + DESIGN.blockH + 0.001);
    }
    const right = (size: string) => Math.max(...slots.filter((s) => s.size === size).map((s) => s.x + s.w));
    const left = (size: string) => Math.min(...slots.filter((s) => s.size === size).map((s) => s.x));
    expect(right("xs")).toBeLessThan(left("s"));
    expect(right("m")).toBeLessThan(left("xl"));
    expect(right("xl")).toBeLessThanOrEqual(DESIGN.width);
  });
});

describe("collectorRowY", () => {
  it("puts the strongest bullish row at the top and the strongest bearish row at the bottom", () => {
    const n = 213;
    expect(collectorRowY(0, n)).toBeCloseTo(DESIGN.bullTop + DESIGN.rowH(n) / 2);
    expect(collectorRowY(n - 1, n)).toBeCloseTo(DESIGN.bearTop + DESIGN.blockH - DESIGN.rowH(n) / 2);
  });
});
