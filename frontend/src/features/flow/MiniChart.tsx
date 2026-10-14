import { usePalette, dirColor, dirMid, dirSoft, fmtPrice, minuteLabel } from "./theme";
import type { FlowStock } from "./types";

interface Props {
  stock: FlowStock;
  width: number;
  height: number;
  /** Draw S/R/zone labels on the right edge. */
  labels?: boolean;
  /** Draw a time axis under the plot. */
  axis?: boolean;
  candles?: boolean;
  fontSize?: number;
}

/** Intraday price chart with the order-block zone, VWAP and support/resistance levels. */
export function MiniChart({ stock, width, height, labels = true, axis = false, candles = true, fontSize = 9 }: Props) {
  const C = usePalette();
  const axisH = axis ? fontSize + 8 : 0;
  const plotH = height - axisH;
  const padR = labels ? fontSize * 7.5 : 4;
  const plotW = width - padR;
  const n = stock.path.length - 1;
  const lo = Math.min(stock.s2, ...stock.candles.map((c) => c.l));
  const hi = Math.max(stock.r2, ...stock.candles.map((c) => c.h));
  const pad = (hi - lo) * 0.06;
  const y = (p: number) => 3 + ((hi + pad - p) / (hi - lo + 2 * pad)) * (plotH - 6);
  const x = (t: number) => (t / n) * plotW;
  const color = dirColor(C, stock.direction);
  const px = (pct: number) => stock.prevClose * (1 + pct / 100);

  const line = stock.path.map((p, t) => `${t ? "L" : "M"}${x(t).toFixed(1)},${y(px(p)).toFixed(1)}`).join("");
  const area = `${line}L${plotW},${plotH}L0,${plotH}Z`;
  const vwap = stock.vwap.filter((_, t) => t % 3 === 0).map((v, i) => `${i ? "L" : "M"}${x(i * 3).toFixed(1)},${y(v).toFixed(1)}`).join("");
  const zoneStart = Math.round(n * 0.35);
  const cw = Math.max(1, (plotW / stock.candles.length) * 0.6);

  const levels = [
    { key: "R2", v: stock.r2, c: C.muted },
    { key: "R1", v: stock.r1, c: C.muted },
    { key: "S1", v: stock.s1, c: C.amber },
    { key: "S2", v: stock.s2, c: C.amber },
  ];

  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} aria-hidden="true" style={{ display: "block", overflow: "visible" }}>
      <path d={area} fill={dirSoft(C, stock.direction)} opacity={0.9} />
      {levels.map((l) => (
        <line key={l.key} x1={0} x2={plotW} y1={y(l.v)} y2={y(l.v)} stroke={l.c} strokeWidth={0.6} strokeDasharray="3 3" opacity={0.7} />
      ))}
      <rect
        x={x(zoneStart)}
        width={plotW - x(zoneStart)}
        y={y(stock.zone[1])}
        height={Math.max(2, y(stock.zone[0]) - y(stock.zone[1]))}
        fill={dirMid(C, stock.direction)}
        opacity={0.55}
        stroke={color}
        strokeWidth={0.6}
      />
      <path d={vwap} fill="none" stroke={C.ink} strokeWidth={0.7} strokeDasharray="1.5 2" opacity={0.55} />
      {candles ? (
        stock.candles.map((c) => {
          const cx = x(c.t + 2.5);
          const up = c.c >= c.o;
          const col = up ? C.bull : C.bear;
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
      <circle cx={x(n)} cy={y(stock.price)} r={fontSize * 0.45} fill={C.card} stroke={color} strokeWidth={1.4} />
      {labels && (
        <g fontSize={fontSize} fontFamily="inherit">
          {spreadLabels(
            [...levels.slice(0, 2), { key: "Z", v: stock.zone[1], c: C.ink }, ...levels.slice(2)].map((l) => ({ ...l, y: y(l.v) })),
            fontSize + 1.5,
            plotH,
          ).map((l) => (
            <text key={l.key} x={plotW + 4} y={l.y + fontSize * 0.35} fill={l.c === C.muted ? C.ink : l.c}>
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
  const src = [...stock.profile].reverse();
  const step = bins ? Math.ceil(src.length / bins) : 1;
  const rows: { up: number; down: number; price: number }[] = [];
  for (let i = 0; i < src.length; i += step) {
    const chunk = src.slice(i, i + step);
    rows.push({ up: chunk.reduce((a, b) => a + b.up, 0), down: chunk.reduce((a, b) => a + b.down, 0), price: chunk[0].price });
  }
  const max = Math.max(...rows.map((r) => r.up + r.down), 1);
  const rh = height / rows.length;
  const lo = stock.profile[0].price;
  const hi = stock.profile[stock.profile.length - 1].price;
  const priceY = ((hi - stock.price) / (hi - lo || 1)) * height;
  const [bullC, bearC] = stock.direction === "bullish" ? [C.bullLine, C.bearMid] : [C.bullMid, C.bearLine];
  const lead = stock.direction === "bullish" ? "up" : "down";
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

/** Day low..high strip with the zone and the current price marked. */
export function RangeBar({ stock, width }: { stock: FlowStock; width: number }) {
  const C = usePalette();
  const lo = Math.min(...stock.candles.map((c) => c.l));
  const hi = Math.max(...stock.candles.map((c) => c.h));
  const x = (p: number) => Math.min(width, Math.max(0, ((p - lo) / (hi - lo || 1)) * width));
  const color = dirColor(C, stock.direction);
  return (
    <svg width={width} height={10} aria-hidden="true" style={{ display: "block" }}>
      <rect x={0} y={4} width={width} height={2} fill={dirMid(C, stock.direction)} />
      <rect x={x(stock.zone[0])} y={1.5} width={Math.max(2, x(stock.zone[1]) - x(stock.zone[0]))} height={7} fill={color} opacity={0.35} />
      <rect x={x(stock.price) - 1} y={0} width={2.2} height={10} fill={color} />
    </svg>
  );
}
