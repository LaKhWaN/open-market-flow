import { useEffect, useMemo, useRef, useState } from "react";
import type { MapPoint, SectorFlow } from "../../api/types";
import { cx } from "../../lib/cx";
import { DIRECTION_META } from "../../lib/labels";
import { echarts } from "../charts/echarts";
import { buildDotMapOption, dotData, sectorOrder, type YMode } from "./dotMapModel";
import { CHART_SURFACE } from "../../lib/colors";
import { useTheme } from "../../lib/theme";
import { fmtPct, fmtSigned, universeText } from "../../lib/format";

const STORAGE_KEY = "omf.dotmap.y";

function readMode(): YMode {
  try {
    return window.localStorage.getItem(STORAGE_KEY) === "strength" ? "strength" : "pct";
  } catch {
    return "pct";
  }
}

function saveMode(mode: YMode): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, mode);
  } catch {
    // storage blocked: preference just isn't remembered
  }
}

interface Props {
  points: MapPoint[];
  sectors: SectorFlow[];
  onSelect: (symbol: string) => void;
}

export function MarketDotMap({ points, sectors, onSelect }: Props) {
  const [mode, setMode] = useState<YMode>(readMode);
  const order = useMemo(() => sectorOrder(points, sectors), [points, sectors]);
  const data = useMemo(() => dotData(points, order, mode), [points, order, mode]);
  const containerRef = useRef<HTMLDivElement>(null);
  const { theme } = useTheme();
  const chartRef = useRef<ReturnType<typeof echarts.init> | null>(null);
  const onSelectRef = useRef(onSelect);

  useEffect(() => {
    onSelectRef.current = onSelect;
  }, [onSelect]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const chart = echarts.init(el, undefined, { renderer: "canvas" });
    chartRef.current = chart;
    chart.on("click", (params: unknown) => {
      const name = (params as { name?: unknown }).name;
      if (typeof name === "string") onSelectRef.current(name);
    });
    const ro = new ResizeObserver(() => chart.resize());
    ro.observe(el);
    return () => {
      ro.disconnect();
      chart.dispose();
      chartRef.current = null;
    };
  }, []);

  useEffect(() => {
    chartRef.current?.setOption(buildDotMapOption(data, order, mode, CHART_SURFACE[theme]), { notMerge: true });
  }, [data, order, mode, theme]);

  const choose = (next: YMode) => {
    setMode(next);
    saveMode(next);
  };
  const axisLabel = mode === "pct" ? "% change from previous close" : "signed strength";

  return (
    <section aria-labelledby="map-h" className="rounded-lg border border-slate-800 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="map-h" className="text-sm font-semibold">
          Market map
        </h2>
        <div role="group" aria-label="Map y-axis" className="flex overflow-hidden rounded border border-slate-700 text-xs">
          {(
            [
              ["pct", "% change"],
              ["strength", "Signed strength"],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              type="button"
              aria-pressed={mode === value}
              onClick={() => choose(value)}
              className={cx("px-2 py-1", mode === value ? "bg-slate-700 text-white" : "text-slate-300 hover:bg-slate-800")}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      <div
        ref={containerRef}
        role="img"
        aria-label={`Dot map of ${universeText(points.length)} grouped by sector; y-axis ${axisLabel}. A list version follows.`}
        className="mt-2 h-72 w-full"
      />
      <details className="mt-2 text-xs">
        <summary className="cursor-pointer text-slate-400 hover:text-slate-200">Show map as a list</summary>
        <div className="mt-2 max-h-64 overflow-y-auto">
          <table className="w-full" aria-label="Market map as a list">
            <thead className="text-slate-400">
              <tr>
                <th scope="col" className="text-left font-normal">Stock</th>
                <th scope="col" className="text-left font-normal">Sector</th>
                <th scope="col" className="text-left font-normal">Direction</th>
                <th scope="col" className="text-right font-normal">% chg</th>
                <th scope="col" className="text-right font-normal">Strength</th>
              </tr>
            </thead>
            <tbody>
              {points.map((p) => {
                const meta = DIRECTION_META[p.direction];
                return (
                  <tr key={p.symbol} className={cx("border-t border-slate-800/70", p.banned && "text-slate-500")}>
                    <td>
                      <button type="button" className="underline-offset-2 hover:underline" onClick={() => onSelect(p.symbol)}>
                        {p.symbol}
                      </button>
                    </td>
                    <td>{p.sector}</td>
                    <td className={p.banned ? undefined : meta.textClass}>
                      {meta.glyph} {meta.label}
                      {p.banned && " · F&O ban"}
                    </td>
                    <td className="text-right tabular-nums">{fmtPct(p.pct_change)}</td>
                    <td className="text-right tabular-nums">{fmtSigned(p.signed_strength)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </details>
    </section>
  );
}
