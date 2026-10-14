import type { Direction } from "./types";

export const C = {
  paper: "#f2f5f0",
  card: "#fbfcfa",
  ink: "#17211c",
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
} as const;

export const dirColor = (d: Direction) => (d === "bullish" ? C.bull : C.bear);
export const dirLine = (d: Direction) => (d === "bullish" ? C.bullLine : C.bearLine);
export const dirSoft = (d: Direction) => (d === "bullish" ? C.bullSoft : C.bearSoft);
export const dirMid = (d: Direction) => (d === "bullish" ? C.bullMid : C.bearMid);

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
