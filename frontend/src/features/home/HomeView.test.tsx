import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { configureDisplay, resetDisplay } from "../../lib/format";
import { generateMockMarket } from "../flow/mock";
import { HomeView } from "./HomeView";

const market = (() => {
  const m = generateMockMarket(4);
  const choppy = m.stocks.slice(40, 52).map((s) => ({ ...s, direction: "neutral" as const, rank: 0 }));
  return { ...m, choppy, choppyCount: choppy.length };
})();

const renderView = (onOpen = vi.fn()) =>
  render(
    <MemoryRouter>
      <HomeView market={market} status={{ text: "LIVE", tone: "bull" }} onOpen={onOpen} />
    </MemoryRouter>,
  );

describe("HomeView", () => {
  it("summarises the market: counts, leading and lagging sectors", () => {
    renderView();
    const summary = screen.getByRole("region", { name: "Market today" });
    expect(within(summary).getByText(String(market.bullCount))).toBeInTheDocument();
    expect(within(summary).getByText(String(market.bearCount))).toBeInTheDocument();
    expect(within(summary).getByText(/Leading/).parentElement).toHaveTextContent(market.sectors[0].name);
    expect(within(summary).getByText(/Lagging/).parentElement).toHaveTextContent(market.sectors.at(-1)!.name);
  });

  it("shows the top three of each side and opens one on click", () => {
    const onOpen = vi.fn();
    renderView(onOpen);
    const bull = screen.getByRole("region", { name: "Strongest bullish" });
    const cards = within(bull).getAllByRole("button");
    expect(cards).toHaveLength(3);
    expect(cards[0]).toHaveAccessibleName(new RegExp(`^${market.bullish[0].symbol}`));
    fireEvent.click(cards[1]);
    expect(onOpen).toHaveBeenCalledWith(market.bullish[1].symbol);
    expect(within(screen.getByRole("region", { name: "Strongest bearish" })).getAllByRole("button")).toHaveLength(3);
  });

  it("previews a card's chart on hover", () => {
    renderView();
    const card = within(screen.getByRole("region", { name: "Strongest bullish" })).getAllByRole("button")[0];
    fireEvent.mouseEnter(card);
    expect(screen.getByRole("tooltip", { name: `${market.bullish[0].symbol} chart preview` })).toBeInTheDocument();
    fireEvent.mouseLeave(card);
    expect(screen.queryByRole("tooltip")).toBeNull();
  });

  it("lists choppy stocks and links to every section", () => {
    renderView();
    const choppy = screen.getByRole("region", { name: "Choppy" });
    expect(within(choppy).getAllByRole("button")).toHaveLength(10);
    const nav = screen.getByRole("navigation", { name: "Sections" });
    for (const name of ["Flow board", "Classic board", "Journal", "Replay", "Stats", "Methodology"]) {
      expect(within(nav).getByRole("link", { name: new RegExp(name) })).toBeInTheDocument();
    }
  });
});

describe("HomeView for forex", () => {
  afterEach(() => resetDisplay());
  it("counts pairs, not F&O stocks", () => {
    configureDisplay({ kind: "forex", broker: "ctrader", price_digits: 5, display_timezone: "America/New_York", session_open_display: "17:00", session_minutes: 1439, currency_symbol: "" });
    renderView();
    expect(screen.getByText(new RegExp(`${market.stocks.length} pairs$`))).toBeInTheDocument();
    expect(screen.queryByText(/F&O/)).toBeNull();
    expect(screen.getByText(/Every pair flowing/)).toBeInTheDocument();
  });
});
