import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { resetUniverseCache } from "../../hooks/useUniverse";
import { detailAlphaFixture, nullHeavyDetail, snapshotFixture, universeFixture } from "../../test/fixtures";
import { mockFetch } from "../../test/mockFetch";
import { StockDetailDrawer } from "./StockDetailDrawer";

function renderDrawer(symbol: string, routes: Record<string, unknown> = {}) {
  mockFetch({
    "/api/universe": universeFixture,
    "/api/stocks/ALPHA?source=live": detailAlphaFixture,
    "/api/stocks/FOXTROT?source=live": nullHeavyDetail,
    ...routes,
  });
  const onClose = vi.fn();
  const onNavigate = vi.fn();
  const user = userEvent.setup();
  render(
    <StockDetailDrawer
      symbol={symbol}
      snapshot={snapshotFixture}
      source="live"
      freshness="LIVE"
      onClose={onClose}
      onNavigate={onNavigate}
    />,
  );
  return { onClose, onNavigate, user };
}

describe("StockDetailDrawer", () => {
  beforeEach(() => resetUniverseCache());

  it("shows the chart, why-text, stats, levels and quality breakdown", async () => {
    renderDrawer("ALPHA");
    const dialog = screen.getByRole("dialog", { name: "ALPHA" });
    await waitFor(() => expect(within(dialog).getByText("Alpha Technologies · Information Technology")).toBeInTheDocument());

    const why = within(dialog).getByRole("region", { name: "Why it's here" });
    expect(within(why).getAllByRole("listitem")).toHaveLength(5);
    expect(why).toHaveTextContent("Invalidated on a 5-min close below 825.00.");

    const stats = within(dialog).getByRole("region", { name: "Stats" });
    expect(stats).toHaveTextContent("1.80× ADR · Bullish");
    expect(stats).toHaveTextContent("Long build-up (OI +6.40%, futures +2.05%)");

    const levels = within(dialog).getByRole("region", { name: "Reference levels" });
    expect(levels).toHaveTextContent("Invalidation level825.00");
    expect(levels).toHaveTextContent("Room-to-risk ratio0.48");

    const quality = within(dialog).getByRole("table", { name: /Setup-quality score 68.5/ });
    expect(within(quality).getAllByRole("row")).toHaveLength(1 + 6 + 1); // header + components + total
    expect(quality).toHaveTextContent("Strength percentile");
    expect(quality).toHaveTextContent("28.5");

    expect(within(dialog).getByText("Bullish board #1", { exact: false })).toBeInTheDocument();
    expect(within(dialog).getByText("Data as of 10:05 IST · LIVE")).toBeInTheDocument();
    expect(within(dialog).getByRole("img", { name: /5-minute chart of ALPHA/ })).toBeInTheDocument();
  });

  it("moves focus to the heading when opened", () => {
    renderDrawer("ALPHA");
    expect(screen.getByRole("heading", { level: 2, name: "ALPHA" })).toHaveFocus();
  });

  it("shows a not-found message for an unknown symbol", async () => {
    renderDrawer("NOPE");
    expect(await screen.findByRole("alert")).toHaveTextContent("No detail available for NOPE at this minute.");
    expect(screen.getByRole("button", { name: "No previous stock" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "No next stock" })).toBeDisabled();
    expect(screen.getByRole("combobox", { name: "Search F&O stocks" })).toBeEnabled();
  });

  it("renders a null-heavy detail without crashing", async () => {
    renderDrawer("FOXTROT");
    const dialog = screen.getByRole("dialog", { name: "FOXTROT" });
    await waitFor(() => expect(within(dialog).getByRole("region", { name: "Stats" })).toBeInTheDocument());
    expect(within(dialog).queryByText("OI build-up")).not.toBeInTheDocument();
    expect(within(dialog).getByText("No rule-based notes for this stock this minute.")).toBeInTheDocument();
    expect(within(dialog).getByText("Setup quality is computed only for stocks on a board.")).toBeInTheDocument();
    expect(within(dialog).getByRole("region", { name: "Reference levels" })).toHaveTextContent("Invalidation level—");
  });

  it("navigates to the previous and next board stocks", async () => {
    const { onNavigate, user } = renderDrawer("ALPHA");
    expect(screen.getByRole("button", { name: "No previous stock" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Next stock: BRAVO" }));
    expect(onNavigate).toHaveBeenCalledWith("BRAVO");
  });

  it("closes with Escape and with the close button", async () => {
    const { onClose, user } = renderDrawer("ALPHA");
    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledTimes(1);
    await user.click(screen.getByRole("button", { name: "Close detail" }));
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  it("switches the chart to 1-minute candles", async () => {
    const { user } = renderDrawer("ALPHA");
    await screen.findByRole("img", { name: /5-minute chart/ });
    await user.click(screen.getByRole("button", { name: "1 min" }));
    expect(screen.getByRole("button", { name: "1 min" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("img", { name: /1-minute chart of ALPHA/ })).toBeInTheDocument();
  });

  it("searches any F&O stock and opens it; Escape in search does not close the drawer", async () => {
    const { onNavigate, onClose, user } = renderDrawer("ALPHA");
    const box = screen.getByRole("combobox", { name: "Search F&O stocks" });
    await user.type(box, "gol");
    const option = await screen.findByRole("option", { name: /GOLF/ });
    expect(option).toHaveTextContent("F&O ban");
    await user.keyboard("{Escape}");
    expect(onClose).not.toHaveBeenCalled();
    expect(box).toHaveValue("");
    await user.type(box, "bra");
    await user.keyboard("{ArrowDown}{Enter}");
    expect(onNavigate).toHaveBeenCalledWith("BRAVO");
  });
});
