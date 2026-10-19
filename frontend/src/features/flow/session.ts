import { displayProfile } from "../../lib/format";

/** Finished minutes in a regular session (NSE 09:15 -> 15:30 = 375). Chart x axes span this. */
export const sessionMinutes = (): number => displayProfile().session_minutes;

/** Minute indices for the chart's time labels: whole hours for a short session, every 4 h for a long one. */
export function axisTicks(): number[] {
  const [h = 0, m = 0] = displayProfile().session_open_display.split(":").map(Number);
  const step = sessionMinutes() <= 400 ? 60 : 240;
  const toWholeHour = (60 - ((h * 60 + m) % 60)) % 60;
  const out: number[] = [];
  for (let t = toWholeHour === 0 ? step : toWholeHour; t < sessionMinutes(); t += step) out.push(t);
  return out;
}
