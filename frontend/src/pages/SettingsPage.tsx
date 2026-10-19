import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api/client";
import type { AuthStatusOut } from "../api/types";
import { ScoringEditor } from "../features/scoring/ScoringEditor";
import { displayProfile, fmtDateIST, fmtTimeIST, tzLabel } from "../lib/format";

const METHOD_TEXT: Record<AuthStatusOut["method"], string> = {
  analytics_token: "Analytics token",
  access_token: "Daily login token",
  none: "No token",
};

const CARD = "space-y-3 rounded-lg border border-slate-800 p-4";
const ALERT = "rounded border border-amber-500/40 bg-amber-500/10 p-3 text-sm text-amber-200";

function errorText(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

function BrokerSection() {
  const broker = displayProfile().broker;
  const ctrader = broker === "ctrader";
  const yahoo = broker === "yahoo";
  const [status, setStatus] = useState<AuthStatusOut | null>(null);
  const [token, setToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    api.brokerStatus().then(
      (s) => {
        if (alive) setStatus(s);
      },
      (err: unknown) => {
        if (alive) setError(`Could not read broker status: ${errorText(err)}`);
      },
    );
    return () => {
      alive = false;
    };
  }, []);

  const save = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const value = token.trim();
    if (!value) return;
    setBusy(true);
    setError(null);
    api
      .brokerToken(value)
      .then(
        (s) => setStatus(s),
        (err: unknown) => setError(errorText(err)),
      )
      .finally(() => {
        setToken(""); // never keep the secret around, saved or not
        setBusy(false);
      });
  };

  return (
    <section aria-labelledby="broker-h" className={CARD}>
      <h2 id="broker-h" className="font-semibold">
        Broker connection
      </h2>
      {status ? (
        <div className="text-sm">
          <p className={status.ok ? "text-emerald-300" : "text-amber-300"}>
            {status.ok ? (ctrader || yahoo ? "Connected" : `Connected · ${METHOD_TEXT[status.method]}`) : "Not connected"}
          </p>
          <p className="text-slate-400">{status.message}</p>
          {status.expires_at && (
            <p className="text-slate-400">
              Valid until {fmtDateIST(status.expires_at)} {fmtTimeIST(status.expires_at)} {tzLabel()}
            </p>
          )}
        </div>
      ) : (
        !error && <p className="text-sm text-slate-400">Checking…</p>
      )}
      {error && (
        <p role="alert" className={ALERT}>
          {error}
        </p>
      )}

      {yahoo ? (
        <p className="text-sm text-slate-400">Data source: Yahoo Finance (dev only). No login needed.</p>
      ) : ctrader ? (
        <div className="space-y-1 text-sm">
          <a href="/api/broker/login" className="inline-block rounded border border-slate-700 px-3 py-1 hover:bg-slate-800">
            Log in with cTrader
          </a>
          <p className="text-xs text-slate-400">
            Opens cTrader to grant read-only access to your account. The login is renewed automatically.
          </p>
        </div>
      ) : (
        <>
        <form onSubmit={save} className="space-y-2">
          <label htmlFor="analytics-token" className="block text-sm font-medium">
            Upstox analytics token
          </label>
          <p className="text-xs text-slate-400">
            Generate it in Upstox Developer Apps → Analytics. It is read-only, lasts about a year and avoids the daily login.
            It is sent only to this app's backend, which keeps it on this machine and uses it ahead of the token in .env.
          </p>
          <div className="flex flex-wrap gap-2">
            <input
              id="analytics-token"
              type="password"
              autoComplete="off"
              spellCheck={false}
              value={token}
              onChange={(e) => setToken(e.currentTarget.value)}
              className="min-w-0 flex-1 rounded border border-slate-700 bg-slate-900 px-2 py-1 text-sm"
            />
            <button
              type="submit"
              disabled={busy || token.trim() === ""}
              className="rounded border border-slate-700 px-3 py-1 text-sm hover:bg-slate-800 disabled:opacity-40"
            >
              Save token
            </button>
          </div>
        </form>

        <div className="space-y-1 border-t border-slate-800 pt-3 text-sm">
          <a href="/api/broker/login" className="inline-block rounded border border-slate-700 px-3 py-1 hover:bg-slate-800">
            Log in with Upstox
          </a>
          <p className="text-xs text-slate-400">
            Daily login: use it only without an analytics token. Its token expires at 03:30 IST the next day.
          </p>
        </div>
        </>
      )}
    </section>
  );
}

export function SettingsPage() {
  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <h1 className="text-xl font-semibold">Settings</h1>
      <BrokerSection />
      <ScoringEditor />
      <section aria-labelledby="data-h" className={CARD}>
        <h2 id="data-h" className="font-semibold">
          About this data
        </h2>
        <p className="text-sm text-slate-400">
          Market data comes from your own broker account and is for your personal use. Recordings stay in the var/
          folder on this machine; do not publish them or share this board with others.
        </p>
      </section>
    </div>
  );
}
