import type {
  MarketSnapshot,
  MethodologyOut,
  ReplaySessionOut,
  ReplayState,
  StatusOut,
  StockDetail,
  UniverseOut,
} from "../../api/types";
import detailAlphaJson from "./detail-ALPHA.json";
import methodologyJson from "./methodology.json";
import replayStateJson from "./replay-state.json";
import sessionsJson from "./sessions.json";
import snapshotJson from "./snapshot.json";
import statusLiveJson from "./status-live.json";
import statusReplayJson from "./status-replay.json";
import universeJson from "./universe.json";

// JSON imports widen string literals; the casts restore the API types.
export const snapshotFixture = snapshotJson as unknown as MarketSnapshot;
export const detailAlphaFixture = detailAlphaJson as unknown as StockDetail;
export const statusLiveFixture = statusLiveJson as unknown as StatusOut;
export const statusReplayFixture = statusReplayJson as unknown as StatusOut;
export const universeFixture = universeJson as unknown as UniverseOut[];
export const sessionsFixture = sessionsJson as unknown as ReplaySessionOut[];
export const replayStateFixture = replayStateJson as unknown as ReplayState;
export const methodologyFixture = methodologyJson as unknown as MethodologyOut;

export function withAsOf(snapshot: MarketSnapshot, asOf: string): MarketSnapshot {
  return { ...snapshot, as_of: asOf };
}

/** A stock with no future, no zone, no ADR/VWAP/quality and no liquidity (Review Focus 4). */
export const nullHeavyDetail: StockDetail = {
  ...detailAlphaFixture,
  symbol: "FOXTROT",
  name: "Foxtrot Auto Parts",
  sector: "Automobiles",
  strength: null,
  pct_change: null,
  adr: null,
  vwap: { vwap: null, relation: "unknown", distance_pct: null, distance_adr: null },
  vwap_series: [],
  prev_day_high: null,
  prev_day_low: null,
  swings: [],
  order_blocks: [],
  active_zone_id: null,
  liquidity: [],
  levels: { invalidation: null, next1: null, next2: null, next_source: "none", room_to_risk: null },
  oi: null,
  quality: null,
  why: [],
  board: null,
  board_rank: null,
};
