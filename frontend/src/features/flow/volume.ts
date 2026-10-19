import type { FlowStock } from "./types";

/** True when the stock's volume-at-price bins exist and are all zero. */
export const profileHasNoVolume = (s: FlowStock): boolean => s.profile.length > 0 && s.profile.every((b) => !(b.up + b.down > 0));

/** True when the stock has no volume at all: zero profile, no relative volume, no pace. Unknown (no profile yet) counts as having volume. */
export const stockHasNoVolume = (s: FlowStock): boolean => profileHasNoVolume(s) && !((s.relVolume ?? 0) > 0) && !((s.volPace ?? 0) > 0);

/** True when some profile has loaded and none of the stocks shows any volume. */
export const marketHasNoVolume = (stocks: readonly FlowStock[]): boolean =>
  stocks.some((s) => s.profile.length > 0) && stocks.every((s) => s.profile.length === 0 ? !((s.relVolume ?? 0) > 0) : stockHasNoVolume(s));
