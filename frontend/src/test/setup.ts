import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";
import { echartsInstances } from "./echartsMock";
import { lwcCharts } from "./lwcMock";
import { resetDisplay } from "../lib/format";

// jsdom has no canvas: every component imports ECharts through components/charts/echarts, which we stub.
vi.mock("lightweight-charts", async () => (await import("./lwcMock")).createLwcMock());
vi.mock("../components/charts/echarts", async () => (await import("./echartsMock")).createEchartsMock());

afterEach(() => {
  cleanup();
  resetDisplay();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.useRealTimers();
  echartsInstances.length = 0;
  lwcCharts.length = 0;
});

class ResizeObserverStub {
  observe(): void {}
  unobserve(): void {}
  disconnect(): void {}
}
if (!("ResizeObserver" in globalThis)) {
  (globalThis as unknown as { ResizeObserver: unknown }).ResizeObserver = ResizeObserverStub;
}

if (!window.matchMedia) {
  window.matchMedia = (query: string): MediaQueryList =>
    ({
      matches: false,
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    }) as MediaQueryList;
}

// jsdom does not implement scrolling.
window.scrollTo = (() => {}) as typeof window.scrollTo;
