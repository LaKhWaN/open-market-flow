import { useEffect, useMemo, useState } from "react";
import { api, ApiError } from "../../api/client";
import type { FlowSnapshot, MarketSnapshot, Source, StockDetail } from "../../api/types";
import { toFlowMarket } from "./fromApi";
import type { FlowMarket } from "./types";

/** Cards that draw a chart (the top three on each side) get their detail with the flow. */
export const DETAIL_CARDS_PER_SIDE = 3;

const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

interface Loaded {
  snap: MarketSnapshot;
  flow: FlowSnapshot;
  details: Record<string, StockDetail>;
}

export interface FlowMarketState {
  market: FlowMarket | null;
  error: string | null;
  sessionOpen: string | null;
}

/**
 * Loads /api/flow and the top cards' detail for the stream's current minute. The previous minute's
 * board stays on screen until the new one is complete, so the page never flashes empty.
 */
export function useFlowMarket(source: Source, snapshot: MarketSnapshot | null): FlowMarketState {
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!snapshot) return;
    const ctrl = new AbortController();
    const asOf = snapshot.as_of;
    const top = [...snapshot.bullish.slice(0, DETAIL_CARDS_PER_SIDE), ...snapshot.bearish.slice(0, DETAIL_CARDS_PER_SIDE)].map((r) => r.symbol);
    Promise.all([api.flow(source, asOf, ctrl.signal), Promise.allSettled(top.map((s) => api.stockAt(s, source, asOf, ctrl.signal)))]).then(
      ([flow, results]) => {
        if (ctrl.signal.aborted) return;
        const details: Record<string, StockDetail> = {};
        results.forEach((r, i) => {
          if (r.status === "fulfilled") details[top[i]] = r.value;
        });
        setLoaded({ snap: snapshot, flow, details });
        setError(null);
      },
      (e: unknown) => {
        if (!ctrl.signal.aborted) setError(message(e));
      },
    );
    return () => ctrl.abort();
  }, [snapshot, source]);

  const market = useMemo(() => (loaded ? toFlowMarket(loaded.snap, loaded.flow, loaded.details) : null), [loaded]);
  return { market, error, sessionOpen: loaded?.flow.session_open ?? null };
}

interface Done {
  key: string;
  data: StockDetail | null;
  error: string | null;
}

/** One stock's detail at one evaluated minute (for the popup of a card without a chart). */
export function useMinuteDetail(symbol: string | null, source: Source, asOf: string | null) {
  const [done, setDone] = useState<Done | null>(null);
  const key = `${source}:${symbol}:${asOf}`;

  useEffect(() => {
    if (!symbol || !asOf) return;
    const ctrl = new AbortController();
    api.stockAt(symbol, source, asOf, ctrl.signal).then(
      (data) => {
        if (!ctrl.signal.aborted) setDone({ key, data, error: null });
      },
      (e: unknown) => {
        if (ctrl.signal.aborted) return;
        const error = e instanceof ApiError && e.status === 404 ? `No detail for ${symbol} at this minute.` : message(e);
        setDone({ key, data: null, error });
      },
    );
    return () => ctrl.abort();
  }, [symbol, source, asOf, key]);

  if (!symbol || !asOf) return { data: null, error: null, loading: false };
  if (!done || done.key !== key) return { data: null, error: null, loading: true };
  return { data: done.data, error: done.error, loading: false };
}
