import { marketTzLabel } from "../../lib/format";

export const DIMENSION_LABELS: Record<string, string> = {
  all: "All zones",
  direction: "Direction",
  get time_bucket() {
    return `Formation time (${marketTzLabel()})`;
  },
  displacement: "Displacement",
  on_board: "On board when formed",
  sector: "Sector",
};

const KEY_LABELS: Record<string, string> = {
  all: "All",
  bullish: "Bullish",
  bearish: "Bearish",
  fvg: "Fair value gap",
  range: "Range expansion",
  on_board: "On board",
  off_board: "Not on board",
  unknown: "Unknown (no snapshot)",
};

export function keyLabel(dimension: string, key: string): string {
  if (dimension === "sector" || dimension === "time_bucket") return key;
  return KEY_LABELS[key] ?? key;
}

export function pct(value: number | null | undefined): string {
  return value == null ? "" : `${(value * 100).toFixed(1)}%`;
}
