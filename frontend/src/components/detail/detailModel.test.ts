import { describe, expect, it } from "vitest";
import { detailAlphaFixture, nullHeavyDetail, snapshotFixture, universeFixture } from "../../test/fixtures";
import { levelItems, neighbors, searchUniverse, statItems, vwapText } from "./detailModel";

describe("neighbors", () => {
  it("walks the bullish board then the bearish board", () => {
    expect(neighbors(snapshotFixture, "ALPHA")).toEqual({ prev: null, next: "BRAVO" });
    expect(neighbors(snapshotFixture, "CHARLIE")).toEqual({ prev: "BRAVO", next: "DELTA" });
    expect(neighbors(snapshotFixture, "ECHO")).toEqual({ prev: "DELTA", next: null });
  });

  it("has no neighbours for a stock that is not on a board", () => {
    expect(neighbors(snapshotFixture, "FOXTROT")).toEqual({ prev: null, next: null });
    expect(neighbors(null, "ALPHA")).toEqual({ prev: null, next: null });
  });
});

describe("searchUniverse", () => {
  it("ranks symbol prefix matches before name matches", () => {
    expect(searchUniverse(universeFixture, "al").map((u) => u.symbol)).toEqual(["ALPHA", "GOLF"]);
    expect(searchUniverse(universeFixture, "bank").map((u) => u.symbol)).toEqual(["DELTA"]);
    expect(searchUniverse(universeFixture, "  auto ").map((u) => u.symbol)).toEqual(["FOXTROT"]);
  });

  it("returns nothing for an empty query and respects the limit", () => {
    expect(searchUniverse(universeFixture, "   ")).toEqual([]);
    expect(searchUniverse(universeFixture, "a", 2)).toHaveLength(2);
  });
});

describe("statItems", () => {
  it("formats the stats panel", () => {
    expect(statItems(detailAlphaFixture)).toEqual([
      { label: "Strength", value: "1.80× ADR · Bullish" },
      { label: "% change", value: "+2.10%" },
      { label: "ADR", value: "9.78" },
      { label: "VWAP", value: "Above VWAP 831.42 (0.90%, 0.77 ADR)" },
      { label: "OI build-up", value: "Long build-up (OI +6.40%, futures +2.05%)" },
      { label: "Setup quality", value: "68.5 / 100" },
    ]);
  });

  it("hides OI entirely and shows dashes when data is missing", () => {
    expect(statItems(nullHeavyDetail)).toEqual([
      { label: "Strength", value: "—" },
      { label: "% change", value: "—" },
      { label: "ADR", value: "—" },
      { label: "VWAP", value: "—" },
      { label: "Setup quality", value: "—" },
    ]);
  });

  it("words VWAP relations", () => {
    expect(vwapText({ vwap: 100, relation: "below", distance_pct: -1.5, distance_adr: -0.4 })).toBe("Below VWAP 100.00 (1.50%, 0.40 ADR)");
    expect(vwapText({ vwap: 100, relation: "at", distance_pct: 0, distance_adr: 0 })).toBe("At VWAP 100.00");
    expect(vwapText({ vwap: 100, relation: "above", distance_pct: null, distance_adr: null })).toBe("Above VWAP 100.00");
  });
});

describe("levelItems", () => {
  it("lists the reference levels and the room-to-risk number", () => {
    expect(levelItems(detailAlphaFixture)).toEqual([
      { label: "Invalidation level", value: "825.00" },
      { label: "Next level 1", value: "845.60" },
      { label: "Next level 2", value: "—" },
      { label: "Room-to-risk ratio", value: "0.48" },
    ]);
  });
});
