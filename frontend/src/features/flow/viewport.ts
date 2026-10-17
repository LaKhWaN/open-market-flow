import { useSyncExternalStore } from "react";

/** Below this width /flow switches to its stacked phone layout. */
export const NARROW_QUERY = "(max-width: 899px)";

const media = () => (typeof window !== "undefined" && window.matchMedia ? window.matchMedia(NARROW_QUERY) : null);

function subscribe(cb: () => void) {
  const mq = media();
  if (!mq) return () => {};
  mq.addEventListener("change", cb);
  window.addEventListener("resize", cb);
  return () => {
    mq.removeEventListener("change", cb);
    window.removeEventListener("resize", cb);
  };
}

export function useNarrow(): boolean {
  return useSyncExternalStore(subscribe, () => media()?.matches ?? false, () => false);
}

/** Current viewport width (for sizing SVG charts in the phone sheet). */
export function useViewportWidth(): number {
  return useSyncExternalStore(
    subscribe,
    () => (typeof window !== "undefined" ? window.innerWidth : 1024),
    () => 1024,
  );
}
