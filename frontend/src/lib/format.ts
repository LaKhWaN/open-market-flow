import type { MarketOut } from "../api/types";

const DASH = "—";

const NSE_PROFILE: MarketOut = {
  kind: "nse",
  broker: "upstox",
  price_digits: 2,
  display_timezone: "Asia/Kolkata",
  session_open_display: "09:15",
  session_minutes: 375,
  currency_symbol: "₹",
};

// One place for every market-dependent display rule. NSE until configureDisplay() is given /api/market.
let profile: MarketOut = NSE_PROFILE;
let timeFmt: Intl.DateTimeFormat;
let timeSecFmt: Intl.DateTimeFormat;
let dateFmt: Intl.DateTimeFormat;
let dayKeyFmt: Intl.DateTimeFormat;
let offsetFmt: Intl.DateTimeFormat;
let priceFmt: Intl.NumberFormat;

export function configureDisplay(m: MarketOut): void {
  profile = m;
  const timeZone = m.display_timezone;
  timeFmt = new Intl.DateTimeFormat("en-GB", { timeZone, hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  timeSecFmt = new Intl.DateTimeFormat("en-GB", { timeZone, hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" });
  dateFmt = new Intl.DateTimeFormat("en-GB", { timeZone, day: "numeric", month: "short", year: "numeric" });
  dayKeyFmt = new Intl.DateTimeFormat("en-CA", { timeZone });
  offsetFmt = new Intl.DateTimeFormat("en-US", {
    timeZone,
    hourCycle: "h23",
    year: "numeric",
    month: "numeric",
    day: "numeric",
    hour: "numeric",
    minute: "numeric",
    second: "numeric",
  });
  priceFmt = new Intl.NumberFormat(m.kind === "nse" ? "en-IN" : "en-US", {
    minimumFractionDigits: m.price_digits,
    maximumFractionDigits: m.price_digits,
  });
}

export const resetDisplay = (): void => configureDisplay(NSE_PROFILE);
export const displayProfile = (): MarketOut => profile;
export const currencySymbol = (): string => profile.currency_symbol;
/** Short zone name for labels after a clock time. */
export const tzLabel = (): string => (profile.display_timezone === "Asia/Kolkata" ? "IST" : profile.display_timezone === "America/New_York" ? "ET" : profile.display_timezone);
resetDisplay();

/** "29 F&O stocks" for NSE, "29 pairs" for forex. */
export const universeText = (n: number): string => (profile.kind === "nse" ? `${n} F&O stocks` : `${n} pairs`);
/** "stock" for NSE, "pair" for forex (add your own plural). */
export const unitWord = (): string => (profile.kind === "nse" ? "stock" : "pair");

/** Waiting text before the first board: the session open plus one minute (the first candle closing), in the display zone. */
export function firstBoardWaiting(): string {
  const [h = 0, m = 0] = profile.session_open_display.split(":").map(Number);
  const t = (h * 60 + m + 1) % (24 * 60);
  const clock = `${String(Math.floor(t / 60)).padStart(2, "0")}:${String(t % 60).padStart(2, "0")}`;
  return `Waiting for the first board. On a trading day it appears shortly after ${clock} ${tzLabel()}, once the first 1-minute candle has closed.`;
}

/** Label for "HH:MM" strings the backend sends in market time (IST for NSE, FX = New York + 7 h for forex). */
export const marketTzLabel = (): string => (profile.kind === "nse" ? tzLabel() : "market time");

/** A market-time "HH:MM" shown in the display zone: unchanged for NSE, minus the 7 h FX shift for forex. */
export function marketMinuteDisplay(hhmm: string): string {
  if (profile.kind === "nse") return hhmm;
  const [h = 0, m = 0] = hhmm.split(":").map(Number);
  const t = (h * 60 + m - 7 * 60 + 24 * 60) % (24 * 60);
  return `${String(Math.floor(t / 60)).padStart(2, "0")}:${String(t % 60).padStart(2, "0")}`;
}

/** lightweight-charts priceFormat for the current market (NSE: precision 2, minMove 0.01). */
export const chartPriceFormat = () => ({
  type: "price" as const,
  precision: profile.price_digits,
  minMove: 10 ** -profile.price_digits,
});

/** Display-timezone UTC offset (seconds) at an instant; follows DST, unlike a fixed constant. */
export function displayOffsetSeconds(epochSeconds: number): number {
  const p: Record<string, number> = {};
  for (const part of offsetFmt.formatToParts(new Date(epochSeconds * 1000))) {
    if (part.type !== "literal") p[part.type] = Number(part.value);
  }
  const wall = Date.UTC(p.year ?? 0, (p.month ?? 1) - 1, p.day, p.hour, p.minute, p.second) / 1000;
  return wall - Math.floor(epochSeconds);
}

/** Today's calendar date ("YYYY-MM-DD") in the display timezone. */
export const todayInDisplayTz = (): string => dayKeyFmt.format(new Date());

function round(v: number, digits: number): number {
  const f = 10 ** digits;
  // "+ 0" turns -0 into 0 so we never print "-0.00".
  return Math.round(v * f) / f + 0;
}

export function fmtPrice(v: number | null | undefined): string {
  return v == null ? DASH : priceFmt.format(v);
}

export function fmtSigned(v: number | null | undefined, digits = 2): string {
  if (v == null) return DASH;
  const r = round(v, digits);
  return `${r > 0 ? "+" : ""}${r.toFixed(digits)}`;
}

export function fmtPct(v: number | null | undefined): string {
  return v == null ? DASH : `${fmtSigned(v, 2)}%`;
}

export function fmtRatio(v: number | null | undefined, digits = 2): string {
  return v == null ? DASH : round(v, digits).toFixed(digits);
}

export function fmtTimeIST(iso: string | null | undefined, withSeconds = false): string {
  if (!iso) return DASH;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return DASH;
  return (withSeconds ? timeSecFmt : timeFmt).format(d);
}

/** Accepts "YYYY-MM-DD" (treated as that calendar day) or a full ISO datetime (converted to the display time zone). */
export function fmtDateIST(value: string | null | undefined): string {
  if (!value) return DASH;
  const d = /^\d{4}-\d{2}-\d{2}$/.test(value) ? new Date(`${value}T12:00:00Z`) : new Date(value);
  if (Number.isNaN(d.getTime())) return DASH;
  return dateFmt.format(d);
}
