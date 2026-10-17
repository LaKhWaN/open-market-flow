import { extraLevels } from "./fromApi";
import { SESSION_MINUTES } from "./session";
import { usePalette, dirColor, dirMid, dirSoft, fmtPrice, minuteLabel } from "./theme";
import type { FlowStock } from "./types";

interface Props {
  stock: FlowStock;
  width: number;
  height: number;
  /** Draw level/zone labels on the right edge. */
  labels?: boolean;
  /** Draw a time axis under the plot. */
  axis?: boolean;
  candles?: boolean;
  fontSize?: number;
}

/** Path as SVG "M/L" segments; a null point breaks the line. */
function pathD(values: (number | null)[], x: (t: number) => number, y: (v: number) => number): string {
  let d = "";
  let pen = false;
  values.forEach((v, t) => {
    if (v == null) {
      pen = false;
      return;
    }
    d += `${pen ? "L" : "M"}${x(t).toFixed(1)},${y(v).toFixed(1)}`;
    pen = true;
  });
  return d;
}

/**
 * Intraday price chart: candles (or the % path as a line when no candles are loaded), the active
 * order-block zone, VWAP and reference levels. The x axis is the whole session, so a live chart fills
 * in from the left as the day goes on.
 */
export function MiniChart({ stock, width, height, labels = true, axis = false, candles = true, fontSize = 9 }: Props) {
  const C = usePalette();
  const axisH = axis ? fontSize + 8 : 0;
  const plotH = height - axisH;
  const padR = labels ? fontSize * 7.5 : 4;
  const plotW = width - padR;
  const prev = stock.prevClose;
  const prices = stock.path.map((p) => (p == null || !prev ? null : prev * (1 + p / 100)));
  const extras = extraLevels(stock);
  const levelValues = [stock.s2, stock.s1, stock.r1, stock.r2, stock.zone?.[0], stock.zone?.[1], ...extras.map((l) => l.price)].filter(
    (v): v is number => v != null,
  );
  const known = [...prices.filter((v): v is number => v != null), ...stock.candles.flatMap((c) => [c.l, c.h]), ...levelValues, stock.price];
  const lo = Math.min(...known);
  const hi = Math.max(...known);
  const pad = (hi - lo || hi * 0.01 || 1) * 0.06;
  const y = (p: number) => 3 + ((hi + pad - p) / (hi - lo + 2 * pad || 1)) * (plotH - 6);
  const x = (t: number) => (t / SESSION_MINUTES) * plotW;
  const color = dirColor(C, stock.direction);
  const lastT = Math.max(stock.path.length - 1, 0);

  const line = pathD(prices, x, y);
  const firstT = prices.findIndex((v) => v != null);
  const area = line && firstT >= 0 ? `${line}L${x(lastT)},${plotH}L${x(firstT)},${plotH}Z` : "";
  const vwap = stock.vwap.map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)},${y(p.v).toFixed(1)}`).join("");
  const zoneStart = Math.round(lastT * 0.35);
  const cw = Math.max(1, (plotW / (SESSION_MINUTES / 5)) * 0.6);
  const drawCandles = candles && stock.candles.length > 0;

  const levels = [
    { key: "R2", v: stock.r2, c: C.ink },
    { key: "R1", v: stock.r1, c: C.ink },
    { key: "S1", v: stock.s1, c: C.amber },
    { key: "S2", v: stock.s2, c: C.amber },
  ].filter((l): l is { key: string; v: number; c: string } => l.v != null);
  const tags = [
    ...(stock.zone ? [...levels, { key: "Z", v: stock.zone[1], c: C.ink }] : levels),
    ...extras.map((l, i) => ({ key: `L${i + 1}`, v: l.price, c: C.muted })),
  ];
  const zoneColor = (side: "bullish" | "bearish") => (side === "bullish" ? C.bull : C.bear);
  const zoneFill = (side: "bullish" | "bearish") => dirMid(C, side);

  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden="true" style={{ display: "block", overflow: "visible" }}>
      {area && <path d={area} fill={dirSoft(C, stock.direction)} opacity={0.9} />}
      {levels.map((l) => (
        <line key={l.key} x1={0} x2={plotW} y1={y(l.v)} y2={y(l.v)} stroke={l.c === C.amber ? C.amber : C.muted} strokeWidth={0.6} strokeDasharray="3 3" opacity={0.7} />
      ))}
      {stock.liquidity.map((l, i) => {
        const end = l.to ?? lastT;
        return (
          <line
            key={`liq-${i}`}
            x1={x(l.from)}
            x2={x(Math.max(end, l.from + 1))}
            y1={y(l.price)}
            y2={y(l.price)}
            stroke={l.side === "above" ? C.bear : C.bull}
            strokeWidth={0.7}
            strokeDasharray="1 2"
            opacity={l.to == null ? 0.7 : 0.3}
          />
        );
      })}
      {stock.zones.map((z, i) => (
        <rect
          key={`zone-${i}`}
          x={x(z.from)}
          width={Math.max(3, x(z.to ?? lastT) - x(z.from))}
          y={y(z.high)}
          height={Math.max(2, y(z.low) - y(z.high))}
          fill={zoneFill(z.side)}
          opacity={z.active ? 0.6 : z.state === "invalid" ? 0.18 : 0.35}
          stroke={zoneColor(z.side)}
          strokeWidth={z.active ? 0.9 : 0.5}
          strokeDasharray={z.state === "invalid" ? "2 2" : undefined}
        />
      ))}
      {stock.zone && stock.zones.length === 0 && (
        <rect
          x={x(zoneStart)}
          width={Math.max(4, x(lastT) - x(zoneStart))}
          y={y(stock.zone[1])}
          height={Math.max(2, y(stock.zone[0]) - y(stock.zone[1]))}
          fill={dirMid(C, stock.direction)}
          opacity={0.55}
          stroke={color}
          strokeWidth={0.6}
        />
      )}
      {vwap && <path d={vwap} fill="none" stroke={C.ink} strokeWidth={0.7} strokeDasharray="1.5 2" opacity={0.55} />}
      {drawCandles ? (
        stock.candles.map((c) => {
          const cx = x(c.t + 2.5);
          const col = c.c >= c.o ? C.bull : C.bear;
          return (
            <g key={c.t}>
              <line x1={cx} x2={cx} y1={y(c.h)} y2={y(c.l)} stroke={col} strokeWidth={0.6} />
              <rect x={cx - cw / 2} width={cw} y={y(Math.max(c.o, c.c))} height={Math.max(0.8, Math.abs(y(c.o) - y(c.c)))} fill={col} />
            </g>
          );
        })
      ) : (
        <path d={line} fill="none" stroke={color} strokeWidth={1.1} />
      )}
      {prices.some((v) => v != null) && <circle cx={x(lastT)} cy={y(stock.price)} r={fontSize * 0.45} fill={C.card} stroke={color} strokeWidth={1.4} />}
      {labels && (
        <g fontSize={fontSize} fontFamily="inherit">
          {spreadLabels(
            tags.map((l) => ({ ...l, y: y(l.v) })),
            fontSize + 1.5,
            plotH,
          ).map((l) => (
            <text key={l.key} x={plotW + 4} y={l.y + fontSize * 0.35} fill={l.c}>
              {`${l.key} ${fmtPrice(l.v)}`}
            </text>
          ))}
        </g>
      )}
      {axis && (
        <g fontSize={fontSize - 1} fill={C.muted}>
          {[45, 105, 165, 225, 285, 345].map((t) => (
            <text key={t} x={x(t)} y={height - 2} textAnchor="middle">
              {minuteLabel(t)}
            </text>
          ))}
        </g>
      )}
    </svg>
  );
}

/** Nudges right-edge labels apart so none overlap, keeping their top-to-bottom order. */
function spreadLabels<T extends { y: number }>(labels: T[], gap: number, height: number): T[] {
  const out = [...labels].sort((a, b) => a.y - b.y).map((l) => ({ ...l }));
  for (let i = 1; i < out.length; i++) out[i].y = Math.max(out[i].y, out[i - 1].y + gap);
  const overflow = out.length ? out[out.length - 1].y - (height - 2) : 0;
  if (overflow > 0) for (const l of out) l.y -= overflow;
  for (let i = out.length - 2; i >= 0; i--) out[i].y = Math.min(out[i].y, out[i + 1].y - gap);
  return out;
}

/** Horizontal volume-at-price bars, price on the vertical axis (high at the top). */
export function VolumeProfile({ stock, width, height, bins }: { stock: FlowStock; width: number; height: number; bins?: number }) {
  const C = usePalette();
  if (stock.profile.length === 0) return <svg width={width} height={height} aria-hidden="true" />;
  const src = [...stock.profile].reverse();
  const step = bins ? Math.ceil(src.length / bins) : 1;
  const rows: { up: number; down: number }[] = [];
  for (let i = 0; i < src.length; i += step) {
    const chunk = src.slice(i, i + step);
    rows.push({ up: chunk.reduce((a, b) => a + b.up, 0), down: chunk.reduce((a, b) => a + b.down, 0) });
  }
  const max = Math.max(...rows.map((r) => r.up + r.down), 1);
  const rh = height / rows.length;
  const lo = stock.profile[0].price;
  const hi = stock.profile[stock.profile.length - 1].price;
  const priceY = Math.min(height, Math.max(0, ((hi - stock.price) / (hi - lo || 1)) * height));
  const bullish = stock.direction !== "bearish";
  const [bullC, bearC] = bullish ? [C.bullLine, C.bearMid] : [C.bullMid, C.bearLine];
  const lead = bullish ? "up" : "down";
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden="true" style={{ display: "block" }}>
      {rows.map((r, i) => {
        const total = ((r.up + r.down) / max) * width;
        const a = (r[lead] / (r.up + r.down || 1)) * total;
        return (
          <g key={i}>
            <rect x={0} y={i * rh + rh * 0.18} width={a} height={rh * 0.64} fill={lead === "up" ? bullC : bearC} />
            <rect x={a} y={i * rh + rh * 0.18} width={total - a} height={rh * 0.64} fill={lead === "up" ? bearC : bullC} opacity={0.7} />
          </g>
        );
      })}
      <line x1={0} x2={width} y1={priceY} y2={priceY} stroke={C.ink} strokeWidth={0.7} strokeDasharray="2 2" />
    </svg>
  );
}

/** Day low..high strip with the zone (when known) and the current price marked. */
export function RangeBar({ stock, width }: { stock: FlowStock; width: number }) {
  const C = usePalette();
  const lo = stock.dayLow ?? stock.price;
  const hi = stock.dayHigh ?? stock.price;
  const x = (p: number) => Math.min(width, Math.max(0, ((p - lo) / (hi - lo || 1)) * width));
  const color = dirColor(C, stock.direction);
  return (
    <svg width={width} height={10} aria-hidden="true" style={{ display: "block" }}>
      <rect x={0} y={4} width={width} height={2} fill={dirMid(C, stock.direction)} />
      {stock.zone && (
        <rect x={x(stock.zone[0])} y={1.5} width={Math.max(2, x(stock.zone[1]) - x(stock.zone[0]))} height={7} fill={color} opacity={0.35} />
      )}
      <rect x={x(stock.price) - 1} y={0} width={2.2} height={10} fill={color} />
    </svg>
  );
}
