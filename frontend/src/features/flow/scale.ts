/**
 * Bar length (0-1) relative to the 90th percentile of `values`, capped at 1, so a single outlier (a stock
 * trading 20x its normal volume) doesn't shrink every other bar to nothing.
 */
export function barScale(values: readonly (number | null)[]): (v: number | null) => number {
  const sorted = values.filter((v): v is number => v != null && v > 0).sort((a, b) => a - b);
  if (sorted.length === 0) return () => 0;
  const ref = sorted[Math.max(0, Math.ceil(sorted.length * 0.9) - 1)];
  return (v) => (v == null || v <= 0 ? 0 : Math.min(1, v / ref));
}
