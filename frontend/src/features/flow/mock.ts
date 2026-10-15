// Synthetic, seeded market for the flow-board mockup. Not market data: every number is generated.
import type { Buildup, Candle, FlowMarket, FlowStock, ProfileBin, SectorFlow } from "./types";
import { MOCK_UNIVERSE } from "./universe";

import { SESSION_MINUTES } from "./session";

export { SESSION_MINUTES };

function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function normalFrom(rand: () => number) {
  return () => {
    const u = Math.max(rand(), 1e-12);
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * rand());
  };
}

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));
const tick = (p: number) => Math.round(p * 20) / 20;

function buildup(pct: number, oiPct: number): Buildup {
  if (pct >= 0) return oiPct >= 0 ? "LONG BUILD-UP" : "SHORT COVERING";
  return oiPct >= 0 ? "SHORT BUILD-UP" : "LONG UNWINDING";
}

function titleCase(symbol: string) {
  return symbol.charAt(0) + symbol.slice(1).toLowerCase();
}

interface Draft extends Omit<FlowStock, "direction" | "rank" | "score" | "percentile" | "pct"> {
  pct: number;
  strength: number;
}

function makeStock(symbol: string, sector: string, sectorBias: number, rand: () => number, normal: () => number): Draft {
  const n = SESSION_MINUTES;
  const prevClose = tick(Math.exp(Math.log(40) + rand() * (Math.log(9000) - Math.log(40))));
  const gap = normal() * 0.5;
  const final = clamp(sectorBias + normal() * 1.7, -6.5, 8);

  // Random walk, pinned to 0 at both ends, laid over a front-loaded trend from gap to final.
  const walk = [0];
  for (let t = 1; t <= n; t++) walk.push(walk[t - 1] + normal() * 0.055);
  const early = 0.35 + rand() * 0.5;
  const path = walk.map((w, t) => {
    const f = t / n;
    const trend = 1 - Math.pow(1 - f, 1 + early * 3);
    return gap + (final - gap) * trend + (w - f * walk[n]);
  });
  path[n] = final;

  const px = (p: number) => prevClose * (1 + p / 100);
  const candles: Candle[] = [];
  for (let t = 0; t < n; t += 5) {
    const seg = path.slice(t, Math.min(t + 6, n + 1)).map(px);
    const wick = prevClose * 0.0006 * rand();
    candles.push({ t, o: seg[0], c: seg[seg.length - 1], h: Math.max(...seg) + wick, l: Math.min(...seg) - wick });
  }

  // Volume-weighted average price with a U-shaped intraday volume curve.
  let pv = 0;
  let vol = 0;
  const vwap = path.map((p, t) => {
    const w = 1 + 2.5 * Math.pow((t - n / 2) / (n / 2), 2);
    pv += px(p) * w;
    vol += w;
    return { t, v: pv / vol };
  });

  const price = px(final);
  const relVolume = Math.exp(normal() * 0.45 + 0.25);
  const oiPct = (rand() < 0.72 ? 1 : -1) * (1 + Math.abs(normal()) * 7);
  const futPct = final + normal() * 0.15;
  const bull = final >= 0;
  const d = price * 0.001;

  const zoneLo = bull ? price - d * (4 + rand() * 6) : price + d * (1 + rand() * 3);
  const zone: [number, number] = [tick(zoneLo), tick(zoneLo + d * (1.5 + rand() * 2.5)) + 0.05];
  const s1 = tick(Math.min(zone[0], price) - d * (2 + rand() * 4));
  const s2 = tick(s1 - d * (6 + rand() * 10));
  const r1 = tick(Math.max(zone[1], price) + d * (2 + rand() * 4));
  const r2 = tick(r1 + d * (3 + rand() * 6));

  const lo = Math.min(...candles.map((c) => c.l));
  const hi = Math.max(...candles.map((c) => c.h));
  const bins = 22;
  const profile: ProfileBin[] = Array.from({ length: bins }, (_, i) => ({ price: lo + ((i + 0.5) * (hi - lo)) / bins, up: 0, down: 0 }));
  for (let t = 1; t <= n; t++) {
    const p = px(path[t]);
    const i = clamp(Math.floor(((p - lo) / (hi - lo || 1)) * bins), 0, bins - 1);
    const v = 0.4 + rand();
    if (path[t] >= path[t - 1]) profile[i].up += v;
    else profile[i].down += v;
  }

  return {
    symbol,
    name: titleCase(symbol),
    sector,
    prevClose,
    price,
    change: price - prevClose,
    pct: final,
    path,
    candles,
    vwap,
    vwapNow: vwap[n].v,
    volPace: relVolume,
    relVolume,
    oiPct,
    futPct,
    dayLow: lo,
    dayHigh: hi,
    buildup: buildup(final, oiPct),
    zone,
    s1,
    s2,
    r1,
    r2,
    profile,
    zones: [
      { low: zone[0], high: zone[1], side: bull ? "bullish" : "bearish", state: "untested", from: Math.round(n * 0.35), to: null, active: true },
    ],
    liquidity: [
      { price: s2, kind: "swing_low", side: "below", from: Math.round(n * 0.2), to: null },
      { price: r2, kind: "swing_high", side: "above", from: Math.round(n * 0.3), to: null },
      { price: lo, kind: "prev_day_low", side: "below", from: 0, to: null },
    ],
    rankChange: null,
    newInTop: false,
    why: [],
    strength: Math.abs(final) * (0.75 + 0.25 * Math.min(relVolume, 3)),
  };
}

