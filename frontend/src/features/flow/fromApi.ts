// Maps the backend's minute (snapshot + flow, plus stock detail where loaded) onto the board's view model.
import type { BoardRow, FlowSnapshot, MarketSnapshot, OiLabel, StockDetail } from "../../api/types";
import type { Buildup, Direction, FlowMarket, FlowStock, LiquidityMark, SectorFlow } from "./types";

const BUILDUP: Record<OiLabel, Buildup | null> = {
  long_buildup: "LONG BUILD-UP",
  short_covering: "SHORT COVERING",
  short_buildup: "SHORT BUILD-UP",
  long_unwinding: "LONG UNWINDING",
  no_clear_signal: null,
};

const ist = new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", hour12: false });

const minutesFrom = (open: string, ts: string) => Math.round((Date.parse(ts) - Date.parse(open)) / 60000);

function sideOf(direction: string | null | undefined): Direction {
  return direction === "bullish" || direction === "bearish" ? direction : "neutral";
}

export function toFlowMarket(snap: MarketSnapshot, flow: FlowSnapshot, details: Record<string, StockDetail> = {}): FlowMarket {
  const mapBySymbol = new Map(snap.map.map((m) => [m.symbol, m]));
  const rows = new Map<string, BoardRow>();
  for (const r of [...snap.bullish, ...snap.bearish]) rows.set(r.symbol, r);

  const signed = (symbol: string) => mapBySymbol.get(symbol)?.signed_strength ?? 0;
  const ordered = [...flow.stocks].sort(
    (a, b) => signed(b.symbol) - signed(a.symbol) || (b.pct_change ?? 0) - (a.pct_change ?? 0) || a.symbol.localeCompare(b.symbol),
  );
  const n = ordered.length;
  // On the first evaluated minute every row is "new"; only flag entries once there is a minute to compare with.
  const hasPrevious = [...snap.bullish, ...snap.bearish].some((r) => r.rank_change !== null);

  const stocks: FlowStock[] = ordered.map((f, i) => {
    const point = mapBySymbol.get(f.symbol);
    const row = rows.get(f.symbol);
    const direction = sideOf(point?.direction ?? f.direction);
    const pct = row?.pct_change ?? f.pct_change;
    const price = row?.ltp ?? f.last ?? 0;
    const prevClose = pct == null || !price ? null : price / (1 + pct / 100);
    const fromTop = direction === "bearish" ? n - 1 - i : i;
    const stock: FlowStock = {
      symbol: f.symbol,
      name: row?.name ?? f.symbol,
      sector: point?.sector ?? f.sector,
      direction,
      rank: row?.rank ?? 0,
      score: row?.quality ?? (direction === "neutral" ? 0 : null),
      percentile: direction === "neutral" ? null : Math.round((1 - fromTop / n) * 1000) / 10,
      prevClose,
      price,
      change: prevClose == null ? null : price - prevClose,
      pct,
      path: f.path,
      dayLow: f.low,
      dayHigh: f.high,
      candles: [],
      vwap: [],
      vwapNow: null,
      volPace: f.vol_pace,
      relVolume: f.rel_volume,
      oiPct: null,
      futPct: null,
      buildup: row?.setup_label ? BUILDUP[row.setup_label] : null,
      zone: null,
      s1: null,
      s2: null,
      r1: null,
      r2: null,
      zones: [],
      liquidity: [],
      rankChange: row?.rank_change ?? null,
      newInTop: hasPrevious && (row?.new_in_top ?? false),
      profile: (flow.profiles[f.symbol] ?? []).map((b) => ({ price: (b.price_low + b.price_high) / 2, up: b.up_volume, down: b.down_volume })),
      why: [],
    };
    const detail = details[f.symbol];
    return detail ? withDetail(stock, detail, flow.session_open) : stock;
  });

  const bySymbol = new Map(stocks.map((s) => [s.symbol, s]));
  const board = (side: BoardRow[]) => side.map((r) => bySymbol.get(r.symbol)).filter((s): s is FlowStock => s !== undefined);

  const members = new Map<string, number[]>();
  for (const s of stocks) if (s.pct != null) members.set(s.sector, [...(members.get(s.sector) ?? []), s.pct]);
  const sectors: SectorFlow[] = snap.sectors
    .map((sec) => ({ name: sec.sector, pct: sec.avg_pct_change, members: (members.get(sec.sector) ?? []).sort((a, b) => b - a) }))
    .sort((a, b) => b.pct - a.pct);

  const choppy = stocks.filter((s) => s.direction === "neutral" && s.pct != null).sort((a, b) => Math.abs(b.pct ?? 0) - Math.abs(a.pct ?? 0));

  return {
    asOf: ist.format(new Date(snap.as_of)),
    minutes: flow.minutes,
    stocks,
    bullish: board(snap.bullish),
    bearish: board(snap.bearish),
    choppy,
    bullCount: snap.breadth.bullish,
    bearCount: snap.breadth.bearish,
    choppyCount: snap.breadth.choppy,
    sectors,
  };
}

/**
 * Adds a stock's chart data from /api/stocks/{symbol}. Levels follow the engine's reference levels:
 * the invalidation level sits on the far side of the zone (below for bullish, above for bearish) and
 * the next reference levels on the near side.
 */
export function withDetail(stock: FlowStock, detail: StockDetail, sessionOpen: string): FlowStock {
  const active = detail.order_blocks.find((ob) => ob.id === detail.active_zone_id);
  const { invalidation, next1, next2 } = detail.levels;
  const bearish = stock.direction === "bearish";
  return {
    ...stock,
    candles: detail.candles_5m.map((c) => ({ t: minutesFrom(sessionOpen, c.ts), o: c.open, h: c.high, l: c.low, c: c.close })),
    vwap: detail.vwap_series.map(([ts, v]) => ({ t: minutesFrom(sessionOpen, ts), v })),
    vwapNow: detail.vwap.vwap,
    oiPct: detail.oi?.oi_change_pct ?? null,
    futPct: detail.oi?.fut_price_change_pct ?? null,
    buildup: detail.oi ? BUILDUP[detail.oi.label] : stock.buildup,
    zone: active ? [active.zone_low, active.zone_high] : null,
    s1: bearish ? next1 : invalidation,
    s2: bearish ? next2 : null,
    r1: bearish ? invalidation : next1,
    r2: bearish ? null : next2,
    zones: detail.order_blocks.map((ob) => ({
      low: ob.zone_low,
      high: ob.zone_high,
      side: ob.direction,
      state: ob.state,
      from: minutesFrom(sessionOpen, ob.formed_at),
      to: ob.invalidated_at ? minutesFrom(sessionOpen, ob.invalidated_at) : null,
      active: ob.id === detail.active_zone_id,
    })),
    liquidity: detail.liquidity.map((l) => ({
      price: l.price,
      kind: l.kind,
      side: l.side,
      from: minutesFrom(sessionOpen, l.created_at),
      to: l.swept_at ? minutesFrom(sessionOpen, l.swept_at) : null,
    })),
    why: detail.why,
  };
}

/** Up to three still-standing liquidity levels that are not already the setup's S/R levels, nearest first. */
export function extraLevels(stock: FlowStock, max = 3): LiquidityMark[] {
  const taken = [stock.s1, stock.s2, stock.r1, stock.r2].filter((v): v is number => v != null);
  return stock.liquidity
    .filter((l) => l.to == null && !taken.some((v) => Math.abs(v - l.price) < 1e-6))
    .sort((a, b) => Math.abs(a.price - stock.price) - Math.abs(b.price - stock.price))
    .slice(0, max);
}
