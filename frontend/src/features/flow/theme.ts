import { createContext, useContext } from "react";
import { displayProfile, fmtPrice } from "../../lib/format";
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

const pick = (d: Direction, bull: string, bear: string, neutral: string) => (d === "bullish" ? bull : d === "bearish" ? bear : neutral);
export const dirColor = (C: Palette, d: Direction) => pick(d, C.bull, C.bear, C.muted);
export const dirLine = (C: Palette, d: Direction) => pick(d, C.bullLine, C.bearLine, C.muted);
export const dirSoft = (C: Palette, d: Direction) => pick(d, C.bullSoft, C.bearSoft, C.paper);
export const dirMid = (C: Palette, d: Direction) => pick(d, C.bullMid, C.bearMid, C.grid);

export const MONO = '"JetBrains Mono", "SF Mono", ui-monospace, Menlo, Consolas, monospace';
export const DISPLAY = '"DIN Condensed", "Bahnschrift SemiCondensed", "Roboto Condensed", "Arial Narrow", sans-serif';

type Num = number | null | undefined;
const DASH = "—";
export { fmtPrice };
export const fmtPct = (v: Num) => (v == null ? DASH : `${v >= 0 ? "+" : ""}${v.toFixed(2)}%`);
export const fmtSigned = (v: Num) => (v == null ? DASH : `${v >= 0 ? "+" : ""}${fmtPrice(v)}`);
export const rankLabel = (r: number) => String(r).padStart(2, "0");
export const minuteLabel = (t: number) => {
  const [h = 0, min = 0] = displayProfile().session_open_display.split(":").map(Number);
  const m = (h * 60 + min + t) % (24 * 60);
  return `${String(Math.floor(m / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;
};
export const initials = (symbol: string) => symbol.replace(/[^A-Z]/g, "").slice(0, 2) || symbol.slice(0, 2);

const SECTOR_SHORT: Record<string, string> = {
  "Financial Services": "FIN",
  "Capital Goods": "CAP GOODS",
  Healthcare: "PHARMA",
  "Automobile and Auto Components": "AUTO",
  "Fast Moving Consumer Goods": "FMCG",
  Chemicals: "CHEM",
  "Information Technology": "IT",
  "Consumer Services": "CONSUMER",
  "Metals & Mining": "METAL",
  Power: "POWER",
  "Oil Gas & Consumable Fuels": "OIL & GAS",
  "Consumer Durables": "DURABLES",
  Services: "SERVICES",
  Realty: "REALTY",
  Construction: "INFRA",
  Telecommunication: "TELECOM",
  "Construction Materials": "CEMENT",
  Textiles: "TEXTILES",
  "Media Entertainment & Publication": "MEDIA",
  Diversified: "DIVERSIFIED",
  Unclassified: "OTHERS",
};

/** Short upper-case sector label for the board's tight columns. */
export const sectorLabel = (name: string) => SECTOR_SHORT[name] ?? name.toUpperCase();
