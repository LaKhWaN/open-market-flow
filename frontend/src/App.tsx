import { Fragment } from "react";
import { Route, Routes, useLocation } from "react-router";
import type { Source } from "./api/types";
import { AppShell } from "./components/layout/AppShell";
import { Dashboard } from "./pages/Dashboard";
import { FlowPage } from "./features/flow/FlowPage";
import { HomePage } from "./features/home/HomePage";
import { LandingPage } from "./features/landing/LandingPage";
import { JournalPage } from "./features/journal/JournalPage";
import { StatsPage } from "./features/stats/StatsPage";
import { MethodologyPage } from "./pages/MethodologyPage";
import { NotFound } from "./pages/NotFound";
import { ReplayPage } from "./pages/ReplayPage";
import { SettingsPage } from "./pages/SettingsPage";
import { useMarketProfile } from "./hooks/useMarketProfile";
import { StreamProvider } from "./stream/StreamContext";
import type { StreamOptions } from "./stream/useSnapshotStream";

/** Remounts the tree once if /api/market reports a non-default profile, so every formatter re-reads it. */
export function App({ streamOptions }: { streamOptions?: StreamOptions }) {
  const profileKey = useMarketProfile();
  return (
    <Fragment key={profileKey}>
      <AppRoutes streamOptions={streamOptions} />
    </Fragment>
  );
}

function AppRoutes({ streamOptions }: { streamOptions?: StreamOptions }) {
  const { pathname, search } = useLocation();
  const source: Source = pathname.startsWith("/replay") ? "replay" : "live";
  // The flow board is full-bleed: it brings its own header, so no app shell.
  if (pathname === "/flow") {
    const flowSource: Source = new URLSearchParams(search).get("source") === "replay" ? "replay" : "live";
    return (
      <StreamProvider key={`flow-${flowSource}`} source={flowSource} options={streamOptions}>
        <FlowPage />
      </StreamProvider>
    );
  }
  // The landing page needs no market data: it renders a synthetic preview only.
  if (pathname === "/") return <LandingPage />;
  if (pathname === "/dashboard") {
    return (
      <StreamProvider key="home" source="live" options={streamOptions}>
        <HomePage />
      </StreamProvider>
    );
  }
  return (
    // key={source}: switching live <-> replay gets a fresh stream and fresh state.
    <StreamProvider key={source} source={source} options={streamOptions}>
      <AppShell>
        <Routes>
          <Route path="/board" element={<Dashboard />} />
          <Route path="/replay" element={<ReplayPage />} />
          <Route path="/journal" element={<JournalPage />} />
          <Route path="/stats" element={<StatsPage />} />
          <Route path="/methodology" element={<MethodologyPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </AppShell>
    </StreamProvider>
  );
}
