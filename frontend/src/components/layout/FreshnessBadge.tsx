import type { Freshness, StatusOut } from "../../api/types";
import { fmtDateIST } from "../../lib/format";
import { cx } from "../../lib/cx";

const STYLES: Record<Freshness | "CONNECTING", string> = {
  LIVE: "bg-emerald-500/15 text-emerald-300 ring-emerald-500/40",
  STALE: "bg-amber-500/15 text-amber-300 ring-amber-500/40",
  REPLAY: "bg-sky-500/15 text-sky-300 ring-sky-500/40",
  MARKET_CLOSED: "bg-slate-500/15 text-slate-300 ring-slate-500/40",
  HOLIDAY: "bg-slate-500/15 text-slate-300 ring-slate-500/40",
  CONNECTING: "bg-slate-500/15 text-slate-400 ring-slate-500/40",
};

/** A live board must not claim LIVE when the stream or polling is dead: show STALE instead. */
export function effectiveStatus(status: StatusOut | null, offline: boolean): StatusOut | null {
  if (status && offline && status.freshness === "LIVE") return { ...status, freshness: "STALE" };
  return status;
}

export function freshnessText(status: StatusOut | null): string {
  if (!status) return "CONNECTING";
  switch (status.freshness) {
    case "LIVE":
      return "LIVE";
    case "STALE":
      return "STALE";
    case "REPLAY":
      return status.replay ? `REPLAY ${fmtDateIST(status.replay.date)} ${status.replay.minute}` : "REPLAY";
    case "MARKET_CLOSED":
      return "MARKET CLOSED";
    case "HOLIDAY":
      return "HOLIDAY";
  }
}

export function FreshnessBadge({ status }: { status: StatusOut | null }) {
  const text = freshnessText(status);
  const key = status ? status.freshness : "CONNECTING";
  return (
    <span
      role="status"
      aria-live="polite"
      aria-label={`Data freshness: ${text}`}
      className={cx("inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-semibold ring-1", STYLES[key])}
    >
      {key === "LIVE" && <span aria-hidden="true" className="size-1.5 rounded-full bg-emerald-400 motion-safe:animate-pulse" />}
      {text}
    </span>
  );
}
