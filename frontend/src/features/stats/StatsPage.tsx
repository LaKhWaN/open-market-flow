import { useCallback, useEffect, useState } from "react";
import { getJson } from "../../api/client";
import type { ZoneStatsOut, ZoneStatsRow } from "../../api/types";
import { HoldRateChart } from "./HoldRateChart";
import { DIMENSION_LABELS, keyLabel, pct } from "./labels";

const DIMENSION_ORDER = ["all", "direction", "time_bucket", "displacement", "on_board", "sector"] as const;

function statsUrl(from: string, to: string): string {
  const query = new URLSearchParams();
  if (from) query.set("from", from);
  if (to) query.set("to", to);
  const text = query.toString();
  return text ? `/api/stats/zones?${text}` : "/api/stats/zones";
}

export function StatsPage() {
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [data, setData] = useState<ZoneStatsOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(async (rangeFrom: string, rangeTo: string) => {
    setLoading(true);
    setError(null);
    try {
      const result = await getJson<ZoneStatsOut>(statsUrl(rangeFrom, rangeTo));
      setData(result);
      setFrom(result.from_date);
      setTo(result.to_date);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load("", "");
  }, [load]);

  return (
    <main className="mx-auto max-w-5xl space-y-6 px-4 py-6">
      <header className="space-y-1">
        <h1 className="text-xl font-semibold">Zone statistics</h1>
        <p className="text-sm text-slate-600 dark:text-slate-300">
          How order-block zones behaved in your own recorded sessions.
        </p>
      </header>
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          void load(from, to);
        }}
      >
        <label className="flex flex-col text-sm">
          From
          <input type="date" value={from} onChange={(e) => setFrom(e.target.value)} className="rounded border px-2 py-1" />
        </label>
        <label className="flex flex-col text-sm">
          To
          <input type="date" value={to} onChange={(e) => setTo(e.target.value)} className="rounded border px-2 py-1" />
        </label>
        <button type="submit" disabled={loading} className="rounded border px-3 py-1 text-sm">
          {loading ? "Loading…" : "Update"}
        </button>
      </form>
      {error && (
        <p role="alert" className="text-sm text-red-700 dark:text-red-400">
          {error}
        </p>
      )}
      {data && <StatsBody data={data} />}
    </main>
  );
}

function StatsBody({ data }: { data: ZoneStatsOut }) {
  return (
    <>
      {data.sessions === 0 ? (
        <p className="text-sm">
          No complete recorded sessions in this range. Sessions are recorded while the app runs during market hours.
        </p>
      ) : (
        <>
          <p className="text-sm font-medium">{`${data.sessions} sessions · ${data.zones} zones`}</p>
          <p className="text-sm text-slate-600 dark:text-slate-300">{data.note}</p>
          {DIMENSION_ORDER.map((dimension) => {
            const rows = data.rows.filter((r) => r.dimension === dimension);
            if (rows.length === 0) return null;
            const title = DIMENSION_LABELS[dimension];
            return (
              <section key={dimension} className="space-y-2">
                <h2 className="text-lg font-semibold">{title}</h2>
                {dimension !== "all" && <HoldRateChart rows={rows.filter((r) => r.sufficient)} title={title} />}
                <StatsTable rows={rows} minSample={data.min_sample} title={title} />
              </section>
            );
          })}
        </>
      )}
      {data.skipped.length > 0 && (
        <section className="space-y-1">
          <h2 className="text-lg font-semibold">Skipped days</h2>
          <ul className="list-disc pl-5 text-sm">
            {data.skipped.map((s) => (
              <li key={s.session_date}>{`${s.session_date}: ${s.reason}`}</li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

function rateCell(row: ZoneStatsRow, minSample: number): string {
  if (!row.sufficient) return `Insufficient data (${row.resolved} of ${minSample})`;
  return `${pct(row.hold_rate)} (${pct(row.ci_low)}–${pct(row.ci_high)})`;
}

function StatsTable({ rows, minSample, title }: { rows: ZoneStatsRow[]; minSample: number; title: string }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm" aria-label={title}>
        <thead>
          <tr className="text-left">
            <th scope="col">Group</th>
            <th scope="col">Zones</th>
            <th scope="col">Held</th>
            <th scope="col">Invalidated</th>
            <th scope="col">Untested</th>
            <th scope="col">Hold rate (95% interval)</th>
            <th scope="col">Median minutes to invalidation</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.key}>
              <th scope="row" className="text-left font-normal">
                {keyLabel(row.dimension, row.key)}
              </th>
              <td>{row.zones}</td>
              <td>{row.held}</td>
              <td>{row.invalidated}</td>
              <td>{row.untested}</td>
              <td>{rateCell(row, minSample)}</td>
              <td>{row.median_minutes_to_invalidation ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
