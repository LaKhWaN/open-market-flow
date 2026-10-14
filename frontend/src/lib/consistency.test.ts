import { describe, expect, it } from "vitest";
import { detailAlphaFixture, snapshotFixture } from "../test/fixtures";
import { findBoardRow, rowDetailMismatches } from "./consistency";

describe("board/detail consistency", () => {
  it("finds a row and its side on either board", () => {
    expect(findBoardRow(snapshotFixture, "ALPHA")?.side).toBe("bullish");
    expect(findBoardRow(snapshotFixture, "DELTA")?.side).toBe("bearish");
    expect(findBoardRow(snapshotFixture, "GOLF")).toBeNull();
    expect(findBoardRow(null, "ALPHA")).toBeNull();
  });

  it("reports no mismatches for the matching fixtures", () => {
    const hit = findBoardRow(snapshotFixture, "ALPHA");
    expect(hit).not.toBeNull();
    if (!hit) return;
    expect(rowDetailMismatches(hit.row, hit.side, detailAlphaFixture)).toEqual([]);
  });

  it("names each field that disagrees", () => {
    const hit = findBoardRow(snapshotFixture, "ALPHA");
    if (!hit) throw new Error("fixture missing ALPHA");
    const drifted = {
      ...detailAlphaFixture,
      pct_change: 2.11,
      quality: detailAlphaFixture.quality && { ...detailAlphaFixture.quality, total: 70 },
      board_rank: 2,
    };
    expect(rowDetailMismatches(hit.row, hit.side, drifted)).toEqual([
      { field: "pct_change", board: 2.1, detail: 2.11 },
      { field: "quality", board: 68.5, detail: 70 },
      { field: "board_rank", board: 1, detail: 2 },
    ]);
  });

  it("treats a missing OI block as a null setup label", () => {
    const hit = findBoardRow(snapshotFixture, "CHARLIE"); // setup_label null in the fixture
    if (!hit) throw new Error("fixture missing CHARLIE");
    const detail = {
      ...detailAlphaFixture,
      symbol: "CHARLIE",
      name: hit.row.name,
      sector: hit.row.sector,
      oi: null,
    };
    const fields = rowDetailMismatches(hit.row, hit.side, detail).map((m) => m.field);
    expect(fields).not.toContain("setup_label");
  });
});
