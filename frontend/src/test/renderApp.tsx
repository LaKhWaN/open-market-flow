import { render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { App } from "../App";
import { resetMethodologyCache } from "../hooks/useMethodology";
import { resetUniverseCache } from "../hooks/useUniverse";
import type { StreamOptions } from "../stream/useSnapshotStream";
import { FakeEventSource, fakeEventSourceFactory } from "./fakeEventSource";
import {
  detailAlphaFixture,
  methodologyFixture,
  sessionsFixture,
  snapshotFixture,
  statusLiveFixture,
  statusReplayFixture,
  universeFixture,
} from "./fixtures";
import { mockFetch, type FetchRoutes } from "./mockFetch";

const STREAM_OPTIONS: StreamOptions = { createEventSource: fakeEventSourceFactory };

export function defaultRoutes(): FetchRoutes {
  return {
    "/api/snapshot?source=live": snapshotFixture,
    "/api/status?source=live": statusLiveFixture,
    "/api/status?source=replay": { ...statusReplayFixture, replay: null, as_of: null },
    "/api/universe": universeFixture,
    "/api/stocks/ALPHA?source=live": detailAlphaFixture,
    "/api/methodology": methodologyFixture,
    "/api/replay/sessions": sessionsFixture,
    "/api/broker/status": statusLiveFixture.broker,
    "/api/config/scoring": { config: {}, defaults: {}, scoring_hash: "h1", fields: [], editable: true, reason: null },
  };
}

export function renderApp(path = "/", routes: FetchRoutes = defaultRoutes()) {
  FakeEventSource.reset();
  resetUniverseCache();
  resetMethodologyCache();
  const fetchMock = mockFetch(routes);
  const user = userEvent.setup();
  const utils = render(
    <MemoryRouter initialEntries={[path]}>
      <App streamOptions={STREAM_OPTIONS} />
    </MemoryRouter>,
  );
  return { ...utils, fetchMock, user };
}
