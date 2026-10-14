import { type FormEvent, useCallback, useEffect, useState } from "react";
import { ApiError, getJson } from "../../api/client";
import type { JournalOut, JournalTrade, JournalTradeIn } from "../../api/types";
import { cx } from "../../lib/cx";
import { monthGrid, shiftMonth } from "./calendar";

const money = (v: number) => `${v > 0 ? "+" : ""}${v.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const todayIST = () => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata" }).format(new Date());

async function send(method: "POST" | "PUT" | "DELETE", path: string, body?: unknown): Promise<void> {
  const res = await fetch(path, {
    method,
    headers: { Accept: "application/json", "Content-Type": "application/json", "X-OMF-Request": "1" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    let detail = res.statusText || `HTTP ${res.status}`;
    try {
      const b = (await res.json()) as { detail?: unknown };
      if (typeof b.detail === "string") detail = b.detail;
      else if (Array.isArray(b.detail)) detail = "Check the highlighted values: " + b.detail.map((d: { loc?: unknown[] }) => String(d.loc?.at(-1))).join(", ");
    } catch {
      // not JSON
    }
    throw new ApiError(res.status, detail);
  }
}

interface Draft {
  trade_date: string;
  symbol: string;
  side: "long" | "short";
  qty: string;
  entry: string;
  exit: string;
  tag: string;
  note: string;
}

const emptyDraft = (date: string): Draft => ({ trade_date: date, symbol: "", side: "long", qty: "", entry: "", exit: "", tag: "", note: "" });

const toDraft = (t: JournalTrade): Draft => ({
  trade_date: t.trade_date,
  symbol: t.symbol,
  side: t.side,
  qty: String(t.qty),
  entry: String(t.entry),
  exit: t.exit == null ? "" : String(t.exit),
  tag: t.tag ?? "",
  note: t.note,
});

const fromDraft = (d: Draft): JournalTradeIn => ({
  trade_date: d.trade_date,
  symbol: d.symbol.trim().toUpperCase(),
  side: d.side,
  qty: Number(d.qty),
  entry: Number(d.entry),
  exit: d.exit.trim() === "" ? null : Number(d.exit),
  tag: d.tag.trim() || null,
  note: d.note.trim(),
});

/** `/journal`: your own trades, kept on this machine, with P&L by trade and a monthly calendar. */
export function JournalPage({ today = todayIST() }: { today?: string }) {
  const [filters, setFilters] = useState({ tag: "", from: "", to: "" });
  const [data, setData] = useState<JournalOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft>(() => emptyDraft(today));
  const [editing, setEditing] = useState<number | null>(null);
  const [confirming, setConfirming] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [month, setMonth] = useState<[number, number]>(() => [Number(today.slice(0, 4)), Number(today.slice(5, 7))]);

  const query = new URLSearchParams(Object.entries(filters).filter(([, v]) => v)).toString();
  const url = `/api/journal${query ? `?${query}` : ""}`;

  const reload = useCallback(() => {
    getJson<JournalOut>(url).then(
      (body) => {
        setData(body);
        setError(null);
      },
      (e: unknown) => setError(e instanceof Error ? e.message : String(e)),
    );
  }, [url]);

  useEffect(() => {
    reload();
  }, [reload]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      if (editing === null) await send("POST", "/api/journal", fromDraft(draft));
      else await send("PUT", `/api/journal/${editing}`, fromDraft(draft));
      setDraft(emptyDraft(today));
      setEditing(null);
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const remove = async (id: number) => {
    setConfirming(null);
    try {
      await send("DELETE", `/api/journal/${id}`);
      if (editing === id) {
        setEditing(null);
        setDraft(emptyDraft(today));
      }
      reload();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const set = (k: keyof Draft) => (e: { target: { value: string } }) => setDraft((d) => ({ ...d, [k]: e.target.value }));
  const s = data?.summary;
  const weeks = monthGrid(month[0], month[1], data?.by_day ?? []);
  const maxAbs = Math.max(1, ...(data?.by_day ?? []).map((d) => Math.abs(d.pnl)));
  const input = "rounded border border-slate-700 bg-slate-900 px-2 py-1 text-sm";

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h1 className="text-xl font-semibold">Journal</h1>
        <p className="text-sm text-slate-400">Your own trades, stored only on this machine. P&L counts closed trades.</p>
      </div>
      {error && (
        <p role="alert" className="rounded border border-amber-500/40 bg-amber-500/10 p-3 text-sm text-amber-200">
          {error}
        </p>
      )}

      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col text-xs text-slate-400">
          Tag
          <select value={filters.tag} onChange={(e) => setFilters((f) => ({ ...f, tag: e.target.value }))} className={input}>
            <option value="">All</option>
            {(data?.tags ?? []).map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col text-xs text-slate-400">
          From
          <input type="date" value={filters.from} onChange={(e) => setFilters((f) => ({ ...f, from: e.target.value }))} className={input} />
        </label>
        <label className="flex flex-col text-xs text-slate-400">
          To
          <input type="date" value={filters.to} onChange={(e) => setFilters((f) => ({ ...f, to: e.target.value }))} className={input} />
        </label>
      </div>

      <section aria-label="Summary" className="grid grid-cols-2 gap-3 sm:grid-cols-5">
        {[
          ["Trades", s ? String(s.trades) : "—"],
          ["Closed", s ? String(s.closed) : "—"],
          ["Wins / losses", s ? `${s.wins} / ${s.losses}` : "—"],
          ["Win rate", s?.win_rate == null ? "—" : `${Math.round(s.win_rate * 100)}%`],
          ["Net P&L", s ? money(s.net_pnl) : "—"],
        ].map(([label, value]) => (
          <div key={label} className="rounded-lg border border-slate-800 p-3">
            <div className="text-xs text-slate-400">{label}</div>
            <div className={cx("text-lg font-semibold tabular-nums", label === "Net P&L" && s && (s.net_pnl >= 0 ? "text-emerald-300" : "text-red-400"))}>{value}</div>
          </div>
        ))}
      </section>

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
        <section aria-label="P&L calendar" className="rounded-lg border border-slate-800 p-3">
          <div className="mb-2 flex items-center justify-between">
            <button type="button" className="rounded border border-slate-700 px-2 py-0.5 text-sm" onClick={() => setMonth(([y, m]) => shiftMonth(y, m, -1))} aria-label="Previous month">
              ←
            </button>
            <h2 className="text-sm font-semibold">{`${MONTHS[month[1] - 1]} ${month[0]}`}</h2>
            <button type="button" className="rounded border border-slate-700 px-2 py-0.5 text-sm" onClick={() => setMonth(([y, m]) => shiftMonth(y, m, 1))} aria-label="Next month">
              →
            </button>
          </div>
          <div role="grid" aria-label={`P&L by day, ${MONTHS[month[1] - 1]} ${month[0]}`} className="grid gap-1">
            <div role="row" className="grid grid-cols-7 gap-1 text-center text-[10px] text-slate-500">
              {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => (
                <span key={d} role="columnheader">
                  {d}
                </span>
              ))}
            </div>
            {weeks.map((week) => (
              <div key={week[0].date} role="row" className="grid grid-cols-7 gap-1">
                {week.map((c) => {
                  const day = Number(c.date.slice(8));
                  const label = `${day} ${MONTHS[Number(c.date.slice(5, 7)) - 1]}${c.pnl == null ? "" : `: ${money(c.pnl)} (${c.trades} trade${c.trades === 1 ? "" : "s"})`}`;
                  const strength = c.pnl == null ? 0 : 0.25 + 0.75 * (Math.abs(c.pnl) / maxAbs);
                  return (
                    <div
                      key={c.date}
                      role="gridcell"
                      aria-label={label}
                      title={label}
                      className={cx("flex h-12 flex-col justify-between rounded p-1 text-[10px]", c.inMonth ? "text-slate-300" : "text-slate-600")}
                      style={{
                        background:
                          c.pnl == null ? "transparent" : `color-mix(in srgb, ${c.pnl >= 0 ? "var(--color-bull)" : "var(--color-bear)"} ${Math.round(strength * 60)}%, transparent)`,
                        border: "1px solid var(--color-slate-800)",
                      }}
                    >
                      <span>{day}</span>
                      {c.pnl != null && <span className="tabular-nums font-semibold">{money(c.pnl)}</span>}
                    </div>
                  );
                })}
              </div>
            ))}
          </div>
        </section>

        <form aria-label={editing === null ? "Add trade" : "Edit trade"} onSubmit={(e) => void submit(e)} className="space-y-2 rounded-lg border border-slate-800 p-3">
          <h2 className="text-sm font-semibold">{editing === null ? "Add trade" : "Edit trade"}</h2>
          <div className="grid grid-cols-2 gap-2">
            <label className="flex flex-col text-xs text-slate-400">
              Date
              <input type="date" required value={draft.trade_date} onChange={set("trade_date")} className={input} />
            </label>
            <label className="flex flex-col text-xs text-slate-400">
              Symbol
              <input required value={draft.symbol} onChange={set("symbol")} className={cx(input, "uppercase")} maxLength={30} />
            </label>
            <label className="flex flex-col text-xs text-slate-400">
              Side
              <select value={draft.side} onChange={set("side")} className={input}>
                <option value="long">Long</option>
                <option value="short">Short</option>
              </select>
            </label>
            <label className="flex flex-col text-xs text-slate-400">
              Qty
              <input type="number" required min={1} step={1} value={draft.qty} onChange={set("qty")} className={input} />
            </label>
            <label className="flex flex-col text-xs text-slate-400">
              Entry
              <input type="number" required min={0} step="any" value={draft.entry} onChange={set("entry")} className={input} />
            </label>
            <label className="flex flex-col text-xs text-slate-400">
              Exit
              <input type="number" min={0} step="any" value={draft.exit} onChange={set("exit")} className={input} placeholder="open" />
            </label>
          </div>
          <label className="flex flex-col text-xs text-slate-400">
            Setup tag
            <input value={draft.tag} onChange={set("tag")} className={input} maxLength={40} list="journal-tags" placeholder="e.g. zone retest" />
            <datalist id="journal-tags">
              {(data?.tags ?? []).map((t) => (
                <option key={t} value={t} />
              ))}
            </datalist>
          </label>
          <label className="flex flex-col text-xs text-slate-400">
            Note
            <textarea value={draft.note} onChange={set("note")} className={input} rows={2} maxLength={2000} />
          </label>
          <div className="flex gap-2">
            <button type="submit" disabled={busy} className="rounded border border-slate-600 bg-slate-800 px-3 py-1 text-sm">
              {editing === null ? "Add trade" : "Save changes"}
            </button>
            {editing !== null && (
              <button
                type="button"
                className="rounded border border-slate-700 px-3 py-1 text-sm"
                onClick={() => {
                  setEditing(null);
                  setDraft(emptyDraft(today));
                }}
              >
                Cancel
              </button>
            )}
          </div>
        </form>
      </div>

      <div className="overflow-x-auto rounded-lg border border-slate-800">
        <table className="w-full text-sm">
          <caption className="sr-only">Trades</caption>
          <thead className="text-xs text-slate-400">
            <tr>
              {["Date", "Symbol", "Side", "Qty", "Entry", "Exit", "P&L", "Tag", "Note", ""].map((h) => (
                <th key={h} scope="col" className="px-2 py-2 text-left font-medium">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(data?.trades ?? []).map((t) => (
              <tr key={t.id} className="border-t border-slate-800">
                <td className="px-2 py-1.5 tabular-nums">{t.trade_date}</td>
                <th scope="row" className="px-2 py-1.5 text-left font-semibold">
                  {t.symbol}
                </th>
                <td className="px-2 py-1.5">{t.side === "long" ? "Long" : "Short"}</td>
                <td className="px-2 py-1.5 tabular-nums">{t.qty}</td>
                <td className="px-2 py-1.5 tabular-nums">{t.entry}</td>
                <td className="px-2 py-1.5 tabular-nums">{t.exit ?? "open"}</td>
                <td className={cx("px-2 py-1.5 tabular-nums", t.pnl == null ? "text-slate-500" : t.pnl >= 0 ? "text-emerald-300" : "text-red-400")}>
                  {t.pnl == null ? "—" : money(t.pnl)}
                </td>
                <td className="px-2 py-1.5">{t.tag ?? ""}</td>
                <td className="max-w-[16rem] truncate px-2 py-1.5 text-slate-400" title={t.note}>
                  {t.note}
                </td>
                <td className="whitespace-nowrap px-2 py-1.5 text-right">
                  <button
                    type="button"
                    className="mr-2 underline"
                    onClick={() => {
                      setEditing(t.id);
                      setDraft(toDraft(t));
                    }}
                  >
                    Edit
                  </button>
                  {confirming === t.id ? (
                    <button type="button" className="text-red-400 underline" onClick={() => void remove(t.id)}>
                      Confirm delete
                    </button>
                  ) : (
                    <button type="button" className="underline" onClick={() => setConfirming(t.id)}>
                      Delete
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {data && data.trades.length === 0 && <p className="p-4 text-center text-sm text-slate-400">No trades yet. Add one above.</p>}
      </div>
    </div>
  );
}
