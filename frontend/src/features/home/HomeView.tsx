import { useState } from "react";
import { Link } from "react-router";
import { MiniChart } from "../flow/MiniChart";
import { Dots, RankTag } from "../flow/StockCard";
import { DISPLAY, dirColor, dirSoft, fmtPct, fmtPrice, sectorLabel, usePalette } from "../flow/theme";
import type { FlowMarket, FlowStock } from "../flow/types";
import { currencySymbol, tzLabel, unitWord, universeText } from "../../lib/format";

export type StatusTone = "bull" | "amber" | "muted";

interface Props {
  market: FlowMarket;
  status: { text: string; tone: StatusTone };
  onOpen: (symbol: string) => void;
}

const sections = () => [
  { to: "/flow", label: "Flow board", note: `Every ${unitWord()} flowing into the top 20 each side` },
  { to: "/board", label: "Classic board", note: "Ranked tables, market map and sector flow" },
  { to: "/journal", label: "Journal", note: "Log your trades, see P&L by day" },
  { to: "/replay", label: "Replay", note: "Step through any recorded session" },
  { to: "/stats", label: "Stats", note: "How past zones held up" },
  { to: "/methodology", label: "Methodology", note: "How every number is computed" },
];

/** The landing page: today's market in one screen, the strongest stocks each side, and the way in. */
export function HomeView({ market, status, onOpen }: Props) {
  const C = usePalette();
  const total = Math.max(1, market.bullCount + market.bearCount + market.choppyCount);
  const leading = market.sectors.at(0);
  const lagging = market.sectors.at(-1);
  const toneColor = status.tone === "bull" ? C.bull : status.tone === "amber" ? C.amber : C.muted;
  const counts = [
    { label: "Bullish", value: market.bullCount, color: C.bull },
    { label: "Bearish", value: market.bearCount, color: C.bear },
    { label: "Choppy", value: market.choppyCount, color: C.muted },
  ];

  return (
    <div style={{ maxWidth: 1180, margin: "0 auto", padding: "20px 16px 40px", display: "grid", gap: 20 }}>
      <section aria-label="Market today" style={{ ...panel(C), display: "grid", gap: 14 }}>
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 10 }}>
          <h1 style={{ fontFamily: DISPLAY, fontSize: 30, margin: 0, letterSpacing: 0.5 }}>Market today</h1>
          <span style={{ background: toneColor, color: C.onInk, padding: "2px 8px", borderRadius: 3, fontSize: 11, fontWeight: 700, letterSpacing: 1 }}>
            {status.text}
          </span>
          <span style={{ color: C.muted, fontSize: 12 }}>{`as of ${market.asOf} ${tzLabel()} · ${universeText(market.stocks.length)}`}</span>
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 28 }}>
          {counts.map((c) => (
            <div key={c.label}>
              <div style={{ fontSize: 10, letterSpacing: 1.5, color: C.muted }}>{c.label.toUpperCase()}</div>
              <div style={{ fontFamily: DISPLAY, fontSize: 44, lineHeight: 1, color: c.color }}>{c.value}</div>
            </div>
          ))}
        </div>
        <div style={{ display: "flex", height: 8, borderRadius: 4, overflow: "hidden" }} aria-hidden="true">
          <span style={{ width: `${(market.bullCount / total) * 100}%`, background: C.bull }} />
          <span style={{ width: `${(market.choppyCount / total) * 100}%`, background: C.grid }} />
          <span style={{ width: `${(market.bearCount / total) * 100}%`, background: C.bear }} />
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 20, fontSize: 13 }}>
          {leading && (
            <span>
              <span style={{ color: C.muted }}>Leading </span>
              <strong>{leading.name}</strong> <span style={{ color: leading.pct >= 0 ? C.bull : C.bear }}>{fmtPct(leading.pct)}</span>
            </span>
          )}
          {lagging && lagging !== leading && (
            <span>
              <span style={{ color: C.muted }}>Lagging </span>
              <strong>{lagging.name}</strong> <span style={{ color: lagging.pct >= 0 ? C.bull : C.bear }}>{fmtPct(lagging.pct)}</span>
            </span>
          )}
        </div>
      </section>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 20 }}>
        <TopSide title="Strongest bullish" stocks={market.bullish.slice(0, 3)} onOpen={onOpen} />
        <TopSide title="Strongest bearish" stocks={market.bearish.slice(0, 3)} onOpen={onOpen} />
      </div>

      <section aria-label="Choppy" style={panel(C)}>
        <h2 style={heading(C)}>{`Choppy · ${market.choppyCount}`}</h2>
        <p style={{ fontSize: 12, color: C.muted, margin: "4px 0 10px" }}>No clear one-sided move: kept off the boards. Largest moves first.</p>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
          {market.choppy.slice(0, 10).map((s) => (
            <button
              key={s.symbol}
              type="button"
              onClick={() => onOpen(s.symbol)}
              style={{ border: `1px solid ${C.grid}`, background: C.paper, color: C.ink, borderRadius: 999, padding: "4px 10px", fontFamily: "inherit", fontSize: 12, cursor: "pointer" }}
            >
              {s.symbol} <span style={{ color: (s.pct ?? 0) >= 0 ? C.bull : C.bear }}>{fmtPct(s.pct)}</span>
            </button>
          ))}
          {market.choppy.length === 0 && <span style={{ fontSize: 12, color: C.muted }}>None this minute.</span>}
        </div>
      </section>

      <nav aria-label="Sections" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 12 }}>
        {sections().map((s) => (
          <Link key={s.to} to={s.to} style={{ ...panel(C), textDecoration: "none", color: C.ink, display: "block" }}>
            <span style={{ display: "block", fontFamily: DISPLAY, fontSize: 18, fontWeight: 700 }}>{`${s.label} →`}</span>
            <span style={{ display: "block", fontSize: 11, color: C.muted, marginTop: 4 }}>{s.note}</span>
          </Link>
        ))}
      </nav>

      <footer style={{ fontSize: 11, color: C.muted, textAlign: "center" }}>
        Open Market Flow is a market analytics tool, not investment advice. Equity derivatives carry a high risk of loss.
      </footer>
    </div>
  );
}

