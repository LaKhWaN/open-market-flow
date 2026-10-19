import { RankTag } from "./StockCard";
import { DISPLAY, dirColor, dirSoft, fmtPct, fmtPrice, sectorLabel, usePalette } from "./theme";
import type { FlowMarket, FlowStock } from "./types";
import { unitWord } from "../../lib/format";

export type FlowTab = "bullish" | "bearish" | "choppy";

interface Props {
  market: FlowMarket;
  tab: FlowTab;
  onTab: (tab: FlowTab) => void;
  onOpen: (symbol: string) => void;
}

export const tabList = (market: FlowMarket, tab: FlowTab): FlowStock[] =>
  tab === "bullish" ? market.bullish : tab === "bearish" ? market.bearish : market.choppy;

/** Phone layout of the flow board: everything stacked, boards as tabs, rows open a sheet. */
export function MobileFlow({ market, tab, onTab, onOpen }: Props) {
  const C = usePalette();
  const tabs: { key: FlowTab; label: string; count: number; color: string }[] = [
    { key: "bullish", label: "Bullish", count: market.bullCount, color: C.bull },
    { key: "bearish", label: "Bearish", count: market.bearCount, color: C.bear },
    { key: "choppy", label: "Choppy", count: market.choppyCount, color: C.muted },
  ];
  const total = Math.max(1, market.bullCount + market.bearCount + market.choppyCount);
  const list = tabList(market, tab);
  const label = tabs.find((t) => t.key === tab)?.label ?? "";

  return (
    <div style={{ padding: "12px 16px 32px", display: "flex", flexDirection: "column", gap: 14 }}>
      <section aria-label="Market breadth">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline" }}>
          {tabs.map((t) => (
            <div key={t.key} style={{ textAlign: t.key === "bullish" ? "left" : t.key === "bearish" ? "center" : "right" }}>
              <div style={{ fontSize: 9, letterSpacing: 1.5, color: C.muted }}>{t.label.toUpperCase()}</div>
              <div style={{ fontFamily: DISPLAY, fontSize: 30, lineHeight: 1, color: t.color }}>{t.count}</div>
            </div>
          ))}
        </div>
        <div style={{ display: "flex", height: 6, borderRadius: 3, overflow: "hidden", marginTop: 8 }} aria-hidden="true">
          <span style={{ width: `${(market.bullCount / total) * 100}%`, background: C.bull }} />
          <span style={{ width: `${(market.choppyCount / total) * 100}%`, background: C.grid }} />
          <span style={{ width: `${(market.bearCount / total) * 100}%`, background: C.bear }} />
        </div>
      </section>

      <DotStrip market={market} />

      <details style={{ border: `1px solid ${C.grid}`, borderRadius: 8, padding: "8px 10px", background: C.card }}>
        <summary style={{ fontSize: 12, fontWeight: 700, letterSpacing: 1, cursor: "pointer" }}>
          {`SECTORS · ${market.sectors[0] ? `${sectorLabel(market.sectors[0].name)} ${fmtPct(market.sectors[0].pct)} leads` : ""}`}
        </summary>
        <ul style={{ listStyle: "none", padding: 0, margin: "8px 0 0", display: "grid", gap: 6 }}>
          {market.sectors.map((s) => (
            <li key={s.name} style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }}>
              <span>{sectorLabel(s.name)}</span>
              <span style={{ color: s.pct >= 0 ? C.bull : C.bear, fontVariantNumeric: "tabular-nums" }}>{fmtPct(s.pct)}</span>
            </li>
          ))}
        </ul>
      </details>

      <div role="tablist" aria-label="Boards" style={{ display: "flex", gap: 6 }}>
        {tabs.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={tab === t.key}
            onClick={() => onTab(t.key)}
            style={{
              flex: 1,
              padding: "8px 4px",
              borderRadius: 6,
              border: `1px solid ${tab === t.key ? t.color : C.grid}`,
              background: tab === t.key ? (t.key === "choppy" ? C.grid : dirSoft(C, t.key)) : C.card,
              color: tab === t.key ? t.color : C.ink,
              fontFamily: "inherit",
              fontSize: 12,
              fontWeight: 700,
              letterSpacing: 1,
            }}
          >
            {`${t.label.toUpperCase()} ${t.key === "choppy" ? t.count : tabList(market, t.key).length}`}
          </button>
        ))}
      </div>

      <ul aria-label={`${label} ${unitWord()}s`} style={{ listStyle: "none", padding: 0, margin: 0, display: "grid", gap: 6 }}>
        {list.map((s) => (
          <li key={s.symbol}>
            <Row stock={s} onOpen={onOpen} />
          </li>
        ))}
      </ul>
      {list.length === 0 && <p style={{ color: C.muted, fontSize: 12, textAlign: "center" }}>Nothing here this minute.</p>}
    </div>
  );
}

