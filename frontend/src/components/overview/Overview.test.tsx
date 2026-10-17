import { act, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { snapshotFixture, withAsOf } from "../../test/fixtures";
import { FakeEventSource } from "../../test/fakeEventSource";
import { defaultRoutes, renderApp } from "../../test/renderApp";

const ALPHA_ROW = /^1\. ALPHA,/;

describe("Overview (dashboard)", () => {
  afterEach(() => vi.restoreAllMocks());

  it("shows waiting state when no snapshot exists yet", async () => {
    const routes = defaultRoutes();
    delete routes["/api/snapshot?source=live"]; // backend answers 404 before the first minute closes
    renderApp("/board", routes);
    expect(await screen.findByText(/Waiting for the first board/)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.queryByRole("list", { name: "Bullish board" })).not.toBeInTheDocument();
  });

  it("renders the market strip, map and both boards from the snapshot", async () => {
    renderApp("/board");
    const bullish = await screen.findByRole("list", { name: "Bullish board" });
    expect(within(bullish).getAllByRole("listitem")).toHaveLength(3);
    expect(within(screen.getByRole("list", { name: "Bearish board" })).getAllByRole("listitem")).toHaveLength(2);
    expect(screen.getByRole("region", { name: "Market strip" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Market overview" })).toBeInTheDocument();
  });

  it("opens the drawer from a board row and gives focus back on Escape", async () => {
    const { user } = renderApp("/board");
    const row = await screen.findByRole("button", { name: ALPHA_ROW });
    await user.click(row);
    expect(screen.getByRole("dialog", { name: "ALPHA" })).toBeInTheDocument();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(row).toHaveFocus();
  });

  it("opens the drawer from a ?stock= deep link", async () => {
    renderApp("/board?stock=ALPHA");
    expect(await screen.findByRole("dialog", { name: "ALPHA" })).toBeInTheDocument();
  });

  it("keeps the open drawer and the row DOM nodes across a minute refresh", async () => {
    const scrollTo = vi.spyOn(window, "scrollTo").mockImplementation(() => undefined);
    const { user, fetchMock } = renderApp("/board");
    const row = await screen.findByRole("button", { name: ALPHA_ROW });
    await user.click(row);
    const detailCalls = () => fetchMock.mock.calls.filter(([url]) => url === "/api/stocks/ALPHA?source=live");
    await waitFor(() => expect(detailCalls()).toHaveLength(1));

    act(() => FakeEventSource.latest().emit("snapshot", withAsOf(snapshotFixture, "2026-10-13T10:06:00+05:30")));

    await waitFor(() => expect(screen.getByTestId("as-of")).toHaveTextContent("As of 10:06 IST"));
    expect(screen.getByRole("dialog", { name: "ALPHA" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: ALPHA_ROW })).toBe(row); // same DOM node, not a remount
    await waitFor(() => expect(detailCalls()).toHaveLength(2)); // detail refetched for the new minute
    expect(scrollTo).not.toHaveBeenCalled();
  });

  it("moves along a board with the arrow keys and opens with Enter", async () => {
    const { user } = renderApp("/board");
    const row = await screen.findByRole("button", { name: ALPHA_ROW });
    act(() => row.focus());
    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("button", { name: /^2\. BRAVO,/ })).toHaveFocus();
    await user.keyboard("{Enter}");
    expect(screen.getByRole("dialog", { name: "BRAVO" })).toBeInTheDocument();
  });

  it("navigates to the next board stock inside the drawer", async () => {
    const { user } = renderApp("/board?stock=ALPHA");
    await screen.findByRole("dialog", { name: "ALPHA" });
    await user.click(screen.getByRole("button", { name: "Next stock: BRAVO" }));
    expect(screen.getByRole("dialog", { name: "BRAVO" })).toBeInTheDocument();
    // BRAVO has no detail fixture → the drawer says so instead of crashing (Review Focus 3).
    expect(await screen.findByRole("alert")).toHaveTextContent("No detail available for BRAVO at this minute.");
  });
});
