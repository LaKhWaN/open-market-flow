import { act, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { replayStateFixture, snapshotFixture, statusReplayFixture } from "../test/fixtures";
import { FakeEventSource } from "../test/fakeEventSource";
import { jsonResponse } from "../test/mockFetch";
import { defaultRoutes, renderApp } from "../test/renderApp";

const REPLAYED = { ...snapshotFixture, mode: "replay" as const, as_of: "2026-10-12T09:16:00+05:30" };

describe("ReplayPage", () => {
  it("says when nothing is playing", async () => {
    renderApp("/replay");
    expect(await screen.findByText(/No replay running/)).toBeInTheDocument();
    expect(await screen.findByRole("combobox", { name: "Recorded session" })).toBeInTheDocument();
  });

  it("starts the selected session and shows the returned state", async () => {
    let body: unknown = null;
    const { user } = renderApp("/replay", {
      ...defaultRoutes(),
      "POST /api/replay/start": (init?: RequestInit) => {
        body = JSON.parse(String(init?.body));
        return jsonResponse(replayStateFixture);
      },
    });
    await user.click(await screen.findByRole("button", { name: "Start" }));
    expect(body).toEqual({ date: "2026-10-12", speed: 1 });
    expect(await screen.findByRole("button", { name: "Play" })).toBeInTheDocument();
    expect(screen.getByRole("slider", { name: "Replay minute" })).toHaveAttribute("aria-valuetext", "09:16 IST");
  });

  it("plays after start and then shows Pause", async () => {
    const { user } = renderApp("/replay", {
      ...defaultRoutes(),
      "POST /api/replay/start": () => jsonResponse(replayStateFixture),
      "POST /api/replay/control": () => jsonResponse({ ...replayStateFixture, playing: true }),
    });
    await user.click(await screen.findByRole("button", { name: "Start" }));
    await user.click(await screen.findByRole("button", { name: "Play" }));
    expect(await screen.findByRole("button", { name: "Pause" })).toBeInTheDocument();
  });

  it("shows the REPLAY badge and the replayed board from the stream", async () => {
    renderApp("/replay");
    await screen.findByRole("combobox", { name: "Recorded session" });
    // Let the initial /api/status poll land first so it cannot overwrite the streamed status below.
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("REPLAY"));
    act(() => {
      const es = FakeEventSource.latest();
      es.emit("status", statusReplayFixture);
      es.emit("snapshot", REPLAYED);
    });
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("REPLAY 12 Oct 2026 09:16"));
    expect(screen.getByRole("list", { name: "Bullish board" })).toBeInTheDocument();
    // The stream's replay state drives the controls even without our own POST.
    expect(screen.getByRole("button", { name: "Play" })).toBeInTheDocument();
  });

  it("lets a newer status event win over an older control response", async () => {
    const { user } = renderApp("/replay", {
      ...defaultRoutes(),
      "POST /api/replay/start": () => jsonResponse(replayStateFixture),
    });
    await user.click(await screen.findByRole("button", { name: "Start" }));
    await screen.findByRole("button", { name: "Play" });
    act(() =>
      FakeEventSource.latest().emit("status", {
        ...statusReplayFixture,
        replay: { ...replayStateFixture, minute: "10:00", playing: true },
      }),
    );
    expect(await screen.findByRole("button", { name: "Pause" })).toBeInTheDocument();
    expect(screen.getByRole("slider", { name: "Replay minute" })).toHaveAttribute("aria-valuetext", "10:00 IST");
  });

  it("shows the backend's message when a control call fails", async () => {
    const { user } = renderApp("/replay", {
      ...defaultRoutes(),
      "POST /api/replay/start": () => jsonResponse({ detail: "Recording for 2026-10-12 has no ticks or candles" }, 409),
    });
    await user.click(await screen.findByRole("button", { name: "Start" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Recording for 2026-10-12 has no ticks or candles");
  });

  it("clears the controls after Stop", async () => {
    const { user } = renderApp("/replay", {
      ...defaultRoutes(),
      "POST /api/replay/start": () => jsonResponse(replayStateFixture),
      "POST /api/replay/control": () => jsonResponse(replayStateFixture),
    });
    await user.click(await screen.findByRole("button", { name: "Start" }));
    await user.click(await screen.findByRole("button", { name: "Stop replay" }));
    await waitFor(() => expect(screen.queryByRole("slider")).not.toBeInTheDocument());
    expect(screen.getByRole("button", { name: "Start" })).toBeInTheDocument();
  });
});
