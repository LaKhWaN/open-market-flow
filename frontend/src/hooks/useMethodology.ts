import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { MethodologyOut } from "../api/types";

let cache: Promise<MethodologyOut> | null = null;

export function resetMethodologyCache(): void {
  cache = null;
}

function loadMethodology(): Promise<MethodologyOut> {
  if (!cache) {
    cache = api.methodology().catch((err: unknown) => {
      cache = null; // let the next caller retry
      throw err;
    });
  }
  return cache;
}

export interface MethodologyState {
  data: MethodologyOut | null;
  error: string | null;
}

export function useMethodology(): MethodologyState {
  const [state, setState] = useState<MethodologyState>({ data: null, error: null });
  useEffect(() => {
    let alive = true;
    loadMethodology().then(
      (data) => {
        if (alive) setState({ data, error: null });
      },
      (err: unknown) => {
        if (alive) setState({ data: null, error: err instanceof Error ? err.message : String(err) });
      },
    );
    return () => {
      alive = false;
    };
  }, []);
  return state;
}

/** Reads a number at a dotted path in the scoring config, e.g. "board.highlight_top_n". */
export function configNumber(config: Record<string, unknown> | undefined, path: string, fallback: number): number {
  let current: unknown = config;
  for (const key of path.split(".")) {
    if (typeof current !== "object" || current === null) return fallback;
    current = (current as Record<string, unknown>)[key];
  }
  return typeof current === "number" ? current : fallback;
}
