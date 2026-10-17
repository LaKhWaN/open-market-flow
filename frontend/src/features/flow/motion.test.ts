import { describe, expect, it } from "vitest";
import { flowSeconds, phase } from "./motion";

describe("flowSeconds", () => {
  it("flows faster for higher relative volume, within bounds", () => {
    expect(flowSeconds(3)).toBeLessThan(flowSeconds(1));
    expect(flowSeconds(100)).toBe(0.7);
    expect(flowSeconds(0)).toBe(4);
  });
});

describe("phase", () => {
  it("is a negative offset inside one cycle", () => {
    for (let i = 0; i < 50; i++) {
      const p = phase(i, 2);
      expect(p).toBeLessThanOrEqual(0);
      expect(p).toBeGreaterThan(-2);
    }
  });
});
