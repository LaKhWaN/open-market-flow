export interface DayCell {
  /** YYYY-MM-DD */
  date: string;
  inMonth: boolean;
  /** Net P&L of closed trades that day; null when there were none (or the day is outside the month). */
  pnl: number | null;
  trades: number;
}

const iso = (d: Date) => d.toISOString().slice(0, 10);

/** Weeks (Monday first) covering `month` (1-12) of `year`, with P&L from `byDay`. Dates are UTC calendar days. */
export function monthGrid(year: number, month: number, byDay: { day: string; pnl: number; trades: number }[]): DayCell[][] {
  const pnl = new Map(byDay.map((d) => [d.day, d]));
  const first = new Date(Date.UTC(year, month - 1, 1));
  const start = new Date(first);
  start.setUTCDate(1 - ((first.getUTCDay() + 6) % 7));
  const last = new Date(Date.UTC(year, month, 0));
  const weeks: DayCell[][] = [];
  for (const d = new Date(start); d <= last || weeks.at(-1)?.length !== 7; d.setUTCDate(d.getUTCDate() + 1)) {
    if (!weeks.length || weeks[weeks.length - 1].length === 7) {
      if (d > last) break;
      weeks.push([]);
    }
    const key = iso(d);
    const inMonth = d.getUTCMonth() === month - 1;
    const hit = inMonth ? pnl.get(key) : undefined;
    weeks[weeks.length - 1].push({ date: key, inMonth, pnl: hit ? hit.pnl : null, trades: hit ? hit.trades : 0 });
  }
  return weeks;
}

export function shiftMonth(year: number, month: number, by: number): [number, number] {
  const m = year * 12 + (month - 1) + by;
  return [Math.floor(m / 12), (m % 12) + 1];
}
