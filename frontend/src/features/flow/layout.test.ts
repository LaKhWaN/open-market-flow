import { describe, expect, it } from "vitest";
import { cardSlots, COLUMN_RANKS, collectorRowY, DESIGN } from "./layout";

describe("cardSlots", () => {
  it("places 20 ranked cards in five columns that grow from small to big", () => {
    const slots = cardSlots(DESIGN.bullTop);
    expect(slots).toHaveLength(23);
    expect(COLUMN_RANKS.map((c) => c.length)).toEqual([8, 5, 4, 3, 3]);
    const sizes = [...new Set(slots.map((s) => s.size))];
    expect(sizes).toEqual(["xs", "s", "m", "l", "xl"]);
    const ranks = new Set(slots.filter((s) => s.size !== "xl").map((s) => s.rank));
    expect([...ranks].sort((a, b) => a - b)).toEqual(Array.from({ length: 20 }, (_, i) => i + 1));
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
    expect(right("l")).toBeLessThan(left("xl"));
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
