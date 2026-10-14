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

// Identical requests made in the same moment (e.g. the drawer and the dev-only drift check) share one call.
const inflight = new Map<string, Promise<StockDetail>>();

function fetchShared(requestKey: string, symbol: string, source: Source): Promise<StockDetail> {
  const existing = inflight.get(requestKey);
  if (existing) return existing;
  const request = api.stock(symbol, source).finally(() => inflight.delete(requestKey));
  inflight.set(requestKey, request);
  return request;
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
    let cancelled = false;
    const key = `${source}:${symbol}`;
    fetchShared(`${key}:${asOf ?? ""}`, symbol, source).then(
      (data) => {
        if (!cancelled) setDone({ key, asOf, data, error: null });
      },
      (err: unknown) => {
        if (cancelled) return;
        const error =
          err instanceof ApiError && err.status === 404
            ? `No detail available for ${symbol} at this minute.`
            : `Could not load ${symbol}: ${err instanceof Error ? err.message : String(err)}`;
        setDone({ key, asOf, data: null, error });
      },
    );
    return () => {
      cancelled = true;
    };
  }, [symbol, source, asOf]);

  if (!symbol) return { data: null, error: null, loading: false };
  const key = `${source}:${symbol}`;
  if (!done || done.key !== key) return { data: null, error: null, loading: true };
  return { data: done.data, error: done.error, loading: done.asOf !== asOf };
}
