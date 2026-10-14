import type { KeyboardEvent } from "react";
import type { BoardRow, Side } from "../../api/types";
import { cx } from "../../lib/cx";
import { fmtPct, fmtPrice, fmtRatio } from "../../lib/format";
import { DIRECTION_META, OI_LABEL_TEXT } from "../../lib/labels";
import { RankChange } from "./RankChange";
import { Sparkline } from "./Sparkline";

function changeText(change: number | null): string {
  if (change === null) return "new on board";
  if (change === 0) return "rank unchanged";
  const n = Math.abs(change);
  return `${change > 0 ? "up" : "down"} ${n} ${n === 1 ? "place" : "places"}`;
}

// eslint-disable-next-line react-refresh/only-export-components
export function rowLabel(row: BoardRow, direction: Side, topN: number): string {
  const setup = row.setup_label ? OI_LABEL_TEXT[row.setup_label] : "no OI label";
  return (
    `${row.rank}. ${row.symbol}, ${row.name}, ${row.sector}. ` +
    `${DIRECTION_META[direction].label}, ${changeText(row.rank_change)}${row.new_in_top ? `, new in top ${topN}` : ""}. ` +
    `Last ${fmtPrice(row.ltp)}, ${fmtPct(row.pct_change)}, strength ${fmtRatio(row.strength)} times ADR, ${setup}.`
  );
}

interface Props {
  row: BoardRow;
  direction: Side;
  topN: number;
  selected: boolean;
  tabIndex: number;
  onSelect: (symbol: string) => void;
  onKeyDown: (e: KeyboardEvent<HTMLButtonElement>) => void;
  buttonRef: (el: HTMLButtonElement | null) => void;
}

export function BoardRowItem({ row, direction, topN, selected, tabIndex, onSelect, onKeyDown, buttonRef }: Props) {
  return (
    <li>
      <button
        ref={buttonRef}
        type="button"
        data-symbol={row.symbol}
        tabIndex={tabIndex}
        aria-label={rowLabel(row, direction, topN)}
        aria-current={selected ? "true" : undefined}
        onClick={() => onSelect(row.symbol)}
        onKeyDown={onKeyDown}
        className={cx(
          "grid w-full items-center gap-2 rounded px-2 py-1.5 text-left text-sm hover:bg-slate-800/60",
          "grid-cols-[1.5rem_2.5rem_minmax(0,1fr)_auto_3.25rem]",
          "sm:grid-cols-[1.5rem_2.5rem_minmax(0,1fr)_7rem_auto_3.25rem_4rem]",
          "focus-visible:outline-2 focus-visible:outline-sky-400",
          row.new_in_top && "omf-flash",
          selected && "bg-slate-800",
        )}
      >
        <span className="tabular-nums text-slate-400">{row.rank}</span>
        <RankChange change={row.rank_change} />
        <span className="min-w-0">
          <span className="font-semibold">{row.symbol}</span>
          <span className="block truncate text-xs text-slate-400">
            {row.name} · {row.sector}
          </span>
        </span>
        <span className="hidden truncate text-xs text-slate-300 sm:block">
          {row.setup_label ? OI_LABEL_TEXT[row.setup_label] : "—"}
        </span>
        <span className="text-right tabular-nums">
          <span className="block">{fmtPrice(row.ltp)}</span>
          <span className={cx("block text-xs", row.pct_change >= 0 ? "text-bull" : "text-bear")}>{fmtPct(row.pct_change)}</span>
        </span>
        <span className="text-right tabular-nums" title="Strength: move from open ÷ average daily range">
          {fmtRatio(row.strength)}×
        </span>
        <span className="hidden sm:block">
          <Sparkline values={row.spark} direction={direction} />
        </span>
      </button>
    </li>
  );
}
