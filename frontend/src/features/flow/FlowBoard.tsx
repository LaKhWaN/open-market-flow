import { memo, useMemo } from "react";
import { cardSlots, collectorRowY, DESIGN, type CardSlot } from "./layout";
import "./flow.css";
import { flowSeconds, phase, useReducedMotion } from "./motion";
import { barScale } from "./scale";
import { SESSION_MINUTES } from "./session";
import { StockCard } from "./StockCard";
import { sectorLabel, usePalette, DISPLAY, dirColor, dirLine, fmtPct, minuteLabel } from "./theme";
import type { FlowMarket, FlowStock, SectorFlow } from "./types";

interface Props {
  market: FlowMarket;
  hovered: string | null;
  onHover: (symbol: string | null) => void;
  onOpen: (s: FlowStock) => void;
}


export function FlowBoard({ market, hovered, onHover, onOpen }: Props) {
  const C = usePalette();
  const bullSlots = useMemo(() => cardSlots(DESIGN.bullTop), []);
  const bearSlots = useMemo(() => cardSlots(DESIGN.bearTop), []);
  const n = market.stocks.length;
  const rowIndex = useMemo(() => new Map(market.stocks.map((s, i) => [s.symbol, i])), [market]);

  const placed: { stock: FlowStock; slot: CardSlot }[] = [];
  for (const [side, slots] of [
    [market.bullish, bullSlots],
    [market.bearish, bearSlots],
  ] as const) {
    for (const slot of slots) {
      const stock = side[slot.rank - 1];
      if (stock) placed.push({ stock, slot });
    }
  }

  return (
    <div style={{ position: "relative", width: DESIGN.width, height: DESIGN.height, background: C.paper, color: C.ink }}>
      <svg width={DESIGN.width} height={DESIGN.height} style={{ position: "absolute", inset: 0 }} aria-hidden="true">
        <HeaderStrip market={market} />
        <FlowLines market={market} />
        <Collector market={market} hovered={hovered} />
        <Connectors placed={placed} rowIndex={rowIndex} n={n} hovered={hovered} />
      </svg>
      <SectorPanel sectors={market.sectors} />
      <Counts market={market} />
      {placed.map(({ stock, slot }) => (
        <StockCard
          key={`${stock.direction}-${slot.size}-${stock.symbol}`}
          stock={stock}
          slot={slot}
          active={hovered === stock.symbol}
          onOpen={onOpen}
          onHover={onHover}
        />
      ))}
      <ZoneLabel y={DESIGN.bullTop - 22} text={`TOP ${market.bullish.length} · BULLISH`} color={C.bull} />
      <ZoneLabel y={DESIGN.bearTop - 22} text={`TOP ${market.bearish.length} · BEARISH`} color={C.bear} />
    </div>
  );
}

function ZoneLabel({ y, text, color }: { y: number; text: string; color: string }) {
  return (
    <div style={{ position: "absolute", left: DESIGN.cardsX, top: y, fontSize: 10, letterSpacing: 2, color, fontWeight: 700 }}>{text}</div>
  );
}

/** Percent-change scale shared by the header strip (horizontal) and the flow chart (vertical). */
function pctDomain(market: FlowMarket) {
  let lo = 0;
  let hi = 0;
  for (const s of market.stocks) {
    for (const p of s.path) {
      if (p == null) continue;
      if (p < lo) lo = p;
      if (p > hi) hi = p;
    }
  }
  return [Math.min(-1, Math.floor(lo)), Math.max(1, Math.ceil(hi))] as const;
}

