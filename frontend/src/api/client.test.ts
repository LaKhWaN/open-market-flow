import { describe, expect, it } from "vitest";
import { detailAlphaFixture, snapshotFixture } from "../test/fixtures";
import { jsonResponse, mockFetch } from "../test/mockFetch";
import { api, ApiError } from "./client";

describe("api client", () => {
  it("fetches the snapshot for a source", async () => {
    const fetchMock = mockFetch({ "/api/snapshot?source=live": snapshotFixture });
    const snap = await api.snapshot("live");
    expect(snap.as_of).toBe("2026-10-13T10:05:00+05:30");
    expect(fetchMock).toHaveBeenCalledWith("/api/snapshot?source=live", expect.objectContaining({ headers: { Accept: "application/json" } }));
  });

  it("encodes the symbol in the stock detail URL", async () => {
    const fetchMock = mockFetch({ "/api/stocks/M%26M?source=replay": detailAlphaFixture });
    await api.stock("M&M", "replay");
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/stocks/M%26M?source=replay");
  });

  it("throws ApiError with status and detail on non-2xx", async () => {
    mockFetch({});
    await expect(api.snapshot("live")).rejects.toMatchObject({ status: 404, message: "Not Found" });
    await expect(api.snapshot("live")).rejects.toBeInstanceOf(ApiError);
  });

  it("falls back to the status text when the error body is not JSON", async () => {
    mockFetch({ "/api/universe": () => new Response("boom", { status: 502, statusText: "Bad Gateway" }) });
    await expect(api.universe()).rejects.toMatchObject({ status: 502, message: "Bad Gateway" });
  });

  it("posts JSON bodies for replay control", async () => {
    const fetchMock = mockFetch({
      "POST /api/replay/control": () => jsonResponse({ date: "2026-10-12", minute: "09:17", playing: false, speed: 1, first_minute: "09:16", last_minute: "15:30" }),
    });
    const state = await api.replayControl({ action: "step" });
    expect(state.minute).toBe("09:17");
    const init = fetchMock.mock.calls[0]?.[1];
    expect(init?.method).toBe("POST");
    expect(init?.body).toBe(JSON.stringify({ action: "step" }));
  });
});
