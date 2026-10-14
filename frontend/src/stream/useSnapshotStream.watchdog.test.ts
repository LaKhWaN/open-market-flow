import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { FakeEventSource, fakeEventSourceFactory } from "../test/fakeEventSource";
import { snapshotFixture, statusLiveFixture } from "../test/fixtures";
import { jsonResponse, mockFetch } from "../test/mockFetch";
import { useSnapshotStream } from "./useSnapshotStream";

const routes = {
  "/api/snapshot?source=live": snapshotFixture,
  "/api/status?source=live": statusLiveFixture,
};
const opts = {
  createEventSource: fakeEventSourceFactory,
  pollMs: 5000,
  maxFailures: 3,
  sseRetryMs: 30000,
  watchdogMs: 25000,
};

describe("useSnapshotStream staleness (review finding 7)", () => {
  beforeEach(() => FakeEventSource.reset());

  it("flags the stream offline when an open connection goes silent, and clears it on the next event", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    mockFetch(routes);
    const { result } = renderHook(() => useSnapshotStream("live", opts));
    await waitFor(() => expect(result.current.snapshot).not.toBeNull());
    act(() => FakeEventSource.latest().open());
    expect(result.current.offline).toBe(false);
    act(() => {
      vi.advanceTimersByTime(40000); // no heartbeat for 40 s: half-open socket after sleep / network switch
    });
    expect(result.current.offline).toBe(true);
    act(() => FakeEventSource.latest().emit("status", statusLiveFixture));
    expect(result.current.offline).toBe(false);
    vi.useRealTimers();
  });

  it("flags offline when polling cannot reach the backend, and recovers when it can", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let up = false;
    mockFetch({
      "/api/snapshot?source=live": () => (up ? jsonResponse(snapshotFixture) : jsonResponse({ detail: "down" }, 502)),
      "/api/status?source=live": () => (up ? jsonResponse(statusLiveFixture) : jsonResponse({ detail: "down" }, 502)),
    });
    const { result } = renderHook(() => useSnapshotStream("live", opts));
    await waitFor(() => expect(result.current.offline).toBe(true)); // the very first load already failed
    up = true;
    const es = FakeEventSource.latest();
    for (let i = 0; i < 3; i++) act(() => es.fail(false)); // 3 errors without an open → polling
    await act(async () => {
      await vi.advanceTimersByTimeAsync(6000);
    });
    await waitFor(() => expect(result.current.offline).toBe(false));
    vi.useRealTimers();
  });
});
