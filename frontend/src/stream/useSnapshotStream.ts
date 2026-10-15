import { useEffect, useState } from "react";
import { api, ApiError } from "../api/client";
import type { MarketSnapshot, QuotesOut, Source, StatusOut } from "../api/types";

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
  /** True when the live data path is dead or silent (no event within the watchdog window, or polling fails). */
  offline: boolean;
  /** Latest index levels and stock prices (live only, about once a second); null until the first event. */
  quotes: QuotesOut | null;
}

export interface StreamOptions {
  createEventSource?: EventSourceFactory;
  pollMs?: number;
  maxFailures?: number;
  sseRetryMs?: number;
  /** An open stream with no event (incl. the 15 s heartbeat) for this long is treated as dead. */
  watchdogMs?: number;
}

const ES_CLOSED = 2;
const browserEventSource: EventSourceFactory = (url) => new EventSource(url) as unknown as EventSourceLike;

const INITIAL: StreamState = { snapshot: null, status: null, connection: "connecting", error: null, offline: false, quotes: null };

/**
 * One SSE connection per source. The latest event always wins (replay seeks may move backwards).
 * Failure handling:
 *   - fatal error (readyState CLOSED): reconnect after min(1000 * 2^n, 10000) ms;
 *   - `maxFailures` consecutive errors without an `open`: close, poll every `pollMs`,
 *     and retry SSE after `sseRetryMs`; a successful `open` stops polling.
 * The parent must remount (key={source}) when the source changes.
 */
export function useSnapshotStream(source: Source, options: StreamOptions = {}): StreamState {
  const { createEventSource = browserEventSource, pollMs = 5000, maxFailures = 3, sseRetryMs = 30000, watchdogMs = 25000 } = options;
  const [state, setState] = useState<StreamState>(INITIAL);

  useEffect(() => {
    let disposed = false;
    let es: EventSourceLike | null = null;
    let failures = 0;
    let pollTimer: ReturnType<typeof setInterval> | null = null;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;
    let watchdog: ReturnType<typeof setInterval> | null = null;
    let lastEventAt = Date.now();
    let isOpen = false;

    const refresh = async (): Promise<void> => {
      const [snap, status] = await Promise.allSettled([api.snapshot(source), api.status(source)]);
      if (disposed) return;
      setState((prev) => ({
        ...prev,
        snapshot: snap.status === "fulfilled" ? snap.value : prev.snapshot,
        status: status.status === "fulfilled" ? status.value : prev.status,
        offline: snap.status === "rejected" && status.status === "rejected",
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
      const touch = (): void => {
        lastEventAt = Date.now();
      };
      current.onopen = () => {
        touch();
        isOpen = true;
        failures = 0;
        stopPolling();
        setState((prev) => ({ ...prev, connection: "open" }));
      };
      current.addEventListener("snapshot", (ev) => {
        const snapshot = JSON.parse(ev.data) as MarketSnapshot;
        touch();
        setState((prev) => ({ ...prev, snapshot, error: null, offline: false }));
      });
      current.addEventListener("status", (ev) => {
        const status = JSON.parse(ev.data) as StatusOut;
        touch();
        setState((prev) => ({ ...prev, status, offline: false }));
      });
      current.addEventListener("quotes", (ev) => {
        const quotes = JSON.parse(ev.data) as QuotesOut;
        touch();
        setState((prev) => ({ ...prev, quotes }));
      });
      current.addEventListener("heartbeat", touch);
      current.onerror = () => {
        if (es !== current) return;
        isOpen = false;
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

    // A half-open socket (laptop sleep, mobile network switch) never fires onerror: watch for silence.
    watchdog = setInterval(
      () => {
        if (disposed || !isOpen || es === null || Date.now() - lastEventAt <= watchdogMs) return;
        isOpen = false;
        es.close();
        es = null;
        setState((prev) => ({ ...prev, offline: true }));
        connect();
      },
      Math.max(1000, Math.min(5000, Math.floor(watchdogMs / 5))),
    );

    void refresh();
    connect();

    return () => {
      disposed = true;
      es?.close();
      stopPolling();
      if (retryTimer !== null) clearTimeout(retryTimer);
      if (watchdog !== null) clearInterval(watchdog);
    };
  }, [source, createEventSource, pollMs, maxFailures, sseRetryMs, watchdogMs]);

  return state;
}
