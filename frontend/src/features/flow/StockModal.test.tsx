import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { generateMockMarket } from "./mock";
import { StockModal } from "./StockModal";
import type { FlowStock } from "./types";

const base = generateMockMarket(3).bullish[0];
const flat: FlowStock = { ...base, relVolume: null, volPace: null, profile: base.profile.map((b) => ({ ...b, up: 0, down: 0 })) };
const open = (stock: FlowStock) => render(<StockModal stock={stock} sideCount={10} onClose={() => {}} />);

describe("StockModal volume row", () => {
  it("shows REL VOL for a stock with volume", () => {
    open(base);
    expect(screen.getByText("REL VOL")).toBeInTheDocument();
  });

  it("drops it when the stock has no volume, keeping the side", () => {
    open(flat);
    expect(screen.queryByText("REL VOL")).toBeNull();
    expect(screen.getByText("SIDE")).toBeInTheDocument();
  });
});
