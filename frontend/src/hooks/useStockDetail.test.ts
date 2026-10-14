import { renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { detailAlphaFixture } from "../test/fixtures";
import { jsonResponse, mockFetch } from "../test/mockFetch";
import { useStockDetail } from "./useStockDetail";

const T1 = "2026-10-13T10:05:00+05:30";
const T2 = "2026-10-13T10:06:00+05:30";

describe("useStockDetail", () => {
  it("does nothing without a symbol", () => {
    const fetchMock = mockFetch({});
    const { result } = renderHook(() => useStockDetail(null, "live", T1));
    expect(result.current).toEqual({ data: null, error: null, loading: false });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("loads the detail for a symbol", async () => {
    mockFetch({ "/api/stocks/ALPHA?source=live": detailAlphaFixture });
    const { result } = renderHook(() => useStockDetail("ALPHA", "live", T1));
    expect(result.current.loading).toBe(true);
    await waitFor(() => expect(result.current.data?.symbol).toBe("ALPHA"));
    expect(result.current.loading).toBe(false);
  });

  it("refetches when the minute changes and keeps old data meanwhile", async () => {
    let release: (r: Response) => void = () => {};
    let calls = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(() => {
        calls += 1;
        if (calls === 1) return Promise.resolve(jsonResponse(detailAlphaFixture));
        return new Promise<Response>((resolve) => {
          release = resolve;
        });
      }),
    );
    const { result, rerender } = renderHook(({ asOf }) => useStockDetail("ALPHA", "live", asOf), {
      initialProps: { asOf: T1 },
    });
    await waitFor(() => expect(result.current.loading).toBe(false));

    rerender({ asOf: T2 });
    expect(calls).toBe(2);
    expect(result.current.loading).toBe(true);
    expect(result.current.data?.symbol).toBe("ALPHA"); // no flash of empty content

    release(jsonResponse({ ...detailAlphaFixture, as_of: T2 }));
    await waitFor(() => expect(result.current.data?.as_of).toBe(T2));
    expect(result.current.loading).toBe(false);
  });

  it("refetches on an earlier minute too (replay seek backwards)", async () => {
    const fetchMock = mockFetch({ "/api/stocks/ALPHA?source=replay": detailAlphaFixture });
    const { result, rerender } = renderHook(({ asOf }) => useStockDetail("ALPHA", "replay", asOf), {
      initialProps: { asOf: T2 },
    });
    await waitFor(() => expect(result.current.loading).toBe(false));
    rerender({ asOf: T1 });
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("reports a readable error for an unknown symbol", async () => {
    mockFetch({});
    const { result } = renderHook(() => useStockDetail("NOPE", "live", T1));
    await waitFor(() => expect(result.current.error).toBe("No detail available for NOPE at this minute."));
    expect(result.current.data).toBeNull();
    expect(result.current.loading).toBe(false);
  });

  it("drops the previous stock's data when the symbol changes", async () => {
    mockFetch({ "/api/stocks/ALPHA?source=live": detailAlphaFixture });
    const { result, rerender } = renderHook(({ symbol }) => useStockDetail(symbol, "live", T1), {
      initialProps: { symbol: "ALPHA" },
    });
    await waitFor(() => expect(result.current.data).not.toBeNull());
    rerender({ symbol: "BRAVO" });
    expect(result.current.data).toBeNull();
    expect(result.current.loading).toBe(true);
  });
});
