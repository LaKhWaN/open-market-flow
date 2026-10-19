import {
  CandlestickSeries,
  ColorType,
  createChart,
  CrosshairMode,
  LineSeries,
  type IChartApi,
  type IPriceLine,
  type ISeriesApi,
} from "lightweight-charts";
import { useEffect, useRef } from "react";
import type { StockDetail } from "../../api/types";
import { CHART_SURFACE, COLORS } from "../../lib/colors";
import { chartPriceFormat } from "../../lib/format";
import { useTheme } from "../../lib/theme";
import { candleSeriesData, levelLines, LINE_STYLES, vwapSeriesData, zoneBoxes } from "./chartModel";
import { ZoneBoxesPrimitive } from "./ZoneBoxesPrimitive";

interface ChartHandles {
  chart: IChartApi;
  candles: ISeriesApi<"Candlestick">;
  vwap: ISeriesApi<"Line">;
  zones: ZoneBoxesPrimitive;
  lines: IPriceLine[];
  fitKey: string | null;
}

export function StockChart({ detail, interval }: { detail: StockDetail; interval: "1m" | "5m" }) {
  const containerRef = useRef<HTMLDivElement>(null);
  const handles = useRef<ChartHandles | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const chart = createChart(el, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: COLORS.background },
        textColor: COLORS.text,
        attributionLogo: true, // TradingView attribution required by the Lightweight Charts licence
      },
      grid: { vertLines: { color: COLORS.grid }, horzLines: { color: COLORS.grid } },
      rightPriceScale: { borderColor: COLORS.grid },
      timeScale: { borderColor: COLORS.grid, timeVisible: true, secondsVisible: false },
      crosshair: { mode: CrosshairMode.Normal },
    });
    const candles = chart.addSeries(CandlestickSeries, {
      upColor: COLORS.bull,
      downColor: COLORS.bear,
      wickUpColor: COLORS.bull,
      wickDownColor: COLORS.bear,
      borderVisible: false,
      priceLineVisible: false,
      priceFormat: chartPriceFormat(),
    });
    const vwap = chart.addSeries(LineSeries, {
      color: COLORS.vwap,
      lineWidth: 1,
      priceLineVisible: false,
      lastValueVisible: false,
      crosshairMarkerVisible: false,
      priceFormat: chartPriceFormat(),
    });
    const zones = new ZoneBoxesPrimitive();
    candles.attachPrimitive(zones);
    handles.current = { chart, candles, vwap, zones, lines: [], fitKey: null };
    return () => {
      chart.remove();
      handles.current = null;
    };
  }, []);

  const { theme } = useTheme();
  useEffect(() => {
    const h = handles.current;
    if (!h) return;
    const surface = CHART_SURFACE[theme];
    h.chart.applyOptions({
      layout: { background: { type: ColorType.Solid, color: surface.background }, textColor: surface.text },
      grid: { vertLines: { color: surface.grid }, horzLines: { color: surface.grid } },
      rightPriceScale: { borderColor: surface.grid },
      timeScale: { borderColor: surface.grid },
    });
    h.vwap.applyOptions({ color: surface.vwap });
    h.zones.setTextColor(surface.text);
  }, [theme]);

  useEffect(() => {
    const h = handles.current;
    if (!h) return;
    h.candles.setData(candleSeriesData(interval === "1m" ? detail.candles_1m : detail.candles_5m));
    h.vwap.setData(vwapSeriesData(detail.vwap_series, interval));
    for (const line of h.lines) h.candles.removePriceLine(line);
    h.lines = levelLines(detail).map((l) =>
      h.candles.createPriceLine({ price: l.price, title: l.title, axisLabelVisible: l.title !== "", ...LINE_STYLES[l.kind] }),
    );
    h.zones.setBoxes(zoneBoxes(detail));
    // Fit only when the stock or interval changes; minute updates keep the user's zoom/scroll.
    const fitKey = `${detail.symbol}:${interval}`;
    if (h.fitKey !== fitKey) {
      h.chart.timeScale().fitContent();
      h.fitKey = fitKey;
    }
  }, [detail, interval]);

  return (
    <div
      ref={containerRef}
      role="img"
      aria-label={`${interval === "1m" ? "1-minute" : "5-minute"} chart of ${detail.symbol} with zones, levels and VWAP. Values are listed below the chart.`}
      className="h-72 w-full sm:h-80"
    />
  );
}