function rankSide(drafts: Draft[], direction: "bullish" | "bearish", total: number, universeRank: Map<Draft, number>): FlowStock[] {
  const sorted = [...drafts].sort((a, b) => b.strength - a.strength);
  return sorted.map(({ strength: _strength, ...d }, i) => ({
    ...d,
    direction,
    rank: i + 1,
    score: Math.round(99 - (i / Math.max(sorted.length - 1, 1)) * 44),
    percentile: Math.round((1 - (universeRank.get(sorted[i]) ?? 0) / total) * 1000) / 10,
  }));
}

export function generateMockMarket(seed = 20261014): FlowMarket {
  const rand = mulberry32(seed);
  const normal = normalFrom(rand);
  const sectorBias = new Map<string, number>();
  for (const [, sector] of MOCK_UNIVERSE) {
    if (!sectorBias.has(sector)) sectorBias.set(sector, 1.1 + normal() * 0.9);
  }
  const drafts = MOCK_UNIVERSE.map(([symbol, sector]) => makeStock(symbol, sector, sectorBias.get(sector) ?? 0, rand, normal));

  // Universe order: strongest up-move first, strongest down-move last.
  const signed = (d: Draft) => (d.pct >= 0 ? d.strength : -d.strength);
  const universeRank = new Map([...drafts].sort((a, b) => signed(b) - signed(a)).map((d, i) => [d, i]));
  const bullish = rankSide(drafts.filter((d) => d.pct >= 0), "bullish", drafts.length, universeRank);
  const bearishDrafts = drafts.filter((d) => d.pct < 0);
  const bearish = rankSide(bearishDrafts, "bearish", drafts.length, universeRank).map((s) => ({
    ...s,
    percentile: Math.round((100 - (s.percentile ?? 0)) * 10) / 10,
  }));

  const groups = new Map<string, number[]>();
  for (const s of [...bullish, ...bearish]) groups.set(s.sector, [...(groups.get(s.sector) ?? []), s.pct ?? 0]);
  const sectors: SectorFlow[] = [...groups.entries()]
    .map(([name, members]) => ({ name, pct: members.reduce((a, b) => a + b, 0) / members.length, members: members.sort((a, b) => b - a) }))
    .sort((a, b) => b.pct - a.pct);

  return {
    asOf: "15:30",
    minutes: SESSION_MINUTES,
    stocks: [...bullish, ...[...bearish].reverse()],
    bullish: bullish.slice(0, 20),
    bearish: bearish.slice(0, 20),
    choppy: [],
    bullCount: bullish.length,
    bearCount: bearish.length,
    choppyCount: 0,
    sectors,
  };
}