const HeaderStrip = memo(function HeaderStrip({ market }: { market: FlowMarket }) {
  const C = usePalette();
  const x0 = 160;
  const x1 = DESIGN.collectorX - 30;
  const axisY = 96;
  const lo = -6;
  const hi = 8;
  const x = (p: number) => x0 + ((Math.max(lo, Math.min(hi, p)) - lo) / (hi - lo)) * (x1 - x0);
  const binW = 0.1;
  const stackUp = new Map<number, number>();
  const stackDown = new Map<number, number>();
  const marks = market.stocks.flatMap((s) => {
    if (s.pct == null) return [];
    const bin = Math.round(s.pct / binW);
    const up = s.pct >= 0;
    const m = up ? stackUp : stackDown;
    const k = m.get(bin) ?? 0;
    m.set(bin, k + 1);
    const prev = s.path[Math.max(0, s.path.length - 31)] ?? s.pct;
    return [{ s, cx: x(s.pct), cy: up ? axisY - 5 - k * 5 : axisY + 5 + k * 5, from: x(prev) }];
  });
  const best = market.sectors.at(0);
  const worst = market.sectors.at(-1);
  const leaders = new Set([...market.bullish.slice(0, 3), ...market.bearish.slice(0, 3)].map((s) => s.symbol));
  return (
    <g>
      {worst && (
        <text x={DESIGN.sectorsX} y={34} fontSize={12} fontWeight={700} fill={C.ink} letterSpacing={1}>
          {sectorLabel(worst.name)}
          <tspan fill={worst.pct >= 0 ? C.bull : C.bear} fontWeight={500}>{`  ${fmtPct(worst.pct)}`}</tspan>
        </text>
      )}
      {best && (
        <text x={x(best.pct)} y={34} fontSize={12} fontWeight={700} fill={C.ink} letterSpacing={1} textAnchor="middle">
          {`↗ ${sectorLabel(best.name)}`}
          <tspan fill={best.pct >= 0 ? C.bull : C.bear} fontWeight={500}>{`  ${fmtPct(best.pct)}`}</tspan>
        </text>
      )}
      <line x1={x0} x2={x1} y1={axisY} y2={axisY} stroke={C.ink} strokeWidth={0.8} />
      {[-5, -2.5, 0, 2.5, 5, 7.5].map((p) => (
        <g key={p}>
          <line x1={x(p)} x2={x(p)} y1={axisY - 3} y2={axisY + 3} stroke={C.ink} strokeWidth={0.8} />
          <text x={x(p)} y={axisY + 52} fontSize={8} fill={C.muted} textAnchor="middle">{`${p > 0 ? "+" : ""}${p}%`}</text>
        </g>
      ))}
      {marks.map(({ s, cx, cy, from }) => {
        const col = dirLine(C, s.direction);
        return (
          <g key={s.symbol}>
            <line x1={from} x2={cx} y1={cy} y2={cy} stroke={col} strokeWidth={0.6} opacity={0.45} />
            <rect x={cx - 2} y={cy - 2} width={4} height={4} fill={col} opacity={0.85} />
            {leaders.has(s.symbol) && <circle cx={cx} cy={cy} r={4.5} fill="none" stroke={C.ink} strokeWidth={1} />}
          </g>
        );
      })}
    </g>
  );
});

const FlowLines = memo(function FlowLines({ market }: { market: FlowMarket }) {
  const C = usePalette();
  const [lo, hi] = pctDomain(market);
  const top = DESIGN.bullTop;
  const bottom = DESIGN.bearTop + DESIGN.blockH;
  const y = (p: number) => top + ((hi - p) / (hi - lo)) * (bottom - top);
  const x = (t: number) => DESIGN.chartX + (t / SESSION_MINUTES) * DESIGN.chartW;
  const n = market.stocks.length;
  const endX = DESIGN.chartX + DESIGN.chartW;
  const leaders = new Set([...market.bullish.slice(0, 3), ...market.bearish.slice(0, 3)].map((s) => s.symbol));
  const ticks = [];
  for (let p = lo; p <= hi; p++) ticks.push(p);
  return (
    <g>
      <rect x={DESIGN.chartX} y={top} width={DESIGN.chartW} height={y(0) - top} fill={C.bullSoft} opacity={0.35} />
      <rect x={DESIGN.chartX} y={y(0)} width={DESIGN.chartW} height={bottom - y(0)} fill={C.bearSoft} opacity={0.35} />
      {ticks.map((p) => (
        <g key={p}>
          <line x1={DESIGN.chartX} x2={endX} y1={y(p)} y2={y(p)} stroke={p === 0 ? C.ink : C.grid} strokeWidth={p === 0 ? 0.8 : 0.6} />
          <text x={DESIGN.chartX - 4} y={y(p) + 3} fontSize={8} fill={C.muted} textAnchor="end">{p > 0 ? `+${p}` : p}</text>
        </g>
      ))}
      {[45, 105, 165, 225, 285, 345].map((t) => (
        <text key={t} x={x(t)} y={bottom + 18} fontSize={9} fill={C.muted} textAnchor="middle">
          {minuteLabel(t)}
        </text>
      ))}
      {market.stocks.map((s, i) => {
        if (s.pct == null) return null;
        const lastT = s.path.length - 1;
        const d = trailD(s.path, x, y);
        const ry = collectorRowY(i, n);
        const ex = x(lastT);
        const ey = y(s.pct);
        const bend = Math.max(26, (DESIGN.collectorX - ex) * 0.45);
        const tail = `M${ex.toFixed(1)},${ey.toFixed(1)}C${(ex + bend).toFixed(1)},${ey.toFixed(1)} ${DESIGN.collectorX - 22},${ry.toFixed(1)} ${DESIGN.collectorX},${ry.toFixed(1)}`;
        const lead = leaders.has(s.symbol);
        const col = dirLine(C, s.direction);
        return (
          <g key={s.symbol}>
            <path d={d} fill="none" stroke={lead ? dirColor(C, s.direction) : col} strokeWidth={lead ? 1.2 : 0.7} opacity={lead ? 0.95 : 0.32} />
            <path d={tail} fill="none" stroke={col} strokeWidth={0.5} opacity={0.3} />
            <FlowDash d={tail} color={dirColor(C, s.direction)} width={lead ? 1.4 : 0.9} opacity={lead ? 0.9 : 0.55} seconds={flowSeconds(s.relVolume ?? 1)} index={i} />
            {lead && (
              <>
                <circle cx={ex} cy={ey} r={2.5} fill={dirColor(C, s.direction)} />
                <circle className="omf-flow-pulse" cx={ex} cy={ey} r={2.5} fill="none" stroke={dirColor(C, s.direction)} strokeWidth={1} />
              </>
            )}
          </g>
        );
      })}
    </g>
  );
});

