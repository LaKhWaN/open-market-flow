interface Searchable {
  symbol: string;
}

const norm = (q: string) => q.trim().toUpperCase();

/** Matches for a typed query: symbol prefix first, then symbol contains; alphabetical within each. */
export function suggestStocks<T extends Searchable>(stocks: readonly T[], query: string, max = 8): T[] {
  const q = norm(query);
  if (!q) return [];
  const byName = (a: T, b: T) => a.symbol.localeCompare(b.symbol);
  const prefix = stocks.filter((s) => s.symbol.startsWith(q)).sort(byName);
  const contains = stocks.filter((s) => !s.symbol.startsWith(q) && s.symbol.includes(q)).sort(byName);
  return [...prefix, ...contains].slice(0, max);
}

/** The stock a submitted query means: the exact symbol if there is one, else the first suggestion. */
export function findStock<T extends Searchable>(stocks: readonly T[], query: string): T | null {
  const q = norm(query);
  if (!q) return null;
  return stocks.find((s) => s.symbol === q) ?? suggestStocks(stocks, q, 1)[0] ?? null;
}
