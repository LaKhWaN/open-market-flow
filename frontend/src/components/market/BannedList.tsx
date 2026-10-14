export function BannedList({ symbols }: { symbols: string[] }) {
  if (symbols.length === 0) return null;
  return (
    <section aria-labelledby="banned-h" className="rounded-lg border border-slate-800 p-3 text-xs text-slate-400">
      <h2 id="banned-h" className="text-sm font-semibold text-slate-300">
        In F&amp;O ban
      </h2>
      <p className="mt-1">
        Excluded from the boards while in the exchange&apos;s F&amp;O ban period:{" "}
        <span className="text-slate-300">{symbols.join(", ")}</span>
      </p>
    </section>
  );
}
