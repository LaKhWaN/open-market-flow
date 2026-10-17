import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { fmtPct, fmtRatio } from "../lib/format";
import { OI_LABEL_TEXT } from "../lib/labels";
import { detailAlphaFixture, snapshotFixture } from "./fixtures";
import { defaultRoutes, renderApp } from "./renderApp";

function escapeRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

describe("board and detail agree on screen", () => {
  afterEach(() => vi.restoreAllMocks());

  it("shows the same % change, strength, setup label and quality for ALPHA", async () => {
    renderApp("/board?stock=ALPHA");
    const row = snapshotFixture.bullish.find((r) => r.symbol === "ALPHA");
    if (!row || !row.setup_label || row.quality === null) throw new Error("fixture changed: ALPHA row incomplete");

    // The row's accessible name is rowLabel(...) (Task 10): "... Last 838.90, +2.10%, strength 1.80 times ADR, Long build-up."
    const expectedRow = new RegExp(
      `^1\\. ALPHA,.*${escapeRegExp(fmtPct(row.pct_change))}, strength ${escapeRegExp(fmtRatio(row.strength))} times ADR, ${OI_LABEL_TEXT[row.setup_label]}\\.$`,
    );
    expect(await screen.findByRole("button", { name: expectedRow })).toBeInTheDocument();

    const dialog = await screen.findByRole("dialog", { name: "ALPHA" });
    const stats = await within(dialog).findByRole("region", { name: "Stats" });
    expect(stats).toHaveTextContent(fmtPct(row.pct_change));
    expect(stats).toHaveTextContent(`${fmtRatio(row.strength)}× ADR`);
    expect(stats).toHaveTextContent(OI_LABEL_TEXT[row.setup_label]);
    expect(stats).toHaveTextContent(`${row.quality.toFixed(1)} / 100`);
    expect(within(dialog).getByText(/Bullish board #1/)).toBeInTheDocument();
  });

  it("warns in development when the detail drifts from the board for the same minute", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    renderApp("/board?stock=ALPHA", {
      ...defaultRoutes(),
      "/api/stocks/ALPHA?source=live": { ...detailAlphaFixture, pct_change: 2.11 },
    });
    await screen.findByRole("dialog", { name: "ALPHA" });
    await waitFor(() =>
      expect(warn).toHaveBeenCalledWith("[omf] board/detail mismatch", "ALPHA", [
        { field: "pct_change", board: 2.1, detail: 2.11 },
      ]),
    );
  });

  it("does not warn when the detail is for a different minute", async () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => undefined);
    renderApp("/board?stock=ALPHA", {
      ...defaultRoutes(),
      "/api/stocks/ALPHA?source=live": { ...detailAlphaFixture, as_of: "2026-10-13T10:04:00+05:30", pct_change: 1.9 },
    });
    await screen.findByRole("dialog", { name: "ALPHA" });
    await new Promise((r) => setTimeout(r, 50));
    expect(warn).not.toHaveBeenCalledWith("[omf] board/detail mismatch", expect.anything(), expect.anything());
  });
});
