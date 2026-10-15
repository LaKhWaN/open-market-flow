import type { FlowMarket, FlowStock } from "../flow/types";

export type MoodTone = "bull" | "bear" | "muted";

/**
 * Overall market call for the strip: one side only when breadth leans clearly (20%+ more stocks) that
 * way and the headline index agrees (or isn't known yet). Otherwise "MIXED".
 */
export function marketMood(counts: { bullish: number; bearish: number }, indexPct: number | null): { label: string; tone: MoodTone } {
  const { bullish, bearish } = counts;
  if (bullish > bearish * 1.2 && (indexPct == null || indexPct >= 0)) return { label: "BULLISH", tone: "bull" };
  if (bearish > bullish * 1.2 && (indexPct == null || indexPct <= 0)) return { label: "BEARISH", tone: "bear" };
  return { label: "MIXED", tone: "muted" };
}

/**
 * Overlay the latest traded prices (from the quotes stream, every second) on the minute board: price,
 * change and % move follow the market; ranks, zones and levels stay those of the last finished minute.
 * Returns the same object when nothing changed, so memoised children don't re-render.
 */
export function applyQuotes(market: FlowMarket, prices: Record<string, number>): FlowMarket {
  let changed = false;
  const live = (s: FlowStock): FlowStock => {
    const ltp = prices[s.symbol];
    if (ltp == null || ltp === s.price || !s.prevClose) return s;
    changed = true;
    return { ...s, price: ltp, change: ltp - s.prevClose, pct: (ltp / s.prevClose - 1) * 100 };
  };
  const stocks = market.stocks.map(live);
  if (!changed) return market;
  const by = new Map(stocks.map((s) => [s.symbol, s]));
  const pick = (list: FlowStock[]) => list.map((s) => by.get(s.symbol) ?? s);
  return { ...market, stocks, bullish: pick(market.bullish), bearish: pick(market.bearish), choppy: pick(market.choppy) };
}
