import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { snapshotFixture } from "../../test/fixtures";
import { Board } from "./Board";
import { rowLabel } from "./BoardRowItem";

const rows = snapshotFixture.bullish;

function renderBoard(onSelect = vi.fn(), selected: string | null = null) {
  render(<Board title="Bullish" direction="bullish" rows={rows} selected={selected} topN={10} onSelect={onSelect} />);
  return onSelect;
}

describe("rowLabel", () => {
  it("reads the whole row for screen readers", () => {
    expect(rowLabel(rows[0]!, "bullish", 10)).toBe(
      "1. ALPHA, Alpha Technologies, Information Technology. Bullish, up 2 places. Last 838.90, +2.10%, strength 1.80 times ADR, Long build-up.",
    );
    expect(rowLabel(rows[1]!, "bullish", 10)).toContain("down 1 place.");
    expect(rowLabel(rows[2]!, "bullish", 10)).toContain("new on board, new in top 10.");
    expect(rowLabel(rows[2]!, "bullish", 10)).toContain("no OI label.");
    expect(rowLabel(snapshotFixture.bearish[0]!, "bearish", 10)).toContain("Bearish, rank unchanged.");
  });
});

describe("Board", () => {
  it("renders rows in rank order with the visible fields", () => {
    renderBoard();
    const list = screen.getByRole("list", { name: "Bullish board" });
    const buttons = within(list).getAllByRole("button");
    expect(buttons.map((b) => b.dataset.symbol)).toEqual(["ALPHA", "BRAVO", "CHARLIE"]);
    const alpha = buttons[0]!;
    expect(alpha).toHaveTextContent("ALPHA");
    expect(alpha).toHaveTextContent("Alpha Technologies");
    expect(alpha).toHaveTextContent("838.90");
    expect(alpha).toHaveTextContent("+2.10%");
    expect(alpha).toHaveTextContent("1.80×");
    expect(alpha).toHaveTextContent("Long build-up");
    expect(alpha).toHaveTextContent("▲ 2");
  });

  it("highlights new entries into the top N with text as well as animation", () => {
    renderBoard();
    const charlie = screen.getByRole("button", { name: /^3\. CHARLIE,/ });
    expect(charlie).toHaveClass("omf-flash");
    expect(screen.getByRole("button", { name: /^1\. ALPHA,/ })).not.toHaveClass("omf-flash");
  });

  it("moves focus with arrow keys and opens with Enter", async () => {
    const user = userEvent.setup();
    const onSelect = renderBoard();
    const alpha = screen.getByRole("button", { name: /^1\. ALPHA,/ });
    expect(alpha).toHaveAttribute("tabindex", "0");
    expect(screen.getByRole("button", { name: /^2\. BRAVO,/ })).toHaveAttribute("tabindex", "-1");
    alpha.focus();
    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("button", { name: /^2\. BRAVO,/ })).toHaveFocus();
    await user.keyboard("{End}");
    expect(screen.getByRole("button", { name: /^3\. CHARLIE,/ })).toHaveFocus();
    await user.keyboard("{ArrowDown}");
    expect(screen.getByRole("button", { name: /^3\. CHARLIE,/ })).toHaveFocus();
    await user.keyboard("{Home}{Enter}");
    expect(onSelect).toHaveBeenCalledWith("ALPHA");
  });

  it("marks the open stock as current", () => {
    renderBoard(vi.fn(), "BRAVO");
    expect(screen.getByRole("button", { name: /^2\. BRAVO,/ })).toHaveAttribute("aria-current", "true");
    expect(screen.getByRole("button", { name: /^2\. BRAVO,/ })).toHaveAttribute("tabindex", "0");
  });

  it("keeps the same DOM node for a stock when the ranking changes", () => {
    const { rerender } = render(
      <Board title="Bullish" direction="bullish" rows={rows} selected={null} topN={10} onSelect={() => {}} />,
    );
    const bravoBefore = screen.getByRole("button", { name: /BRAVO/ });
    const reordered = [
      { ...rows[1]!, rank: 1, rank_change: 1 },
      { ...rows[0]!, rank: 2, rank_change: -1 },
      rows[2]!,
    ];
    rerender(<Board title="Bullish" direction="bullish" rows={reordered} selected={null} topN={10} onSelect={() => {}} />);
    expect(screen.getByRole("button", { name: /BRAVO/ })).toBe(bravoBefore);
  });

  it("explains an empty board", () => {
    render(<Board title="Bearish" direction="bearish" rows={[]} selected={null} topN={10} onSelect={() => {}} />);
    expect(screen.getByText("No bearish stocks meet the rules this minute.")).toBeInTheDocument();
  });
});
