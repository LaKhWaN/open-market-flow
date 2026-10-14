// View model for the flow board. Shaped so the live snapshot can be mapped onto it later;
// for now `mock.ts` fills it with synthetic data.

export type Direction = "bullish" | "bearish";

export type Buildup = "LONG BUILD-UP" | "SHORT COVERING" | "SHORT BUILD-UP" | "LONG UNWINDING";

export interface Candle {
  /** Minute index from 09:15 (0) of the candle's open. */
  t: number;
  o: number;
  h: number;
  l: number;
  c: number;
}

export interface ProfileBin {
  price: number;
  /** Volume traded in up-ticks / down-ticks at this price band (arbitrary units). */
  up: number;
  down: number;
}

export interface FlowStock {
  symbol: string;
  name: string;
  sector: string;
  direction: Direction;
  /** 1 = strongest on its side. */
  rank: number;
  /** 0-100 strength score. */
  score: number;
  /** Percentile within the whole universe, e.g. 99.8. */
  percentile: number;
  prevClose: number;
  price: number;
  change: number;
  pct: number;
  /** % change from the previous close, one point per minute from 09:15. */
  path: number[];
  /** 5-minute candles. */
  candles: Candle[];
  vwap: number[];
  /** Relative volume vs. the 20-day average for the same time of day. */
  relVolume: number;
  oiPct: number;
  oiDelta: number;
  buildup: Buildup;
  zone: [number, number];
  s1: number;
  s2: number;
  r1: number;
  r2: number;
  profile: ProfileBin[];
}

export interface SectorFlow {
  name: string;
  pct: number;
  /** Members' % change, sorted high to low; drives the segmented bar. */
  members: number[];
}

export interface FlowMarket {
  asOf: string;
  minutes: number;
  stocks: FlowStock[];
  bullish: FlowStock[];
  bearish: FlowStock[];
  sectors: SectorFlow[];
}
