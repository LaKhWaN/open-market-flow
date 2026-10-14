import type { CSSProperties } from "react";
import { COLORS } from "../../lib/colors";

const ITEMS: Array<{ text: string; style: CSSProperties }> = [
  { text: "Active zone (shaded box, labelled)", style: { background: "rgba(34,197,94,0.2)", border: `1px solid ${COLORS.bull}`, height: 10 } },
  { text: "Earlier zones (faint boxes, drawn only while they were valid)", style: { background: "rgba(148,163,184,0.15)", height: 10 } },
  { text: "VWAP (thin light line)", style: { borderTop: `1px solid ${COLORS.vwap}` } },
  { text: "Invalidation level (solid, thick)", style: { borderTop: `2px solid ${COLORS.invalidation}` } },
  { text: "Next levels (dashed)", style: { borderTop: `1px dashed ${COLORS.next}` } },
  { text: "Liquidity (dotted)", style: { borderTop: `1px dotted ${COLORS.liquidity}` } },
  { text: "Previous day high/low (long dashes)", style: { borderTop: `2px dashed ${COLORS.prevDay}` } },
];

export function ChartLegend() {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-slate-400" aria-label="Chart legend">
      {ITEMS.map((item) => (
        <li key={item.text} className="flex items-center gap-1.5">
          <span aria-hidden="true" className="inline-block w-5" style={item.style} />
          {item.text}
        </li>
      ))}
    </ul>
  );
}
