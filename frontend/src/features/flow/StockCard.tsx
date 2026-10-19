import type { CSSProperties, ReactNode } from "react";
import type { CardSlot } from "./layout";
import { MiniChart, RangeBar, VolumeProfile } from "./MiniChart";
import { sectorLabel, usePalette, DISPLAY, dirColor, dirMid, dirSoft, fmtPct, fmtPrice, fmtSigned, initials, rankLabel } from "./theme";
import type { FlowStock } from "./types";
import { profileHasNoVolume } from "./volume";
import { currencySymbol } from "../../lib/format";

interface Props {
  stock: FlowStock;
  slot: CardSlot;
  active: boolean;
  onOpen: (s: FlowStock) => void;
  onHover: (symbol: string | null) => void;
}

export function StockCard({ stock, slot, active, onOpen, onHover }: Props) {
  const C = usePalette();
  const color = dirColor(C, stock.direction);
  const style: CSSProperties = {
    position: "absolute",
    left: slot.x,
    top: slot.y,
    width: slot.w,
    height: slot.h,
    background: slot.size === "xl" ? `linear-gradient(180deg, ${dirSoft(C, stock.direction)} 0%, ${C.card} 70%)` : C.card,
    border: `1px solid ${active ? color : dirMid(C, stock.direction)}`,
    boxShadow: active ? `0 0 0 2px ${color}33, 0 6px 18px -8px ${color}88` : "0 1px 0 rgba(0,0,0,0.03)",
    borderRadius: slot.size === "xl" ? 10 : 6,
    overflow: "hidden",
    cursor: "pointer",
    textAlign: "left",
    padding: 0,
    color: C.ink,

  };
  return (
    <button
      type="button"
      className={stock.newInTop ? "omf-flow-card omf-flow-new" : "omf-flow-card"}
      data-symbol={stock.symbol}
      style={style}
      aria-label={`${stock.symbol} ${fmtPct(stock.pct)}, ${stock.direction} rank ${stock.rank}`}
      onClick={() => onOpen(stock)}
      onMouseEnter={() => onHover(stock.symbol)}
      onMouseLeave={() => onHover(null)}
      onFocus={() => onHover(stock.symbol)}
      onBlur={() => onHover(null)}
    >
      {slot.size === "xl" ? <DetailCard stock={stock} slot={slot} /> : <CompactCard stock={stock} slot={slot} />}
    </button>
  );
}

function Symbol({ children, size }: { children: ReactNode; size: number }) {
  return (
    <div style={{ fontFamily: DISPLAY, fontWeight: 700, fontSize: size, lineHeight: 1, letterSpacing: 0.3, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
      {children}
    </div>
  );
}

/** Rank badge with the move since the previous minute (▲ up the board, ▼ down). */
export function RankTag({ rank, color, change }: { rank: number; color: string; change?: number | null }) {
  const C = usePalette();
  const moved = change != null && change !== 0;
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 3 }}>
      {moved && (
        <span
          aria-label={`${change > 0 ? "up" : "down"} ${Math.abs(change)} since the previous minute`}
          style={{ fontSize: 8, color: change > 0 ? C.bull : C.bear, fontWeight: 700 }}
        >
          {`${change > 0 ? "▲" : "▼"}${Math.abs(change)}`}
        </span>
      )}
      <span style={{ fontSize: 9, border: `1px solid ${color}55`, color, padding: "0 3px", borderRadius: 2, lineHeight: "13px" }}>{rankLabel(rank)}</span>
    </span>
  );
}

function Logo({ symbol, color, size }: { symbol: string; color: string; size: number }) {
  const C = usePalette();
  return (
    <span
      style={{
        width: size,
        height: size,
        flex: "none",
        borderRadius: size * 0.22,
        border: `1px solid ${color}55`,
        background: C.card,
        color,
        display: "inline-flex",
        alignItems: "center",
        justifyContent: "center",
        fontFamily: DISPLAY,
        fontWeight: 800,
        fontSize: size * 0.45,
      }}
    >
      {initials(symbol)}
    </span>
  );
}

export function Dots({ score, color }: { score: number | null; color: string }) {
  if (score == null) return null;
  const filled = Math.max(1, Math.min(5, Math.round((score - 50) / 10)));
  return (
    <span aria-label={`score ${score}`} style={{ letterSpacing: 1, color, fontSize: 9 }}>
      {"●".repeat(filled)}
      <span style={{ opacity: 0.25 }}>{"●".repeat(5 - filled)}</span>
    </span>
  );
}

