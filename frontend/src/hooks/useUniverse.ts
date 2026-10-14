import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { UniverseOut } from "../api/types";

let cache: Promise<UniverseOut[]> | null = null;

export function resetUniverseCache(): void {
  cache = null;
}

function loadUniverse(): Promise<UniverseOut[]> {
  if (!cache) {
    cache = api.universe().catch((err: unknown) => {
      cache = null; // let the next caller retry
      throw err;
    });
  }
  return cache;
}

export function useUniverse(): UniverseOut[] {
  const [items, setItems] = useState<UniverseOut[]>([]);
  useEffect(() => {
    let alive = true;
    loadUniverse().then(
      (list) => {
        if (alive) setItems(list);
      },
      () => {
        // search simply shows no results; the board does not depend on the universe list
      },
    );
    return () => {
      alive = false;
    };
  }, []);
  return items;
}
