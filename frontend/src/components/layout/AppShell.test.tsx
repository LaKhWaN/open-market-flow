import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { snapshotFixture, statusLiveFixture } from "../../test/fixtures";
import { asOfText } from "./AppShell";
import { Disclaimer } from "./Disclaimer";

describe("asOfText", () => {
  it("shows the snapshot minute and last tick in IST", () => {
    expect(asOfText(snapshotFixture, statusLiveFixture, "open")).toBe("As of 10:05 IST · last tick 10:05:41");
  });

  it("says when it is waiting or reconnecting", () => {
    expect(asOfText(null, null, "connecting")).toBe("Waiting for data");
    expect(asOfText(snapshotFixture, null, "polling")).toBe("As of 10:05 IST · reconnecting");
  });
});

describe("Disclaimer", () => {
  it("states the analytics-only framing", () => {
    render(
      <MemoryRouter>
        <Disclaimer />
      </MemoryRouter>,
    );
    expect(screen.getByRole("contentinfo")).toHaveTextContent("Analytics tool, not investment advice.");
    expect(screen.getByRole("link", { name: "How every number is calculated" })).toHaveAttribute("href", "/methodology");
  });
});
