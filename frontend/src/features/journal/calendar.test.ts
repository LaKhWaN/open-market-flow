import { describe, expect, it } from "vitest";
import { monthGrid, shiftMonth } from "./calendar";

describe("monthGrid", () => {
  it("lays a month out Monday-first with P&L on trading days", () => {
    const weeks = monthGrid(2026, 10, [
      { day: "2026-10-14", pnl: 500, trades: 2 },
      { day: "2026-10-13", pnl: -200, trades: 1 },
      { day: "2026-09-30", pnl: 50, trades: 1 },
    ]);
    // Oct 2026 starts on a Thursday: the first row begins with Mon 28 Sep.
    expect(weeks[0].map((c) => c.date)).toEqual([
      "2026-09-28", "2026-09-29", "2026-09-30", "2026-10-01", "2026-10-02", "2026-10-03", "2026-10-04",
    ]);
    expect(weeks[0][2]).toMatchObject({ inMonth: false, pnl: null });
    const flat = weeks.flat();
    expect(flat.find((c) => c.date === "2026-10-14")).toMatchObject({ inMonth: true, pnl: 500, trades: 2 });
    expect(flat.find((c) => c.date === "2026-10-13")?.pnl).toBe(-200);
    expect(flat.find((c) => c.date === "2026-10-15")?.pnl).toBeNull();
    expect(weeks.every((w) => w.length === 7)).toBe(true);
    expect(weeks.at(-1)?.at(-1)?.date).toBe("2026-11-01");
  });
});

describe("shiftMonth", () => {
  it("moves across year boundaries", () => {
    expect(shiftMonth(2026, 1, -1)).toEqual([2025, 12]);
    expect(shiftMonth(2026, 12, 1)).toEqual([2027, 1]);
  });
});
