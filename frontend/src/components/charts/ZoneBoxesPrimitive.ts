import type {
  IPrimitivePaneRenderer,
  IPrimitivePaneView,
  ISeriesPrimitive,
  SeriesAttachedParameter,
  Time,
  UTCTimestamp,
} from "lightweight-charts";
import { COLORS } from "../../lib/colors";
import { boxRect, type ZoneBox } from "./chartModel";

type DrawTarget = Parameters<IPrimitivePaneRenderer["draw"]>[0];
type Attached = SeriesAttachedParameter<Time>;

const FILL = {
  bullish: { active: "rgba(34, 197, 94, 0.20)", earlier: "rgba(34, 197, 94, 0.08)" },
  bearish: { active: "rgba(248, 113, 113, 0.20)", earlier: "rgba(248, 113, 113, 0.08)" },
} as const;

/** Draws order-block zones as rectangles behind the candles (series primitive, Lightweight Charts v5). */
export class ZoneBoxesPrimitive implements ISeriesPrimitive<Time> {
  private boxes: ZoneBox[] = [];
  private chart: Attached["chart"] | null = null;
  private series: Attached["series"] | null = null;
  private requestUpdate: (() => void) | null = null;
  private textColor: string = COLORS.text;
  private readonly view: IPrimitivePaneView;

  constructor() {
    const renderer: IPrimitivePaneRenderer = { draw: (target) => this.draw(target) };
    this.view = { zOrder: () => "bottom", renderer: () => renderer };
  }

  /** Label colour for the current theme. */
  setTextColor(color: string): void {
    this.textColor = color;
    this.requestUpdate?.();
  }

  attached(param: Attached): void {
    this.chart = param.chart;
    this.series = param.series;
    this.requestUpdate = param.requestUpdate;
  }

  detached(): void {
    this.chart = null;
    this.series = null;
    this.requestUpdate = null;
  }

  setBoxes(boxes: ZoneBox[]): void {
    this.boxes = boxes;
    this.requestUpdate?.();
  }

  updateAllViews(): void {
    // Coordinates are computed at draw time; nothing to cache.
  }

  paneViews(): readonly IPrimitivePaneView[] {
    return [this.view];
  }

  private draw(target: DrawTarget): void {
    const chart = this.chart;
    const series = this.series;
    if (!chart || !series || this.boxes.length === 0) return;
    const timeScale = chart.timeScale();
    target.useBitmapCoordinateSpace((scope) => {
      const ctx = scope.context;
      const hr = scope.horizontalPixelRatio;
      const vr = scope.verticalPixelRatio;
      for (const box of this.boxes) {
        const rect = boxRect(
          box,
          (t: UTCTimestamp) => timeScale.timeToCoordinate(t),
          (p: number) => series.priceToCoordinate(p),
          scope.mediaSize.width,
        );
        if (!rect) continue;
        const x = Math.round(rect.x * hr);
        const y = Math.round(rect.y * vr);
        const w = Math.round(rect.w * hr);
        const h = Math.round(rect.h * vr);
        ctx.fillStyle = FILL[box.direction][box.active ? "active" : "earlier"];
        ctx.fillRect(x, y, w, h);
        if (box.active) {
          ctx.strokeStyle = box.direction === "bullish" ? COLORS.bull : COLORS.bear;
          ctx.lineWidth = Math.max(1, Math.round(hr));
          ctx.strokeRect(x, y, w, h);
          if (box.label) {
            ctx.fillStyle = this.textColor;
            ctx.font = `${Math.round(11 * vr)}px system-ui, sans-serif`;
            ctx.fillText(box.label, x + Math.round(4 * hr), Math.max(y - Math.round(4 * vr), Math.round(12 * vr)));
          }
        }
      }
    });
  }
}
