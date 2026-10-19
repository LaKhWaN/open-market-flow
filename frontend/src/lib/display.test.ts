import { afterEach, expect, it } from "vitest";
import type { MarketOut } from "../api/types";
import { axisTicks, sessionMinutes } from "../features/flow/session";
import { minuteLabel } from "../features/flow/theme";
import { DIMENSION_LABELS } from "../features/stats/labels";
import { chartPriceFormat, configureDisplay, fmtPrice, fmtTimeIST, marketMinuteDisplay, resetDisplay } from "./format";

afterEach(() => resetDisplay());

const FOREX: MarketOut = {
  kind: "forex",
  broker: "ctrader",
  price_digits: 5,
  display_timezone: "America/New_York",
  session_open_display: "17:00",
  session_minutes: 1439,
  currency_symbol: "",
};

it("formats forex prices and minutes from the market profile", () => {
  configureDisplay(FOREX);
  expect(fmtPrice(1.085432)).toBe("1.08543");
  expect(minuteLabel(0)).toBe("17:00");
  expect(minuteLabel(7 * 60)).toBe("00:00");
  expect(sessionMinutes()).toBe(1439);
  expect(axisTicks().slice(0, 3)).toEqual([240, 480, 720]);
});

it("shows clock times in the display time zone, following DST", () => {
  configureDisplay(FOREX);
  expect(fmtTimeIST("2026-07-01T21:00:00Z")).toBe("17:00"); // EDT
  expect(fmtTimeIST("2026-01-05T22:00:00Z")).toBe("17:00"); // EST
});

it("keeps NSE formatting by default", () => {
  expect(fmtPrice(838.9)).toBe("838.90");
  expect(fmtPrice(1520.4)).toBe("1,520.40");
  expect(minuteLabel(0)).toBe("09:15");
  expect(sessionMinutes()).toBe(375);
  expect(axisTicks()).toEqual([45, 105, 165, 225, 285, 345]);
});

it("labels market-time strings truthfully per profile", () => {
  expect(marketMinuteDisplay("09:16")).toBe("09:16");
  expect(DIMENSION_LABELS.time_bucket).toBe("Formation time (IST)");
  expect(chartPriceFormat()).toEqual({ type: "price", precision: 2, minMove: 0.01 });
  configureDisplay(FOREX);
  expect(marketMinuteDisplay("00:30")).toBe("17:30");
  expect(marketMinuteDisplay("07:00")).toBe("00:00");
  expect(DIMENSION_LABELS.time_bucket).toBe("Formation time (market time)");
});

it("words the universe and the first-board wait from the market profile", async () => {
  const { universeText, firstBoardWaiting } = await import("./format");
  expect(universeText(29)).toBe("29 F&O stocks");
  expect(firstBoardWaiting()).toBe(
    "Waiting for the first board. On a trading day it appears shortly after 09:16 IST, once the first 1-minute candle has closed.",
  );
  configureDisplay(FOREX);
  expect(universeText(29)).toBe("29 pairs");
  expect(firstBoardWaiting()).toBe(
    "Waiting for the first board. On a trading day it appears shortly after 17:01 ET, once the first 1-minute candle has closed.",
  );
});
