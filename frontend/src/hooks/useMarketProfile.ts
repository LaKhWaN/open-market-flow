import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { MarketOut } from "../api/types";
import { configureDisplay, displayProfile } from "../lib/format";

/**
 * Loads /api/market once and configures the display module. Rendering never waits for it: NSE defaults
 * apply while loading or on failure. The returned key changes only when the profile differs from what is
 * showing, so callers can remount the tree to pick up the new formatting.
 */
export function useMarketProfile(): string {
  const [key, setKey] = useState(() => JSON.stringify(displayProfile()));
  useEffect(() => {
    let alive = true;
    api.market().then(
      (m: MarketOut) => {
        if (!alive || JSON.stringify(m) === JSON.stringify(displayProfile())) return;
        configureDisplay(m);
        setKey(JSON.stringify(m));
      },
      () => {}, // keep the defaults
    );
    return () => {
      alive = false;
    };
  }, []);
  return key;
}
