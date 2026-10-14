import { createContext, useContext } from "react";
import type { Direction } from "./types";

export const LIGHT = {
  paper: "#f2f5f0",
  card: "#fbfcfa",
  ink: "#17211c",
  /** Text on an `ink` background. */
  onInk: "#ffffff",
  muted: "#7b8a82",
  grid: "#dfe6e0",
  bull: "#1d8a4e",
  bullLine: "#2f9e62",
  bullSoft: "#e3f3e9",
  bullMid: "#9fd4b5",
  bear: "#c93440",
  bearLine: "#d9525d",
  bearSoft: "#fbe8ea",
  bearMid: "#efacb2",
  accent: "#3a6ee0",
  amber: "#d9a227",
  shadow: "rgba(0,0,0,0.35)",
};

export type Palette = typeof LIGHT;

export const DARK: Palette = {
  paper: "#0c1210",
  card: "#131b18",
  ink: "#e2ebe6",
  onInk: "#0c1210",
  muted: "#7d8d85",
  grid: "#23302a",
  bull: "#3ccf84",
  bullLine: "#2fb06d",
  bullSoft: "#11281d",
  bullMid: "#1f5b3e",
  bear: "#f2646f",
  bearLine: "#e0505c",
  bearSoft: "#2b1417",
  bearMid: "#6f2b32",
  accent: "#6b95ff",
  amber: "#e3b341",
  shadow: "rgba(0,0,0,0.7)",
};

export const PaletteContext = createContext<Palette>(LIGHT);
export const usePalette = () => useContext(PaletteContext);

export const dirColor = (C: Palette, d: Direction) => (d === "bullish" ? C.bull : C.bear);
export const dirLine = (C: Palette, d: Direction) => (d === "bullish" ? C.bullLine : C.bearLine);
export const dirSoft = (C: Palette, d: Direction) => (d === "bullish" ? C.bullSoft : C.bearSoft);
export const dirMid = (C: Palette, d: Direction) => (d === "bullish" ? C.bullMid : C.bearMid);

export const MONO = '"JetBrains Mono", "SF Mono", ui-monospace, Menlo, Consolas, monospace';
export const DISPLAY = '"DIN Condensed", "Bahnschrift SemiCondensed", "Roboto Condensed", "Arial Narrow", sans-serif';

const inr = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const fmtPrice = (v: number) => inr.format(v);
export const fmtPct = (v: number) => `${v >= 0 ? "+" : ""}${v.toFixed(2)}%`;
export const fmtSigned = (v: number) => `${v >= 0 ? "+" : ""}${inr.format(v)}`;
export const fmtQty = (v: number) => {
  const a = Math.abs(v);
  const s = v >= 0 ? "+" : "-";
  if (a >= 1e5) return `${s}${(a / 1e5).toFixed(2)}L`;
  if (a >= 1e3) return `${s}${(a / 1e3).toFixed(1)}K`;
  return `${s}${a.toFixed(0)}`;
};
export const rankLabel = (r: number) => String(r).padStart(2, "0");
export const minuteLabel = (t: number) => {
  const m = 9 * 60 + 15 + t;
  return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
};
export const initials = (symbol: string) => symbol.replace(/[^A-Z]/g, "").slice(0, 2) || symbol.slice(0, 2);
