import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { FakeEventSource, fakeEventSourceFactory } from "../test/fakeEventSource";
import { snapshotFixture, statusLiveFixture, withAsOf } from "../test/fixtures";
import { mockFetch } from "../test/mockFetch";
import { useSnapshotStream } from "./useSnapshotStream";

const routes = {
  "/api/snapshot?source=live": snapshotFixture,
  "/api/status?source=live": statusLiveFixture,
};
const opts = { createEventSource: fakeEventSourceFactory, pollMs: 5000, maxFailures: 3, sseRetryMs: 30000 };

describe("useSnapshotStream", () => {
  beforeEach(() => FakeEventSource.reset());

  it("loads the current snapshot and status, then opens the stream for the source", async () => {
    mockFetch(routes);
    const { result } = renderHook(() => useSnapshotStream("live", opts));
    expect(FakeEventSource.latest().url).toBe("/api/stream?source=live");
    await waitFor(() => expect(result.current.snapshot?.as_of).toBe(snapshotFixture.as_of));
    expect(result.current.status?.freshness).toBe("LIVE");
    act(() => FakeEventSource.latest().open());
    expect(result.current.connection).toBe("open");
  });

  it("applies snapshot and status events as they arrive", async () => {
    mockFetch(routes);
    const { result } = renderHook(() => useSnapshotStream("live", opts));
    await waitFor(() => expect(result.current.snapshot).not.toBeNull());
    const es = FakeEventSource.latest();
    act(() => es.emit("snapshot", withAsOf(snapshotFixture, "2026-10-13T10:06:00+05:30")));
    expect(result.current.snapshot?.as_of).toBe("2026-10-13T10:06:00+05:30");
    act(() => es.emit("status", { ...statusLiveFixture, freshness: "STALE" }));
    expect(result.current.status?.freshness).toBe("STALE");
  });

  it("keeps the latest quotes (index levels and prices) from the stream", async () => {
    mockFetch(routes);
    const { result } = renderHook(() => useSnapshotStream("live", opts));
    await waitFor(() => expect(result.current.snapshot).not.toBeNull());
    expect(result.current.quotes).toBeNull();
    const quotes = {
      as_of: "2026-10-13T10:06:12+05:30",
      indices: [{ key: "NSE_INDEX|Nifty 50", label: "NIFTY 50", ltp: 22777.85, prev_close: 22622.7, change: 155.15, pct: 0.69 }],
      prices: { ALPHA: 840.1 },
    };
    act(() => FakeEventSource.latest().emit("quotes", quotes));
    expect(result.current.quotes).toEqual(quotes);
  });

  it("accepts an earlier minute (replay seek backwards)", async () => {
    mockFetch(routes);
    const { result } = renderHook(() => useSnapshotStream("live", opts));
    await waitFor(() => expect(result.current.snapshot).not.toBeNull());
    act(() => FakeEventSource.latest().emit("snapshot", withAsOf(snapshotFixture, "2026-10-13T09:30:00+05:30")));
    expect(result.current.snapshot?.as_of).toBe("2026-10-13T09:30:00+05:30");
  });

  it("treats a 404 snapshot as 'not yet available', not an error", async () => {
    const fetchMock = mockFetch({ "/api/status?source=live": statusLiveFixture });
    const { result } = renderHook(() => useSnapshotStream("live", opts));
    await waitFor(() => expect(result.current.status).not.toBeNull());
    expect(fetchMock).toHaveBeenCalledWith("/api/snapshot?source=live", expect.anything());
    expect(result.current.snapshot).toBeNull();
    expect(result.current.error).toBeNull();
  });

  it("reconnects with backoff after a fatal stream error", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval"] });
    mockFetch(routes);
    renderHook(() => useSnapshotStream("live", opts));
    act(() => FakeEventSource.latest().fail(true));
    expect(FakeEventSource.instances).toHaveLength(1);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2000); // 1000 * 2^1
    });
    expect(FakeEventSource.instances).toHaveLength(2);
  });

  it("falls back to polling after repeated failures and returns to SSE", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval"] });
    const fetchMock = mockFetch(routes);
    const { result } = renderHook(() => useSnapshotStream("live", opts));
    const es = FakeEventSource.latest();

    act(() => {
      es.fail(false);
      es.fail(false);
    });
    expect(result.current.connection).toBe("connecting");
    act(() => es.fail(false));
    expect(result.current.connection).toBe("polling");
    expect(es.readyState).toBe(2);

    const before = fetchMock.mock.calls.length;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(5000);
    });
    expect(fetchMock.mock.calls.length).toBe(before + 2); // snapshot + status

    await act(async () => {
      await vi.advanceTimersByTimeAsync(25000); // 30 s since fallback → retry SSE
    });
    expect(FakeEventSource.instances).toHaveLength(2);
    act(() => FakeEventSource.latest().open());
    expect(result.current.connection).toBe("open");

    const afterOpen = fetchMock.mock.calls.length;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(15000);
    });
    expect(fetchMock.mock.calls.length).toBe(afterOpen); // polling stopped
  });

  it("closes the stream on unmount", () => {
    mockFetch(routes);
    const { unmount } = renderHook(() => useSnapshotStream("live", opts));
    const es = FakeEventSource.latest();
    unmount();
    expect(es.readyState).toBe(2);
  });
});
