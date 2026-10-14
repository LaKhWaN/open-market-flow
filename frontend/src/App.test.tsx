import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { App } from "./App";

describe("App scaffold", () => {
  it("renders the product name", () => {
    render(<App />);
    expect(screen.getByText("Open Market Flow")).toBeInTheDocument();
  });

  it("runs tests with the process timezone forced to UTC", () => {
    expect(new Date(0).getTimezoneOffset()).toBe(0);
  });
});
