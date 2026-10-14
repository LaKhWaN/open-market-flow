import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { methodologyFixture } from "../test/fixtures";
import { jsonResponse } from "../test/mockFetch";
import { defaultRoutes, renderApp } from "../test/renderApp";

describe("MethodologyPage", () => {
  it("renders the generated markdown, including tables", async () => {
    renderApp("/methodology");
    expect(await screen.findByRole("heading", { level: 2, name: "Strength score" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Methodology" })).toBeInTheDocument();
    const table = screen.getByRole("table");
    expect(table).toHaveTextContent("strength.k");
    expect(table).toHaveTextContent("2.0");
    expect(screen.getByText(/same configuration the engine runs with/)).toBeInTheDocument();
  });

  it("does not render raw HTML from the markdown", async () => {
    const { container } = renderApp("/methodology", {
      ...defaultRoutes(),
      "/api/methodology": { ...methodologyFixture, markdown: "# Methodology\n\n<b>bold</b><script>window.x = 1</script>\n\nPlain text." },
    });
    expect(await screen.findByText("Plain text.")).toBeInTheDocument();
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("b")).toBeNull();
  });

  it("shows an error when the methodology cannot be loaded", async () => {
    renderApp("/methodology", {
      ...defaultRoutes(),
      "/api/methodology": () => jsonResponse({ detail: "scoring.yaml is invalid" }, 500),
    });
    expect(await screen.findByRole("alert")).toHaveTextContent("scoring.yaml is invalid");
    expect(screen.getByRole("heading", { level: 1, name: "Methodology" })).toBeInTheDocument();
  });
});
