import { afterEach, describe, expect, it, vi } from "vitest";
import { loadPref, nextPref, resolveTheme, savePref } from "./theme";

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
    localStorage.setItem("omf.theme", "purple");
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

describe("legacy key", () => {
  it("reads the first /flow release's key when the shared one is unset", () => {
    localStorage.setItem("omf.flow.theme", "light");
    expect(loadPref()).toBe("light");
  });
});

describe("ThemeProvider", () => {
  it("applies the theme to <html> and cycles it", async () => {
    const { render, screen, fireEvent } = await import("@testing-library/react");
    const { createElement } = await import("react");
    const { ThemeProvider, useTheme, themeLabel } = await import("./theme");
    function Toggle() {
      const { pref, theme, cycle } = useTheme();
      return createElement("button", { onClick: cycle }, themeLabel(pref, theme));
    }
    render(createElement(ThemeProvider, null, createElement(Toggle)));
    const button = screen.getByRole("button");
    fireEvent.click(button); // system -> light
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(button).toHaveTextContent("Theme: Light");
    fireEvent.click(button); // light -> dark
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(localStorage.getItem("omf.theme")).toBe("dark");
  });
});
