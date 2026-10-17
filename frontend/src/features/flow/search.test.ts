import { describe, expect, it } from "vitest";
import { findStock, suggestStocks } from "./search";

const stocks = ["TCS", "TATASTEEL", "TATAMOTORS", "ITC", "HDFCBANK"].map((symbol) => ({ symbol, name: `${symbol} Ltd` }));

describe("findStock", () => {
  it("prefers an exact symbol, then a prefix, ignoring case and spaces", () => {
    expect(findStock(stocks, " tcs ")?.symbol).toBe("TCS");
    expect(findStock(stocks, "tata")?.symbol).toBe("TATAMOTORS"); // alphabetical among prefix matches
    expect(findStock(stocks, "bank")?.symbol).toBe("HDFCBANK"); // falls back to contains
    expect(findStock(stocks, "zzz")).toBeNull();
    expect(findStock(stocks, "")).toBeNull();
  });
});

describe("suggestStocks", () => {
  it("lists prefix matches before contains matches, capped", () => {
    expect(suggestStocks(stocks, "t", 3).map((s) => s.symbol)).toEqual(["TATAMOTORS", "TATASTEEL", "TCS"]);
    expect(suggestStocks(stocks, "c").map((s) => s.symbol)).toEqual(["HDFCBANK", "ITC", "TCS"]);
  });
});
