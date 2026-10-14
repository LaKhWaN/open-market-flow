import { useEffect, useState } from "react";
import { api, ApiError } from "../api/client";
import type { Source, StockDetail } from "../api/types";

export interface DetailState {
  data: StockDetail | null;
  error: string | null;
  loading: boolean;
}

interface Completed {
  key: string;
  asOf: string | null;
  data: StockDetail | null;
  error: string | null;
}

/**
 * Fetches /api/stocks/{symbol} for the current minute. `asOf` is the snapshot minute: every change
 * (forwards in live, backwards on a replay seek) triggers a refetch. While a refetch for the same
 * stock is in flight the previous detail stays visible; `loading` is derived, never set synchronously.
 */
export function useStockDetail(symbol: string | null, source: Source, asOf: string | null): DetailState {
  const [done, setDone] = useState<Completed | null>(null);

  useEffect(() => {
    if (!symbol) return;
    const controller = new AbortController();
    const key = `${source}:${symbol}`;
    api.stock(symbol, source, controller.signal).then(
      (data) => setDone({ key, asOf, data, error: null }),
      (err: unknown) => {
        if (controller.signal.aborted) return;
        const error =
          err instanceof ApiError && err.status === 404
            ? `No detail available for ${symbol} at this minute.`
            : `Could not load ${symbol}: ${err instanceof Error ? err.message : String(err)}`;
        setDone({ key, asOf, data: null, error });
      },
    );
    return () => controller.abort();
  }, [symbol, source, asOf]);

  if (!symbol) return { data: null, error: null, loading: false };
  const key = `${source}:${symbol}`;
  if (!done || done.key !== key) return { data: null, error: null, loading: true };
  return { data: done.data, error: done.error, loading: done.asOf !== asOf };
}
