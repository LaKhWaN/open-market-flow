import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { echartsInstances } from "../../test/echartsMock";
import { snapshotFixture } from "../../test/fixtures";
import { MarketDotMap } from "./MarketDotMap";

type Option = { series: Array<{ data: Array<{ name: string }> }>; yAxis: { name: string } };
const lastOption = (): Option => {
  const calls = echartsInstances[0]!.setOption.mock.calls;
  return calls[calls.length - 1]![0] as Option;
};

describe("MarketDotMap", () => {
  it("renders every stock into the chart", () => {
    render(<MarketDotMap points={snapshotFixture.map} sectors={snapshotFixture.sectors} onSelect={() => {}} />);
    expect(echartsInstances).toHaveLength(1);
    const names = lastOption().series.flatMap((s) => s.data.map((d) => d.name));
    expect(names.sort()).toEqual(["ALPHA", "BRAVO", "CHARLIE", "DELTA", "ECHO", "FOXTROT", "GOLF"]);
    expect(screen.getByRole("img", { name: /Dot map of 7 F&O stocks/ })).toBeInTheDocument();
  });

  it("switches the y-axis between % change and signed strength", async () => {
    const user = userEvent.setup();
    render(<MarketDotMap points={snapshotFixture.map} sectors={snapshotFixture.sectors} onSelect={() => {}} />);
    expect(lastOption().yAxis.name).toBe("% change");
    await user.click(screen.getByRole("button", { name: "Signed strength" }));
    expect(lastOption().yAxis.name).toBe("Signed strength (× ADR)");
    expect(screen.getByRole("button", { name: "Signed strength" })).toHaveAttribute("aria-pressed", "true");
  });

  it("opens the stock when a dot is clicked", () => {
    const onSelect = vi.fn();
    render(<MarketDotMap points={snapshotFixture.map} sectors={snapshotFixture.sectors} onSelect={onSelect} />);
    echartsInstances[0]!.handlers.get("click")!({ name: "DELTA" });
    expect(onSelect).toHaveBeenCalledWith("DELTA");
  });

  it("offers an accessible list with the same stocks", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    render(<MarketDotMap points={snapshotFixture.map} sectors={snapshotFixture.sectors} onSelect={onSelect} />);
    await user.click(screen.getByText("Show map as a list"));
    const table = screen.getByRole("table", { name: "Market map as a list" });
    const golf = within(table).getByRole("row", { name: /GOLF/ });
    expect(golf).toHaveTextContent("F&O ban");
    expect(golf).toHaveTextContent("● Choppy");
    await user.click(within(table).getByRole("button", { name: "ALPHA" }));
    expect(onSelect).toHaveBeenCalledWith("ALPHA");
  });

  it("disposes the chart on unmount", () => {
    const { unmount } = render(<MarketDotMap points={snapshotFixture.map} sectors={snapshotFixture.sectors} onSelect={() => {}} />);
    unmount();
    expect(echartsInstances[0]!.dispose).toHaveBeenCalled();
  });
});
