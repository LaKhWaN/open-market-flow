const IST = "Asia/Kolkata";
const DASH = "—";

const timeFmt = new Intl.DateTimeFormat("en-GB", { timeZone: IST, hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const timeSecFmt = new Intl.DateTimeFormat("en-GB", {
  timeZone: IST,
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hourCycle: "h23",
});
const dateFmt = new Intl.DateTimeFormat("en-GB", { timeZone: IST, day: "numeric", month: "short", year: "numeric" });
const priceFmt = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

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

/** Accepts "YYYY-MM-DD" (treated as that calendar day) or a full ISO datetime (converted to IST). */
export function fmtDateIST(value: string | null | undefined): string {
  if (!value) return DASH;
  const d = /^\d{4}-\d{2}-\d{2}$/.test(value) ? new Date(`${value}T12:00:00+05:30`) : new Date(value);
  if (Number.isNaN(d.getTime())) return DASH;
  return dateFmt.format(d);
}
