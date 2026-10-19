import { LineStyle, type CandlestickData, type LineData, type UTCTimestamp } from "lightweight-charts";
import type { CandleOut, Side, StockDetail } from "../../api/types";
import { COLORS } from "../../lib/colors";
import { displayOffsetSeconds, fmtPrice } from "../../lib/format";

/** Lightweight Charts renders timestamps as UTC; shifting by the display zone's offset at that instant makes the axis read local wall-clock (DST-aware). */
export function toChartTime(iso: string): UTCTimestamp {
  const seconds = Math.floor(Date.parse(iso) / 1000);
  return (seconds + displayOffsetSeconds(seconds)) as UTCTimestamp;
}

export function candleSeriesData(candles: CandleOut[]): CandlestickData<UTCTimestamp>[] {
  return candles.map((c) => ({ time: toChartTime(c.ts), open: c.open, high: c.high, low: c.low, close: c.close }));
}

/**
 * VWAP has one point per 1-minute candle. On the 5-minute chart every point must sit on a bar time,
 * so we keep the last VWAP of each 5-minute bucket, stamped at the bucket start (like the candle).
 */
export function vwapSeriesData(series: StockDetail["vwap_series"], interval: "1m" | "5m"): LineData<UTCTimestamp>[] {
  const points = series.map(([ts, value]) => ({ time: toChartTime(ts), value }));
  if (interval === "1m") return points;
  const byBucket = new Map<number, number>();
  for (const p of points) byBucket.set(Math.floor(p.time / 300) * 300, p.value);
  return [...byBucket.entries()].sort((a, b) => a[0] - b[0]).map(([time, value]) => ({ time: time as UTCTimestamp, value }));
}

export interface ZoneBox {
  id: string;
  from: UTCTimestamp;
  to: UTCTimestamp;
  low: number;
  high: number;
  direction: Side;
  active: boolean;
  label: string | null;
}

/** Each zone is drawn from formation until invalidation (or until now if still valid). */
export function zoneBoxes(detail: StockDetail): ZoneBox[] {
  const now = toChartTime(detail.as_of);
  return detail.order_blocks.flatMap((ob) => {
    const active = ob.id === detail.active_zone_id;
    const from = toChartTime(ob.formed_at);
    const to = ob.invalidated_at ? toChartTime(ob.invalidated_at) : now;
    if (to <= from && !active) return [];
    const label = active
      ? `${ob.direction === "bullish" ? "Bullish" : "Bearish"} zone ${fmtPrice(ob.zone_low)}–${fmtPrice(ob.zone_high)}`
      : null;
    return [{ id: ob.id, from, to, low: ob.zone_low, high: ob.zone_high, direction: ob.direction, active, label }];
  });
}

export type LineKind = "invalidation" | "next1" | "next2" | "liquidity" | "prev_day";

export interface LevelLine {
  price: number;
  kind: LineKind;
  title: string;
}

export const LINE_STYLES: Record<LineKind, { color: string; lineWidth: 1 | 2; lineStyle: LineStyle }> = {
  invalidation: { color: COLORS.invalidation, lineWidth: 2, lineStyle: LineStyle.Solid },
  next1: { color: COLORS.next, lineWidth: 1, lineStyle: LineStyle.Dashed },
  next2: { color: COLORS.next, lineWidth: 1, lineStyle: LineStyle.Dashed },
  liquidity: { color: COLORS.liquidity, lineWidth: 1, lineStyle: LineStyle.Dotted },
  prev_day: { color: COLORS.prevDay, lineWidth: 1, lineStyle: LineStyle.LargeDashed },
};

/**
 * Horizontal lines. Only the current setup (needs an active zone) gets titles: invalidation and next levels.
 * Unswept liquidity and previous-day high/low are drawn unlabeled. A price already drawn is not drawn again.
 */
export function levelLines(detail: StockDetail): LevelLine[] {
  const out: LevelLine[] = [];
  const seen = new Set<number>();
  const push = (price: number | null, kind: LineKind, title: string) => {
    if (price === null || seen.has(price)) return;
    seen.add(price);
    out.push({ price, kind, title });
  };
  if (detail.active_zone_id) {
    push(detail.levels.invalidation, "invalidation", "Invalidation");
    push(detail.levels.next1, "next1", "Next level 1");
    push(detail.levels.next2, "next2", "Next level 2");
  }
  for (const lv of detail.liquidity) {
    if (lv.swept_at !== null || lv.kind === "prev_day_high" || lv.kind === "prev_day_low") continue;
    push(lv.price, "liquidity", "");
  }
  push(detail.prev_day_high, "prev_day", "");
  push(detail.prev_day_low, "prev_day", "");
  return out;
}

export const MIN_BOX_WIDTH = 6;

/** Media-space rectangle for a zone, or null if it cannot be placed. Pure, so it is unit-tested. */
export function boxRect(
  box: ZoneBox,
  toX: (t: UTCTimestamp) => number | null,
  toY: (price: number) => number | null,
  paneWidth: number,
): { x: number; y: number; w: number; h: number } | null {
  const yHigh = toY(box.high);
  const yLow = toY(box.low);
  if (yHigh === null || yLow === null) return null;
  const x2 = toX(box.to) ?? paneWidth; // "until now" is right of the last bar
  const x1 = toX(box.from) ?? (box.active ? Math.max(0, x2 - MIN_BOX_WIDTH) : null);
  if (x1 === null) return null;
  return {
    x: x1,
    y: Math.min(yHigh, yLow),
    w: Math.max(x2 - x1, MIN_BOX_WIDTH),
    h: Math.max(Math.abs(yLow - yHigh), 1),
  };
}
