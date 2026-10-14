import { describe, expect, it } from "vitest";
import type { FieldSpecOut } from "../../api/types";
import { flatten, fromDraft, toDraft, unflatten } from "./form";

const field = (path: string, kind: FieldSpecOut["kind"], choices: string[] = []): FieldSpecOut => ({
  path, kind, choices, default: 0, gt: null, ge: null, lt: null, le: null,
});
const FIELDS = [field("strength.k", "number"), field("swings.n", "integer"), field("adr.method", "choice", ["high_low", "close_open"]), field("board.exclude_banned", "boolean")];
const CONFIG = { version: 1, strength: { k: 2 }, swings: { n: 2 }, adr: { method: "high_low" }, board: { exclude_banned: true } };

describe("form helpers", () => {
  it("flattens and unflattens nested config", () => {
    expect(flatten({ a: { b: 1, c: { d: true } }, e: "x" })).toEqual({ "a.b": 1, "a.c.d": true, e: "x" });
    expect(unflatten({ "a.b": 1, "a.c.d": true, e: "x" })).toEqual({ a: { b: 1, c: { d: true } }, e: "x" });
  });

  it("round-trips through a draft and keeps non-editable keys", () => {
    const draft = toDraft(CONFIG, FIELDS);
    expect(draft).toEqual({ "strength.k": "2", "swings.n": "2", "adr.method": "high_low", "board.exclude_banned": true });
    expect(fromDraft({ ...draft, "strength.k": " 3.5 " }, FIELDS, CONFIG)).toEqual({
      config: { ...CONFIG, strength: { k: 3.5 } },
      errors: {},
    });
  });

  it("reports client-side number errors", () => {
    const draft = { ...toDraft(CONFIG, FIELDS), "strength.k": "abc", "swings.n": "2.5" };
    expect(fromDraft(draft, FIELDS, CONFIG).errors).toEqual({ "strength.k": "Enter a number", "swings.n": "Enter a whole number" });
  });
});