function Row({ stock, onOpen }: { stock: FlowStock; onOpen: (symbol: string) => void }) {
  const C = usePalette();
  const color = dirColor(C, stock.direction);
  return (
    <button
      type="button"
      onClick={() => onOpen(stock.symbol)}
      aria-label={`${stock.symbol} ${fmtPct(stock.pct)}${stock.rank ? `, rank ${stock.rank}` : ""}`}
      className={stock.newInTop ? "omf-flow-new" : undefined}
      style={{
        width: "100%",
        display: "grid",
        gridTemplateColumns: "1fr auto 72px",
        alignItems: "center",
        gap: 10,
        padding: "8px 10px",
        borderRadius: 8,
        border: `1px solid ${C.grid}`,
        borderLeft: `3px solid ${color}`,
        background: C.card,
        color: C.ink,
        textAlign: "left",
        fontFamily: "inherit",
      }}
    >
      <span style={{ minWidth: 0 }}>
        <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
          {stock.rank > 0 && <RankTag rank={stock.rank} color={color} change={stock.rankChange} />}
          <span style={{ fontFamily: DISPLAY, fontWeight: 700, fontSize: 16, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>{stock.symbol}</span>
        </span>
        <span style={{ display: "block", fontSize: 10, color: C.muted, marginTop: 2 }}>
          {stock.buildup ?? sectorLabel(stock.sector)}
        </span>
      </span>
      <span style={{ textAlign: "right", fontVariantNumeric: "tabular-nums" }}>
        <span style={{ display: "block", color, fontWeight: 700, fontSize: 13 }}>{fmtPct(stock.pct)}</span>
        <span style={{ display: "block", fontSize: 10, color: C.muted }}>{fmtPrice(stock.price)}</span>
      </span>
      <Spark path={stock.path} color={color} />
    </button>
  );
}

function Spark({ path, color }: { path: (number | null)[]; color: string }) {
  const pts = path.map((p, t) => [t, p] as const).filter((x): x is readonly [number, number] => x[1] != null);
  if (pts.length < 2) return <svg width={72} height={24} aria-hidden="true" />;
  const lo = Math.min(...pts.map((p) => p[1]));
  const hi = Math.max(...pts.map((p) => p[1]));
  const n = path.length - 1 || 1;
  const d = pts.map(([t, p], i) => `${i ? "L" : "M"}${((t / n) * 72).toFixed(1)},${(22 - ((p - lo) / (hi - lo || 1)) * 20).toFixed(1)}`).join("");
  return (
    <svg width={72} height={24} viewBox="0 0 72 24" aria-hidden="true">
      <path d={d} fill="none" stroke={color} strokeWidth={1.3} />
    </svg>
  );
}

/** Every stock as a dot at its % move: up-movers stacked above the line, down-movers below. */
function DotStrip({ market }: { market: FlowMarket }) {
  const C = usePalette();
  const w = 360;
  const axis = 46;
  const x = (p: number) => 8 + ((Math.max(-6, Math.min(8, p)) + 6) / 14) * (w - 16);
  const stacks = new Map<string, number>();
  const dots = market.stocks.flatMap((s) => {
    if (s.pct == null) return [];
    const up = s.pct >= 0;
    const key = `${up}:${Math.round(s.pct / 0.2)}`;
    const k = stacks.get(key) ?? 0;
    stacks.set(key, k + 1);
    return [{ s, cx: x(s.pct), cy: up ? axis - 4 - k * 4 : axis + 4 + k * 4 }];
  });
  return (
    <svg viewBox={`0 0 ${w} 92`} width="100%" role="img" aria-label={`Every ${unitWord()} by its move today`}>
      <line x1={8} x2={w - 8} y1={axis} y2={axis} stroke={C.ink} strokeWidth={0.6} />
      <line x1={x(0)} x2={x(0)} y1={axis - 3} y2={axis + 3} stroke={C.ink} />
      {dots.map(({ s, cx, cy }) => (
        <rect key={s.symbol} x={cx - 1.5} y={cy - 1.5} width={3} height={3} fill={s.pct != null && s.pct >= 0 ? C.bullLine : C.bearLine} />
      ))}
    </svg>
  );
}
