import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { ReplayControlBody, ReplaySessionOut, ReplayState, StatusOut } from "../api/types";
import { Overview } from "../components/overview/Overview";
import { ReplayControls } from "../components/replay/ReplayControls";
import { useStream } from "../stream/StreamContext";

interface LocalReplay {
  value: ReplayState | null;
  /** The status object that was current when this value arrived; a newer status wins over it. */
  seenStatus: StatusOut | null;
}

function errorText(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

export function ReplayPage() {
  const { status } = useStream();
  const [sessions, setSessions] = useState<ReplaySessionOut[] | null>(null);
  const [local, setLocal] = useState<LocalReplay | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const statusRef = useRef<StatusOut | null>(status);

  useEffect(() => {
    statusRef.current = status;
  }, [status]);

  useEffect(() => {
    let alive = true;
    api.replaySessions().then(
      (list) => {
        if (alive) setSessions(list);
      },
      (err: unknown) => {
        if (!alive) return;
        setSessions([]);
        setError(`Could not list recorded sessions: ${errorText(err)}`);
      },
    );
    return () => {
      alive = false;
    };
  }, []);

  const replay: ReplayState | null =
    local !== null && local.seenStatus === status ? local.value : (status?.replay ?? null);

  const run = (call: () => Promise<ReplayState>, clear = false) => {
    setBusy(true);
    setError(null);
    call()
      .then(
        (value) => setLocal({ value: clear ? null : value, seenStatus: statusRef.current }),
        (err: unknown) => setError(errorText(err)),
      )
      .finally(() => setBusy(false));
  };

  const onStart = (date: string, speed: number) => run(() => api.replayStart(date, speed));
  const onControl = (body: ReplayControlBody) => run(() => api.replayControl(body), body.action === "stop");

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h1 className="text-xl font-semibold">Replay</h1>
        <p className="text-sm text-slate-400">
          Rebuilds the board minute by minute from a session recorded on this machine, exactly as it looked live.
        </p>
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
