import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { snapshotFixture } from "../../test/fixtures";
import { BreadthBar, leanText } from "./BreadthBar";

describe("BreadthBar", () => {
  it("always shows the numbers, not only colour", () => {
    render(<BreadthBar breadth={snapshotFixture.breadth} />);
    const region = screen.getByRole("region", { name: "Breadth" });
    for (const [label, value] of [
      ["Up", "4"],
      ["Down", "3"],
      ["Unchanged", "0"],
      ["Bullish", "3"],
      ["Bearish", "2"],
      ["Choppy", "2"],
    ]) {
      const term = within(region).getByText(label, { selector: "dt" });
      expect(term.nextElementSibling).toHaveTextContent(value);
    }
    expect(region).toHaveTextContent("Leaning up");
  });

  it("sizes the bar segments by share of the universe", () => {
    render(<BreadthBar breadth={{ ...snapshotFixture.breadth, up: 3, down: 1, unchanged: 0 }} />);
    const bar = screen.getByTestId("breadth-bar");
    const [up, unchanged, down] = Array.from(bar.children) as HTMLElement[];
    expect(up?.style.width).toBe("75%");
    expect(unchanged?.style.width).toBe("0%");
    expect(down?.style.width).toBe("25%");
  });

  it("handles an empty universe without dividing by zero", () => {
    render(<BreadthBar breadth={{ up: 0, down: 0, unchanged: 0, bullish: 0, bearish: 0, choppy: 0, majority: "mixed" }} />);
    expect(screen.getByTestId("breadth-bar").firstElementChild).toHaveStyle({ width: "0%" });
  });

  it("words the majority", () => {
    expect(leanText("up")).toBe("Leaning up");
    expect(leanText("down")).toBe("Leaning down");
    expect(leanText("mixed")).toBe("Mixed");
  });
});
