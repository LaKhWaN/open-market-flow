import { renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { FlowSnapshot } from "../../api/types";
import { detailAlphaFixture, snapshotFixture } from "../../test/fixtures";
import { jsonResponse, mockFetch } from "../../test/mockFetch";
import { useFlowMarket, useMinuteDetail } from "./useFlowMarket";

const AS_OF = encodeURIComponent(snapshotFixture.as_of);
const FLOW: FlowSnapshot = {
  as_of: snapshotFixture.as_of,
  mode: "live",
  session_open: "2026-10-13T09:15:00+05:30",
  minutes: 50,
  stocks: snapshotFixture.map.map((m) => ({
    symbol: m.symbol,
    sector: m.sector,
    direction: null,
    signed_strength: null,
    banned: false,
    pct_change: m.pct_change,
    path: [m.pct_change],
    open: 1,
    high: 1,
    low: 1,
    last: 1,
    volume: 1,
    vol_pace: 1,
    rel_volume: 1,
  })),
  profiles: {},
};
const flowUrl = `/api/flow?source=live&as_of=${AS_OF}`;
const detailUrl = (s: string) => `/api/stocks/${s}?source=live&as_of=${AS_OF}&interval=5m`;

afterEach(() => vi.unstubAllGlobals());

describe("useFlowMarket", () => {
  it("waits for a snapshot", () => {
    const fetchMock = mockFetch({});
    const { result } = renderHook(() => useFlowMarket("live", null));
    expect(result.current.market).toBeNull();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("loads the minute's flow and the top cards' detail", async () => {
    const fetchMock = mockFetch({ [flowUrl]: FLOW, [detailUrl("ALPHA")]: detailAlphaFixture });
    const { result } = renderHook(() => useFlowMarket("live", snapshotFixture));
    await waitFor(() => expect(result.current.market?.bullish[0].zone).toEqual([825.0, 826.6]));
    expect(result.current.market?.stocks).toHaveLength(7);
    expect(result.current.error).toBeNull();
    const requested = fetchMock.mock.calls.map(([u]) => String(u));
    for (const s of ["ALPHA", "BRAVO", "CHARLIE", "DELTA", "ECHO"]) expect(requested).toContain(detailUrl(s));
    // a failed detail (BRAVO is unmapped -> 404) only leaves that card without a chart
    expect(result.current.market?.bullish[1].zone).toBeNull();
  });

  it("reports a flow error", async () => {
    mockFetch({ [flowUrl]: () => jsonResponse({ detail: "no snapshot for that minute" }, 404) });
    const { result } = renderHook(() => useFlowMarket("live", snapshotFixture));
    await waitFor(() => expect(result.current.error).toMatch(/no snapshot/));
    expect(result.current.market).toBeNull();
  });
});

describe("useMinuteDetail", () => {
  it("loads one stock at the minute", async () => {
    mockFetch({ [detailUrl("ALPHA")]: detailAlphaFixture });
    const { result } = renderHook(() => useMinuteDetail("ALPHA", "live", snapshotFixture.as_of));
    expect(result.current.loading).toBe(true);
    await waitFor(() => expect(result.current.data?.symbol).toBe("ALPHA"));
    expect(result.current.loading).toBe(false);
  });
});
