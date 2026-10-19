import type { ReactNode } from "react";
import { Link, NavLink } from "react-router";
import { themeLabel, useTheme } from "../../lib/theme";
import { DARK, LIGHT, PaletteContext } from "../../features/flow/theme";
import { IndexStrip } from "../../features/quotes/IndexStrip";
import type { MarketSnapshot, StatusOut } from "../../api/types";
import { cx } from "../../lib/cx";
import { fmtTimeIST, tzLabel } from "../../lib/format";
import { useStream } from "../../stream/StreamContext";
import type { Connection } from "../../stream/useSnapshotStream";
import { Disclaimer } from "./Disclaimer";
import { effectiveStatus, FreshnessBadge } from "./FreshnessBadge";

const LINKS = [
  { to: "/dashboard", label: "Dashboard", end: true },
  { to: "/board", label: "Board", end: true },
  { to: "/flow", label: "Flow", end: false },
  { to: "/journal", label: "Journal", end: false },
  { to: "/replay", label: "Replay", end: false },
  { to: "/stats", label: "Stats", end: false },
  { to: "/methodology", label: "Methodology", end: false },
  { to: "/settings", label: "Settings", end: false },
];

// eslint-disable-next-line react-refresh/only-export-components
export function asOfText(snapshot: MarketSnapshot | null, status: StatusOut | null, connection: Connection): string {
  const asOf = snapshot?.as_of ?? status?.as_of ?? null;
  const parts = [asOf ? `As of ${fmtTimeIST(asOf)} ${tzLabel()}` : "Waiting for data"];
  if (status?.source === "live" && status.last_tick_at) parts.push(`last tick ${fmtTimeIST(status.last_tick_at, true)}`);
  if (connection === "polling") parts.push("reconnecting");
  return parts.join(" · ");
}

export function AppShell({ children }: { children: ReactNode }) {
  const { snapshot, status, connection, offline, quotes } = useStream();
  const { pref, theme, cycle } = useTheme();
  const shownStatus = effectiveStatus(status, offline);
  return (
    <div className="flex min-h-screen flex-col bg-slate-950 text-slate-100">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:bg-slate-800 focus:px-3 focus:py-1"
      >
        Skip to content
      </a>
      <header className="sticky top-0 z-30 border-b border-slate-800 bg-slate-950/95 backdrop-blur">
        <div className="mx-auto flex max-w-screen-2xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2">
          <Link to="/" className="text-base font-semibold tracking-tight">
            Open Market Flow
          </Link>
          <nav aria-label="Main" className="flex flex-wrap gap-1 text-sm">
            {LINKS.map((l) => (
              <NavLink
                key={l.to}
                to={l.to}
                end={l.end}
                className={({ isActive }) =>
                  cx("rounded px-2 py-1 hover:bg-slate-800", isActive ? "bg-slate-800 text-white" : "text-slate-300")
                }
              >
                {l.label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex flex-wrap items-center gap-2 text-xs text-slate-400">
            <button
              type="button"
              onClick={cycle}
              className="rounded border border-slate-700 px-2 py-0.5 hover:bg-slate-800"
              title="Theme: follows your system until you pick one"
            >
              {themeLabel(pref, theme)}
            </button>
            <FreshnessBadge status={shownStatus} />
            <span data-testid="as-of">{asOfText(snapshot, status, connection)}</span>
          </div>
        </div>
        {quotes && (
          <PaletteContext.Provider value={theme === "dark" ? DARK : LIGHT}>
            <IndexStrip quotes={quotes} breadth={snapshot ? snapshot.breadth : null} />
          </PaletteContext.Provider>
        )}
      </header>
      <main id="main" className="mx-auto w-full max-w-screen-2xl flex-1 px-4 py-4">
        {children}
      </main>
      <Disclaimer />
    </div>
  );
}
