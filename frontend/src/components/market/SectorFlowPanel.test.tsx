import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { snapshotFixture } from "../../test/fixtures";
import { BannedList } from "./BannedList";
import { SectorFlowPanel } from "./SectorFlowPanel";

describe("SectorFlowPanel", () => {
  it("ranks sectors and calls out leading and lagging ones", () => {
    render(<SectorFlowPanel sectors={[...snapshotFixture.sectors].reverse()} />);
    const region = screen.getByRole("region", { name: "Sector flow" });
    expect(region).toHaveTextContent("Leading: Information Technology, Automobiles");
    expect(region).toHaveTextContent("Lagging: Banks");
    const rows = within(region).getAllByRole("row").slice(1) as HTMLTableRowElement[];
    expect(rows.map((r) => r.cells[1]?.textContent)).toEqual([
      "Information TechnologyLeading",
      "AutomobilesLeading",
      "Metals",
      "BanksLagging",
    ]);
    expect(rows[0]).toHaveTextContent("+1.51");
    expect(rows[3]).toHaveTextContent("-1.05");
    expect(rows[3]).toHaveTextContent("-1.24%");
  });

  it("says none when there are no leading or lagging sectors", () => {
    render(<SectorFlowPanel sectors={[{ sector: "Metals", score: 0, avg_pct_change: 0, count: 1, rank: 1, tag: "neutral" }]} />);
    expect(screen.getByRole("region", { name: "Sector flow" })).toHaveTextContent("Leading: none · Lagging: none");
  });
});

describe("BannedList", () => {
  it("lists banned symbols and renders nothing when empty", () => {
    const { container, rerender } = render(<BannedList symbols={[]} />);
    expect(container).toBeEmptyDOMElement();
    rerender(<BannedList symbols={["GOLF"]} />);
    expect(screen.getByRole("region", { name: "In F&O ban" })).toHaveTextContent("GOLF");
  });
});
