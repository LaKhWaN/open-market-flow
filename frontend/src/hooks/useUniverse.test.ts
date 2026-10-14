import { renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { universeFixture } from "../test/fixtures";
import { mockFetch } from "../test/mockFetch";
import { resetUniverseCache, useUniverse } from "./useUniverse";

describe("useUniverse", () => {
  beforeEach(() => resetUniverseCache());

  it("fetches the universe once and shares it", async () => {
    const fetchMock = mockFetch({ "/api/universe": universeFixture });
    const a = renderHook(() => useUniverse());
    const b = renderHook(() => useUniverse());
    await waitFor(() => expect(a.result.current).toHaveLength(7));
    await waitFor(() => expect(b.result.current).toHaveLength(7));
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("returns an empty list and retries later when the request fails", async () => {
    const fetchMock = mockFetch({});
    const first = renderHook(() => useUniverse());
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    expect(first.result.current).toEqual([]);
    renderHook(() => useUniverse());
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
  });
});
