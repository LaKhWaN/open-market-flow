// Hex values for canvas-based charts (ECharts, Lightweight Charts). Keep in sync with @theme in index.css.
export const COLORS = {
  bull: "#22c55e",
  bear: "#f87171",
  chop: "#94a3b8",
  banned: "#475569",
  highlight: "#facc15",
  background: "#020617",
  grid: "#1e293b",
  axis: "#94a3b8",
  text: "#cbd5e1",
  vwap: "#e2e8f0",
  invalidation: "#f97316",
  next: "#38bdf8",
  liquidity: "#94a3b8",
  prevDay: "#a78bfa",
} as const;

/** Background, grid and text for canvas charts, per theme. Series colours stay the same in both. */
export interface ChartSurface {
  background: string;
  grid: string;
  axis: string;
  text: string;
  vwap: string;
}

export const CHART_SURFACE: Record<"dark" | "light", ChartSurface> = {
  dark: { background: COLORS.background, grid: COLORS.grid, axis: COLORS.axis, text: COLORS.text, vwap: COLORS.vwap },
  light: { background: "#f8fafc", grid: "#e2e8f0", axis: "#475569", text: "#334155", vwap: "#334155" },
};
