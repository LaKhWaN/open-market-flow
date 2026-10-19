// The ONLY module app code imports API types from. If Plan 04's exported schema uses different
// component names, fix the aliases here and nowhere else.
import type { components } from "./schema";

type Schemas = components["schemas"];

export type StrengthResult = Schemas["StrengthResult"];
export type Breadth = Schemas["Breadth"];
export type SectorFlow = Schemas["SectorFlow"];
export type SwingPoint = Schemas["SwingPoint"];
export type OrderBlock = Schemas["OrderBlock"];
export type LiquidityLevel = Schemas["LiquidityLevel"];
export type ReferenceLevels = Schemas["ReferenceLevels"];
export type VwapInfo = Schemas["VwapInfo"];
export type OiInfo = Schemas["OiInfo"];
export type QualityComponent = Schemas["QualityComponent"];
export type Quality = Schemas["Quality"];
export type BoardRow = Schemas["BoardRow"];
export type MapPoint = Schemas["MapPoint"];
export type MarketSnapshot = Schemas["MarketSnapshot"];
export type CandleOut = Schemas["CandleOut"];
export type StockDetail = Schemas["StockDetail"];
export type FlowSnapshot = Schemas["FlowSnapshot"];
export type FlowStockOut = Schemas["FlowStock"];
export type FlowProfileBin = Schemas["FlowProfileBin"];
export type AuthStatusOut = Schemas["AuthStatusOut"];
export type ReplayState = Schemas["ReplayState"];
export type StatusOut = Schemas["StatusOut"];
export type UniverseOut = Schemas["UniverseOut"];
export type ReplaySessionOut = Schemas["RecordingSessionOut"];
export type MethodologyOut = Schemas["MethodologyOut"];
export type MarketOut = Schemas["MarketOut"];

export type Source = "live" | "replay";
export type Direction = MapPoint["direction"];
export type Side = OrderBlock["direction"];
export type OiLabel = OiInfo["label"];
export type Freshness = StatusOut["freshness"];
export type QualityComponentName = QualityComponent["name"];

export type ReplayAction = "play" | "pause" | "step" | "seek" | "speed" | "stop";
export interface ReplayControlBody {
  action: ReplayAction;
  minute?: string;
  speed?: number;
}
export type ZoneStatsOut = components["schemas"]["ZoneStatsOut"];
export type ZoneStatsRow = components["schemas"]["ZoneStatsRow"];
export type ScoringEditorOut = components["schemas"]["ScoringEditorOut"];
export type FieldSpecOut = components["schemas"]["FieldSpecOut"];
export type FieldChangeOut = components["schemas"]["FieldChangeOut"];
export type FieldErrorOut = components["schemas"]["FieldErrorOut"];
export type ScoringValidateOut = components["schemas"]["ScoringValidateOut"];
export type ScoringUpdateOut = components["schemas"]["ScoringUpdateOut"];
export type JournalOut = components["schemas"]["JournalOut"];
export type JournalTrade = components["schemas"]["Trade"];
export type JournalTradeIn = components["schemas"]["TradeIn"];
export type QuotesOut = components["schemas"]["QuotesOut"];
export type IndexQuote = components["schemas"]["IndexQuote"];
