import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { detailAlphaFixture } from "../../test/fixtures";
import { configureDisplay } from "../../lib/format";
import { lwcCharts } from "../../test/lwcMock";
import { ChartLegend } from "./ChartLegend";
import { StockChart } from "./StockChart";
import { ZoneBoxesPrimitive } from "./ZoneBoxesPrimitive";

const T2 = "2026-10-13T10:06:00+05:30";

describe("StockChart", () => {
  it("creates a chart with attribution, candles and an unlabeled VWAP line", () => {
    render(<StockChart detail={detailAlphaFixture} interval="5m" />);
    const chart = lwcCharts[0]!;
    expect((chart.options.layout as { attributionLogo: boolean }).attributionLogo).toBe(true);
    expect(chart.series.map((s) => s.kind)).toEqual(["Candlestick", "Line"]);
    expect(chart.series[1]!.options.title).toBeUndefined();
    expect(chart.series[0]!.setData.mock.calls[0]![0]).toHaveLength(10);
    expect(chart.series[0]!.attachPrimitive.mock.calls[0]![0]).toBeInstanceOf(ZoneBoxesPrimitive);
    expect(screen.getByRole("img", { name: /5-minute chart of ALPHA/ })).toBeInTheDocument();
  });

  it("keeps NSE price precision at 2 and follows price_digits for forex", () => {
    const { unmount } = render(<StockChart detail={detailAlphaFixture} interval="5m" />);
    for (const s of lwcCharts[0]!.series) expect(s.options.priceFormat).toEqual({ type: "price", precision: 2, minMove: 0.01 });
    unmount();
    configureDisplay({
      kind: "forex",
      broker: "ctrader",
      price_digits: 5,
      display_timezone: "America/New_York",
      session_open_display: "17:00",
      session_minutes: 1439,
      currency_symbol: "",
    });
    render(<StockChart detail={detailAlphaFixture} interval="5m" />);
    for (const s of lwcCharts[1]!.series) expect(s.options.priceFormat).toEqual({ type: "price", precision: 5, minMove: 0.00001 });
  });

  it("labels only the current setup's price lines", () => {
    render(<StockChart detail={detailAlphaFixture} interval="5m" />);
    const titles = lwcCharts[0]!.series[0]!.createPriceLine.mock.calls.map((c) => (c[0] as { title: string }).title);
    expect(titles.filter(Boolean)).toEqual(["Invalidation", "Next level 1"]);
  });

  it("switches to 1-minute candles and refits", () => {
    const { rerender } = render(<StockChart detail={detailAlphaFixture} interval="5m" />);
    const chart = lwcCharts[0]!;
    expect(chart.timeScaleApi.fitContent).toHaveBeenCalledTimes(1);
    rerender(<StockChart detail={detailAlphaFixture} interval="1m" />);
    expect(chart.series[0]!.setData.mock.calls.at(-1)![0]).toHaveLength(5);
    expect(chart.timeScaleApi.fitContent).toHaveBeenCalledTimes(2);
  });

  it("replaces price lines on a new minute without refitting (keeps the user's zoom)", () => {
    const { rerender } = render(<StockChart detail={detailAlphaFixture} interval="5m" />);
    const chart = lwcCharts[0]!;
    const candles = chart.series[0]!;
    const before = candles.createPriceLine.mock.calls.length;
    rerender(<StockChart detail={{ ...detailAlphaFixture, as_of: T2 }} interval="5m" />);
    expect(candles.removePriceLine).toHaveBeenCalledTimes(before);
    expect(candles.createPriceLine.mock.calls.length).toBe(before * 2);
    expect(chart.timeScaleApi.fitContent).toHaveBeenCalledTimes(1);
  });

  it("removes the chart on unmount", () => {
    const { unmount } = render(<StockChart detail={detailAlphaFixture} interval="5m" />);
    unmount();
    expect(lwcCharts[0]!.remove).toHaveBeenCalled();
  });
});

describe("ChartLegend", () => {
  it("explains every line style in words", () => {
    render(<ChartLegend />);
    for (const text of ["Active zone", "Earlier zones", "VWAP", "Invalidation level", "Next levels", "Liquidity", "Previous day high/low"]) {
      expect(screen.getByText(text, { exact: false })).toBeInTheDocument();
    }
  });
});
