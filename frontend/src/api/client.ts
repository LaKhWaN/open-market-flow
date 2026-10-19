import type {
  AuthStatusOut,
  FlowSnapshot,
  MarketSnapshot,
  MarketOut,
  MethodologyOut,
  ReplayControlBody,
  ReplaySessionOut,
  ReplayState,
  Source,
  StatusOut,
  StockDetail,
  UniverseOut,
} from "./types";

export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function handle<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = (await res.json()) as { detail?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      // body was not JSON; keep the status text
    }
    throw new ApiError(res.status, detail || `HTTP ${res.status}`);
  }
  return (await res.json()) as T;
}

export async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(path, { signal, headers: { Accept: "application/json" } });
  return handle<T>(res);
}

export async function postJson<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(path, {
    method: "POST",
    headers: { Accept: "application/json", "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return handle<T>(res);
}

export const api = {
  status: (source: Source) => getJson<StatusOut>(`/api/status?source=${source}`),
  snapshot: (source: Source) => getJson<MarketSnapshot>(`/api/snapshot?source=${source}`),
  stock: (symbol: string, source: Source, signal?: AbortSignal) =>
    getJson<StockDetail>(`/api/stocks/${encodeURIComponent(symbol)}?source=${source}`, signal),
  flow: (source: Source, asOf: string, signal?: AbortSignal) =>
    getJson<FlowSnapshot>(`/api/flow?source=${source}&as_of=${encodeURIComponent(asOf)}`, signal),
  /** Stock detail at one evaluated minute, 5-minute candles only. */
  stockAt: (symbol: string, source: Source, asOf: string, signal?: AbortSignal) =>
    getJson<StockDetail>(
      `/api/stocks/${encodeURIComponent(symbol)}?source=${source}&as_of=${encodeURIComponent(asOf)}&interval=5m`,
      signal,
    ),
  universe: () => getJson<UniverseOut[]>("/api/universe"),
  market: () => getJson<MarketOut>("/api/market"),
  methodology: () => getJson<MethodologyOut>("/api/methodology"),
  replaySessions: () => getJson<ReplaySessionOut[]>("/api/replay/sessions"),
  replayStart: (date: string, speed: number) => postJson<ReplayState>("/api/replay/start", { date, speed }),
  replayControl: (body: ReplayControlBody) => postJson<ReplayState>("/api/replay/control", body),
  brokerStatus: () => getJson<AuthStatusOut>("/api/broker/status"),
  brokerToken: (token: string) => postJson<AuthStatusOut>("/api/broker/token", { token }),
};
export async function putJson<T>(path: string, body: unknown, headers: Record<string, string> = {}): Promise<T> {
  const res = await fetch(path, {
    method: "PUT",
    headers: { Accept: "application/json", "Content-Type": "application/json", ...headers },
    body: JSON.stringify(body),
  });
  return handle<T>(res);
}
