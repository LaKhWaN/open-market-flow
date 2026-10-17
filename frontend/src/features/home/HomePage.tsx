import { useMemo, useState } from "react";
import { Link } from "react-router";
import { effectiveStatus, freshnessText } from "../../components/layout/FreshnessBadge";
import { themeLabel, useTheme } from "../../lib/theme";
import { useStream } from "../../stream/StreamContext";
import { LiveModal } from "../flow/FlowPage";
import { listNav } from "../flow/nav";
import { DARK, LIGHT, MONO, PaletteContext } from "../flow/theme";
import { useFlowMarket } from "../flow/useFlowMarket";
import { IndexStrip } from "../quotes/IndexStrip";
import { applyQuotes } from "../quotes/quotes";
import { HomeView, type StatusTone } from "./HomeView";

/** `/`: today's market at a glance, live from the stream. */
export function HomePage() {
  const { snapshot, status, source, offline, error: streamError, quotes } = useStream();
  const { market: minuteMarket, error, sessionOpen } = useFlowMarket(source, snapshot);
  const prices = quotes?.prices;
  const market = useMemo(() => (minuteMarket && prices ? applyQuotes(minuteMarket, prices) : minuteMarket), [minuteMarket, prices]);
  const { pref, theme, cycle } = useTheme();
  const C = theme === "dark" ? DARK : LIGHT;
  const [openSymbol, setOpenSymbol] = useState<string | null>(null);
  const shown = effectiveStatus(status, offline);
  const tone: StatusTone = shown?.freshness === "LIVE" ? "bull" : shown?.freshness === "STALE" ? "amber" : "muted";

  const open = openSymbol && market ? (market.stocks.find((s) => s.symbol === openSymbol) ?? null) : null;
  const list = !open || !market ? [] : open.direction === "bullish" ? market.bullish : open.direction === "bearish" ? market.bearish : market.choppy;
  const where = open ? listNav(list, open.symbol) : null;
  const btn = { border: `1px solid ${C.grid}`, background: C.card, color: C.ink, padding: "4px 10px", borderRadius: 4, fontFamily: "inherit", fontSize: 11, cursor: "pointer" } as const;

  return (
    <PaletteContext.Provider value={C}>
      <div style={{ minHeight: "100vh", background: C.paper, color: C.ink, fontFamily: MONO }}>
        <header style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 12, padding: "10px 16px", borderBottom: `1px solid ${C.grid}`, fontSize: 12 }}>
          <Link to="/" style={{ fontWeight: 700, letterSpacing: 1, color: C.ink, textDecoration: "none" }}>
            OPEN MARKET FLOW
          </Link>
          <nav aria-label="Main" style={{ display: "flex", flexWrap: "wrap", gap: 12 }}>
            {[
              ["/dashboard", "Dashboard"],
              ["/flow", "Flow"],
              ["/board", "Board"],
              ["/journal", "Journal"],
              ["/replay", "Replay"],
              ["/settings", "Settings"],
            ].map(([to, label]) => (
              <Link key={to} to={to} style={{ color: C.muted, textDecoration: "none" }}>
                {label}
              </Link>
            ))}
          </nav>
          <span style={{ flex: 1 }} />
          <button type="button" onClick={cycle} style={btn}>
            {themeLabel(pref, theme)}
          </button>
        </header>
        <IndexStrip quotes={quotes} breadth={snapshot ? snapshot.breadth : null} />
        {(error ?? streamError) && (
          <p role="alert" style={{ margin: "8px 16px", padding: "6px 10px", border: `1px solid ${C.amber}`, fontSize: 12, borderRadius: 4 }}>
            {`Could not load the market: ${error ?? streamError}`}
          </p>
        )}
        {snapshot && market ? (
          <HomeView market={market} status={{ text: freshnessText(shown), tone }} onOpen={setOpenSymbol} />
        ) : (
          <p style={{ maxWidth: 640, margin: "40px auto", padding: 24, border: `1px solid ${C.grid}`, borderRadius: 8, textAlign: "center", color: C.muted, fontSize: 13 }}>
            {snapshot
              ? "Loading the market…"
              : "Waiting for the first board. On a trading day it appears shortly after 09:16 IST, once the first 1-minute candle has closed."}
          </p>
        )}
        {open && (
          <LiveModal
            stock={open}
            sideCount={open.direction === "bearish" ? (market?.bearCount ?? 0) : (market?.bullCount ?? 0)}
            onClose={() => setOpenSymbol(null)}
            source={source}
            asOf={snapshot?.as_of ?? null}
            sessionOpen={sessionOpen}
            nav={
              where
                ? {
                    position: where.position,
                    total: where.total,
                    onPrev: where.prev ? () => setOpenSymbol(where.prev) : null,
                    onNext: where.next ? () => setOpenSymbol(where.next) : null,
                  }
                : undefined
            }
          />
        )}
      </div>
    </PaletteContext.Provider>
  );
}
