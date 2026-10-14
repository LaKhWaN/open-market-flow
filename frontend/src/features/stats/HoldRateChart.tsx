import { useEffect, useRef } from "react";
import * as echarts from "echarts";
import type { CustomSeriesRenderItem, EChartsOption } from "echarts";
import type { ZoneStatsRow } from "../../api/types";
import { keyLabel } from "./labels";

// Neutral greys: the chart shows counts, not a direction call. Readable on light and dark backgrounds.
const BAR_COLOR = "#94a3b8";
const WHISKER_COLOR = "#475569";

const round1 = (value: number) => Math.round(value * 10) / 10;

const renderWhisker: CustomSeriesRenderItem = (_params, api) => {
  const x = Number(api.value(0));
  const low = api.coord([x, Number(api.value(1))]);
  const high = api.coord([x, Number(api.value(2))]);
  const cap = 6;
  const style = { stroke: WHISKER_COLOR, lineWidth: 1.5 };
  return {
    type: "group",
    children: [
      { type: "line", shape: { x1: low[0], y1: low[1], x2: high[0], y2: high[1] }, style },
      { type: "line", shape: { x1: low[0] - cap, y1: low[1], x2: low[0] + cap, y2: low[1] }, style },
      { type: "line", shape: { x1: high[0] - cap, y1: high[1], x2: high[0] + cap, y2: high[1] }, style },
    ],
  };
};

export function buildOption(rows: ZoneStatsRow[]): EChartsOption {
  const labels = rows.map((r) => keyLabel(r.dimension, r.key));
  return {
    animation: false,
    grid: { left: 8, right: 16, top: 16, bottom: 8, containLabel: true },
    xAxis: { type: "category", data: labels, axisLabel: { interval: 0, rotate: labels.length > 4 ? 30 : 0 } },
    yAxis: { type: "value", min: 0, max: 100, axisLabel: { formatter: "{value}%" } },
    tooltip: { trigger: "axis" },
    series: [
      { type: "bar", name: "Hold rate", data: rows.map((r) => round1((r.hold_rate ?? 0) * 100)), itemStyle: { color: BAR_COLOR } },
      {
        type: "custom",
        name: "95% interval",
        renderItem: renderWhisker,
        data: rows.map((r, i) => [i, round1((r.ci_low ?? 0) * 100), round1((r.ci_high ?? 0) * 100)]),
        z: 3,
      },
    ],
  };
}

export function HoldRateChart({ rows, title }: { rows: ZoneStatsRow[]; title: string }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current || rows.length === 0) return;
    const chart = echarts.init(ref.current, undefined, { renderer: "svg" });
    chart.setOption(buildOption(rows));
    const onResize = () => chart.resize();
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      chart.dispose();
    };
  }, [rows]);
  if (rows.length === 0) return null;
  return <div ref={ref} role="img" aria-label={`${title}: hold rate per group with 95% interval`} className="h-56 w-full" />;
}
