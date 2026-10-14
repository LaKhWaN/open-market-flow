import type { EChartsCoreOption } from "echarts/core";
import type { Direction, MapPoint, SectorFlow } from "../../api/types";
import { CHART_SURFACE, type ChartSurface, COLORS } from "../../lib/colors";
import { fmtPct, fmtSigned } from "../../lib/format";
import { DIRECTION_META } from "../../lib/labels";

export type YMode = "pct" | "strength";

export interface DotDatum {
  symbol: string;
  sector: string;
  direction: Direction;
  banned: boolean;
  x: number;
  y: number;
  pct: number | null;
  strength: number | null;
}

/** FNV-1a hash of the symbol mapped to [0, 1): stable jitter, so dots don't jump between minutes. */
export function hashUnit(s: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < s.length; i += 1) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 0x01000193);
  }
  return (h >>> 0) / 0x100000000;
}

export function sectorOrder(points: MapPoint[], sectors: SectorFlow[]): string[] {
  const ranked = [...sectors].sort((a, b) => a.rank - b.rank).map((s) => s.sector);
  const known = new Set(ranked);
  const extra = [...new Set(points.map((p) => p.sector))].filter((s) => !known.has(s)).sort();
  return [...ranked, ...extra];
}

export function dotData(points: MapPoint[], order: string[], mode: YMode): DotDatum[] {
  const index = new Map(order.map((s, i) => [s, i]));
  const out: DotDatum[] = [];
  for (const p of points) {
    const y = mode === "pct" ? p.pct_change : p.signed_strength;
    const band = index.get(p.sector);
    if (y === null || band === undefined) continue;
    out.push({
      symbol: p.symbol,
      sector: p.sector,
      direction: p.direction,
      banned: p.banned,
      x: band + (hashUnit(p.symbol) - 0.5) * 0.7,
      y,
      pct: p.pct_change,
      strength: p.signed_strength,
    });
  }
  return out;
}

function escapeHtml(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

export function tooltipHtml(d: DotDatum): string {
  const meta = DIRECTION_META[d.direction];
  return (
    `<strong>${escapeHtml(d.symbol)}</strong> · ${escapeHtml(d.sector)}<br/>` +
    `${meta.glyph} ${meta.label}${d.banned ? " · F&amp;O ban" : ""}<br/>` +
    `% change ${fmtPct(d.pct)} · strength ${fmtSigned(d.strength)}`
  );
}

type GroupKey = "bullish" | "bearish" | "choppy" | "banned";

const GROUPS: Array<{ key: GroupKey; name: string; symbol: string; rotate: number; color: string }> = [
  { key: "bullish", name: "Bullish", symbol: "triangle", rotate: 0, color: COLORS.bull },
  { key: "bearish", name: "Bearish", symbol: "triangle", rotate: 180, color: COLORS.bear },
  { key: "choppy", name: "Choppy", symbol: "circle", rotate: 0, color: COLORS.chop },
  { key: "banned", name: "F&O ban", symbol: "rect", rotate: 45, color: COLORS.banned },
];

export function buildDotMapOption(
  data: DotDatum[],
  order: string[],
  mode: YMode,
  surface: ChartSurface = CHART_SURFACE.dark,
): EChartsCoreOption {
  const groupOf = (d: DotDatum): GroupKey => (d.banned ? "banned" : d.direction);
  return {
    animation: false,
    grid: { left: 44, right: 12, top: 36, bottom: 64 },
    legend: { top: 0, textStyle: { color: surface.text } },
    tooltip: {
      trigger: "item",
      formatter: (params: unknown) => {
        const datum = (params as { data?: { datum?: DotDatum } }).data?.datum;
        return datum ? tooltipHtml(datum) : "";
      },
    },
    xAxis: [
      // Visible category axis: one band per sector, labels centred.
      {
        type: "category",
        data: order,
        boundaryGap: true,
        axisLabel: { color: surface.axis, rotate: 30, interval: 0, fontSize: 10 },
        axisTick: { alignWithLabel: false },
        axisLine: { lineStyle: { color: surface.grid } },
      },
      // Hidden value axis the dots are plotted on: band i spans [i - 0.5, i + 0.5].
      { type: "value", min: -0.5, max: Math.max(order.length - 0.5, 0.5), show: false },
    ],
    yAxis: {
      type: "value",
      name: mode === "pct" ? "% change" : "Signed strength (× ADR)",
      nameTextStyle: { color: surface.axis },
      axisLabel: { color: surface.axis },
      splitLine: { lineStyle: { color: surface.grid } },
    },
    series: GROUPS.map((g) => ({
      type: "scatter",
      name: g.name,
      xAxisIndex: 1,
      symbol: g.symbol,
      symbolRotate: g.rotate,
      symbolSize: 10,
      itemStyle: { color: g.color, opacity: g.key === "banned" ? 0.6 : 0.9 },
      data: data.filter((d) => groupOf(d) === g.key).map((d) => ({ name: d.symbol, value: [d.x, d.y], datum: d })),
    })),
  };
}
