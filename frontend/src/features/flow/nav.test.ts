import { describe, expect, it } from "vitest";
import { listNav } from "./nav";

const list = [{ symbol: "A" }, { symbol: "B" }, { symbol: "C" }];

describe("listNav", () => {
  it("gives position and neighbours", () => {
    expect(listNav(list, "B")).toEqual({ position: 2, total: 3, prev: "A", next: "C" });
    expect(listNav(list, "A")?.prev).toBeNull();
    expect(listNav(list, "C")?.next).toBeNull();
    expect(listNav(list, "Z")).toBeNull();
  });
});
