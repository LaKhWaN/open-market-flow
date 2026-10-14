import type { UTCTimestamp } from "lightweight-charts";
import { describe, expect, it, vi } from "vitest";
import { boxRect, type ZoneBox } from "./chartModel";
import { ZoneBoxesPrimitive } from "./ZoneBoxesPrimitive";

const box = (over: Partial<ZoneBox> = {}): ZoneBox => ({
  id: "z",
  from: 100 as UTCTimestamp,
  to: 200 as UTCTimestamp,
  low: 10,
  high: 20,
  direction: "bullish",
  active: false,
  label: null,
  ...over,
});
const toX = (t: UTCTimestamp) => (t === 100 ? 40 : t === 200 ? 90 : null);
const toY = (p: number) => 300 - p * 10; // higher price -> smaller y

describe("boxRect", () => {
  it("maps time and price to a rectangle", () => {
    expect(boxRect(box(), toX, toY, 500)).toEqual({ x: 40, y: 100, w: 50, h: 100 });
  });

  it("extends a zone that is still valid to the right edge", () => {
    expect(boxRect(box({ to: 999 as UTCTimestamp }), toX, toY, 500)).toEqual({ x: 40, y: 100, w: 460, h: 100 });
  });

  it("keeps a just-formed active zone visible as a sliver at the right edge", () => {
    const r = boxRect(box({ from: 555 as UTCTimestamp, to: 555 as UTCTimestamp, active: true }), toX, toY, 500);
    expect(r).toEqual({ x: 494, y: 100, w: 6, h: 100 });
  });

  it("skips an inactive zone whose start is off the time scale, or prices off the scale", () => {
    expect(boxRect(box({ from: 555 as UTCTimestamp }), toX, toY, 500)).toBeNull();
    expect(boxRect(box(), toX, () => null, 500)).toBeNull();
  });
});

describe("ZoneBoxesPrimitive", () => {
  it("draws boxes below the series and redraws when boxes change", () => {
    const requestUpdate = vi.fn();
    const primitive = new ZoneBoxesPrimitive();
    primitive.attached({
      chart: { timeScale: () => ({ timeToCoordinate: toX }) },
      series: { priceToCoordinate: toY },
      requestUpdate,
    } as never);
    primitive.setBoxes([box({ active: true, label: "Bullish zone 10.00–20.00" })]);
    expect(requestUpdate).toHaveBeenCalledTimes(1);

    const [view] = primitive.paneViews();
    expect(view?.zOrder?.()).toBe("bottom");

    const ctx = { fillRect: vi.fn(), strokeRect: vi.fn(), fillText: vi.fn(), fillStyle: "", strokeStyle: "", lineWidth: 1, font: "" };
    const target = {
      useBitmapCoordinateSpace: (cb: (scope: unknown) => void) =>
        cb({ context: ctx, mediaSize: { width: 500, height: 300 }, horizontalPixelRatio: 2, verticalPixelRatio: 2 }),
    };
    view?.renderer()?.draw(target as never);
    expect(ctx.fillRect).toHaveBeenCalledWith(80, 200, 100, 200);
    expect(ctx.strokeRect).toHaveBeenCalledTimes(1);
    expect(ctx.fillText).toHaveBeenCalledWith("Bullish zone 10.00–20.00", expect.any(Number), expect.any(Number));
  });

  it("draws nothing before it is attached", () => {
    const primitive = new ZoneBoxesPrimitive();
    primitive.setBoxes([box()]);
    const cb = vi.fn();
    primitive.paneViews()[0]?.renderer()?.draw({ useBitmapCoordinateSpace: cb } as never);
    expect(cb).not.toHaveBeenCalled();
  });
});