function TopSide({ title, stocks, onOpen }: { title: string; stocks: FlowStock[]; onOpen: (symbol: string) => void }) {
  const C = usePalette();
  return (
    <section aria-label={title} style={panel(C)}>
      <h2 style={heading(C)}>{title}</h2>
      <div style={{ display: "grid", gap: 10, marginTop: 10 }}>
        {stocks.map((s) => (
          <TopCard key={s.symbol} stock={s} onOpen={onOpen} />
        ))}
        {stocks.length === 0 && <p style={{ fontSize: 12, color: C.muted }}>Nothing on this side yet.</p>}
      </div>
    </section>
  );
}

function TopCard({ stock, onOpen }: { stock: FlowStock; onOpen: (symbol: string) => void }) {
  const C = usePalette();
  const [preview, setPreview] = useState(false);
  const color = dirColor(C, stock.direction);
  return (
    <div style={{ position: "relative" }}>
      <button
        type="button"
        onClick={() => onOpen(stock.symbol)}
        onMouseEnter={() => setPreview(true)}
        onMouseLeave={() => setPreview(false)}
        onFocus={() => setPreview(true)}
        onBlur={() => setPreview(false)}
        aria-label={`${stock.symbol} ${fmtPct(stock.pct)}, ${stock.direction} rank ${stock.rank}`}
        aria-describedby={preview ? `preview-${stock.symbol}` : undefined}
        style={{
          width: "100%",
          display: "grid",
          gridTemplateColumns: "1fr 130px",
          gap: 10,
          alignItems: "center",
          textAlign: "left",
          padding: 10,
          borderRadius: 8,
          border: `1px solid ${C.grid}`,
          borderLeft: `3px solid ${color}`,
          background: `linear-gradient(90deg, ${dirSoft(C, stock.direction)}, ${C.card} 60%)`,
          color: C.ink,
          fontFamily: "inherit",
          cursor: "pointer",
        }}
      >
        <span style={{ minWidth: 0 }}>
          <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
            <RankTag rank={stock.rank} color={color} change={stock.rankChange} />
            <span style={{ fontFamily: DISPLAY, fontSize: 20, fontWeight: 700 }}>{stock.symbol}</span>
          </span>
          <span style={{ display: "block", fontSize: 10, color: C.muted, marginTop: 2 }}>{`${stock.name} · ${sectorLabel(stock.sector)}`}</span>
          <span style={{ display: "flex", alignItems: "baseline", gap: 8, marginTop: 6 }}>
            <span style={{ fontFamily: DISPLAY, fontSize: 26, color, lineHeight: 1 }}>{fmtPct(stock.pct)}</span>
            <span style={{ fontSize: 11 }}>{`${currencySymbol()}${fmtPrice(stock.price)}`}</span>
          </span>
          <span style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 4, fontSize: 9, letterSpacing: 0.6 }}>
            {stock.buildup && <span style={{ color, fontWeight: 700 }}>{stock.buildup}</span>}
            <Dots score={stock.score} color={color} />
          </span>
        </span>
        <MiniChart stock={stock} width={130} height={64} labels={false} candles={false} />
      </button>
      {preview && (
        <div
          id={`preview-${stock.symbol}`}
          role="tooltip"
          aria-label={`${stock.symbol} chart preview`}
          style={{
            position: "absolute",
            zIndex: 20,
            top: "100%",
            left: 0,
            marginTop: 6,
            padding: 10,
            background: C.card,
            border: `1px solid ${C.grid}`,
            borderTop: `3px solid ${color}`,
            borderRadius: 8,
            boxShadow: `0 16px 40px -18px ${C.shadow}`,
            pointerEvents: "none",
          }}
        >
          <MiniChart stock={stock} width={420} height={200} axis fontSize={9} />
          <div style={{ fontSize: 10, color: C.muted, marginTop: 4 }}>
            {stock.zone ? `Zone ${fmtPrice(stock.zone[0])}–${fmtPrice(stock.zone[1])} · ` : ""}Click for the full detail
          </div>
        </div>
      )}
    </div>
  );
}

const panel = (C: ReturnType<typeof usePalette>) =>
  ({ background: C.card, border: `1px solid ${C.grid}`, borderRadius: 10, padding: 16 }) as const;
const heading = (C: ReturnType<typeof usePalette>) =>
  ({ margin: 0, fontSize: 12, letterSpacing: 2, color: C.muted, fontWeight: 700, textTransform: "uppercase" }) as const;
