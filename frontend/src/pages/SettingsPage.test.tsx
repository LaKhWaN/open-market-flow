import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { jsonResponse } from "../test/mockFetch";
import { defaultRoutes, renderApp } from "../test/renderApp";

const SECRET = "test-token-abc123";

describe("SettingsPage", () => {
  it("shows the broker connection status", async () => {
    renderApp("/settings");
    const broker = await screen.findByRole("region", { name: "Broker connection" });
    await waitFor(() => expect(broker).toHaveTextContent("Connected · Analytics token"));
    expect(broker).toHaveTextContent("Analytics token valid");
    expect(broker).toHaveTextContent(/Valid until/);
  });

  it("shows a not-connected state", async () => {
    renderApp("/settings", {
      ...defaultRoutes(),
      "/api/broker/status": { ok: false, method: "none", expires_at: null, message: "No token configured" },
    });
    const broker = await screen.findByRole("region", { name: "Broker connection" });
    await waitFor(() => expect(broker).toHaveTextContent("Not connected"));
    expect(broker).toHaveTextContent("No token configured");
  });

  it("saves a pasted token, clears the field and never shows or stores it", async () => {
    let sent: unknown = null;
    const { user } = renderApp("/settings", {
      ...defaultRoutes(),
      "POST /api/broker/token": (init?: RequestInit) => {
        sent = JSON.parse(String(init?.body));
        return jsonResponse({ ok: true, method: "analytics_token", expires_at: null, message: "Analytics token saved" });
      },
    });
    const input = await screen.findByLabelText("Upstox analytics token");
    expect(input).toHaveAttribute("type", "password");
    expect(input).toHaveAttribute("autocomplete", "off");
    expect(screen.getByRole("button", { name: "Save token" })).toBeDisabled();

    await user.type(input, SECRET);
    await user.click(screen.getByRole("button", { name: "Save token" }));

    expect(sent).toEqual({ token: SECRET });
    await waitFor(() => expect(input).toHaveValue(""));
    expect(await screen.findByText("Analytics token saved")).toBeInTheDocument();
    expect(document.body.textContent).not.toContain(SECRET);
    expect(JSON.stringify({ ...window.localStorage })).not.toContain(SECRET);
    expect(JSON.stringify({ ...window.sessionStorage })).not.toContain(SECRET);
  });

  it("reports a rejected token without echoing it", async () => {
    const { user } = renderApp("/settings", {
      ...defaultRoutes(),
      "POST /api/broker/token": () => jsonResponse({ detail: "Upstox rejected the token (401)" }, 400),
    });
    await user.type(await screen.findByLabelText("Upstox analytics token"), SECRET);
    await user.click(screen.getByRole("button", { name: "Save token" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Upstox rejected the token (401)");
    expect(document.body.textContent).not.toContain(SECRET);
  });

  it("offers the daily login as a full-page link to the backend", async () => {
    renderApp("/settings");
    const link = await screen.findByRole("link", { name: "Log in with Upstox" });
    expect(link).toHaveAttribute("href", "/api/broker/login");
  });

  it("shows the scoring parameters read-only", async () => {
    renderApp("/settings");
    const section = await screen.findByRole("region", { name: "Scoring parameters" });
    const table = await within(section).findByRole("table");
    expect(within(table).getByRole("row", { name: /strength\.k\s*2/ })).toBeInTheDocument();
    expect(within(table).getByRole("row", { name: /board\.size\s*20/ })).toBeInTheDocument();
    expect(section).toHaveTextContent("config/scoring.yaml");
    expect(within(section).queryByRole("textbox")).not.toBeInTheDocument();
  });
});
