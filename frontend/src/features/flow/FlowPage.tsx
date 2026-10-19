import { type FormEvent, type ReactNode, useCallback, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router";
import { effectiveStatus, freshnessText } from "../../components/layout/FreshnessBadge";
import { themeLabel, useTheme } from "../../lib/theme";
import { ReplayControls } from "../../components/replay/ReplayControls";
import { useReplayControl } from "../../hooks/useReplayControl";
import { IndexStrip } from "../quotes/IndexStrip";
import { applyQuotes } from "../quotes/quotes";
import { useStream } from "../../stream/StreamContext";
import { FlowBoard } from "./FlowBoard";
import { withDetail } from "./fromApi";
import { DESIGN } from "./layout";
import { generateMockMarket } from "./mock";
import { MobileFlow, type FlowTab, tabList } from "./MobileFlow";
import { listNav } from "./nav";
import { findStock } from "./search";
import { useNarrow } from "./viewport";
import { StockModal } from "./StockModal";
import { DARK, LIGHT, MONO, type Palette, PaletteContext } from "./theme";
import type { FlowMarket, FlowStock } from "./types";
import { useFlowMarket, useMinuteDetail } from "./useFlowMarket";
import { tzLabel } from "../../lib/format";

/** Full-bleed flow board. Live data from the stream; `?mock=1` shows a synthetic day instead. */
export function FlowPage() {
  const [params] = useSearchParams();
  return params.get("mock") === "1" ? <MockFlow /> : <LiveFlow />;
}

function MockFlow() {
  const [seed, setSeed] = useState(20261014);
  const market = useMemo(() => generateMockMarket(seed), [seed]);
  return (
    <FlowShell
      market={market}
      badge={{ text: "MOCK DATA", tone: "amber" }}
      actions={(btn) => (
        <button type="button" onClick={() => setSeed((s) => s + 1)} style={btn}>
          New random day
        </button>
      )}
      modal={(stock, sideCount, close, nav) => <StockModal stock={stock} sideCount={sideCount} onClose={close} nav={nav} mock />}
    />
  );
}

function LiveFlow() {
  const { snapshot, status, source, offline, error: streamError, quotes } = useStream();
  const { market: minuteMarket, error, sessionOpen } = useFlowMarket(source, snapshot);
  // Prices move every second from the quotes stream; ranks, zones and levels stay per minute.
  const prices = source === "live" ? quotes?.prices : undefined;
  const market = useMemo(() => (minuteMarket && prices ? applyQuotes(minuteMarket, prices) : minuteMarket), [minuteMarket, prices]);
  const shown = effectiveStatus(status, offline);
  const text = freshnessText(shown);
  const tone: Tone = shown?.freshness === "LIVE" ? "bull" : shown?.freshness === "STALE" ? "amber" : "muted";
  let empty = "Loading the board…";
  if (!snapshot) {
    empty =
      source === "live"
        ? "Waiting for the first board. On a trading day it appears shortly after 09:16 IST, once the first 1-minute candle has closed."
        : "No replay running. Pick a recorded session above and press Start.";
  }
  return (
    <FlowShell
      market={snapshot ? market : null}
      empty={empty}
      error={error ?? streamError}
      badge={{ text, tone }}
      sourceLinks={source}
      panel={
        source === "replay" ? (
          <ReplayPanel />
        ) : (
          <IndexStrip quotes={quotes} breadth={snapshot ? snapshot.breadth : null} />
        )
      }
      modal={(stock, sideCount, close, nav) => (
        <LiveModal stock={stock} sideCount={sideCount} onClose={close} nav={nav} source={source} asOf={snapshot?.as_of ?? null} sessionOpen={sessionOpen} />
      )}
    />
  );
}

/** Popup for a live stock; cards without a chart fetch their detail when opened. */
export function LiveModal({
  stock,
  sideCount,
  onClose,
  source,
  asOf,
  sessionOpen,
  nav,
}: {
  stock: FlowStock;
  sideCount: number;
  onClose: () => void;
  nav?: SheetNav;
  source: "live" | "replay";
  asOf: string | null;
  sessionOpen: string | null;
}) {
  const needs = stock.candles.length === 0 && stock.why.length === 0;
  const { data, loading } = useMinuteDetail(needs ? stock.symbol : null, source, asOf);
  const full = data && sessionOpen ? withDetail(stock, data, sessionOpen) : stock;
  return <StockModal stock={full} sideCount={sideCount} onClose={onClose} loading={loading} why={full.why} nav={nav} />;
}

/** Replay session picker and transport (play/pause/step/seek/speed) above the flow board. */
function ReplayPanel() {
  const { sessions, replay, busy, error, onStart, onControl } = useReplayControl();
  return (
    <div style={{ padding: "10px 16px 0" }}>
      {error && (
        <p role="alert" style={{ fontSize: 12, margin: "0 0 8px" }}>
          {error}
        </p>
      )}
      {sessions === null ? (
        <p style={{ fontSize: 12 }}>Loading recorded sessions…</p>
      ) : (
        <ReplayControls sessions={sessions} state={replay} busy={busy} onStart={onStart} onControl={onControl} />
      )}
    </div>
  );
}

type Tone = "bull" | "amber" | "muted";
type SheetNav = { position: number; total: number; onPrev: (() => void) | null; onNext: (() => void) | null };
type ButtonStyle = Record<string, string | number>;

function FlowShell({
  market,
  empty = "",
  error = null,
  badge,
  actions,
  modal,
  panel,
  sourceLinks,
}: {
  market: FlowMarket | null;
  empty?: string;
  error?: string | null;
  badge: { text: string; tone: Tone };
  actions?: (btn: ButtonStyle) => ReactNode;
  /** Shown between the header and the board (replay controls). */
  panel?: ReactNode;
  /** Live/Replay switch for the real-data board. */
  sourceLinks?: "live" | "replay";
  modal: (stock: FlowStock, sideCount: number, close: () => void, nav?: SheetNav) => ReactNode;
}) {
  const narrow = useNarrow();
  const [tab, setTab] = useState<FlowTab>("bullish");
  const [hovered, setHovered] = useState<string | null>(null);
  const [openSymbol, setOpenSymbol] = useState<string | null>(null);
  const [fit, setFit] = useState(true);
  const { pref, theme, cycle: cycleTheme } = useTheme();
  const C: Palette = theme === "dark" ? DARK : LIGHT;
  const btn: ButtonStyle = { border: `1px solid ${C.grid}`, background: C.card, color: C.ink, padding: "3px 10px", borderRadius: 4, cursor: "pointer", fontFamily: "inherit", fontSize: 11 };
  const host = useRef<HTMLDivElement>(null);
  const [hostW, setHostW] = useState(DESIGN.width);

  useLayoutEffect(() => {
    const el = host.current;
    if (!el) return;
    const ro = new ResizeObserver(([entry]) => setHostW(entry.contentRect.width));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const scale = fit ? Math.min(1, hostW / DESIGN.width) : 1;
  const close = useCallback(() => setOpenSymbol(null), []);
  const onOpen = useCallback((s: FlowStock) => setOpenSymbol(s.symbol), []);
  // Follow the open stock across minutes: the popup always shows the current minute's numbers.
  const open = openSymbol && market ? (market.stocks.find((s) => s.symbol === openSymbol) ?? null) : null;
  const sideCount = open && market ? (open.direction === "bearish" ? market.bearCount : market.bullCount) : 0;
  const [query, setQuery] = useState("");
  const [notFound, setNotFound] = useState(false);
  const search = (e: FormEvent) => {
    e.preventDefault();
    const hit = market ? findStock(market.stocks, query) : null;
    setNotFound(hit === null);
    if (hit) {
      setOpenSymbol(hit.symbol);
      setHovered(hit.symbol);
      setQuery("");
    }
  };
  // Previous/Next walk the list the stock was opened from: the active tab on phones, its board on desktop.
  const navList = !open || !market ? [] : narrow ? tabList(market, tab) : open.direction === "bullish" ? market.bullish : open.direction === "bearish" ? market.bearish : market.choppy;
  const where = open ? listNav(navList, open.symbol) : null;
  const sheetNav: SheetNav | undefined = where
    ? {
        position: where.position,
        total: where.total,
        onPrev: where.prev ? () => setOpenSymbol(where.prev) : null,
        onNext: where.next ? () => setOpenSymbol(where.next) : null,
      }
    : undefined;
  const toneColor = badge.tone === "bull" ? C.bull : badge.tone === "amber" ? C.amber : C.muted;

  return (
    <PaletteContext.Provider value={C}>
      <div data-flow-theme={theme} style={{ minHeight: "100vh", background: C.paper, color: C.ink, fontFamily: MONO, colorScheme: theme }}>
        <header style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 12, padding: "8px 16px", borderBottom: `1px solid ${C.grid}`, fontSize: 11 }}>
          <Link to="/" style={{ fontWeight: 700, letterSpacing: 1, color: C.ink, textDecoration: "none" }}>
            OPEN MARKET FLOW
          </Link>
          <span
            role="status"
            aria-label={`Data freshness: ${badge.text}`}
            style={{ background: toneColor, color: theme === "dark" ? C.paper : "white", padding: "1px 6px", borderRadius: 3, fontWeight: 700, letterSpacing: 1 }}
          >
            {badge.text}
          </span>
          {sourceLinks && (
            <nav aria-label="Data source" style={{ display: "flex", gap: 8 }}>
              {(["live", "replay"] as const).map((s) => (
                <Link
                  key={s}
                  to={s === "live" ? "/flow" : "/flow?source=replay"}
                  aria-current={sourceLinks === s ? "page" : undefined}
                  style={{ color: sourceLinks === s ? C.ink : C.muted, fontWeight: sourceLinks === s ? 700 : 400, textDecoration: "none" }}
                >
                  {s === "live" ? "Live" : "Replay"}
                </Link>
              ))}
            </nav>
          )}
          {market && <span style={{ color: C.muted }}>{`as of ${market.asOf} ${tzLabel()} · ${market.stocks.length} F&O stocks`}</span>}
          <span style={{ flex: 1 }} />
          {market && (
            <form role="search" onSubmit={search} style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <input
                type="search"
                aria-label="Find a stock"
                placeholder="Find stock…"
                list="omf-flow-symbols"
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setNotFound(false);
                }}
                style={{ ...btn, cursor: "text", width: 150, textTransform: "uppercase" }}
              />
              <datalist id="omf-flow-symbols">
                {market.stocks.map((s) => (
                  <option key={s.symbol} value={s.symbol} />
                ))}
              </datalist>
              {notFound && <span style={{ color: C.bear }}>No match</span>}
            </form>
          )}
          {actions?.(btn)}
          <button type="button" onClick={cycleTheme} style={btn} title="Theme: follows your system until you pick one">
            {themeLabel(pref, theme)}
          </button>
          {!narrow && (
            <button type="button" onClick={() => setFit((f) => !f)} style={btn} aria-pressed={fit}>
              {fit ? "Actual size" : "Fit to width"}
            </button>
          )}
        </header>
        {panel}
        {error && (
          <p role="alert" style={{ margin: "8px 16px", padding: "6px 10px", border: `1px solid ${C.amber}`, color: C.ink, fontSize: 12, borderRadius: 4 }}>
            {`Could not load the board: ${error}`}
          </p>
        )}
        <div ref={host} style={{ overflow: fit ? "hidden" : "auto" }}>
          {market && narrow ? (
            <MobileFlow market={market} tab={tab} onTab={setTab} onOpen={setOpenSymbol} />
          ) : market ? (
            <div style={{ width: DESIGN.width * scale, height: DESIGN.height * scale }}>
              <div style={{ transform: `scale(${scale})`, transformOrigin: "0 0", width: DESIGN.width }}>
                <FlowBoard market={market} hovered={hovered} onHover={setHovered} onOpen={onOpen} />
              </div>
            </div>
          ) : (
            <p style={{ margin: 24, padding: 24, border: `1px solid ${C.grid}`, borderRadius: 8, textAlign: "center", color: C.muted, fontSize: 13 }}>{empty}</p>
          )}
        </div>
        {open && modal(open, sideCount, close, sheetNav)}
      </div>
    </PaletteContext.Provider>
  );
}
