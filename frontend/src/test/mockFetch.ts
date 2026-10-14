import { vi } from "vitest";

/**
 * Keys are either "/api/path?query" (any method) or "POST /api/path" (method-specific).
 * Values are JSON bodies (200), or functions returning a fresh Response (for errors / POST bodies).
 * Unmatched requests get 404 {"detail":"Not Found"}.
 */
export type FetchRoutes = Record<string, unknown | ((init?: RequestInit) => Response)>;

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

export function mockFetch(routes: FetchRoutes) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
    const path = url.replace(/^https?:\/\/[^/]+/, "");
    const method = (init?.method ?? "GET").toUpperCase();
    const methodKey = `${method} ${path}`;
    const hit = methodKey in routes ? routes[methodKey] : routes[path];
    if (hit === undefined) return jsonResponse({ detail: "Not Found" }, 404);
    if (typeof hit === "function") return (hit as (init?: RequestInit) => Response)(init);
    return jsonResponse(hit);
  });
  vi.stubGlobal("fetch", fn);
  return fn;
}
