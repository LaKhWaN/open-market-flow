import { screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { FakeEventSource } from "./test/fakeEventSource";
import { renderApp } from "./test/renderApp";

describe("App", () => {
  it("renders the shell with product name, navigation and disclaimer", () => {
    renderApp("/board");
    expect(screen.getByRole("link", { name: "Open Market Flow" })).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Main" });
    for (const name of ["Dashboard", "Board", "Flow", "Journal", "Replay", "Methodology", "Settings"]) {
      expect(nav).toContainElement(screen.getByRole("link", { name }));
    }
    expect(screen.getByRole("contentinfo")).toHaveTextContent("not investment advice");
  });

  it("opens on the landing page, which needs no stream", () => {
    renderApp("/");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/F&O market/);
    expect(FakeEventSource.instances).toHaveLength(0);
  });

  it("serves the market dashboard at /dashboard with the live stream", () => {
    renderApp("/dashboard");
    expect(FakeEventSource.latest().url).toBe("/api/stream?source=live");
    expect(screen.getByText(/Waiting for the first board/)).toBeInTheDocument();
  });

  it("streams the live source on the board route", async () => {
    renderApp("/board");
    expect(FakeEventSource.latest().url).toBe("/api/stream?source=live");
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("LIVE"));
  });

  it("streams the replay source on /replay", () => {
    renderApp("/replay");
    expect(FakeEventSource.latest().url).toBe("/api/stream?source=replay");
    expect(screen.getByRole("heading", { level: 1, name: "Replay" })).toBeInTheDocument();
  });

  it("runs the flow board on the replay stream with replay controls", async () => {
    renderApp("/flow?source=replay");
    expect(FakeEventSource.latest().url).toBe("/api/stream?source=replay");
    expect(await screen.findByRole("region", { name: "Replay controls" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Live" })).toHaveAttribute("href", "/flow");
  });

  it("renders the settings route", () => {
    renderApp("/settings");
    expect(screen.getByRole("heading", { level: 1, name: "Settings" })).toBeInTheDocument();
  });

  it("shows a not-found page for unknown paths", () => {
    renderApp("/nope");
    expect(screen.getByRole("heading", { level: 1, name: "Page not found" })).toBeInTheDocument();
  });

  it("runs tests with the process timezone forced to UTC", () => {
    expect(new Date(0).getTimezoneOffset()).toBe(0);
  });
});
