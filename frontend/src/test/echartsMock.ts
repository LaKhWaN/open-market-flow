import { vi } from "vitest";

export interface EChartsStub {
  setOption: ReturnType<typeof vi.fn>;
  on: ReturnType<typeof vi.fn>;
  resize: ReturnType<typeof vi.fn>;
  dispose: ReturnType<typeof vi.fn>;
  handlers: Map<string, (params: unknown) => void>;
}

export const echartsInstances: EChartsStub[] = [];

export function createEchartsMock() {
  return {
    echarts: {
      init: vi.fn(() => {
        const handlers = new Map<string, (params: unknown) => void>();
        const stub: EChartsStub = {
          setOption: vi.fn(),
          on: vi.fn((event: string, fn: (params: unknown) => void) => {
            handlers.set(event, fn);
          }),
          resize: vi.fn(),
          dispose: vi.fn(),
          handlers,
        };
        echartsInstances.push(stub);
        return stub;
      }),
    },
  };
}
