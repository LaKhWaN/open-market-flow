import { useSyncExternalStore } from "react";

export type ThemePref = "system" | "light" | "dark";
export type ThemeName = "light" | "dark";

const KEY = "omf.flow.theme";
const ORDER: ThemePref[] = ["system", "light", "dark"];

export const resolveTheme = (pref: ThemePref, systemDark: boolean): ThemeName => (pref === "system" ? (systemDark ? "dark" : "light") : pref);

export const nextPref = (pref: ThemePref): ThemePref => ORDER[(ORDER.indexOf(pref) + 1) % ORDER.length];

export function loadPref(): ThemePref {
  try {
    const v = localStorage.getItem(KEY);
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
