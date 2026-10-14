import { type ReactNode, useCallback, useEffect, useRef } from "react";
import { useSearchParams } from "react-router";
import type { MarketSnapshot, Source } from "../../api/types";
import { configNumber, useMethodology } from "../../hooks/useMethodology";
import { useStockDetail } from "../../hooks/useStockDetail";
import { findBoardRow, rowDetailMismatches } from "../../lib/consistency";
import { useStream } from "../../stream/StreamContext";
import { Board } from "../board/Board";
import { StockDetailDrawer } from "../detail/StockDetailDrawer";
import { freshnessText } from "../layout/FreshnessBadge";
import { BannedList } from "../market/BannedList";
import { BreadthBar } from "../market/BreadthBar";
import { MarketDotMap } from "../market/MarketDotMap";
import { SectorFlowPanel } from "../market/SectorFlowPanel";

const DEFAULT_HIGHLIGHT_TOP_N = 10;

/** Development-only: warns once per symbol and minute when board and detail disagree. Renders nothing. */
function DriftWarning({ symbol, snapshot, source }: { symbol: string; snapshot: MarketSnapshot; source: Source }) {
  const { data } = useStockDetail(symbol, source, snapshot.as_of);
  const warned = useRef(new Set<string>());
  useEffect(() => {
    if (!data || data.as_of !== snapshot.as_of) return;
    const hit = findBoardRow(snapshot, symbol);
    if (!hit) return;
    const key = `${symbol}@${snapshot.as_of}`;
    if (warned.current.has(key)) return;
    const mismatches = rowDetailMismatches(hit.row, hit.side, data);
    if (mismatches.length > 0) {
      warned.current.add(key);
      console.warn("[omf] board/detail mismatch", symbol, mismatches);
    }
  }, [data, snapshot, symbol]);
  return null;
}

export function Overview() {
  const { snapshot, status, source, error } = useStream();
  const { data: methodology } = useMethodology();
  const topN = configNumber(methodology?.config, "board.highlight_top_n", DEFAULT_HIGHLIGHT_TOP_N);
  const [params, setParams] = useSearchParams();
  const stock = params.get("stock");

  // First open pushes a history entry (Back closes the drawer); moving between stocks replaces it.
  const openStock = useCallback(
    (symbol: string) => {
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          next.set("stock", symbol);
          return next;
        },
        { replace: stock !== null },
      );
    },
    [setParams, stock],
  );

  const closeStock = useCallback(() => {
    setParams((prev) => {
      const next = new URLSearchParams(prev);
      next.delete("stock");
      return next;
    });
  }, [setParams]);

  const drawer = stock ? (
    <StockDetailDrawer
      symbol={stock}
      snapshot={snapshot}
      source={source}
      freshness={freshnessText(status)}
      onClose={closeStock}
      onNavigate={openStock}
    />
  ) : null;

  // One stable tree: the drawer is always the second child of the same wrapper, so a deep-linked
  // drawer is not remounted (and does not lose focus or its chart) when the first snapshot arrives.
  let content: ReactNode;
  if (!snapshot) {
    let waiting: string;
    if (source === "live") {
      waiting =
        "Waiting for the first board. On a trading day it appears shortly after 09:16 IST, once the first 1-minute candle has closed.";
    } else if (status?.replay) {
      waiting = "Rebuilding the board for the selected minute…";
    } else {
      waiting = "No replay running. Pick a recorded session above and press Start.";
    }
    content = (
      <>
        <p className="rounded-lg border border-slate-800 p-6 text-center text-sm text-slate-400">{waiting}</p>
        {error && (
          <p role="alert" className="mt-3 rounded border border-amber-500/40 bg-amber-500/10 p-3 text-sm text-amber-200">
            Could not load the board: {error}
          </p>
        )}
      </>
    );
  } else {
    content = (
      <div className="space-y-4">
        <section aria-label="Market strip" className="grid gap-4 lg:grid-cols-2">
          <div className="min-w-0 space-y-3">
            <BreadthBar breadth={snapshot.breadth} />
            <SectorFlowPanel sectors={snapshot.sectors} />
            <BannedList symbols={snapshot.banned} />
          </div>
          <div className="min-w-0">
            <MarketDotMap points={snapshot.map} sectors={snapshot.sectors} onSelect={openStock} />
          </div>
        </section>
        <div className="grid gap-4 md:grid-cols-2">
          <Board title="Bullish" direction="bullish" rows={snapshot.bullish} selected={stock} topN={topN} onSelect={openStock} />
          <Board title="Bearish" direction="bearish" rows={snapshot.bearish} selected={stock} topN={topN} onSelect={openStock} />
        </div>
      </div>
    );
  }

  return (
    <div>
      <div>{content}</div>
      {drawer}
      {import.meta.env.DEV && stock && snapshot && <DriftWarning symbol={stock} snapshot={snapshot} source={source} />}
    </div>
  );
}
