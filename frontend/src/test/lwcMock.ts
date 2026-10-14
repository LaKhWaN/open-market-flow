import { vi } from "vitest";

export interface SeriesStub {
  kind: string;
  options: Record<string, unknown>;
  setData: ReturnType<typeof vi.fn>;
  createPriceLine: ReturnType<typeof vi.fn>;
  removePriceLine: ReturnType<typeof vi.fn>;
  attachPrimitive: ReturnType<typeof vi.fn>;
  applyOptions: ReturnType<typeof vi.fn>;
  priceToCoordinate: ReturnType<typeof vi.fn>;
}

export interface ChartStub {
  options: Record<string, unknown>;
  series: SeriesStub[];
  timeScaleApi: { fitContent: ReturnType<typeof vi.fn>; timeToCoordinate: ReturnType<typeof vi.fn> };
  addSeries: ReturnType<typeof vi.fn>;
  remove: ReturnType<typeof vi.fn>;
  applyOptions: ReturnType<typeof vi.fn>;
  timeScale: () => ChartStub["timeScaleApi"];
}

export const lwcCharts: ChartStub[] = [];

export function createLwcMock() {
  const createChart = vi.fn((_el: HTMLElement, options: Record<string, unknown>) => {
    const series: SeriesStub[] = [];
    const timeScaleApi = { fitContent: vi.fn(), timeToCoordinate: vi.fn(() => 0) };
    const chart: ChartStub = {
      options,
      series,
      timeScaleApi,
      addSeries: vi.fn((definition: { type: string }, seriesOptions: Record<string, unknown>) => {
        const s: SeriesStub = {
          kind: definition.type,
          options: seriesOptions,
          setData: vi.fn(),
          createPriceLine: vi.fn((o: unknown) => ({ options: () => o })),
          removePriceLine: vi.fn(),
          attachPrimitive: vi.fn(),
          applyOptions: vi.fn(),
          priceToCoordinate: vi.fn(() => 0),
        };
        series.push(s);
        return s;
      }),
      remove: vi.fn(),
      applyOptions: vi.fn(),
      timeScale: () => timeScaleApi,
    };
    lwcCharts.push(chart);
    return chart;
  });
  return {
    createChart,
    CandlestickSeries: { type: "Candlestick" },
    LineSeries: { type: "Line" },
    ColorType: { Solid: "solid", VerticalGradient: "gradient" },
    CrosshairMode: { Normal: 0, Magnet: 1, Hidden: 2 },
    LineStyle: { Solid: 0, Dotted: 1, Dashed: 2, LargeDashed: 3, SparseDotted: 4 },
  };
}
