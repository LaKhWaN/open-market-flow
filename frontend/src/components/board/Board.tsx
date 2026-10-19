import { useRef, useState, type KeyboardEvent } from "react";
import type { BoardRow, Side } from "../../api/types";
import { cx } from "../../lib/cx";
import { DIRECTION_META } from "../../lib/labels";
import { BoardRowItem } from "./BoardRowItem";
import { unitWord } from "../../lib/format";

interface Props {
  title: string;
  direction: Side;
  rows: BoardRow[];
  selected: string | null;
  topN: number;
  onSelect: (symbol: string) => void;
}

export function Board({ title, direction, rows, selected, topN, onSelect }: Props) {
  const buttons = useRef(new Map<string, HTMLButtonElement>());
  const [focusSymbol, setFocusSymbol] = useState<string | null>(null);
  const meta = DIRECTION_META[direction];

  // Roving tabindex: exactly one row is tabbable — the last focused, else the open stock, else rank 1.
  const pick = (sym: string | null) => (sym ? rows.findIndex((r) => r.symbol === sym) : -1);
  const focusIndex = pick(focusSymbol);
  const activeIndex = focusIndex >= 0 ? focusIndex : Math.max(0, pick(selected));

  const moveTo = (index: number) => {
    const target = rows[Math.min(Math.max(index, 0), rows.length - 1)];
    if (!target) return;
    setFocusSymbol(target.symbol);
    buttons.current.get(target.symbol)?.focus();
  };

  const onKeyDown = (index: number) => (e: KeyboardEvent<HTMLButtonElement>) => {
    switch (e.key) {
      case "ArrowDown":
        e.preventDefault();
        moveTo(index + 1);
        break;
      case "ArrowUp":
        e.preventDefault();
        moveTo(index - 1);
        break;
      case "Home":
        e.preventDefault();
        moveTo(0);
        break;
      case "End":
        e.preventDefault();
        moveTo(rows.length - 1);
        break;
      default:
        break;
    }
  };

  const headingId = `${direction}-board-h`;
  return (
    <section aria-labelledby={headingId} className="rounded-lg border border-slate-800 p-2">
      <h2 id={headingId} className={cx("flex items-baseline gap-2 px-2 py-1 text-sm font-semibold", meta.textClass)}>
        <span aria-hidden="true">{meta.glyph}</span>
        {title}
        <span className="text-xs font-normal text-slate-400">top {rows.length}</span>
      </h2>
      <div
        aria-hidden="true"
        className="hidden grid-cols-[1.5rem_2.5rem_minmax(0,1fr)_7rem_auto_3.25rem_4rem] gap-2 px-2 pb-1 text-[11px] text-slate-500 sm:grid"
      >
        <span>#</span>
        <span>Δ</span>
        <span>{unitWord() === "stock" ? "Stock" : "Pair"}</span>
        <span>OI setup</span>
        <span className="text-right">LTP / %</span>
        <span className="text-right">Str.</span>
        <span>Trend</span>
      </div>
      {rows.length === 0 ? (
        <p className="px-2 py-6 text-center text-sm text-slate-400">No {direction} {unitWord()}s meet the rules this minute.</p>
      ) : (
        <ol aria-label={`${title} board`}>
          {rows.map((row, i) => (
            <BoardRowItem
              key={row.symbol}
              row={row}
              direction={direction}
              topN={topN}
              selected={row.symbol === selected}
              tabIndex={i === activeIndex ? 0 : -1}
              onSelect={onSelect}
              onKeyDown={onKeyDown(i)}
              buttonRef={(el) => {
                if (el) buttons.current.set(row.symbol, el);
                else buttons.current.delete(row.symbol);
              }}
            />
          ))}
        </ol>
      )}
    </section>
  );
}
