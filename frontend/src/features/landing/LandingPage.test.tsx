import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import { LandingPage } from "./LandingPage";

const page = () =>
  render(
    <MemoryRouter>
      <LandingPage />
    </MemoryRouter>,
  );

describe("LandingPage", () => {
  it("leads with what the product is and a button into the flow board", () => {
    page();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(/F&O/);
    const hero = screen.getByRole("region", { name: "Introduction" });
    expect(within(hero).getByRole("link", { name: /Open the flow board/ })).toHaveAttribute("href", "/flow");
    expect(within(hero).getByRole("link", { name: /Dashboard/ })).toHaveAttribute("href", "/dashboard");
    expect(screen.getByRole("contentinfo")).toHaveTextContent(/not investment advice/i);
  });

  it("explains features, how it works and the principles", () => {
    page();
    const features = screen.getByRole("region", { name: "Features" });
    expect(within(features).getAllByRole("article").length).toBeGreaterThanOrEqual(6);
    expect(within(screen.getByRole("region", { name: "How it works" })).getAllByRole("listitem")).toHaveLength(3);
    expect(screen.getByRole("region", { name: "Principles" })).toHaveTextContent(/self-hosted/i);
  });

  it("has a working FAQ", () => {
    page();
    const faq = screen.getByRole("region", { name: "FAQ" });
    const first = within(faq).getAllByRole("group")[0] as HTMLDetailsElement;
    expect(first.open).toBe(false);
    fireEvent.click(within(first).getByText(/Is it free/i));
    expect(first.open).toBe(true);
  });

  it("offers ways to get in touch and navigation to every section", () => {
    page();
    const contact = screen.getByRole("region", { name: "Contact" });
    const hrefs = within(contact).getAllByRole("link").map((a) => a.getAttribute("href"));
    expect(hrefs.some((h) => h?.includes("github.com/LaKhWaN/open-market-flow/issues"))).toBe(true);
    expect(hrefs).toContain("mailto:upenderlakhwan@gmail.com");
    expect(contact).toHaveTextContent("upenderlakhwan@gmail.com");
    const nav = screen.getByRole("navigation", { name: "Page" });
    for (const name of ["Features", "How it works", "FAQ", "Contact"]) {
      expect(within(nav).getByRole("link", { name })).toHaveAttribute("href", expect.stringMatching(/^#/));
    }
  });
});
