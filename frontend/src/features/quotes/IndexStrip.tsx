import type { IndexQuote, QuotesOut } from "../../api/types";
import { fmtPrice } from "../../lib/format";
import { DISPLAY, usePalette } from "../flow/theme";
import { marketMood } from "./quotes";

interface Props {
  quotes: QuotesOut | null;
  /** From the latest minute board: advances/declines and bullish/bearish counts. */
  breadth: { up: number; down: number; bullish: number; bearish: number } | null;
}

const signed = (v: number) => `${v >= 0 ? "+" : ""}${fmtPrice(v)}`;

/** Headline indices (live, about once a second) plus the overall market call and advance/decline count. */
export function IndexStrip({ quotes, breadth }: Props) {
  const C = usePalette();
  if (quotes?.indices.length === 0) return null; // forex has no index strip
  const nifty = quotes?.indices.find((q) => q.key === "NSE_INDEX|Nifty 50") ?? quotes?.indices[0];
  const mood = breadth ? marketMood(breadth, nifty?.pct ?? null) : null;
  const moodColor = mood?.tone === "bull" ? C.bull : mood?.tone === "bear" ? C.bear : C.muted;
  return (
    <section
      aria-label="Indices and market mood"
      style={{ display: "flex", gap: 18, alignItems: "center", overflowX: "auto", padding: "6px 16px", borderBottom: `1px solid ${C.grid}`, background: C.card, fontSize: 11, whiteSpace: "nowrap" }}
    >
      {mood && breadth && (
        <div role="group" aria-label="Market" style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span style={{ color: C.muted, letterSpacing: 1 }}>MARKET</span>
          <span style={{ background: moodColor, color: C.onInk, padding: "1px 7px", borderRadius: 3, fontWeight: 700, letterSpacing: 1 }}>{mood.label}</span>
          <span style={{ color: C.muted }}>{`A/D ${breadth.up} / ${breadth.down}`}</span>
        </div>
      )}
      {(quotes?.indices ?? []).map((q) => (
        <Quote key={q.key} q={q} />
      ))}
    </section>
  );
}

function Quote({ q }: { q: IndexQuote }) {
  const C = usePalette();
  const vix = q.key.toUpperCase().includes("VIX");
  const up = (q.change ?? 0) >= 0;
  // A rising VIX isn't "good" or "bad", so it is shown in the neutral colour.
  const color = q.change == null ? C.muted : vix ? C.ink : up ? C.bull : C.bear;
  return (
    <div role="group" aria-label={q.label} style={{ display: "flex", alignItems: "baseline", gap: 6 }}>
      <span style={{ color: C.muted, letterSpacing: 1 }}>{q.label}</span>
      <span style={{ fontFamily: DISPLAY, fontSize: 15, fontWeight: 700, color: C.ink, fontVariantNumeric: "tabular-nums" }}>
        {q.ltp == null ? "—" : fmtPrice(q.ltp)}
      </span>
      {q.change != null && q.pct != null && (
        <span style={{ color, fontVariantNumeric: "tabular-nums" }}>{`${up ? "▲" : "▼"} ${signed(q.change)} (${q.pct >= 0 ? "+" : ""}${q.pct.toFixed(2)}%)`}</span>
      )}
    </div>
  );
}
