export function toMinutes(hhmm: string): number {
  const m = /^(\d{2}):(\d{2})$/.exec(hhmm);
  if (!m) throw new Error(`Invalid minute "${hhmm}" (expected HH:MM)`);
  return Number(m[1]) * 60 + Number(m[2]);
}

export function fromMinutes(total: number): string {
  const h = Math.floor(total / 60);
  const m = total % 60;
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
}

/** Inclusive list of HH:MM minutes from first to last. */
export function minuteRange(first: string, last: string): string[] {
  const out: string[] = [];
  for (let t = toMinutes(first); t <= toMinutes(last); t += 1) out.push(fromMinutes(t));
  return out;
}
