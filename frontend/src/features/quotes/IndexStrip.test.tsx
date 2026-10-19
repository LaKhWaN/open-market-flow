import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { QuotesOut } from "../../api/types";
import { IndexStrip } from "./IndexStrip";

const QUOTES: QuotesOut = {
  as_of: "2026-10-15T09:40:12+05:30",
  indices: [
    { key: "NSE_INDEX|Nifty 50", label: "NIFTY 50", ltp: 22777.85, prev_close: 22622.7, change: 155.15, pct: 0.69 },
    { key: "NSE_INDEX|Nifty Bank", label: "BANK NIFTY", ltp: 55316.0, prev_close: 55516.65, change: -200.65, pct: -0.36 },
    { key: "NSE_INDEX|India VIX", label: "INDIA VIX", ltp: null, prev_close: null, change: null, pct: null },
  ],
  prices: {},
};

describe("IndexStrip", () => {
  it("shows each index with level and move, and the market mood with advances/declines", () => {
    render(<IndexStrip quotes={QUOTES} breadth={{ up: 140, down: 70, bullish: 120, bearish: 50 }} />);
    const strip = screen.getByRole("region", { name: "Indices and market mood" });
    const nifty = within(strip).getByRole("group", { name: "NIFTY 50" });
    expect(nifty).toHaveTextContent("22,777.85");
    expect(nifty).toHaveTextContent("▲ +155.15 (+0.69%)");
    expect(within(strip).getByRole("group", { name: "BANK NIFTY" })).toHaveTextContent("▼ -200.65 (-0.36%)");
    expect(within(strip).getByRole("group", { name: "INDIA VIX" })).toHaveTextContent("—");
    expect(within(strip).getByRole("group", { name: "Market" })).toHaveTextContent("BULLISH");
    expect(strip).toHaveTextContent("A/D 140 / 70");
  });

  it("renders nothing when the market has no indices", () => {
    const { container } = render(<IndexStrip quotes={{ ...QUOTES, indices: [] }} breadth={{ up: 1, down: 1, bullish: 1, bearish: 1 }} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("renders nothing useful without quotes but still shows mood from breadth", () => {
    render(<IndexStrip quotes={null} breadth={{ up: 50, down: 150, bullish: 40, bearish: 110 }} />);
    expect(screen.getByRole("group", { name: "Market" })).toHaveTextContent("BEARISH");
  });
});
