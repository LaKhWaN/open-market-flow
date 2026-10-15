import { describe, expect, it } from "vitest";
import { generateMockMarket } from "../flow/mock";
import { applyQuotes, marketMood } from "./quotes";

describe("marketMood", () => {
  it("calls a side only when breadth and the index agree", () => {
    expect(marketMood({ bullish: 120, bearish: 60 }, 0.6)).toEqual({ label: "BULLISH", tone: "bull" });
    expect(marketMood({ bullish: 57, bearish: 92 }, -0.4)).toEqual({ label: "BEARISH", tone: "bear" });
    expect(marketMood({ bullish: 57, bearish: 92 }, 0.5)).toEqual({ label: "MIXED", tone: "muted" }); // disagree
    expect(marketMood({ bullish: 80, bearish: 75 }, 0.2)).toEqual({ label: "MIXED", tone: "muted" }); // too close
    expect(marketMood({ bullish: 120, bearish: 60 }, null)).toEqual({ label: "BULLISH", tone: "bull" }); // no index yet
  });
});

describe("applyQuotes", () => {
  const market = generateMockMarket(2);
  const s = market.bullish[0];

  it("moves price, change and % to the latest trade, keeping ranks", () => {
    const ltp = Math.round((s.prevClose ?? 0) * 1.05 * 100) / 100;
    const live = applyQuotes(market, { [s.symbol]: ltp });
    const moved = live.bullish[0];
    expect(moved.symbol).toBe(s.symbol);
    expect(moved.price).toBe(ltp);
    expect(moved.pct).toBeCloseTo(((ltp / (s.prevClose ?? 1)) - 1) * 100, 6);
    expect(moved.change).toBeCloseTo(ltp - (s.prevClose ?? 0), 6);
    expect(moved.rank).toBe(s.rank);
    expect(live.stocks.find((x) => x.symbol === s.symbol)?.price).toBe(ltp);
  });

  it("returns the same market when there is nothing new", () => {
    expect(applyQuotes(market, {})).toBe(market);
    expect(applyQuotes(market, { [s.symbol]: s.price })).toBe(market);
  });
});
