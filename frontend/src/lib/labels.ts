import type { Direction, LiquidityLevel, OiLabel, QualityComponentName } from "../api/types";

export const OI_LABEL_TEXT: Record<OiLabel, string> = {
  long_buildup: "Long build-up",
  short_buildup: "Short build-up",
  short_covering: "Short covering",
  long_unwinding: "Long unwinding",
  no_clear_signal: "No clear OI signal",
};

export const DIRECTION_META: Record<Direction, { label: string; glyph: string; textClass: string }> = {
  bullish: { label: "Bullish", glyph: "▲", textClass: "text-bull" },
  bearish: { label: "Bearish", glyph: "▼", textClass: "text-bear" },
  choppy: { label: "Choppy", glyph: "●", textClass: "text-chop" },
};

export const QUALITY_COMPONENT_TEXT: Record<QualityComponentName, string> = {
  strength: "Strength percentile",
  market_alignment: "Market alignment",
  sector_alignment: "Sector alignment",
  zone_proximity: "Zone proximity",
  room_to_risk: "Room-to-risk",
  oi_confirmation: "OI confirmation",
};

export const LIQUIDITY_KIND_TEXT: Record<LiquidityLevel["kind"], string> = {
  swing_high: "Swing high",
  swing_low: "Swing low",
  equal_highs: "Equal highs",
  equal_lows: "Equal lows",
  prev_day_high: "Previous day high",
  prev_day_low: "Previous day low",
};

export const DISCLAIMER_TEXT =
  "Analytics tool, not investment advice. Order blocks, zones and levels are rule-based chart interpretations, not evidence of anyone's orders. Market data comes from your own broker account and stays on this machine.";
