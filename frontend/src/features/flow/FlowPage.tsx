import { useCallback, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router";
import { FlowBoard } from "./FlowBoard";
import { DESIGN } from "./layout";
import { generateMockMarket } from "./mock";
import { StockModal } from "./StockModal";
import { DARK, LIGHT, MONO, PaletteContext } from "./theme";
import { loadPref, nextPref, resolveTheme, savePref, type ThemePref, useSystemDark } from "./themePref";
import type { FlowStock } from "./types";

/** Full-bleed flow board on synthetic data (mockup; not wired to the backend yet). */
export function FlowPage() {
  const [seed, setSeed] = useState(20261014);
  const market = useMemo(() => generateMockMarket(seed), [seed]);
  const [hovered, setHovered] = useState<string | null>(null);
  const [open, setOpen] = useState<FlowStock | null>(null);
  const [fit, setFit] = useState(true);
  const [pref, setPref] = useState<ThemePref>(loadPref);
  const theme = resolveTheme(pref, useSystemDark());
  const C = theme === "dark" ? DARK : LIGHT;
  const cycleTheme = () => {
    const next = nextPref(pref);
    setPref(next);
    savePref(next);
  };
  const btn = { border: `1px solid ${C.grid}`, background: C.card, color: C.ink, padding: "3px 10px", borderRadius: 4, cursor: "pointer", fontFamily: "inherit", fontSize: 11 } as const;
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
  const close = useCallback(() => setOpen(null), []);
  const sideCount = open ? (open.direction === "bullish" ? market.bullish.length : market.bearish.length) : 0;

  return (
    <PaletteContext.Provider value={C}>
    <div data-flow-theme={theme} style={{ minHeight: "100vh", background: C.paper, color: C.ink, fontFamily: MONO, colorScheme: theme }}>
      <header style={{ display: "flex", alignItems: "center", gap: 12, padding: "8px 16px", borderBottom: `1px solid ${C.grid}`, fontSize: 11 }}>
        <Link to="/" style={{ fontWeight: 700, letterSpacing: 1, color: C.ink, textDecoration: "none" }}>
          OPEN MARKET FLOW
        </Link>
        <span style={{ background: C.amber, color: theme === "dark" ? C.paper : "white", padding: "1px 6px", borderRadius: 3, fontWeight: 700, letterSpacing: 1 }}>MOCK DATA</span>
        <span style={{ color: C.muted }}>{`as of ${market.asOf} IST · ${market.stocks.length} F&O stocks`}</span>
        <span style={{ flex: 1 }} />
        <button type="button" onClick={() => setSeed((s) => s + 1)} style={btn}>
          New random day
        </button>
        <button type="button" onClick={cycleTheme} style={btn} title="Theme: follows your system until you pick one">
          {`Theme: ${pref === "system" ? `System (${theme})` : pref === "light" ? "Light" : "Dark"}`}
        </button>
        <button type="button" onClick={() => setFit((f) => !f)} style={btn} aria-pressed={fit}>
          {fit ? "Actual size" : "Fit to width"}
        </button>
      </header>
      <div ref={host} style={{ overflow: fit ? "hidden" : "auto" }}>
        <div style={{ width: DESIGN.width * scale, height: DESIGN.height * scale }}>
          <div style={{ transform: `scale(${scale})`, transformOrigin: "0 0", width: DESIGN.width }}>
            <FlowBoard market={market} hovered={hovered} onHover={setHovered} onOpen={setOpen} />
          </div>
        </div>
      </div>
      {open && <StockModal stock={open} sideCount={sideCount} onClose={close} />}
    </div>
    </PaletteContext.Provider>
  );
}

