import type { Breadth } from "../../api/types";
import { cx } from "../../lib/cx";

// eslint-disable-next-line react-refresh/only-export-components
export function leanText(majority: Breadth["majority"]): string {
  return majority === "up" ? "Leaning up" : majority === "down" ? "Leaning down" : "Mixed";
}

export function BreadthBar({ breadth }: { breadth: Breadth }) {
  const total = breadth.up + breadth.down + breadth.unchanged;
  const share = (n: number) => `${total === 0 ? 0 : Math.round((n / total) * 1000) / 10}%`;
  const leanClass =
    breadth.majority === "up" ? "text-bull" : breadth.majority === "down" ? "text-bear" : "text-chop";
  const stats: Array<[string, number]> = [
    ["Up", breadth.up],
    ["Down", breadth.down],
    ["Unchanged", breadth.unchanged],
    ["Bullish", breadth.bullish],
    ["Bearish", breadth.bearish],
    ["Choppy", breadth.choppy],
  ];
  return (
    <section aria-labelledby="breadth-h" className="rounded-lg border border-slate-800 p-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="breadth-h" className="text-sm font-semibold">
          Breadth
        </h2>
        <span className={cx("text-sm font-semibold", leanClass)}>{leanText(breadth.majority)}</span>
      </div>
      <div data-testid="breadth-bar" aria-hidden="true" className="mt-2 flex h-2.5 overflow-hidden rounded bg-slate-800">
        <div className="bg-bull" style={{ width: share(breadth.up) }} />
        <div className="bg-slate-500" style={{ width: share(breadth.unchanged) }} />
        <div className="bg-bear" style={{ width: share(breadth.down) }} />
      </div>
      <dl className="mt-2 grid grid-cols-3 gap-x-3 gap-y-1 text-xs sm:grid-cols-6">
        {stats.map(([label, value]) => (
          <div key={label} className="flex items-baseline justify-between gap-1 sm:block">
            <dt className="text-slate-400">{label}</dt>
            <dd className="font-semibold tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
