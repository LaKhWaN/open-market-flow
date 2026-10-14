import { describe, expect, it } from "vitest";
import { flattenConfig } from "./config";

describe("flattenConfig", () => {
  it("flattens nested objects to dotted keys in source order", () => {
    expect(flattenConfig({ version: 1, strength: { k: 2.0 }, quality: { weights: { strength: 0.3 } } })).toEqual([
      ["version", "1"],
      ["strength.k", "2"],
      ["quality.weights.strength", "0.3"],
    ]);
  });

  it("joins arrays and stringifies booleans and nulls", () => {
    expect(flattenConfig({ a: [1, 2], b: true, c: null })).toEqual([
      ["a", "1, 2"],
      ["b", "true"],
      ["c", "null"],
    ]);
  });

  it("returns nothing for an empty object", () => {
    expect(flattenConfig({})).toEqual([]);
  });
});
