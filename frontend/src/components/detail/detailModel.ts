import type { MarketSnapshot, StockDetail, UniverseOut, VwapInfo } from "../../api/types";
import { fmtPct, fmtPrice, fmtRatio } from "../../lib/format";
import { DIRECTION_META, OI_LABEL_TEXT } from "../../lib/labels";

export function neighbors(snapshot: MarketSnapshot | null, symbol: string): { prev: string | null; next: string | null } {
  if (!snapshot) return { prev: null, next: null };
  const list = [...snapshot.bullish, ...snapshot.bearish].map((r) => r.symbol);
  const i = list.indexOf(symbol);
  if (i < 0) return { prev: null, next: null };
  return { prev: list[i - 1] ?? null, next: list[i + 1] ?? null };
}

export function searchUniverse(items: UniverseOut[], query: string, limit = 8): UniverseOut[] {
  const q = query.trim().toUpperCase();
  if (!q) return [];
  const bySymbol = items.filter((u) => u.symbol.toUpperCase().startsWith(q));
  const rest = items.filter(
    (u) => !bySymbol.includes(u) && (u.symbol.toUpperCase().includes(q) || u.name.toUpperCase().includes(q)),
  );
  return [...bySymbol, ...rest].slice(0, limit);
}

export function vwapText(v: VwapInfo): string {
  if (v.vwap === null || v.relation === "unknown") return "—";
  if (v.relation === "at") return `At VWAP ${fmtPrice(v.vwap)}`;
  const rel = v.relation === "above" ? "Above" : "Below";
  const dist =
    v.distance_pct !== null && v.distance_adr !== null
      ? ` (${fmtRatio(Math.abs(v.distance_pct))}%, ${fmtRatio(Math.abs(v.distance_adr))} ADR)`
      : "";
  return `${rel} VWAP ${fmtPrice(v.vwap)}${dist}`;
}

export interface StatItem {
  label: string;
  value: string;
}

export function statItems(d: StockDetail): StatItem[] {
  const items: StatItem[] = [
    {
      label: "Strength",
      value: d.strength ? `${fmtRatio(d.strength.strength)}× ADR · ${DIRECTION_META[d.strength.direction].label}` : "—",
    },
    { label: "% change", value: fmtPct(d.pct_change) },
    { label: "ADR", value: fmtPrice(d.adr) },
    { label: "VWAP", value: vwapText(d.vwap) },
  ];
  if (d.oi) {
    items.push({
      label: "OI build-up",
      value: `${OI_LABEL_TEXT[d.oi.label]} (OI ${fmtPct(d.oi.oi_change_pct)}, futures ${fmtPct(d.oi.fut_price_change_pct)})`,
    });
  }
  items.push({ label: "Setup quality", value: d.quality ? `${d.quality.total.toFixed(1)} / 100` : "—" });
  return items;
}

export function levelItems(d: StockDetail): StatItem[] {
  return [
    { label: "Invalidation level", value: fmtPrice(d.levels.invalidation) },
    { label: "Next level 1", value: fmtPrice(d.levels.next1) },
    { label: "Next level 2", value: fmtPrice(d.levels.next2) },
    { label: "Room-to-risk ratio", value: fmtRatio(d.levels.room_to_risk) },
  ];
}
