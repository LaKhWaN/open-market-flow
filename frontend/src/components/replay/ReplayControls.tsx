import { useState } from "react";
import type { ReplayControlBody, ReplaySessionOut, ReplayState } from "../../api/types";
import { fmtDateIST, marketMinuteDisplay, tzLabel } from "../../lib/format";
import { minuteRange } from "../../lib/minutes";

// eslint-disable-next-line react-refresh/only-export-components
export const SPEEDS: readonly number[] = [0.5, 1, 2, 5, 10, 30, 60];

interface Props {
  sessions: ReplaySessionOut[];
  state: ReplayState | null;
  busy: boolean;
  onStart: (date: string, speed: number) => void;
  onControl: (body: ReplayControlBody) => void;
}

const BUTTON = "rounded border border-slate-700 px-3 py-1 text-sm hover:bg-slate-800 disabled:opacity-40";
const SELECT = "mt-1 rounded border border-slate-700 bg-slate-900 px-2 py-1 text-sm text-slate-100";

export function ReplayControls({ sessions, state, busy, onStart, onControl }: Props) {
  const [date, setDate] = useState("");
  const [speed, setSpeed] = useState(1);
  const [pending, setPending] = useState<number | null>(null);

  const selected = date || sessions[0]?.date || "";
  const shownSpeed = state?.speed ?? speed;
  const minutes = state ? minuteRange(state.first_minute, state.last_minute) : [];
  const currentIndex = state ? Math.max(0, minutes.indexOf(state.minute)) : 0;
  const index = pending ?? currentIndex;
  const previewMinute = minutes[index] ?? state?.minute ?? "";

  const commitSeek = () => {
    if (pending === null) return;
    const minute = minutes[pending];
    setPending(null);
    if (state && minute && minute !== state.minute) onControl({ action: "seek", minute });
  };

  const changeSpeed = (value: number) => {
    setSpeed(value);
    if (state) onControl({ action: "speed", speed: value });
  };

  return (
    <section aria-label="Replay controls" className="space-y-3 rounded-lg border border-slate-800 p-3">
      {sessions.length === 0 ? (
        <p className="text-sm text-slate-400">
          No recorded sessions yet. The live board records every trading session on this machine; recorded days appear
          here the next time you open this page.
        </p>
      ) : (
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex flex-col text-xs text-slate-400">
            Recorded session
            <select value={selected} onChange={(e) => setDate(e.currentTarget.value)} className={SELECT}>
              {sessions.map((s) => (
                <option key={s.date} value={s.date}>
                  {`${fmtDateIST(s.date)} · ${s.minutes} min${s.has_ticks ? "" : " · candles only"}`}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col text-xs text-slate-400">
            Speed
            <select value={String(shownSpeed)} onChange={(e) => changeSpeed(Number(e.currentTarget.value))} className={SELECT}>
              {SPEEDS.map((s) => (
                <option key={s} value={String(s)}>
                  {`${s}×`}
                </option>
              ))}
            </select>
          </label>
          <button type="button" disabled={busy || !selected} onClick={() => onStart(selected, shownSpeed)} className={BUTTON}>
            {state ? "Restart" : "Start"}
          </button>
        </div>
      )}

      {state && (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => onControl({ action: state.playing ? "pause" : "play" })}
              className={BUTTON}
            >
              {state.playing ? "Pause" : "Play"}
            </button>
            <button
              type="button"
              aria-label="Step one minute"
              disabled={busy || state.playing || state.minute === state.last_minute}
              onClick={() => onControl({ action: "step" })}
              className={BUTTON}
            >
              +1 min
            </button>
            <button
              type="button"
              aria-label="Stop replay"
              disabled={busy}
              onClick={() => onControl({ action: "stop" })}
              className={BUTTON}
            >
              Stop
            </button>
            <span className="text-sm text-slate-300">
              {`${fmtDateIST(state.date)} · ${marketMinuteDisplay(state.minute)} ${tzLabel()}`}
            </span>
          </div>
          <input
            type="range"
            aria-label="Replay minute"
            aria-valuetext={`${marketMinuteDisplay(previewMinute)} ${tzLabel()}`}
            min={0}
            max={Math.max(0, minutes.length - 1)}
            step={1}
            value={index}
            disabled={busy}
            onChange={(e) => setPending(Number(e.currentTarget.value))}
            onPointerUp={commitSeek}
            onKeyUp={commitSeek}
            onBlur={commitSeek}
            className="w-full accent-sky-400"
          />
          <div className="flex justify-between text-[11px] text-slate-500">
            <span>{marketMinuteDisplay(state.first_minute)}</span>
            <span>{marketMinuteDisplay(previewMinute)}</span>
            <span>{marketMinuteDisplay(state.last_minute)}</span>
          </div>
        </div>
      )}
    </section>
  );
}
