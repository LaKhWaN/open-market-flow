import { useEffect, useState } from "react";
import { api, ApiError } from "../api/client";
import type { MarketSnapshot, Source, StatusOut } from "../api/types";

export interface EventSourceLike {
  readyState: number;
  onopen: ((ev: Event) => void) | null;
  onerror: ((ev: Event) => void) | null;
  addEventListener(type: string, listener: (ev: MessageEvent<string>) => void): void;
  close(): void;
}
export type EventSourceFactory = (url: string) => EventSourceLike;

export type Connection = "connecting" | "open" | "polling";

export interface StreamState {
  snapshot: MarketSnapshot | null;
  status: StatusOut | null;
  connection: Connection;
  error: string | null;
}

export interface StreamOptions {
  createEventSource?: EventSourceFactory;
  pollMs?: number;
  maxFailures?: number;
  sseRetryMs?: number;
}

const ES_CLOSED = 2;
const browserEventSource: EventSourceFactory = (url) => new EventSource(url) as unknown as EventSourceLike;

const INITIAL: StreamState = { snapshot: null, status: null, connection: "connecting", error: null };

/**
 * One SSE connection per source. The latest event always wins (replay seeks may move backwards).
 * Failure handling:
 *   - fatal error (readyState CLOSED): reconnect after min(1000 * 2^n, 10000) ms;
 *   - `maxFailures` consecutive errors without an `open`: close, poll every `pollMs`,
 *     and retry SSE after `sseRetryMs`; a successful `open` stops polling.
 * The parent must remount (key={source}) when the source changes.
 */
export function useSnapshotStream(source: Source, options: StreamOptions = {}): StreamState {
  const { createEventSource = browserEventSource, pollMs = 5000, maxFailures = 3, sseRetryMs = 30000 } = options;
  const [state, setState] = useState<StreamState>(INITIAL);

  useEffect(() => {
    let disposed = false;
    let es: EventSourceLike | null = null;
    let failures = 0;
    let pollTimer: ReturnType<typeof setInterval> | null = null;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;

    const refresh = async (): Promise<void> => {
      const [snap, status] = await Promise.allSettled([api.snapshot(source), api.status(source)]);
      if (disposed) return;
      setState((prev) => ({
        ...prev,
        snapshot: snap.status === "fulfilled" ? snap.value : prev.snapshot,
        status: status.status === "fulfilled" ? status.value : prev.status,
        error:
          snap.status === "rejected" && !(snap.reason instanceof ApiError && snap.reason.status === 404)
            ? String(snap.reason instanceof Error ? snap.reason.message : snap.reason)
            : null,
      }));
    };

    const stopPolling = (): void => {
      if (pollTimer !== null) {
        clearInterval(pollTimer);
        pollTimer = null;
      }
    };

    const startPolling = (): void => {
      setState((prev) => ({ ...prev, connection: "polling" }));
      if (pollTimer !== null) return;
      pollTimer = setInterval(() => void refresh(), pollMs);
    };

    const schedule = (fn: () => void, ms: number): void => {
      if (retryTimer !== null) clearTimeout(retryTimer);
      retryTimer = setTimeout(fn, ms);
    };

    const connect = (): void => {
      if (disposed) return;
      const current = createEventSource(`/api/stream?source=${source}`);
      es = current;
      current.onopen = () => {
        failures = 0;
        stopPolling();
        setState((prev) => ({ ...prev, connection: "open" }));
      };
      current.addEventListener("snapshot", (ev) => {
        const snapshot = JSON.parse(ev.data) as MarketSnapshot;
        setState((prev) => ({ ...prev, snapshot, error: null }));
      });
      current.addEventListener("status", (ev) => {
        const status = JSON.parse(ev.data) as StatusOut;
        setState((prev) => ({ ...prev, status }));
      });
      current.onerror = () => {
        if (es !== current) return;
        failures += 1;
        if (failures >= maxFailures) {
          current.close();
          es = null;
          startPolling();
          schedule(() => {
            failures = 0;
            connect();
          }, sseRetryMs);
        } else if (current.readyState === ES_CLOSED) {
          es = null;
          schedule(connect, Math.min(1000 * 2 ** failures, 10000));
        }
        // otherwise the browser is already reconnecting by itself
      };
    };

    void refresh();
    connect();

    return () => {
      disposed = true;
      es?.close();
      stopPolling();
      if (retryTimer !== null) clearTimeout(retryTimer);
    };
  }, [source, createEventSource, pollMs, maxFailures, sseRetryMs]);

  return state;
}
