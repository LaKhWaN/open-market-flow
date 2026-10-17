import { Link } from "react-router";
import { Overview } from "../components/overview/Overview";
import { ReplayControls } from "../components/replay/ReplayControls";
import { useReplayControl } from "../hooks/useReplayControl";

export function ReplayPage() {
  const { sessions, replay, busy, error, onStart, onControl } = useReplayControl();
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h1 className="text-xl font-semibold">Replay</h1>
        <p className="text-sm text-slate-400">
          Rebuilds the board minute by minute from a session recorded on this machine, exactly as it looked live.
        </p>
        <Link to="/flow?source=replay" className="text-sm underline">
          Watch it on the flow board →
        </Link>
      </div>
      {error && (
        <p role="alert" className="rounded border border-amber-500/40 bg-amber-500/10 p-3 text-sm text-amber-200">
          {error}
        </p>
      )}
      {sessions === null ? (
        <p className="text-sm text-slate-400">Loading recorded sessions…</p>
      ) : (
        <ReplayControls sessions={sessions} state={replay} busy={busy} onStart={onStart} onControl={onControl} />
      )}
      <Overview />
    </div>
  );
}
