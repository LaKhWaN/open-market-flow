import { describe, expect, it } from "vitest";
import { fromMinutes, minuteRange, toMinutes } from "./minutes";

describe("minutes", () => {
  it("round-trips HH:MM", () => {
    expect(toMinutes("09:15")).toBe(555);
    expect(fromMinutes(555)).toBe("09:15");
    expect(fromMinutes(toMinutes("15:30"))).toBe("15:30");
  });

  it("builds an inclusive range", () => {
    expect(minuteRange("09:16", "09:19")).toEqual(["09:16", "09:17", "09:18", "09:19"]);
    expect(minuteRange("09:16", "15:30")).toHaveLength(375);
    expect(minuteRange("10:00", "09:59")).toEqual([]);
  });

  it("rejects malformed input", () => {
    expect(() => toMinutes("9:15")).toThrow("Invalid minute");
  });
});
