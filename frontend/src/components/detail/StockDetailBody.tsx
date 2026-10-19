import type { StockDetail } from "../../api/types";
import { cx } from "../../lib/cx";
import { DIRECTION_META } from "../../lib/labels";
import { ChartLegend } from "../charts/ChartLegend";
import { StockChart } from "../charts/StockChart";
import { levelItems, statItems, type StatItem } from "./detailModel";
import { QualityBreakdown } from "./QualityBreakdown";
import { fmtTimeIST, tzLabel, unitWord } from "../../lib/format";

function StatList({ items }: { items: StatItem[] }) {
  return (
    <dl className="grid grid-cols-1 gap-x-4 gap-y-1 text-sm sm:grid-cols-2">
      {items.map((it) => (
        <div key={it.label} className="flex justify-between gap-2 border-b border-slate-800/60 py-1">
          <dt className="text-slate-400">{it.label}</dt>
          <dd className="text-right tabular-nums">{it.value}</dd>
        </div>
      ))}
    </dl>
  );
}

interface Props {
  detail: StockDetail;
  interval: "1m" | "5m";
  onInterval: (interval: "1m" | "5m") => void;
  freshness: string;
}

export function StockDetailBody({ detail, interval, onInterval, freshness }: Props) {
  const board = detail.board ? DIRECTION_META[detail.board] : null;
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        {board ? (
          <span className={cx("font-semibold", board.textClass)}>
            {board.glyph} {board.label} board #{detail.board_rank}
          </span>
        ) : (
          <span className="text-slate-400">Not on a board this minute</span>
        )}
        <div role="group" aria-label="Chart interval" className="flex overflow-hidden rounded border border-slate-700">
          {(
            [
              ["5m", "5 min"],
              ["1m", "1 min"],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              type="button"
              aria-pressed={interval === value}
              onClick={() => onInterval(value)}
              className={cx("px-2 py-1", interval === value ? "bg-slate-700 text-white" : "text-slate-300 hover:bg-slate-800")}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <StockChart detail={detail} interval={interval} />
      <ChartLegend />

      <section aria-labelledby="why-h">
        <h3 id="why-h" className="mb-1 text-sm font-semibold">
          Why it&apos;s here
        </h3>
        {detail.why.length > 0 ? (
          <ul className="list-disc space-y-1 pl-5 text-sm text-slate-200">
            {detail.why.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-slate-400">No rule-based notes for this {unitWord()} this minute.</p>
        )}
      </section>

      <section aria-labelledby="stats-h">
        <h3 id="stats-h" className="mb-1 text-sm font-semibold">
          Stats
        </h3>
        <StatList items={statItems(detail)} />
      </section>

      <section aria-labelledby="levels-h">
        <h3 id="levels-h" className="mb-1 text-sm font-semibold">
          Reference levels
        </h3>
        <StatList items={levelItems(detail)} />
        <p className="mt-1 text-[11px] text-slate-500">
          Levels are rule outputs for chart analysis. Room-to-risk is shown as a number only.
        </p>
      </section>

      <section aria-labelledby="quality-h">
        <h3 id="quality-h" className="mb-1 text-sm font-semibold">
          Setup quality
        </h3>
        {detail.quality ? (
          <QualityBreakdown quality={detail.quality} />
        ) : (
          <p className="text-sm text-slate-400">Setup quality is computed only for {unitWord()}s on a board.</p>
        )}
      </section>

      <p className="text-xs text-slate-500">
        Data as of {fmtTimeIST(detail.as_of)} {tzLabel()} · {freshness}
      </p>
    </div>
  );
}
