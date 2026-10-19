import { useEffect, useRef, useState } from "react";
import type { MarketSnapshot, Source } from "../../api/types";
import { useStockDetail } from "../../hooks/useStockDetail";
import { neighbors } from "./detailModel";
import { StockDetailBody } from "./StockDetailBody";
import { StockSearch } from "./StockSearch";
import { unitWord } from "../../lib/format";

interface Props {
  symbol: string;
  snapshot: MarketSnapshot | null;
  source: Source;
  freshness: string;
  onClose: () => void;
  onNavigate: (symbol: string) => void;
}

export function StockDetailDrawer({ symbol, snapshot, source, freshness, onClose, onNavigate }: Props) {
  const { data, error } = useStockDetail(symbol, source, snapshot?.as_of ?? null);
  const [interval, setChartInterval] = useState<"1m" | "5m">("5m");
  const headingRef = useRef<HTMLHeadingElement>(null);
  const onCloseRef = useRef(onClose);
  const { prev, next } = neighbors(snapshot, symbol);

  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  // Focus the heading on open; give focus back to whatever had it (e.g. the board row) on close.
  useEffect(() => {
    const previous = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    headingRef.current?.focus();
    return () => previous?.focus();
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onCloseRef.current();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  return (
    <div className="fixed inset-0 z-40 flex justify-end">
      <div aria-hidden="true" className="absolute inset-0 bg-black/50" onClick={onClose} />
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="detail-h"
        className="relative flex h-full w-full flex-col overflow-y-auto bg-slate-900 shadow-xl md:w-[min(760px,92vw)] md:border-l md:border-slate-800"
      >
        <div className="sticky top-0 z-10 space-y-2 border-b border-slate-800 bg-slate-900 px-4 py-3">
          <div className="flex flex-wrap items-center gap-2">
            <h2 id="detail-h" ref={headingRef} tabIndex={-1} className="text-lg font-semibold focus:outline-none">
              {symbol}
            </h2>
            {data && (
              <span className="text-sm text-slate-400">
                {data.name} · {data.sector}
              </span>
            )}
            <div className="ml-auto flex items-center gap-1 text-sm">
              <button
                type="button"
                disabled={!prev}
                aria-label={prev ? `Previous ${unitWord()}: ${prev}` : `No previous ${unitWord()}`}
                onClick={() => prev && onNavigate(prev)}
                className="rounded px-2 py-1 hover:bg-slate-800 disabled:opacity-40"
              >
                ‹ Prev
              </button>
              <button
                type="button"
                disabled={!next}
                aria-label={next ? `Next ${unitWord()}: ${next}` : `No next ${unitWord()}`}
                onClick={() => next && onNavigate(next)}
                className="rounded px-2 py-1 hover:bg-slate-800 disabled:opacity-40"
              >
                Next ›
              </button>
              <button type="button" aria-label="Close detail" onClick={onClose} className="rounded px-2 py-1 hover:bg-slate-800">
                ✕
              </button>
            </div>
          </div>
          <StockSearch onSelect={onNavigate} />
        </div>
        <div className="p-4">
          {error && (
            <p role="alert" className="rounded border border-amber-500/40 bg-amber-500/10 p-3 text-sm text-amber-200">
              {error}
            </p>
          )}
          {!data && !error && <p className="text-sm text-slate-400">Loading {symbol}…</p>}
          {data && <StockDetailBody detail={data} interval={interval} onInterval={setChartInterval} freshness={freshness} />}
        </div>
      </div>
    </div>
  );
}
