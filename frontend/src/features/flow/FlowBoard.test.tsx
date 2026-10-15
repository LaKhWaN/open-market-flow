import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { FlowBoard } from "./FlowBoard";
import { generateMockMarket } from "./mock";
import type { FlowMarket } from "./types";

const noop = () => {};

/** The same market a minute later with ranks 1 and 9 swapped on the bullish side (moving across columns). */
function swapRanks(m: FlowMarket): FlowMarket {
  const bullish = [...m.bullish];
  [bullish[0], bullish[8]] = [bullish[8], bullish[0]];
  return { ...m, bullish: bullish.map((s, i) => ({ ...s, rank: i + 1 })) };
}

const cards = (container: HTMLElement) => Array.from(container.querySelectorAll<HTMLButtonElement>("button[data-symbol]"));

describe("FlowBoard cards across a minute refresh", () => {
  it("keeps each stock's card element when its rank changes, and keeps the card order stable", () => {
    const before = generateMockMarket(9);
    const { container, rerender } = render(<FlowBoard market={before} hovered={null} onHover={noop} onOpen={noop} />);
    const movedSymbol = before.bullish[0].symbol;
    const node = container.querySelector(`button[data-symbol="${movedSymbol}"]`);
    const order = cards(container).map((c) => c.dataset.symbol);

    rerender(<FlowBoard market={swapRanks(before)} hovered={null} onHover={noop} onOpen={noop} />);
    const after = container.querySelector(`button[data-symbol="${movedSymbol}"]`);
    expect(after).toBe(node); // same element: it moves, it is not re-created
    expect(after?.getAttribute("aria-label")).toMatch(/rank 9$/);
    expect(cards(container).map((c) => c.dataset.symbol)).toEqual(order); // no DOM reshuffle
  });
});
