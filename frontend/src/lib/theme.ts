import { createContext, createElement, type ReactNode, useContext, useEffect, useState, useSyncExternalStore } from "react";

export type ThemePref = "system" | "light" | "dark";
export type ThemeName = "light" | "dark";

const KEY = "omf.theme";
const LEGACY_KEY = "omf.flow.theme"; // used by the first /flow release
const ORDER: ThemePref[] = ["system", "light", "dark"];

export const resolveTheme = (pref: ThemePref, systemDark: boolean): ThemeName => (pref === "system" ? (systemDark ? "dark" : "light") : pref);

export const nextPref = (pref: ThemePref): ThemePref => ORDER[(ORDER.indexOf(pref) + 1) % ORDER.length];

export function loadPref(): ThemePref {
  try {
    const v = localStorage.getItem(KEY) ?? localStorage.getItem(LEGACY_KEY);
    return v === "light" || v === "dark" ? v : "system";
  } catch {
    return "system";
  }
}

export function savePref(pref: ThemePref): void {
  try {
    if (pref === "system") localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, pref);
  } catch {
    // Storage blocked (private mode etc.): the choice just isn't remembered.
  }
}

const QUERY = "(prefers-color-scheme: dark)";

function subscribe(cb: () => void) {
  if (typeof window === "undefined" || !window.matchMedia) return () => {};
  const mq = window.matchMedia(QUERY);
  mq.addEventListener("change", cb);
  return () => mq.removeEventListener("change", cb);
}

export function useSystemDark(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => (typeof window !== "undefined" && window.matchMedia ? window.matchMedia(QUERY).matches : false),
    () => false,
  );
}

interface ThemeValue {
  pref: ThemePref;
  theme: ThemeName;
  cycle: () => void;
}

const ThemeContext = createContext<ThemeValue>({ pref: "system", theme: "dark", cycle: () => {} });

/** One theme for every page: System / Light / Dark, remembered per browser, applied as data-theme on <html>. */
export function ThemeProvider({ children }: { children: ReactNode }) {
  const [pref, setPref] = useState<ThemePref>(loadPref);
  const theme = resolveTheme(pref, useSystemDark());
  useEffect(() => {
    const root = document.documentElement;
    root.dataset.theme = theme;
    root.style.colorScheme = theme;
  }, [theme]);
  const cycle = () => {
    const next = nextPref(pref);
    setPref(next);
    savePref(next);
  };
  return createElement(ThemeContext.Provider, { value: { pref, theme, cycle } }, children);
}

export function useTheme(): ThemeValue {
  return useContext(ThemeContext);
}

export function themeLabel(pref: ThemePref, theme: ThemeName): string {
  return `Theme: ${pref === "system" ? `System (${theme})` : pref === "light" ? "Light" : "Dark"}`;
}
