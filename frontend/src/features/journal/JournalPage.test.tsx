import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { JournalOut } from "../../api/types";
import { jsonResponse, mockFetch } from "../../test/mockFetch";
import { JournalPage } from "./JournalPage";

const TRADE = {
  id: 7,
  trade_date: "2026-10-14",
  symbol: "JSWENERGY",
  side: "long" as const,
  qty: 10,
  entry: 480,
  exit: 490,
  tag: "retest",
  note: "waited for the zone",
  pnl: 100,
  created_at: "2026-10-14T16:00:00+05:30",
  updated_at: "2026-10-14T16:00:00+05:30",
};

const BODY: JournalOut = {
  trades: [TRADE],
  summary: { trades: 1, closed: 1, wins: 1, losses: 0, win_rate: 1, net_pnl: 100 },
  by_day: [{ day: "2026-10-14", pnl: 100, trades: 1 }],
  tags: ["retest"],
};

const page = () =>
  render(
    <MemoryRouter>
      <JournalPage today="2026-10-15" />
    </MemoryRouter>,
  );

const header = (init?: RequestInit) => (init?.headers as Record<string, string> | undefined)?.["X-OMF-Request"];

afterEach(() => vi.unstubAllGlobals());

describe("JournalPage", () => {
  it("shows the summary, the trade list and the day on the calendar", async () => {
    mockFetch({ "/api/journal": BODY });
    page();
    const row = await screen.findByRole("row", { name: /JSWENERGY/ });
    expect(within(row).getByText("+100.00")).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Summary" })).toHaveTextContent("Net P&L+100.00");
    expect(screen.getByRole("region", { name: "Summary" })).toHaveTextContent("Win rate100%");
    expect(screen.getByRole("gridcell", { name: /14 Oct: \+100\.00/ })).toBeInTheDocument();
  });

  it("adds a trade with the request header and reloads", async () => {
    const fetchMock = mockFetch({
      "/api/journal": BODY,
      "POST /api/journal": () => jsonResponse({ ...TRADE, id: 8, symbol: "CANBK" }, 201),
    });
    page();
    await screen.findByRole("row", { name: /JSWENERGY/ });
    const form = screen.getByRole("form", { name: "Add trade" });
    fireEvent.change(within(form).getByLabelText("Symbol"), { target: { value: "canbk" } });
    fireEvent.change(within(form).getByLabelText("Side"), { target: { value: "short" } });
    fireEvent.change(within(form).getByLabelText("Qty"), { target: { value: "50" } });
    fireEvent.change(within(form).getByLabelText("Entry"), { target: { value: "125" } });
    fireEvent.change(within(form).getByLabelText("Exit"), { target: { value: "" } });
    fireEvent.click(within(form).getByRole("button", { name: "Add trade" }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([, i]) => i?.method === "POST")).toBe(true));
    const [, init] = fetchMock.mock.calls.find(([, i]) => i?.method === "POST")!;
    expect(header(init)).toBe("1");
    expect(JSON.parse(init!.body as string)).toEqual({
      trade_date: "2026-10-15",
      symbol: "CANBK",
      side: "short",
      qty: 50,
      entry: 125,
      exit: null,
      tag: null,
      note: "",
    });
    await waitFor(() => expect(fetchMock.mock.calls.filter(([u, i]) => u === "/api/journal" && !i?.method).length).toBe(2));
  });

  it("edits and deletes a trade (delete asks for a second click)", async () => {
    const fetchMock = mockFetch({
      "/api/journal": BODY,
      "PUT /api/journal/7": () => jsonResponse({ ...TRADE, exit: 470, pnl: -100 }),
      "DELETE /api/journal/7": () => new Response(null, { status: 204 }),
    });
    page();
    const row = await screen.findByRole("row", { name: /JSWENERGY/ });
    fireEvent.click(within(row).getByRole("button", { name: "Edit" }));
    const form = screen.getByRole("form", { name: "Edit trade" });
    expect(within(form).getByLabelText("Symbol")).toHaveValue("JSWENERGY");
    fireEvent.change(within(form).getByLabelText("Exit"), { target: { value: "470" } });
    fireEvent.click(within(form).getByRole("button", { name: "Save changes" }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([, i]) => i?.method === "PUT")).toBe(true));
    expect(JSON.parse(fetchMock.mock.calls.find(([, i]) => i?.method === "PUT")![1]!.body as string).exit).toBe(470);

    const again = await screen.findByRole("row", { name: /JSWENERGY/ });
    fireEvent.click(within(again).getByRole("button", { name: "Delete" }));
    expect(fetchMock.mock.calls.some(([, i]) => i?.method === "DELETE")).toBe(false);
    fireEvent.click(within(again).getByRole("button", { name: "Confirm delete" }));
    await waitFor(() => expect(fetchMock.mock.calls.some(([, i]) => i?.method === "DELETE")).toBe(true));
    expect(header(fetchMock.mock.calls.find(([, i]) => i?.method === "DELETE")![1])).toBe("1");
  });

  it("filters by tag and dates", async () => {
    const fetchMock = mockFetch({ "/api/journal": BODY, "/api/journal?tag=retest&from=2026-10-01": BODY });
    page();
    await screen.findByRole("row", { name: /JSWENERGY/ });
    fireEvent.change(screen.getByLabelText("Tag"), { target: { value: "retest" } });
    fireEvent.change(screen.getByLabelText("From"), { target: { value: "2026-10-01" } });
    await waitFor(() => expect(fetchMock.mock.calls.map(([u]) => u)).toContain("/api/journal?tag=retest&from=2026-10-01"));
  });
});
