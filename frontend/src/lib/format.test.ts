import { describe, expect, it } from "vitest";
import { fmtDateIST, fmtPct, fmtPrice, fmtRatio, fmtSigned, fmtTimeIST } from "./format";

describe("format", () => {
  it("formats prices with two decimals and Indian grouping", () => {
    expect(fmtPrice(838.9)).toBe("838.90");
    expect(fmtPrice(1520.4)).toBe("1,520.40");
    expect(fmtPrice(null)).toBe("—");
    expect(fmtPrice(undefined)).toBe("—");
  });

  it("formats percentages with an explicit sign and no negative zero", () => {
    expect(fmtPct(2.1)).toBe("+2.10%");
    expect(fmtPct(-1.62)).toBe("-1.62%");
    expect(fmtPct(0)).toBe("0.00%");
    expect(fmtPct(-0.001)).toBe("0.00%");
    expect(fmtPct(null)).toBe("—");
  });

  it("formats signed scores and plain ratios", () => {
    expect(fmtSigned(1.505)).toBe("+1.51");
    expect(fmtSigned(-1.05)).toBe("-1.05");
    expect(fmtSigned(0)).toBe("0.00");
    expect(fmtRatio(1.8)).toBe("1.80");
    expect(fmtRatio(0.482, 2)).toBe("0.48");
    expect(fmtRatio(null)).toBe("—");
  });

  it("formats times in IST even when the process timezone is UTC", () => {
    expect(new Date(0).getTimezoneOffset()).toBe(0); // guard: tests run in UTC (vitest.global-setup.ts)
    expect(fmtTimeIST("2026-10-13T10:05:00+05:30")).toBe("10:05");
    expect(fmtTimeIST("2026-10-13T04:35:41Z", true)).toBe("10:05:41");
    expect(fmtTimeIST(null)).toBe("—");
  });

  it("formats dates in IST", () => {
    expect(fmtDateIST("2026-10-12")).toBe("12 Oct 2026");
    expect(fmtDateIST("2026-10-12T23:00:00Z")).toBe("13 Oct 2026");
    expect(fmtDateIST(null)).toBe("—");
  });
});
