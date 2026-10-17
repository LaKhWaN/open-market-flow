import { useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { ReplayControlBody, ReplaySessionOut, ReplayState, StatusOut } from "../api/types";
import { useStream } from "../stream/StreamContext";

interface LocalReplay {
  value: ReplayState | null;
  /** The status object that was current when this value arrived; a newer status wins over it. */
  seenStatus: StatusOut | null;
}

function errorText(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

export interface ReplayControl {
  sessions: ReplaySessionOut[] | null;
  replay: ReplayState | null;
  busy: boolean;
  error: string | null;
  onStart: (date: string, speed: number) => void;
  onControl: (body: ReplayControlBody) => void;
}

/** Recorded sessions plus start/control calls for the replay stream (used by /replay and /flow). */
export function useReplayControl(): ReplayControl {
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

  return { sessions, replay, busy, error, onStart, onControl };
}
