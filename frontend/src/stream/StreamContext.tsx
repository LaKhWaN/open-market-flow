import { createContext, useContext, type ReactNode } from "react";
import type { Source } from "../api/types";
import { useSnapshotStream, type StreamOptions, type StreamState } from "./useSnapshotStream";

export type StreamValue = StreamState & { source: Source };

const StreamContext = createContext<StreamValue | null>(null);

export function StreamProvider({
  source,
  options,
  children,
}: {
  source: Source;
  options?: StreamOptions;
  children: ReactNode;
}) {
  const state = useSnapshotStream(source, options);
  return <StreamContext.Provider value={{ ...state, source }}>{children}</StreamContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useStream(): StreamValue {
  const value = useContext(StreamContext);
  if (!value) throw new Error("useStream must be used inside <StreamProvider>");
  return value;
}