function PriceTag({ price }: { price: number }) {
  const C = usePalette();
  return (
    <span style={{ background: C.ink, color: C.onInk, fontSize: 9, padding: "1px 4px", borderRadius: 2, fontVariantNumeric: "tabular-nums" }}>
      {fmtPrice(price)}
    </span>
  );
}

function CompactCard({ stock, slot }: { stock: FlowStock; slot: CardSlot }) {
  const C = usePalette();
  const color = dirColor(C, stock.direction);
  const inner = slot.w - 14;
  const medium = slot.size === "m";
  const head = medium ? 40 : 30;
  const profileH = slot.h - head - 26;
  return (
    <div style={{ padding: "6px 7px", height: "100%", display: "flex", flexDirection: "column", gap: 3 }}>
      <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 4 }}>
        <div style={{ display: "flex", gap: 6, alignItems: "center", minWidth: 0 }}>
          <div style={{ minWidth: 0 }}>
            <Symbol size={medium ? 16 : 13}>{stock.symbol}</Symbol>
            <div style={{ color, fontSize: 10, fontWeight: 600 }}>{fmtPct(stock.pct)}</div>
          </div>
        </div>
        <RankTag rank={stock.rank} color={color} change={stock.rankChange} />
      </div>
      {medium && (
        <div style={{ display: "flex", gap: 6, alignItems: "center", fontSize: 8, letterSpacing: 0.6 }}>
          {stock.buildup && (
            <span style={{ background: dirSoft(C, stock.direction), color, padding: "1px 4px", borderRadius: 2, fontWeight: 600 }}>{stock.buildup}</span>
          )}
        </div>
      )}
      {slot.size !== "xs" && profileH > 12 && (
        <div style={{ position: "relative", flex: 1, minHeight: 0 }}>
          {!profileHasNoVolume(stock) && <VolumeProfile stock={stock} width={inner} height={profileH} bins={slot.size === "s" ? 8 : undefined} />}
          {medium && (
            <span style={{ position: "absolute", right: 0, bottom: 2 }}>
              <PriceTag price={stock.price} />
            </span>
          )}
        </div>
      )}
      <div style={{ marginTop: "auto" }}>
        <RangeBar stock={stock} width={inner} />
      </div>
    </div>
  );
}

function Level({ label, value, color, size }: { label: string; value: string; color?: string; size: number }) {
  const C = usePalette();
  return (
    <div style={{ minWidth: 0 }}>
      <div style={{ fontSize: 8, letterSpacing: 0.8, color: color ?? C.muted, fontWeight: 600 }}>{label}</div>
      <div style={{ fontSize: size, fontVariantNumeric: "tabular-nums", whiteSpace: "nowrap" }}>{value}</div>
    </div>
  );
}

