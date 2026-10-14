export function RankChange({ change }: { change: number | null }) {
  if (change === null) {
    return <span className="text-[10px] uppercase text-slate-400">new</span>;
  }
  if (change === 0) {
    return (
      <span className="text-slate-500" aria-hidden="true">
        =
      </span>
    );
  }
  const up = change > 0;
  return (
    <span className={up ? "text-bull" : "text-bear"}>
      {up ? "▲" : "▼"} {Math.abs(change)}
    </span>
  );
}
