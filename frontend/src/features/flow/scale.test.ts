import { describe, expect, it } from "vitest";
import { barScale } from "./scale";

describe("barScale", () => {
  it("scales to the 90th percentile so one outlier doesn't flatten every bar", () => {
    const values = [...Array.from({ length: 19 }, (_, i) => i + 1), 500];
    const scale = barScale(values);
    expect(scale(18)).toBeCloseTo(1, 1);
    expect(scale(500)).toBe(1); // capped
    expect(scale(9)).toBeCloseTo(0.5, 1);
    expect(scale(null)).toBe(0);
  });

  it("copes with nothing to scale", () => {
    expect(barScale([])(3)).toBe(0);
    expect(barScale([null, 0])(0)).toBe(0);
  });
});