function Collector({ market, hovered }: { market: FlowMarket; hovered: string | null }) {
  const C = usePalette();
  const n = market.stocks.length;
  const rh = DESIGN.rowH(n);
  const x0 = DESIGN.collectorX;
  const w = DESIGN.collectorW;
  const scale = barScale(market.stocks.map((s) => s.relVolume));
  const bullN = market.bullCount;
  const topBull = market.bullish.length;
  const topBear = market.bearish.length;
  const boundary = DESIGN.bullTop + bullN * rh;
  const bracket = (y0: number, y1: number, color: string, fill: string) => (
    <g>
      <rect x={x0 - 4} y={y0} width={w + 8} height={y1 - y0} fill={fill} opacity={0.6} />
      <path
        d={`M${x0 + 6},${y0}H${x0 - 4}V${y1}H${x0 + 6}M${x0 + w - 6},${y0}H${x0 + w + 4}V${y1}H${x0 + w - 6}`}
        fill="none"
        stroke={color}
        strokeWidth={1.4}
      />
    </g>
  );
  return (
    <g>
      <line x1={x0} x2={x0} y1={DESIGN.bullTop - 8} y2={DESIGN.bearTop + DESIGN.blockH + 8} stroke={C.ink} strokeWidth={0.6} opacity={0.5} />
      {topBull > 0 && bracket(DESIGN.bullTop, DESIGN.bullTop + topBull * rh, C.bull, C.bullSoft)}
      {topBear > 0 && bracket(DESIGN.bullTop + (n - topBear) * rh, DESIGN.bullTop + n * rh, C.bear, C.bearSoft)}
      {market.stocks.map((s, i) => {
        const y = collectorRowY(i, n);
        const len = scale(s.relVolume) * (w - 6);
        const hot = hovered === s.symbol;
        return (
          <rect
            key={s.symbol}
            x={x0 + 1}
            y={y - rh * 0.36}
            width={len}
            height={Math.max(rh * 0.72, 1.2)}
            fill={hot ? C.accent : dirLine(C, s.direction)}
            opacity={hot ? 1 : i < topBull || i >= n - topBear ? 0.85 : 0.4}
          />
        );
      })}
      <line x1={DESIGN.chartX} x2={x0 + w + 40} y1={boundary} y2={boundary} stroke={C.accent} strokeWidth={0.9} opacity={0.7} />
      <circle cx={x0 + w + 40} cy={boundary} r={3.5} fill={C.accent} />
      <text x={x0 - 6} y={boundary - 4} fontSize={9} fill={C.muted} textAnchor="end">{n}</text>
      <text x={x0 + w / 2} y={DESIGN.bearTop + DESIGN.blockH + 22} fontSize={8} fill={C.muted} textAnchor="middle" letterSpacing={1}>
        REL. VOLUME
      </text>
    </g>
  );
}