function DetailCard({ stock, slot }: { stock: FlowStock; slot: CardSlot }) {
  const C = usePalette();
  const color = dirColor(C, stock.direction);
  const top = stock.rank === 1;
  const hasProfile = !profileHasNoVolume(stock);
  const profileW = hasProfile ? 150 : 0;
  const leftW = 186;
  const chartW = slot.w - profileW - leftW - 40;
  const chartH = slot.h - 66;
  const pctSize = top ? 40 : 30;
  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", padding: "8px 10px 6px" }}>
      <div style={{ display: "flex", gap: 10, flex: 1, minHeight: 0 }}>
        {hasProfile && (
          <div style={{ width: profileW, display: "flex", flexDirection: "column", gap: 4, borderRight: `1px solid ${C.grid}`, paddingRight: 10 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: 8, letterSpacing: 1, color: C.muted }}>
              <span>VOLUME AT PRICE</span>
              <RankTag rank={stock.rank} color={color} change={stock.rankChange} />
            </div>
            <div style={{ position: "relative", flex: 1, minHeight: 0 }}>
              <VolumeProfile stock={stock} width={profileW - 10} height={chartH - 6} />
              <span style={{ position: "absolute", right: 0, bottom: 2 }}>
                <PriceTag price={stock.price} />
              </span>
            </div>
          </div>
        )}
        <div style={{ width: leftW, display: "flex", flexDirection: "column", gap: 4 }}>
          <div style={{ display: "flex", gap: 7, alignItems: "center" }}>
            <Logo symbol={stock.symbol} color={color} size={28} />
            <div style={{ minWidth: 0 }}>
              <Symbol size={20}>{stock.symbol}</Symbol>
              <div style={{ fontSize: 8, color: C.muted, letterSpacing: 0.5 }}>{`${stock.name} · ${sectorLabel(stock.sector)}`}</div>
            </div>
            {!hasProfile && (
              <span style={{ marginLeft: "auto" }}>
                <RankTag rank={stock.rank} color={color} change={stock.rankChange} />
              </span>
            )}
          </div>
          <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
            <span style={{ background: color, color: C.onInk, fontFamily: DISPLAY, fontWeight: 700, fontSize: 13, letterSpacing: 1.2, padding: "3px 10px", borderRadius: 3 }}>
              {stock.direction.toUpperCase()}
            </span>
            <span
              style={{ width: 24, height: 24, borderRadius: 12, border: `1.5px solid ${color}`, display: "inline-flex", alignItems: "center", justifyContent: "center", fontSize: 10, fontWeight: 700, color }}
              title="Score"
            >
              {stock.score == null ? "—" : Math.round(stock.score)}
            </span>
            <Dots score={stock.score} color={color} />
          </div>
          <div style={{ fontFamily: DISPLAY, fontWeight: 700, color, fontSize: pctSize, lineHeight: 1, letterSpacing: -0.5 }}>{fmtPct(stock.pct)}</div>
          <div style={{ fontSize: 10, fontVariantNumeric: "tabular-nums", display: "flex", gap: 6, alignItems: "baseline" }}>
            <span style={{ fontWeight: 600 }}>{`${currencySymbol()}${fmtPrice(stock.price)}`}</span>
            <span style={{ color: C.muted }}>{fmtSigned(stock.change)}</span>
            {stock.percentile != null && (
              <span style={{ border: `1px solid ${C.grid}`, padding: "0 3px", fontSize: 8 }}>{`P${stock.percentile.toFixed(1)}`}</span>
            )}
          </div>
        </div>
        <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 2 }}>
          <div style={{ fontSize: 8, display: "flex", gap: 6, alignItems: "center" }}>
            {stock.buildup && (
              <span style={{ background: dirSoft(C, stock.direction), color, padding: "1px 4px", borderRadius: 2, fontWeight: 600, letterSpacing: 0.6 }}>{stock.buildup}</span>
            )}
            {stock.oiPct != null && <span style={{ color: C.muted }}>{`OI ${fmtPct(stock.oiPct)} · FUT ${fmtPct(stock.futPct)}`}</span>}
          </div>
          <MiniChart stock={stock} width={chartW} height={chartH} fontSize={8} />
        </div>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1.6fr 1fr 1fr", gap: 6, marginTop: 4 }}>
        <Level label="SUPPORT 1" value={fmtPrice(stock.s1)} color={C.amber} size={11} />
        <Level label="ZONE" value={stock.zone ? `${fmtPrice(stock.zone[0])}–${fmtPrice(stock.zone[1])}` : "—"} size={11} />
        <Level label="RESISTANCE 1" value={fmtPrice(stock.r1)} size={11} />
        <Level label="RESISTANCE 2" value={fmtPrice(stock.r2)} size={11} />
      </div>
      <PositionBar stock={stock} />
    </div>
  );
}

/** Where the price sits between S2 and R2, with the zone marked. */
function PositionBar({ stock }: { stock: FlowStock }) {
  const C = usePalette();
  const lo = stock.s2 ?? stock.s1 ?? stock.dayLow;
  const hi = stock.r2 ?? stock.r1 ?? stock.dayHigh;
  if (lo == null || hi == null) return null;
  const span = hi - lo || 1;
  const at = (p: number) => `${Math.min(100, Math.max(0, ((p - lo) / span) * 100))}%`;
  const color = dirColor(C, stock.direction);
  return (
    <div style={{ position: "relative", height: 6, marginTop: 4 }} aria-hidden="true">
      <div style={{ position: "absolute", inset: "2px 0", background: `linear-gradient(90deg, ${C.amber} 0%, ${C.grid} 35%, ${dirMid(C, stock.direction)} 100%)`, borderRadius: 2 }} />
      {stock.zone && (
        <div style={{ position: "absolute", left: at(stock.zone[0]), right: `calc(100% - ${at(stock.zone[1])})`, top: 0, bottom: 0, background: color, opacity: 0.35 }} />
      )}
      <div style={{ position: "absolute", left: at(stock.price), top: -1, width: 2, height: 8, background: C.ink }} />
    </div>
  );
}
