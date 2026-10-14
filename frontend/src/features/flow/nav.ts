interface HasSymbol {
  symbol: string;
}

export interface ListNav {
  /** 1-based position in the list. */
  position: number;
  total: number;
  prev: string | null;
  next: string | null;
}

/** Where `symbol` sits in `list` and its neighbours; null when it is not in the list. */
export function listNav(list: readonly HasSymbol[], symbol: string): ListNav | null {
  const i = list.findIndex((s) => s.symbol === symbol);
  if (i < 0) return null;
  return {
    position: i + 1,
    total: list.length,
    prev: i > 0 ? list[i - 1].symbol : null,
    next: i < list.length - 1 ? list[i + 1].symbol : null,
  };
}
