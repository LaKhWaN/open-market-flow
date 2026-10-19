import { describe, expect, it } from "vitest";
import { detailAlphaFixture, nullHeavyDetail } from "../../test/fixtures";
import { configureDisplay, resetDisplay } from "../../lib/format";
import { candleSeriesData, levelLines, toChartTime, vwapSeriesData, zoneBoxes } from "./chartModel";

const utc = (y: number, mo: number, d: number, h: number, mi: number) => Date.UTC(y, mo - 1, d, h, mi) / 1000;

describe("toChartTime", () => {
  it("toChartTime shifts to IST wall clock", () => {
    expect(toChartTime("2026-10-13T09:15:00+05:30")).toBe(utc(2026, 10, 13, 9, 15));
    expect(toChartTime("2026-10-13T03:45:00Z")).toBe(utc(2026, 10, 13, 9, 15));
  });

  it("uses the New York offset at each instant, so the axis reads wall-clock in summer and winter", () => {
    configureDisplay({
      kind: "forex",
      broker: "ctrader",
      price_digits: 5,
      display_timezone: "America/New_York",
      session_open_display: "17:00",
      session_minutes: 1439,
      currency_symbol: "",
    });
    try {
      expect(toChartTime("2026-07-01T21:00:00Z")).toBe(utc(2026, 7, 1, 17, 0)); // EDT, UTC-4
      expect(toChartTime("2026-01-05T22:00:00Z")).toBe(utc(2026, 1, 5, 17, 0)); // EST, UTC-5
    } finally {
      resetDisplay();
    }
  });
});

describe("series data", () => {
  it("maps candles to chart bars", () => {
    const bars = candleSeriesData(detailAlphaFixture.candles_5m);
    expect(bars).toHaveLength(10);
    expect(bars[0]).toEqual({ time: utc(2026, 10, 13, 9, 15), open: 821.3, high: 823.1, low: 819.9, close: 822.6 });
  });

  it("keeps 1-minute VWAP points as-is", () => {
    const pts = vwapSeriesData(detailAlphaFixture.vwap_series, "1m");
    expect(pts).toHaveLength(5);
    expect(pts[4]).toEqual({ time: utc(2026, 10, 13, 10, 4), value: 831.42 });
  });

  it("resamples VWAP to 5-minute bucket starts using the last value in each bucket", () => {
    const pts = vwapSeriesData(
      [
        ["2026-10-13T09:58:00+05:30", 830.0],
        ["2026-10-13T09:59:00+05:30", 830.5],
        ["2026-10-13T10:00:00+05:30", 831.1],
        ["2026-10-13T10:04:00+05:30", 831.42],
      ],
      "5m",
    );
    expect(pts).toEqual([
      { time: utc(2026, 10, 13, 9, 55), value: 830.5 },
      { time: utc(2026, 10, 13, 10, 0), value: 831.42 },
    ]);
  });
});

describe("zoneBoxes", () => {
  it("draws the active zone up to now with a label and earlier zones only while they were active", () => {
    const boxes = zoneBoxes(detailAlphaFixture);
    expect(boxes).toEqual([
      {
        id: "ALPHA-bearish-0925",
        from: utc(2026, 10, 13, 9, 35),
        to: utc(2026, 10, 13, 9, 55),
        low: 825.4,
        high: 832.4,
        direction: "bearish",
        active: false,
        label: null,
      },
      {
        id: "ALPHA-bullish-0940",
        from: utc(2026, 10, 13, 9, 55),
        to: utc(2026, 10, 13, 10, 5),
        low: 825.0,
        high: 826.6,
        direction: "bullish",
        active: true,
        label: "Bullish zone 825.00–826.60",
      },
    ]);
  });

  it("returns nothing when there are no order blocks", () => {
    expect(zoneBoxes(nullHeavyDetail)).toEqual([]);
  });
});

describe("levelLines", () => {
  it("labels only the current setup's levels", () => {
    const lines = levelLines(detailAlphaFixture);
    expect(lines.filter((l) => l.title !== "").map((l) => [l.kind, l.price, l.title])).toEqual([
      ["invalidation", 825.0, "Invalidation"],
      ["next1", 845.6, "Next level 1"],
    ]);
    // swing_low 825.00 duplicates the invalidation price and PDH 845.60 duplicates Next level 1, so neither
    // is drawn twice; the swept swing high 832.40 is not drawn; PDL 815.20 stays as an unlabeled line.
    expect(lines.filter((l) => l.title === "").map((l) => [l.kind, l.price])).toEqual([["prev_day", 815.2]]);
  });

  it("levelLines returns only unlabeled lines without an active zone", () => {
    const noZone = { ...detailAlphaFixture, active_zone_id: null };
    expect(levelLines(noZone).every((l) => l.title === "")).toBe(true);
    expect(levelLines(nullHeavyDetail)).toEqual([]);
  });
});
