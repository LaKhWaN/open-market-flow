import { describe, expect, it } from "vitest";
import type { FlowSnapshot, StockDetail } from "../../api/types";
import { detailAlphaFixture, snapshotFixture } from "../../test/fixtures";
import { extraLevels, toFlowMarket, withDetail } from "./fromApi";

const OPEN = "2026-10-13T09:15:00+05:30";

const flowStock = (symbol: string, sector: string, pct: number | null, extra: Partial<FlowSnapshot["stocks"][number]> = {}) => ({
  symbol,
  sector,
  direction: null,
  signed_strength: null,
  banned: false,
  pct_change: pct,
  path: [null, 0.4, pct],
  open: 100,
  high: 103,
  low: 99,
  last: 101,
  volume: 5000,
  vol_pace: 1.2,
  rel_volume: 2.5,
  ...extra,
});

const FLOW: FlowSnapshot = {
  as_of: snapshotFixture.as_of,
  mode: "live",
  session_open: OPEN,
  minutes: 3,
  stocks: snapshotFixture.map.map((m) => flowStock(m.symbol, m.sector, m.pct_change)),
  profiles: {
    ALPHA: [
      { price_low: 820, price_high: 830, up_volume: 10, down_volume: 2 },
      { price_low: 830, price_high: 840, up_volume: 7, down_volume: 1 },
    ],
  },
};

describe("toFlowMarket", () => {
  const market = toFlowMarket(snapshotFixture, FLOW);

  it("orders the collector by signed strength, ties by % change", () => {
    expect(market.stocks.map((s) => s.symbol)).toEqual(["ALPHA", "BRAVO", "CHARLIE", "FOXTROT", "GOLF", "ECHO", "DELTA"]);
    expect(market.stocks.find((s) => s.symbol === "FOXTROT")?.direction).toBe("neutral");
  });

  it("takes boards, counts and the minute from the snapshot", () => {
    expect(market.asOf).toBe("10:05");
    expect(market.minutes).toBe(3);
    expect([market.bullCount, market.bearCount]).toEqual([3, 2]);
    expect(market.bullish.map((s) => [s.symbol, s.rank])).toEqual([
      ["ALPHA", 1],
      ["BRAVO", 2],
      ["CHARLIE", 3],
    ]);
    const alpha = market.bullish[0];
    expect(alpha).toMatchObject({ name: "Alpha Technologies", score: 68.5, price: 838.9, pct: 2.1, buildup: "LONG BUILD-UP", volPace: 1.2, relVolume: 2.5, dayLow: 99, dayHigh: 103 });
    expect(alpha.prevClose).toBeCloseTo(838.9 / 1.021, 6);
    expect(alpha.change).toBeCloseTo(838.9 - 838.9 / 1.021, 6);
    expect(market.bullish[2].buildup).toBeNull();
    expect(market.bearish.map((s) => [s.symbol, s.buildup])).toEqual([
      ["DELTA", "SHORT BUILD-UP"],
      ["ECHO", "LONG UNWINDING"],
    ]);
  });

  it("ranks percentiles from each end of the universe", () => {
    expect(market.bullish[0].percentile).toBe(100);
    expect(market.bearish[0].percentile).toBe(100);
    expect(market.bullish[1].percentile).toBeCloseTo(85.7, 1);
  });

  it("maps volume profiles to mid prices and leaves others empty", () => {
    expect(market.bullish[0].profile).toEqual([
      { price: 825, up: 10, down: 2 },
      { price: 835, up: 7, down: 1 },
    ]);
    expect(market.bullish[1].profile).toEqual([]);
  });

  it("builds sectors from the snapshot with member moves from the flow", () => {
    expect(market.sectors.map((s) => s.name)).toEqual(["Information Technology", "Automobiles", "Metals", "Banks"]);
    expect(market.sectors[3].members).toEqual([-0.85, -1.62]);
  });

  it("merges detail for the stocks it is given", () => {
    const merged = toFlowMarket(snapshotFixture, FLOW, { ALPHA: detailAlphaFixture });
    expect(merged.bullish[0].zone).toEqual([825.0, 826.6]);
    expect(merged.bullish[1].zone).toBeNull();
  });
});

