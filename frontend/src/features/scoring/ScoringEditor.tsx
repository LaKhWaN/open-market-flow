import { useCallback, useEffect, useMemo, useState } from "react";
import type { FieldChangeOut, FieldSpecOut, ScoringEditorOut } from "../../api/types";
import { ConflictError, InvalidConfigError, getScoring, updateScoring, validateScoring } from "./api";
import { boundsHint, type Draft, formatValue, fromDraft, toDraft } from "./form";

type Status = { kind: "idle" | "saving" | "saved" | "conflict" | "error"; message?: string };

const message = (e: unknown) => (e instanceof Error ? e.message : String(e));
const sectionOf = (path: string) => path.split(".")[0];
const nameOf = (path: string) => path.split(".").slice(-1)[0];
const inputId = (path: string) => `scoring-${path.replaceAll(".", "-")}`;

export function ScoringEditor({ debounceMs = 400 }: { debounceMs?: number }) {
  const [server, setServer] = useState<ScoringEditorOut | null>(null);
  const [draft, setDraft] = useState<Draft>({});
  const [serverErrors, setServerErrors] = useState<Record<string, string>>({});
  const [changes, setChanges] = useState<FieldChangeOut[]>([]);
  const [status, setStatus] = useState<Status>({ kind: "idle" });
  const [loadError, setLoadError] = useState<string | null>(null);

  const reload = useCallback(async () => {
    try {
      const data = await getScoring();
      setServer(data);
      setDraft(toDraft(data.config, data.fields));
      setServerErrors({});
      setChanges([]);
      setLoadError(null);
    } catch (e) {
      setLoadError(message(e));
    }
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  const parsed = useMemo(() => (server ? fromDraft(draft, server.fields, server.config) : null), [draft, server]);
  const clientErrors = parsed?.errors ?? {};
  const hasClientErrors = Object.keys(clientErrors).length > 0;

  useEffect(() => {
    if (!server || !parsed || hasClientErrors) {
      setServerErrors({});
      setChanges([]);
      return;
    }
    let cancelled = false;
    const timer = setTimeout(() => {
      validateScoring(parsed.config)
        .then((result) => {
          if (cancelled) return;
          setServerErrors(Object.fromEntries(result.errors.map((e) => [e.path, e.message])));
          setChanges(result.changes);
        })
        .catch((e: unknown) => {
          if (!cancelled) setStatus({ kind: "error", message: message(e) });
        });
    }, debounceMs);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [parsed, server, hasClientErrors, debounceMs]);

  if (loadError) return <p role="alert">{loadError}</p>;
  if (!server || !parsed) return <p>Loading scoring parameters…</p>;

  const fieldPaths = new Set(server.fields.map((f) => f.path));
  const groupErrors = Object.entries(serverErrors).filter(([path]) => !fieldPaths.has(path));
  const canSave =
    server.editable && !hasClientErrors && Object.keys(serverErrors).length === 0 && changes.length > 0 && status.kind !== "saving";

  const save = async () => {
    setStatus({ kind: "saving" });
    try {
      const result = await updateScoring(parsed.config, server.scoring_hash);
      await reload();
      const kept = result.backup ? ` Previous file kept at ${result.backup}.` : "";
      // ADR window and rollover only act during the pre-market prepare, so say so instead of "next minute".
      const preMarket = result.changes.some((c) => c.path.startsWith("adr.") || c.path === "oi.rollover");
      const note = preMarket ? " ADR and rollover settings apply at the next pre-market prepare." : "";
      setStatus({ kind: "saved", message: `Saved. Applies from the next minute.${note}${kept}` });
    } catch (e) {
      if (e instanceof ConflictError) setStatus({ kind: "conflict", message: e.message });
      else if (e instanceof InvalidConfigError) {
        setServerErrors(Object.fromEntries(e.errors.map((x) => [x.path, x.message])));
        setStatus({ kind: "error", message: e.message });
      } else setStatus({ kind: "error", message: message(e) });
    }
  };

  const sections = [...new Set(server.fields.map((f) => sectionOf(f.path)))];
  const setValue = (path: string, value: string | boolean) => {
    setDraft((d) => ({ ...d, [path]: value }));
    if (status.kind === "saved") setStatus({ kind: "idle" });
  };

  return (
    <section className="space-y-4" aria-labelledby="scoring-editor-title">
      <h2 id="scoring-editor-title" className="text-lg font-semibold">
        Scoring parameters
      </h2>
      {!server.editable && server.reason && <p className="text-sm">{server.reason}</p>}
      {groupErrors.length > 0 && (
        <ul role="alert" className="text-sm text-red-700 dark:text-red-400">
          {groupErrors.map(([path, text]) => (
            <li key={path}>{`${path}: ${text}`}</li>
          ))}
        </ul>
      )}
      {sections.map((section) => (
        <fieldset key={section} className="space-y-2 rounded border p-3" disabled={!server.editable}>
          <legend className="px-1 font-medium">{section}</legend>
          {server.fields
            .filter((f) => sectionOf(f.path) === section)
            .map((f) => (
              <FieldInput
                key={f.path}
                field={f}
                value={draft[f.path]}
                error={clientErrors[f.path] ?? serverErrors[f.path]}
                onChange={(v) => setValue(f.path, v)}
              />
            ))}
        </fieldset>
      ))}
      {changes.length > 0 && (
        <ul aria-label="Pending changes" className="text-sm">
          {changes.map((c) => (
            <li key={c.path}>{`${c.path}: ${formatValue(c.old)} → ${formatValue(c.new)}`}</li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap gap-2">
        <button type="button" className="rounded border px-3 py-1 text-sm" disabled={!canSave} onClick={() => void save()}>
          Save changes
        </button>
        <button
          type="button"
          className="rounded border px-3 py-1 text-sm"
          disabled={!server.editable}
          onClick={() => setDraft(toDraft(server.config, server.fields))}
        >
          Revert
        </button>
        <button
          type="button"
          className="rounded border px-3 py-1 text-sm"
          disabled={!server.editable}
          onClick={() => setDraft(toDraft(server.defaults, server.fields))}
        >
          Reset to defaults
        </button>
      </div>
      {status.kind !== "idle" && status.message && (
        <div role={status.kind === "saved" ? "status" : "alert"} className="text-sm">
          <p>{status.message}</p>
          {status.kind === "conflict" && (
            <button
              type="button"
              className="mt-1 rounded border px-3 py-1"
              onClick={() => {
                setStatus({ kind: "idle" });
                void reload();
              }}
            >
              Reload
            </button>
          )}
        </div>
      )}
    </section>
  );
}

function FieldInput({
  field,
  value,
  error,
  onChange,
}: {
  field: FieldSpecOut;
  value: string | boolean | undefined;
  error: string | undefined;
  onChange: (value: string | boolean) => void;
}) {
  const id = inputId(field.path);
  const hint = [field.path, boundsHint(field)].filter(Boolean).join(" · ");
  const describedBy = `${id}-hint${error ? ` ${id}-error` : ""}`;
  return (
    <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:gap-3">
      <label htmlFor={id} className="w-48 text-sm font-medium">
        {nameOf(field.path)}
      </label>
      {field.kind === "boolean" ? (
        <input id={id} type="checkbox" checked={value === true} onChange={(e) => onChange(e.target.checked)} aria-describedby={describedBy} />
      ) : field.kind === "choice" ? (
        <select id={id} value={String(value ?? "")} onChange={(e) => onChange(e.target.value)} aria-describedby={describedBy} className="rounded border px-2 py-1 text-sm">
          {field.choices.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
      ) : (
        <input
          id={id}
          type="text"
          inputMode="decimal"
          value={String(value ?? "")}
          onChange={(e) => onChange(e.target.value)}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
          className="w-32 rounded border px-2 py-1 text-sm"
        />
      )}
      <span id={`${id}-hint`} className="text-xs text-slate-500">
        {hint}
      </span>
      {error && (
        <span id={`${id}-error`} className="text-xs text-red-700 dark:text-red-400">
          {error}
        </span>
      )}
    </div>
  );
}
