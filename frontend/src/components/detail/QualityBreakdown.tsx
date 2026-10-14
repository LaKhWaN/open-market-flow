import type { Quality } from "../../api/types";
import { QUALITY_COMPONENT_TEXT } from "../../lib/labels";

const pct = (v: number) => `${Math.round(v * 100)}%`;

export function QualityBreakdown({ quality }: { quality: Quality }) {
  return (
    <table className="w-full text-xs" aria-label={`Setup-quality score ${quality.total.toFixed(1)} out of 100, by component`}>
      <thead className="text-slate-400">
        <tr>
          <th scope="col" className="py-1 text-left font-normal">Component</th>
          <th scope="col" className="py-1 text-right font-normal">Value</th>
          <th scope="col" className="py-1 text-right font-normal">Weight</th>
          <th scope="col" className="py-1 text-right font-normal">Points</th>
        </tr>
      </thead>
      <tbody>
        {quality.components.map((c) => (
          <tr key={c.name} className="border-t border-slate-800/70 align-top">
            <th scope="row" className="py-1 text-left font-normal">
              <span className="block">{QUALITY_COMPONENT_TEXT[c.name]}</span>
              <span aria-hidden="true" className="mt-1 block h-1.5 w-full max-w-40 rounded bg-slate-800">
                <span className="block h-full rounded bg-sky-500" style={{ width: pct(c.value) }} />
              </span>
              <span className="mt-0.5 block text-[11px] text-slate-500">{c.note}</span>
            </th>
            <td className="py-1 text-right tabular-nums">{pct(c.value)}</td>
            <td className="py-1 text-right tabular-nums">{pct(c.weight)}</td>
            <td className="py-1 text-right tabular-nums">{c.contribution.toFixed(1)}</td>
          </tr>
        ))}
      </tbody>
      <tfoot>
        <tr className="border-t border-slate-700 font-semibold">
          <th scope="row" colSpan={3} className="py-1 text-left">
            Total (sum of weight × value × 100)
          </th>
          <td className="py-1 text-right tabular-nums">{quality.total.toFixed(1)}</td>
        </tr>
      </tfoot>
    </table>
  );
}
