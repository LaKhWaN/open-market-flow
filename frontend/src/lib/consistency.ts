import type { BoardRow, MarketSnapshot, Side, StockDetail } from "../api/types";

export interface Mismatch {
  field: string;
  board: unknown;
  detail: unknown;
}

export function findBoardRow(snapshot: MarketSnapshot | null, symbol: string): { row: BoardRow; side: Side } | null {
  if (!snapshot) return null;
  const bull = snapshot.bullish.find((r) => r.symbol === symbol);
  if (bull) return { row: bull, side: "bullish" };
  const bear = snapshot.bearish.find((r) => r.symbol === symbol);
  return bear ? { row: bear, side: "bearish" } : null;
}

/** Values are compared exactly: the backend rounds once (engine Task 1), so equal inputs give equal numbers. */
export function rowDetailMismatches(row: BoardRow, side: Side, detail: StockDetail): Mismatch[] {
  const pairs: Array<[string, unknown, unknown]> = [
    ["symbol", row.symbol, detail.symbol],
    ["name", row.name, detail.name],
    ["sector", row.sector, detail.sector],
    ["ltp", row.ltp, detail.strength?.last ?? null],
    ["pct_change", row.pct_change, detail.pct_change],
    ["strength", row.strength, detail.strength?.strength ?? null],
    ["direction", side, detail.strength?.direction ?? null],
    ["setup_label", row.setup_label, detail.oi?.label ?? null],
    ["quality", row.quality, detail.quality?.total ?? null],
    ["board", side, detail.board],
    ["board_rank", row.rank, detail.board_rank],
  ];
  return pairs.filter(([, board, det]) => board !== det).map(([field, board, det]) => ({ field, board, detail: det }));
}
