import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { StatusOut } from "../../api/types";
import { statusLiveFixture, statusReplayFixture } from "../../test/fixtures";
import { FreshnessBadge, freshnessText } from "./FreshnessBadge";

const withFreshness = (freshness: StatusOut["freshness"]): StatusOut => ({ ...statusLiveFixture, freshness });

describe("freshnessText", () => {
  it("labels every state in words", () => {
    expect(freshnessText(null)).toBe("CONNECTING");
    expect(freshnessText(withFreshness("LIVE"))).toBe("LIVE");
    expect(freshnessText(withFreshness("STALE"))).toBe("STALE");
    expect(freshnessText(withFreshness("MARKET_CLOSED"))).toBe("MARKET CLOSED");
    expect(freshnessText(withFreshness("HOLIDAY"))).toBe("HOLIDAY");
  });

  it("includes the replay date and minute", () => {
    expect(freshnessText(statusReplayFixture)).toBe("REPLAY 12 Oct 2026 09:16");
    expect(freshnessText({ ...statusReplayFixture, replay: null })).toBe("REPLAY");
  });
});

describe("FreshnessBadge", () => {
  it("is a polite live region with a descriptive label", () => {
    render(<FreshnessBadge status={withFreshness("STALE")} />);
    const badge = screen.getByRole("status");
    expect(badge).toHaveTextContent("STALE");
    expect(badge).toHaveAttribute("aria-label", "Data freshness: STALE");
  });
});
