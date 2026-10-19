import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { ReplayState } from "../../api/types";
import { configureDisplay, resetDisplay } from "../../lib/format";
import { replayStateFixture, sessionsFixture } from "../../test/fixtures";
import { ReplayControls } from "./ReplayControls";

function setup(state: ReplayState | null, sessions = sessionsFixture) {
  const onStart = vi.fn();
  const onControl = vi.fn();
  const user = userEvent.setup();
  const utils = render(
    <ReplayControls sessions={sessions} state={state} busy={false} onStart={onStart} onControl={onControl} />,
  );
  return { ...utils, onStart, onControl, user };
}

describe("ReplayControls", () => {
  it("lists recorded sessions and starts the chosen one at the chosen speed", async () => {
    const { onStart, user } = setup(null);
    const session = screen.getByRole("combobox", { name: "Recorded session" });
    expect(screen.getAllByRole("option", { name: /min/ })).toHaveLength(2);
    await user.selectOptions(session, "2026-10-09");
    await user.selectOptions(screen.getByRole("combobox", { name: "Speed" }), "5");
    await user.click(screen.getByRole("button", { name: "Start" }));
    expect(onStart).toHaveBeenCalledWith("2026-10-09", 5);
  });

  it("says when there are no recordings yet", () => {
    setup(null, []);
    expect(screen.getByText(/No recorded sessions yet/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Start" })).not.toBeInTheDocument();
  });

  it("sends play, step and stop while paused, and pause while playing", async () => {
    const { onControl, user, rerender } = setup(replayStateFixture);
    await user.click(screen.getByRole("button", { name: "Play" }));
    await user.click(screen.getByRole("button", { name: "Step one minute" }));
    await user.click(screen.getByRole("button", { name: "Stop replay" }));
    expect(onControl.mock.calls.map(([body]) => body)).toEqual([
      { action: "play" },
      { action: "step" },
      { action: "stop" },
    ]);

    rerender(
      <ReplayControls
        sessions={sessionsFixture}
        state={{ ...replayStateFixture, playing: true }}
        busy={false}
        onStart={vi.fn()}
        onControl={onControl}
      />,
    );
    expect(screen.getByRole("button", { name: "Step one minute" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Pause" }));
    expect(onControl).toHaveBeenLastCalledWith({ action: "pause" });
  });

  it("previews while dragging and seeks once on release", () => {
    const { onControl } = setup(replayStateFixture);
    const slider = screen.getByRole("slider", { name: "Replay minute" });
    expect(slider).toHaveAttribute("aria-valuetext", "09:16 IST");
    fireEvent.change(slider, { target: { value: "30" } });
    expect(slider).toHaveAttribute("aria-valuetext", "09:46 IST");
    expect(onControl).not.toHaveBeenCalled();
    fireEvent.keyUp(slider, { key: "ArrowRight" });
    expect(onControl).toHaveBeenCalledWith({ action: "seek", minute: "09:46" });
    expect(onControl).toHaveBeenCalledTimes(1);
  });

  it("changes speed of a running replay", async () => {
    const { onControl, user } = setup(replayStateFixture);
    await user.selectOptions(screen.getByRole("combobox", { name: "Speed" }), "10");
    expect(onControl).toHaveBeenCalledWith({ action: "speed", speed: 10 });
  });

  it("disables the step button on the last minute", () => {
    setup({ ...replayStateFixture, minute: "15:30" });
    expect(screen.getByRole("button", { name: "Step one minute" })).toBeDisabled();
  });

  it("labels the replay clock IST for NSE", () => {
    setup({ ...replayStateFixture, minute: "09:16" });
    expect(screen.getByText(/· 09:16 IST$/)).toBeInTheDocument();
  });

  it("shows the replay clock in New York time for forex, not the FX market-time string", () => {
    configureDisplay({
      kind: "forex",
      broker: "ctrader",
      price_digits: 5,
      display_timezone: "America/New_York",
      session_open_display: "17:00",
      session_minutes: 1439,
      currency_symbol: "",
    });
    try {
      setup({ ...replayStateFixture, minute: "00:30", first_minute: "00:00", last_minute: "23:59" });
      expect(screen.getByText(/· 17:30 ET$/)).toBeInTheDocument();
      expect(screen.getByRole("slider", { name: "Replay minute" })).toHaveAttribute("aria-valuetext", "17:30 ET");
      expect(document.body.textContent).not.toContain("IST");
    } finally {
      resetDisplay();
    }
  });
});
