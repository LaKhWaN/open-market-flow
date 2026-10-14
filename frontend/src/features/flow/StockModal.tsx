import { useEffect, useRef } from "react";
import { MiniChart } from "./MiniChart";
import { Dots } from "./StockCard";
import { sectorLabel, usePalette, DISPLAY, dirColor, fmtPct, fmtPrice, fmtSigned, initials } from "./theme";
import type { FlowStock } from "./types";

interface Props {
  stock: FlowStock;
  sideCount: number;
  onClose: () => void;
  /** Chart data for this stock is still being fetched. */
  loading?: boolean;
  /** Plain-language reasons from the engine ("why it's here"). */
  why?: string[];
  mock?: boolean;
}

export function StockModal({ stock, sideCount, onClose, loading = false, why = [], mock = false }: Props) {
  const C = usePalette();
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    ref.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const color = dirColor(C, stock.direction);
  const vwapNow = stock.vwapNow;
  const vsVwap = vwapNow == null ? "" : stock.price >= vwapNow ? "▲ above VWAP" : "▼ below VWAP";
  const rankText = stock.rank > 0 ? `#${stock.rank}/${sideCount}` : "not on a board";
  const rows: [string, string, string, string][] = [
    ["RANK", stock.percentile == null ? rankText : `p${stock.percentile.toFixed(1)} · ${rankText}`, "SCORE", stock.score == null ? "—" : String(Math.round(stock.score))],
    ["OI", stock.oiPct == null ? "—" : `${fmtPct(stock.oiPct)} · ${stock.buildup ?? "no clear signal"}`, "FUT", `${fmtPct(stock.futPct)}${vsVwap ? ` · ${vsVwap}` : ""}`],
    ["VWAP", fmtPrice(vwapNow), "ZONE", stock.zone ? `${fmtPrice(stock.zone[0])}–${fmtPrice(stock.zone[1])}` : "—"],
    ["S1/S2", `${fmtPrice(stock.s1)} · ${fmtPrice(stock.s2)}`, "R1/R2", `${fmtPrice(stock.r1)} · ${fmtPrice(stock.r2)}`],
    ["VOL PACE", stock.volPace == null ? "—" : `${stock.volPace.toFixed(2)}×`, "SIDE", stock.rank > 0 ? `${stock.direction.toUpperCase()} #${stock.rank}` : stock.direction.toUpperCase()],
  ];

  return (
    <div
      role="presentation"
      onClick={onClose}
      style={{ position: "fixed", inset: 0, background: `color-mix(in srgb, ${C.paper} 72%, transparent)`, backdropFilter: "blur(2px)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 50, padding: 16 }}
    >
      <div
        ref={ref}
        role="dialog"
        aria-modal="true"
        aria-label={`${stock.symbol} detail`}
        tabIndex={-1}
        onClick={(e) => e.stopPropagation()}
        style={{
          width: "min(760px, 100%)",
          maxHeight: "100%",
          overflow: "auto",
          background: C.card,
          color: C.ink,
          borderRadius: 10,
          borderTop: `3px solid ${color}`,
          boxShadow: `0 24px 60px -20px ${C.shadow}`,
          padding: 20,
          outline: "none",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <span
            style={{ width: 44, height: 44, borderRadius: 10, border: `1px solid ${color}55`, color, display: "inline-flex", alignItems: "center", justifyContent: "center", fontFamily: DISPLAY, fontWeight: 800, fontSize: 20 }}
          >
            {initials(stock.symbol)}
          </span>
          <div style={{ flex: 1 }}>
            <div style={{ fontFamily: DISPLAY, fontWeight: 700, fontSize: 26, lineHeight: 1 }}>{stock.symbol}</div>
            <div style={{ fontSize: 11, color: C.muted, letterSpacing: 1 }}>{`${stock.name.toUpperCase()} · ${sectorLabel(stock.sector)}`}</div>
          </div>
          <MiniChart stock={stock} width={180} height={40} labels={false} candles={false} />
          <button type="button" onClick={onClose} aria-label="Close" style={{ fontSize: 20, color: C.muted, padding: "0 6px", background: "none", border: 0, cursor: "pointer" }}>
            ×
          </button>
        </div>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginTop: 14 }}>
          <span style={{ fontSize: 20, fontWeight: 600, fontVariantNumeric: "tabular-nums" }}>{`₹${fmtPrice(stock.price)}`}</span>
          <span style={{ color, fontSize: 14, fontVariantNumeric: "tabular-nums" }}>{`${fmtPct(stock.pct)} · ${fmtSigned(stock.change)}`}</span>
        </div>
        <dl style={{ display: "grid", gridTemplateColumns: "70px 1fr 70px 1fr", columnGap: 12, rowGap: 6, fontSize: 12, marginTop: 10, fontVariantNumeric: "tabular-nums" }}>
          {rows.map(([a, av, b, bv]) => (
            <div key={a} style={{ display: "contents" }}>
              <dt style={{ color: C.muted }}>{a}</dt>
              <dd style={{ margin: 0, textAlign: "right" }}>{av}</dd>
              <dt style={{ color: C.muted, paddingLeft: 12, borderLeft: `1px solid ${C.grid}` }}>{b}</dt>
              <dd style={{ margin: 0, textAlign: "right" }}>
                {b === "SCORE" ? (
                  <>
                    {bv} <Dots score={stock.score} color={color} />
                  </>
                ) : (
                  bv
                )}
              </dd>
            </div>
          ))}
        </dl>
        <div style={{ marginTop: 16 }}>
          <MiniChart stock={stock} width={716} height={300} axis fontSize={10} />
        </div>
        {loading && <p style={{ fontSize: 11, color: C.muted, marginTop: 6 }}>Loading chart and levels…</p>}
        {why.length > 0 && (
          <ul style={{ fontSize: 11, marginTop: 10, paddingLeft: 16, lineHeight: 1.6 }}>
            {why.map((w) => (
              <li key={w}>{w}</li>
            ))}
          </ul>
        )}
        <p style={{ fontSize: 10, color: C.muted, marginTop: 10 }}>
          {mock ? "Mock data for layout only. " : ""}Levels are descriptive analytics, not advice.
        </p>
      </div>
    </div>
  );
}
