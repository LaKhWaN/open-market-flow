import { describe, expect, it } from "vitest";
import { generateMockMarket } from "./mock";
import type { FlowStock } from "./types";
import { marketHasNoVolume, stockHasNoVolume } from "./volume";

const real = generateMockMarket(3).stocks;
const flat = (s: FlowStock): FlowStock => ({
  ...s,
  relVolume: null,
  volPace: null,
  profile: s.profile.map((b) => ({ ...b, up: 0, down: 0 })),
});

describe("volume presence", () => {
  it("is present for data with volume (NSE look unchanged)", () => {
    expect(real.some((s) => s.profile.length > 0)).toBe(true);
    expect(real.every((s) => !stockHasNoVolume(s))).toBe(true);
    expect(marketHasNoVolume(real)).toBe(false);
  });

  it("is absent when every profile bin and the relative volume are zero", () => {
    const stocks = real.map(flat);
    expect(stocks.filter((s) => s.profile.length > 0).every(stockHasNoVolume)).toBe(true);
    expect(marketHasNoVolume(stocks)).toBe(true);
  });

  it("cannot tell before any profile has loaded, so it keeps showing", () => {
    const bare = real.map((s) => ({ ...s, relVolume: null, volPace: null, profile: [] }));
    expect(stockHasNoVolume(bare[0])).toBe(false);
    expect(marketHasNoVolume(bare)).toBe(false);
  });

  it("shows again as soon as one tick volume appears", () => {
    const stocks = real.map(flat);
    const first = stocks.find((s) => s.profile.length > 0)!;
    first.profile[0] = { ...first.profile[0], up: 3 };
    expect(marketHasNoVolume(stocks)).toBe(false);
  });
});
