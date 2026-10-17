import { useSyncExternalStore } from "react";

const QUERY = "(prefers-reduced-motion: reduce)";

function subscribe(cb: () => void) {
  if (typeof window === "undefined" || !window.matchMedia) return () => {};
  const mq = window.matchMedia(QUERY);
  mq.addEventListener("change", cb);
  return () => mq.removeEventListener("change", cb);
}

const snapshot = () => (typeof window !== "undefined" && window.matchMedia ? window.matchMedia(QUERY).matches : false);

/** SMIL particles ignore CSS, so components ask this before rendering them. */
export function useReducedMotion(): boolean {
  return useSyncExternalStore(subscribe, snapshot, () => false);
}

/** Seconds for one dash cycle: busier stocks (higher relative volume) flow faster. */
export function flowSeconds(relVolume: number): number {
  return Math.min(4, Math.max(0.7, 3.2 / Math.max(relVolume, 0.1)));
}

/** Deterministic phase so links don't pulse in lockstep. */
export function phase(index: number, seconds: number): number {
  return -(((index * 0.6180339887) % 1) * seconds);
}
