// View model for the flow board. `fromApi.ts` maps /api/snapshot + /api/flow (+ stock detail for
// the cards that draw a chart) onto it; `mock.ts` fills it with synthetic data for ?mock=1.

/** Card side. Stocks off the boards (choppy / no signal) are "neutral". */
export type Direction = "bullish" | "bearish" | "neutral";

export type Buildup = "LONG BUILD-UP" | "SHORT COVERING" | "SHORT BUILD-UP" | "LONG UNWINDING";

export interface Candle {
  /** Minute index from the session open (0 = 09:15) of the candle's open. */
  t: number;
  o: number;
  h: number;
  l: number;
  c: number;
}

export interface ProfileBin {
  price: number;
  /** Volume in up / down candles at this price band. */
  up: number;
  down: number;
}

/** An order-block zone over the part of the day it existed. Minutes count from the session open. */
export interface Zone {
  low: number;
  high: number;
  side: "bullish" | "bearish";
  state: "untested" | "tested" | "invalid";
  from: number;
  /** Minute it was invalidated; null while it still stands. */
  to: number | null;
  /** The zone behind the current setup. */
  active: boolean;
}

/** A liquidity level (swing / equal highs-lows / previous day) from creation until swept. */
export interface LiquidityMark {
  price: number;
  kind: string;
  side: "above" | "below";
  from: number;
  to: number | null;
}

export interface FlowStock {
  symbol: string;
  name: string;
  sector: string;
  direction: Direction;
  /** 1 = strongest on its side; 0 when not on a board. */
  rank: number;
  /** 0-100 quality score; null when the engine gave none. */
  score: number | null;
  /** Percentile by signed strength within the universe, e.g. 99.8. */
  percentile: number | null;
  prevClose: number | null;
  price: number;
  change: number | null;
  pct: number | null;
  /** % change from the previous close at each finished minute; null before the first trade. */
  path: (number | null)[];
  dayLow: number | null;
  dayHigh: number | null;
  /** 5-minute candles; empty until the stock's detail is loaded. */
  candles: Candle[];
  vwap: { t: number; v: number }[];
  vwapNow: number | null;
  /** Recent volume per minute vs. the session-so-far average (blank in the first 15 minutes). */
  volPace: number | null;
  /** Volume so far vs. the 20-day average day, pro rata by elapsed session time (1 = normal). */
  relVolume: number | null;
  oiPct: number | null;
  futPct: number | null;
  buildup: Buildup | null;
  zone: [number, number] | null;
  s1: number | null;
  s2: number | null;
  r1: number | null;
  r2: number | null;
  profile: ProfileBin[];
  /** Every zone of the day (empty until detail is loaded). */
  zones: Zone[];
  liquidity: LiquidityMark[];
  /** Places moved since the previous minute (+ = up the board); null when new or off the board. */
  rankChange: number | null;
  /** Entered the highlighted top of its board this minute. */
  newInTop: boolean;
  /** Plain-language reasons from the engine ("why it's here"); empty until detail is loaded. */
  why: string[];
}

export interface SectorFlow {
  name: string;
  pct: number;
  /** Members' % change, sorted high to low; drives the segmented bar. */
  members: number[];
}

export interface FlowMarket {
  /** "HH:MM" IST of the evaluated minute. */
  asOf: string;
  minutes: number;
  /** Strongest up-move first, strongest down-move last (collector order). */
  stocks: FlowStock[];
  bullish: FlowStock[];
  bearish: FlowStock[];
  /** Stocks with no clear one-sided move, largest % move first. */
  choppy: FlowStock[];
  bullCount: number;
  bearCount: number;
  choppyCount: number;
  sectors: SectorFlow[];
}
