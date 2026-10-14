import { afterEach, describe, expect, it, vi } from "vitest";
import { loadPref, nextPref, resolveTheme, savePref } from "./themePref";

afterEach(() => {
  localStorage.clear();
  vi.restoreAllMocks();
});

describe("theme preference", () => {
  it("follows the system unless forced", () => {
    expect(resolveTheme("system", true)).toBe("dark");
    expect(resolveTheme("system", false)).toBe("light");
    expect(resolveTheme("light", true)).toBe("light");
    expect(resolveTheme("dark", false)).toBe("dark");
  });

  it("cycles system -> light -> dark -> system", () => {
    expect(nextPref("system")).toBe("light");
    expect(nextPref("light")).toBe("dark");
    expect(nextPref("dark")).toBe("system");
  });

  it("round-trips through storage and ignores junk", () => {
    expect(loadPref()).toBe("system");
    savePref("dark");
    expect(loadPref()).toBe("dark");
    localStorage.setItem("omf.flow.theme", "purple");
    expect(loadPref()).toBe("system");
  });

  it("survives storage that throws", () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    expect(loadPref()).toBe("system");
    expect(() => savePref("dark")).not.toThrow();
  });
});