describe("withDetail", () => {
  const base = toFlowMarket(snapshotFixture, FLOW).bullish[0];

  it("maps zone, levels, OI, VWAP and 5m candles on the session clock (bullish)", () => {
    const s = withDetail(base, detailAlphaFixture, OPEN);
    expect(s.zone).toEqual([825.0, 826.6]);
    expect([s.s1, s.s2, s.r1, s.r2]).toEqual([825.0, null, 845.6, null]);
    expect([s.oiPct, s.futPct, s.buildup]).toEqual([6.4, 2.05, "LONG BUILD-UP"]);
    expect(s.vwapNow).toBe(831.42);
    expect(s.vwap[0]).toEqual({ t: 45, v: 831.1 });
    expect(s.candles[0]).toEqual({ t: 0, o: 821.3, h: 823.1, l: 819.9, c: 822.6 });
    expect(s.candles).toHaveLength(detailAlphaFixture.candles_5m.length);
    expect(s.why[0]).toMatch(/^Up 2.10%/);
  });

  it("puts the invalidation level above price for a bearish stock", () => {
    const bearish = { ...base, direction: "bearish" as const };
    const detail: StockDetail = { ...detailAlphaFixture, levels: { invalidation: 900, next1: 800, next2: 790, next_source: "liquidity", room_to_risk: 1 } };
    const s = withDetail(bearish, detail, OPEN);
    expect([s.s1, s.s2, s.r1, s.r2]).toEqual([800, 790, 900, null]);
  });

  it("has no zone when the detail has no active zone", () => {
    const s = withDetail(base, { ...detailAlphaFixture, active_zone_id: null }, OPEN);
    expect(s.zone).toBeNull();
  });
});

describe("zones, liquidity, rank change and choppy", () => {
  it("maps every zone and liquidity level on the session clock", () => {
    const s = withDetail(toFlowMarket(snapshotFixture, FLOW).bullish[0], detailAlphaFixture, OPEN);
    expect(s.zones).toEqual([
      { low: 825.4, high: 832.4, side: "bearish", state: "invalid", from: 20, to: 40, active: false },
      { low: 825.0, high: 826.6, side: "bullish", state: "untested", from: 40, to: null, active: true },
    ]);
    expect(s.liquidity[0]).toEqual({ price: 832.4, kind: "swing_high", side: "above", from: 25, to: 40 });
    expect(s.liquidity).toHaveLength(4);
  });

  it("picks up to three unswept levels beyond the setup's own levels", () => {
    const s = withDetail(toFlowMarket(snapshotFixture, FLOW).bullish[0], detailAlphaFixture, OPEN);
    expect(extraLevels(s).map((l) => l.price)).toEqual([815.2]);
  });

  it("carries rank change and new-in-top from the board rows", () => {
    const rows = snapshotFixture.bullish.map((r, i) => ({ ...r, rank_change: i === 0 ? 2 : null, new_in_top: i === 1 }));
    const m = toFlowMarket({ ...snapshotFixture, bullish: rows }, FLOW);
    expect(m.bullish.map((s) => [s.rankChange, s.newInTop])).toEqual([
      [2, false],
      [null, true],
      [null, false],
    ]);
  });

  it("lists choppy stocks by size of move with a zero score", () => {
    const m = toFlowMarket(snapshotFixture, FLOW);
    expect(m.choppyCount).toBe(2);
    expect(m.choppy.map((s) => s.symbol)).toEqual(["GOLF", "FOXTROT"]);
    expect(m.choppy.every((s) => s.score === 0 && s.direction === "neutral")).toBe(true);
  });
});

describe("new-in-top on the first minute", () => {
  it("does not flash every card when there is no previous minute to compare with", () => {
    const rows = snapshotFixture.bullish.map((r) => ({ ...r, rank_change: null, new_in_top: true }));
    const m = toFlowMarket({ ...snapshotFixture, bullish: rows, bearish: [] }, FLOW);
    expect(m.bullish.every((s) => !s.newInTop)).toBe(true);
  });
});
