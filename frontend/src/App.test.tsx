import { screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { FakeEventSource } from "./test/fakeEventSource";
import { renderApp } from "./test/renderApp";

describe("App", () => {
  it("renders the shell with product name, navigation and disclaimer", () => {
    renderApp("/");
    expect(screen.getByRole("link", { name: "Open Market Flow" })).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Main" });
    for (const name of ["Board", "Replay", "Methodology", "Settings"]) {
      expect(nav).toContainElement(screen.getByRole("link", { name }));
    }
    expect(screen.getByRole("contentinfo")).toHaveTextContent("not investment advice");
  });

  it("streams the live source on the board route", async () => {
    renderApp("/");
    expect(FakeEventSource.latest().url).toBe("/api/stream?source=live");
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("LIVE"));
  });

  it("streams the replay source on /replay", () => {
    renderApp("/replay");
    expect(FakeEventSource.latest().url).toBe("/api/stream?source=replay");
    expect(screen.getByRole("heading", { level: 1, name: "Replay" })).toBeInTheDocument();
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
