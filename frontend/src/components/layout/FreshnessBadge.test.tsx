import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { StatusOut } from "../../api/types";
import { statusLiveFixture, statusReplayFixture } from "../../test/fixtures";
import { effectiveStatus, FreshnessBadge, freshnessText } from "./FreshnessBadge";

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

describe("effectiveStatus (review finding 7)", () => {
  it("never shows LIVE while the data path is offline", () => {
    expect(effectiveStatus(withFreshness("LIVE"), true)?.freshness).toBe("STALE");
    expect(freshnessText(effectiveStatus(withFreshness("LIVE"), true))).toBe("STALE");
  });

  it("leaves other states and an online stream alone", () => {
    expect(effectiveStatus(withFreshness("LIVE"), false)?.freshness).toBe("LIVE");
    expect(effectiveStatus(withFreshness("MARKET_CLOSED"), true)?.freshness).toBe("MARKET_CLOSED");
    expect(effectiveStatus(statusReplayFixture, true)?.freshness).toBe("REPLAY");
    expect(effectiveStatus(null, true)).toBeNull();
  });
});
