import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { generateMockMarket } from "./mock";
import { MobileFlow } from "./MobileFlow";

const market = (() => {
  const m = generateMockMarket(3);
  const choppy = m.stocks.slice(30, 33).map((s) => ({ ...s, direction: "neutral" as const, rank: 0 }));
  return { ...m, choppy, choppyCount: choppy.length };
})();

describe("MobileFlow", () => {
  it("shows counts, sectors and the bullish list first", () => {
    render(<MobileFlow market={market} tab="bullish" onTab={() => {}} onOpen={() => {}} />);
    expect(screen.getByText(String(market.bullCount))).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: /bullish/i })).toHaveAttribute("aria-selected", "true");
    const list = screen.getByRole("list", { name: "Bullish stocks" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(market.bullish.length);
    expect(within(list).getAllByRole("button")[0]).toHaveAccessibleName(new RegExp(`^${market.bullish[0].symbol}`));
  });

  it("switches tabs and opens a stock with its list", () => {
    const onTab = vi.fn();
    const onOpen = vi.fn();
    const { rerender } = render(<MobileFlow market={market} tab="bullish" onTab={onTab} onOpen={onOpen} />);
    fireEvent.click(screen.getByRole("tab", { name: /choppy/i }));
    expect(onTab).toHaveBeenCalledWith("choppy");
    rerender(<MobileFlow market={market} tab="choppy" onTab={onTab} onOpen={onOpen} />);
    const list = screen.getByRole("list", { name: "Choppy stocks" });
    fireEvent.click(within(list).getAllByRole("button")[1]);
    expect(onOpen).toHaveBeenCalledWith(market.choppy[1].symbol);
  });
});
