import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ScoringEditorOut } from "../../api/types";
import { jsonResponse, mockFetch } from "../../test/mockFetch";
import { ScoringEditor } from "./ScoringEditor";

const spec = (path: string, kind: "number" | "choice" | "boolean", def: number | string | boolean, choices: string[] = []) => ({
  path, kind, choices, default: def, gt: kind === "number" ? 0 : null, ge: null, lt: null, le: null,
});

const EDITOR: ScoringEditorOut = {
  config: { version: 1, strength: { k: 2.5 }, adr: { method: "high_low" }, board: { exclude_banned: true } },
  defaults: { version: 1, strength: { k: 2 }, adr: { method: "high_low" }, board: { exclude_banned: true } },
  scoring_hash: "h1",
  fields: [spec("strength.k", "number", 2), spec("adr.method", "choice", "high_low", ["high_low", "close_open"]), spec("board.exclude_banned", "boolean", true)],
  editable: true,
  reason: null,
};

const validateOk = (old: number, next: number) => () =>
  jsonResponse({ valid: true, errors: [], changes: [{ path: "strength.k", old, new: next }] });

afterEach(() => vi.unstubAllGlobals());

describe("ScoringEditor", () => {
  it("loads fields and keeps Save disabled until something changes", async () => {
    mockFetch({ "/api/config/scoring": EDITOR, "POST /api/config/scoring/validate": () => jsonResponse({ valid: true, errors: [], changes: [] }) });
    render(<ScoringEditor debounceMs={0} />);
    expect(await screen.findByLabelText("k")).toHaveValue("2.5");
    expect(screen.getByLabelText("method")).toHaveValue("high_low");
    expect(screen.getByLabelText("exclude_banned")).toBeChecked();
    expect(screen.getByRole("button", { name: "Save changes" })).toBeDisabled();
  });

  it("validates, previews the diff and saves with the CSRF header and base hash", async () => {
    const fetchMock = mockFetch({
      "/api/config/scoring": EDITOR,
      "POST /api/config/scoring/validate": validateOk(2.5, 3),
      "PUT /api/config/scoring": () =>
        jsonResponse({ scoring_hash: "h2", changes: [{ path: "strength.k", old: 2.5, new: 3 }], backup: "/var/config-backups/scoring-1.yaml", effective: "from the next minute" }),
    });
    render(<ScoringEditor debounceMs={0} />);
    fireEvent.change(await screen.findByLabelText("k"), { target: { value: "3" } });
    expect(await screen.findByText("strength.k: 2.5 → 3")).toBeInTheDocument();
    const save = screen.getByRole("button", { name: "Save changes" });
    await waitFor(() => expect(save).toBeEnabled());
    fireEvent.click(save);
    expect(await screen.findByText(/Saved\. Applies from the next minute\./)).toBeInTheDocument();
    const put = fetchMock.mock.calls.find(([, init]) => init?.method === "PUT");
    expect(put).toBeDefined();
    const init = put![1]!;
    expect((init.headers as Record<string, string>)["X-OMF-Request"]).toBe("1");
    expect(JSON.parse(init.body as string)).toMatchObject({ base_hash: "h1", config: { strength: { k: 3 }, version: 1 } });
  });

  it("blocks Save on a client-side number error", async () => {
    const fetchMock = mockFetch({ "/api/config/scoring": EDITOR });
    render(<ScoringEditor debounceMs={0} />);
    fireEvent.change(await screen.findByLabelText("k"), { target: { value: "abc" } });
    expect(await screen.findByText("Enter a number")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save changes" })).toBeDisabled();
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === "POST")).toBe(false);
  });

  it("explains a conflict and offers a reload", async () => {
    mockFetch({
      "/api/config/scoring": EDITOR,
      "POST /api/config/scoring/validate": validateOk(2.5, 3),
      "PUT /api/config/scoring": () => jsonResponse({ detail: "The scoring config changed since this form was loaded. Reload and re-apply your edits." }, 409),
    });
    render(<ScoringEditor debounceMs={0} />);
    fireEvent.change(await screen.findByLabelText("k"), { target: { value: "3" } });
    const save = screen.getByRole("button", { name: "Save changes" });
    await waitFor(() => expect(save).toBeEnabled());
    fireEvent.click(save);
    expect(await screen.findByText(/changed since this form was loaded/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reload" })).toBeInTheDocument();
  });

  it("is read-only with a reason when editing is not allowed", async () => {
    mockFetch({ "/api/config/scoring": { ...EDITOR, editable: false, reason: "The config directory is read-only." } });
    render(<ScoringEditor debounceMs={0} />);
    expect(await screen.findByText("The config directory is read-only.")).toBeInTheDocument();
    expect(screen.getByLabelText("k")).toBeDisabled();
  });

  it("resets the form to defaults without saving", async () => {
    mockFetch({ "/api/config/scoring": EDITOR, "POST /api/config/scoring/validate": validateOk(2.5, 2) });
    render(<ScoringEditor debounceMs={0} />);
    expect(await screen.findByLabelText("k")).toHaveValue("2.5");
    fireEvent.click(screen.getByRole("button", { name: "Reset to defaults" }));
    expect(screen.getByLabelText("k")).toHaveValue("2");
    expect(await screen.findByText("strength.k: 2.5 → 2")).toBeInTheDocument();
  });
  it("says pre-market settings (ADR, rollover) apply at the next prepare, not the next minute (review finding 8)", async () => {
    mockFetch({
      "/api/config/scoring": EDITOR,
      "POST /api/config/scoring/validate": validateOk(2.5, 3),
      "PUT /api/config/scoring": () =>
        jsonResponse({
          scoring_hash: "h2",
          changes: [
            { path: "strength.k", old: 2.5, new: 3 },
            { path: "adr.window_calendar_days", old: 50, new: 30 },
          ],
          backup: null,
          effective: "from the next minute",
        }),
    });
    render(<ScoringEditor debounceMs={0} />);
    fireEvent.change(await screen.findByLabelText("k"), { target: { value: "3" } });
    const save = screen.getByRole("button", { name: "Save changes" });
    await waitFor(() => expect(save).toBeEnabled());
    fireEvent.click(save);
    expect(await screen.findByText(/ADR and rollover settings apply at the next pre-market prepare/)).toBeInTheDocument();
  });
});
