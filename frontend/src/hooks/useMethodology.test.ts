import { renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { methodologyFixture } from "../test/fixtures";
import { jsonResponse, mockFetch } from "../test/mockFetch";
import { configNumber, resetMethodologyCache, useMethodology } from "./useMethodology";

describe("useMethodology", () => {
  beforeEach(() => resetMethodologyCache());

  it("loads once and shares the result between components", async () => {
    const fetchMock = mockFetch({ "/api/methodology": methodologyFixture });
    const a = renderHook(() => useMethodology());
    const b = renderHook(() => useMethodology());
    await waitFor(() => expect(a.result.current.data).toEqual(methodologyFixture));
    await waitFor(() => expect(b.result.current.data).toEqual(methodologyFixture));
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("reports an error and lets the next mount retry", async () => {
    mockFetch({ "/api/methodology": () => jsonResponse({ detail: "config unreadable" }, 500) });
    const first = renderHook(() => useMethodology());
    await waitFor(() => expect(first.result.current.error).toBe("config unreadable"));
    mockFetch({ "/api/methodology": methodologyFixture });
    const second = renderHook(() => useMethodology());
    await waitFor(() => expect(second.result.current.data).toEqual(methodologyFixture));
  });

  it("reads numbers at dotted paths with a fallback", () => {
    expect(configNumber(methodologyFixture.config, "board.highlight_top_n", 99)).toBe(10);
    expect(configNumber(methodologyFixture.config, "strength.k", 0)).toBe(2);
    expect(configNumber(methodologyFixture.config, "board.missing", 7)).toBe(7);
    expect(configNumber(methodologyFixture.config, "board", 7)).toBe(7); // an object, not a number
    expect(configNumber(undefined, "board.size", 20)).toBe(20);
  });
});
