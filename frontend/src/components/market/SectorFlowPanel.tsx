import type { SectorFlow } from "../../api/types";
import { cx } from "../../lib/cx";
import { fmtPct, fmtSigned, unitWord } from "../../lib/format";

function names(list: SectorFlow[]): string {
  return list.length === 0 ? "none" : list.map((s) => s.sector).join(", ");
}

export function SectorFlowPanel({ sectors }: { sectors: SectorFlow[] }) {
  const sorted = [...sectors].sort((a, b) => a.rank - b.rank);
  const leading = sorted.filter((s) => s.tag === "leading");
  const lagging = sorted.filter((s) => s.tag === "lagging");
  return (
    <section aria-labelledby="sectors-h" className="rounded-lg border border-slate-800 p-3">
      <h2 id="sectors-h" className="text-sm font-semibold">
        Sector flow
      </h2>
      <p className="mt-1 text-xs text-slate-300">
        Leading: {names(leading)} · Lagging: {names(lagging)}
      </p>
      <div className="mt-2 max-h-80 overflow-y-auto">
        <table className="w-full text-xs">
          <caption className="sr-only">Sectors ranked by average signed strength of their {unitWord() === "stock" ? "F&O stocks" : "pairs"}</caption>
          <thead className="text-slate-400">
            <tr>
              <th scope="col" className="py-1 text-left font-normal">#</th>
              <th scope="col" className="py-1 text-left font-normal">Sector</th>
              <th scope="col" className="py-1 text-right font-normal">Score</th>
              <th scope="col" className="py-1 text-right font-normal">Avg % chg</th>
              <th scope="col" className="py-1 text-right font-normal">{unitWord() === "stock" ? "Stocks" : "Pairs"}</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((s) => (
              <tr key={s.sector} className="border-t border-slate-800/70">
                <td className="py-1 tabular-nums text-slate-400">{s.rank}</td>
                <td className="py-1">
                  {s.sector}
                  {s.tag !== "neutral" && (
                    <span
                      className={cx(
                        "ml-1 rounded px-1 text-[10px] uppercase",
                        s.tag === "leading" ? "bg-emerald-500/15 text-bull" : "bg-red-500/15 text-bear",
                      )}
                    >
                      {s.tag === "leading" ? "Leading" : "Lagging"}
                    </span>
                  )}
                </td>
                <td className={cx("py-1 text-right tabular-nums", s.score > 0 ? "text-bull" : s.score < 0 ? "text-bear" : "")}>
                  {fmtSigned(s.score)}
                </td>
                <td className="py-1 text-right tabular-nums">{fmtPct(s.avg_pct_change)}</td>
                <td className="py-1 text-right tabular-nums">{s.count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
