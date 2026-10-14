import type { Side } from "../../api/types";
import { COLORS } from "../../lib/colors";

// eslint-disable-next-line react-refresh/only-export-components
export function sparkPoints(values: number[], width: number, height: number): string {
  if (values.length < 2) return "";
  const min = Math.min(...values);
  const max = Math.max(...values);
  const span = max - min;
  return values
    .map((v, i) => {
      const x = (i / (values.length - 1)) * width;
      const y = span === 0 ? height / 2 : height - ((v - min) / span) * height;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
}

export function Sparkline({ values, direction }: { values: number[]; direction: Side }) {
  const width = 64;
  const height = 20;
  return (
    <svg aria-hidden="true" width={width} height={height} viewBox={`-1 -1 ${width + 2} ${height + 2}`} className="shrink-0">
      <polyline
        points={sparkPoints(values, width, height)}
        fill="none"
        stroke={direction === "bullish" ? COLORS.bull : COLORS.bear}
        strokeWidth={1.5}
        strokeLinejoin="round"
      />
    </svg>
  );
}
