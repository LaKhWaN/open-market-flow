import { screen, waitFor } from "@testing-library/react";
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

  it("shows the cTrader login when the broker is ctrader", async () => {
    renderApp("/settings", {
      ...defaultRoutes(),
      "/api/market": {
        kind: "forex",
        broker: "ctrader",
        price_digits: 5,
        display_timezone: "America/New_York",
        session_open_display: "17:00",
        session_minutes: 1439,
        currency_symbol: "",
      },
      "/api/broker/status": { ok: true, method: "access_token", expires_at: null, message: "cTrader demo account 123" },
    });
    const link = await screen.findByRole("link", { name: "Log in with cTrader" });
    expect(link).toHaveAttribute("href", "/api/broker/login");
    const broker = screen.getByRole("region", { name: "Broker connection" });
    await waitFor(() => expect(broker).toHaveTextContent("cTrader demo account 123"));
    expect(broker).toHaveTextContent("Connected");
    expect(screen.queryByLabelText("Upstox analytics token")).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Log in with Upstox" })).not.toBeInTheDocument();
  });

  it("shows only the data source line when the broker is yahoo", async () => {
    renderApp("/settings", {
      ...defaultRoutes(),
      "/api/market": {
        kind: "forex",
        broker: "yahoo",
        price_digits: 5,
        display_timezone: "America/New_York",
        session_open_display: "17:00",
        session_minutes: 1439,
        currency_symbol: "",
      },
      "/api/broker/status": { ok: true, method: "none", expires_at: null, message: "Yahoo Finance (unofficial, delayed, dev only)" },
    });
    expect(await screen.findByText("Data source: Yahoo Finance (dev only). No login needed.")).toBeInTheDocument();
    const broker = screen.getByRole("region", { name: "Broker connection" });
    await waitFor(() => expect(broker).toHaveTextContent("Connected"));
    expect(broker).not.toHaveTextContent("Connected ·");
    expect(screen.queryByLabelText("Upstox analytics token")).not.toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /Log in with/ })).not.toBeInTheDocument();
  });

  it("hosts the scoring parameter editor", async () => {
    renderApp("/settings");
    expect(await screen.findByRole("region", { name: "Scoring parameters" })).toBeInTheDocument();
  });
});
