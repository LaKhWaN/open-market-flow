// Fixed design-space geometry for the flow board. Everything is laid out on one canvas of
// DESIGN.width x DESIGN.height and scaled to the viewport, so connectors can be drawn from
// computed coordinates instead of measured DOM boxes.

export type CardSize = "xs" | "s" | "m" | "xl";

export interface CardSlot {
  rank: number;
  size: CardSize;
  col: number;
  x: number;
  y: number;
  w: number;
  h: number;
}

/** Ranks shown in each card column: small cards on the left, the top three as wide detail cards on the right. */
export const COLUMN_RANKS: readonly (readonly number[])[] = [
  [13, 14, 15, 16, 17, 18, 19, 20],
  [8, 9, 10, 11, 12],
  [4, 5, 6, 7],
  [1, 2, 3],
];

const SIZES: readonly CardSize[] = ["xs", "s", "m", "xl"];
// The top-three column takes the width the former profile column (206) + gap (14) + detail column (452) had.
const COL_WIDTHS = [128, 148, 172, 672];
const COL_GAP = 14;
const CARD_GAP = 8;

const bullTop = 176;
const blockH = 640;
const blockGap = 64;
const bearTop = bullTop + blockH + blockGap;
const cardsX = 1010;

export const DESIGN = {
  width: cardsX + COL_WIDTHS.reduce((a, b) => a + b, 0) + COL_GAP * (COL_WIDTHS.length - 1) + 16,
  height: bearTop + blockH + 56,
  headerH: 150,
  bullTop,
  bearTop,
  blockH,
  sectorsX: 18,
  sectorsW: 190,
  chartX: 230,
  chartW: 560,
  collectorX: 806,
  collectorW: 150,
  cardsX,
  /** Height of one collector row when `n` stocks share the full flow span. */
  rowH: (n: number) => (bearTop + blockH - bullTop) / n,
} as const;

export function collectorRowY(index: number, n: number): number {
  return DESIGN.bullTop + (index + 0.5) * DESIGN.rowH(n);
}

export function cardSlots(top: number): CardSlot[] {
  const slots: CardSlot[] = [];
  let x = DESIGN.cardsX;
  COLUMN_RANKS.forEach((ranks, col) => {
    const w = COL_WIDTHS[col];
    const h = (DESIGN.blockH - CARD_GAP * (ranks.length - 1)) / ranks.length;
    ranks.forEach((rank, j) => {
      slots.push({ rank, size: SIZES[col], col, x, y: top + j * (h + CARD_GAP), w, h });
    });
    x += w + COL_GAP;
  });
  return slots;
}
