import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Sparkline, sparkPoints } from "./Sparkline";

describe("sparkPoints", () => {
  it("maps values to an SVG polyline scaled to the box", () => {
    expect(sparkPoints([1, 2, 3], 60, 20)).toBe("0.0,20.0 30.0,10.0 60.0,0.0");
  });

  it("draws a flat line through the middle for constant values", () => {
    expect(sparkPoints([5, 5], 60, 20)).toBe("0.0,10.0 60.0,10.0");
  });

  it("returns nothing for fewer than two points", () => {
    expect(sparkPoints([], 60, 20)).toBe("");
    expect(sparkPoints([1], 60, 20)).toBe("");
  });
});

describe("Sparkline", () => {
  it("is decorative", () => {
    const { container } = render(<Sparkline values={[1, 2, 3]} direction="bullish" />);
    expect(container.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
  });
});