function Connectors({
  placed,
  rowIndex,
  n,
  hovered,
}: {
  placed: { stock: FlowStock; slot: CardSlot }[];
  rowIndex: Map<string, number>;
  n: number;
  hovered: string | null;
}) {
  const C = usePalette();
  const x0 = DESIGN.collectorX + DESIGN.collectorW + 4;
  const reduced = useReducedMotion();
  return (
    <g>
      {placed.map(({ stock, slot }) => {
        const tx = slot.x;
        const ty = slot.y + slot.h / 2;
        const hot = hovered === stock.symbol;
        const color = dirColor(C, stock.direction);
        if (slot.size === "xl") {
          // Top-three cards: short band from the profile card into the detail card.
          return (
            <rect
              key={`band-${stock.direction}-${stock.symbol}`}
              className={hot ? undefined : "omf-flow-band"}
              style={{ animationDelay: `${-stock.rank * 0.4}s` }}
              x={tx - 14}
              y={ty - 9}
              width={14}
              height={18}
              fill={color}
              opacity={hot ? 0.55 : 0.18}
            />
          );
        }
        const sy = collectorRowY(rowIndex.get(stock.symbol) ?? 0, n);
        const mid = (x0 + tx) / 2;
        const d = `M${x0},${sy}C${mid},${sy} ${mid},${ty} ${tx},${ty}`;
        const secs = flowSeconds(stock.relVolume ?? 1) * (hot ? 0.5 : 1);
        return (
          <g key={`link-${stock.direction}-${stock.symbol}`}>
            <path
              d={d}
              fill="none"
              stroke={hot ? color : dirLine(C, stock.direction)}
              strokeWidth={hot ? 1.8 : 0.8}
              opacity={hot ? 1 : 0.45}
            />
            <FlowDash d={d} color={color} width={hot ? 2 : 1.1} opacity={hot ? 1 : 0.7} seconds={secs} index={stock.rank} />
            {!reduced && (
              <circle r={hot ? 3 : 2} fill={color} opacity={0.9}>
                <animateMotion dur={`${secs * 3}s`} begin={`${phase(stock.rank + 7, secs * 3)}s`} repeatCount="indefinite" path={d} />
              </circle>
            )}
            <circle cx={tx} cy={ty} r={2.2} fill={color} />
          </g>
        );
      })}
    </g>
  );
}

function SectorPanel({ sectors }: { sectors: SectorFlow[] }) {
  const C = usePalette();
  return (
    <div style={{ position: "absolute", left: DESIGN.sectorsX, top: DESIGN.bullTop, width: DESIGN.sectorsW, height: DESIGN.bearTop + DESIGN.blockH - DESIGN.bullTop, display: "flex", flexDirection: "column", justifyContent: "space-between" }}>
      {sectors.map((s) => (
        <div key={s.name}>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, fontWeight: 600, letterSpacing: 0.6 }}>
            <span>{sectorLabel(s.name)}</span>
            <span style={{ color: s.pct >= 0 ? C.bull : C.bear, fontVariantNumeric: "tabular-nums" }}>{fmtPct(s.pct)}</span>
          </div>
          <div style={{ display: "flex", gap: 1, height: 7, marginTop: 3 }} aria-hidden="true">
            {s.members.map((p, i) => (
              <span key={i} style={{ flex: 1, background: p >= 0 ? C.bullLine : C.bearLine, opacity: 0.35 + Math.min(Math.abs(p) / 5, 1) * 0.65 }} />
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

function Counts({ market }: { market: FlowMarket }) {
  const C = usePalette();
  return (
    <div style={{ position: "absolute", left: DESIGN.collectorX + 10, top: 18, textAlign: "right", width: DESIGN.collectorW - 10 }}>
      <div style={{ fontSize: 9, letterSpacing: 1.5, color: C.muted }}>▲ BULLISH</div>
      <div style={{ fontFamily: DISPLAY, fontSize: 34, lineHeight: 1, color: C.bull }}>{market.bullCount}</div>
      <div style={{ fontSize: 9, letterSpacing: 1.5, color: C.muted, marginTop: 6 }}>▼ BEARISH</div>
      <div style={{ fontFamily: DISPLAY, fontSize: 34, lineHeight: 1, color: C.bear }}>{market.bearCount}</div>
      <div style={{ position: "absolute", right: DESIGN.collectorW + 4, top: 34, textAlign: "right", whiteSpace: "nowrap" }}>
        <div style={{ fontSize: 9, letterSpacing: 1.5, color: C.muted }}>◆ CHOPPY</div>
        <div style={{ fontFamily: DISPLAY, fontSize: 22, lineHeight: 1, color: C.muted }}>{market.choppyCount}</div>
      </div>
    </div>
  );
}

/** Dashes streaming along a link; one cycle every `seconds`, offset per index. */
function FlowDash({ d, color, width, opacity, seconds, index }: { d: string; color: string; width: number; opacity: number; seconds: number; index: number }) {
  return (
    <path
      className="omf-flow-dash"
      d={d}
      fill="none"
      stroke={color}
      strokeWidth={width}
      opacity={opacity}
      style={{ animationDuration: `${seconds}s`, animationDelay: `${phase(index, seconds)}s` }}
    />
  );
}

/** Every third minute of a % path as SVG segments; nulls (no trade yet) break the line. */
function trailD(path: (number | null)[], x: (t: number) => number, y: (p: number) => number): string {
  let d = "";
  let pen = false;
  const last = path.length - 1;
  for (let t = 0; t <= last; t++) {
    const p = path[t];
    if (p == null) {
      pen = false;
      continue;
    }
    if (pen && t % 3 !== 0 && t !== last) continue;
    d += `${pen ? "L" : "M"}${x(t).toFixed(1)},${y(p).toFixed(1)}`;
    pen = true;
  }
  return d;
}
