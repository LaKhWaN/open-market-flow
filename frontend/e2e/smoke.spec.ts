import { expect, test, type Page } from "@playwright/test";
import { mockApi } from "./mockApi";

async function horizontalOverflow(page: Page): Promise<number> {
  return page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
}

test.describe("board", () => {
  test.beforeEach(async ({ page }) => {
    await mockApi(page);
  });

  test("renders both boards, IST times and the detail drawer", async ({ page }) => {
    await page.goto("/board");
    await expect(page.getByRole("status")).toContainText("LIVE");
    await expect(page.getByTestId("as-of")).toContainText("As of 10:05 IST");

    const bullish = page.getByRole("list", { name: "Bullish board" });
    const bearish = page.getByRole("list", { name: "Bearish board" });
    await expect(bullish.getByRole("listitem")).toHaveCount(3);
    await expect(bearish.getByRole("listitem")).toHaveCount(2);
    await expect(page.getByRole("contentinfo")).toContainText("not investment advice");

    await bullish.getByRole("button", { name: /^1\. ALPHA,/ }).click();
    const dialog = page.getByRole("dialog", { name: "ALPHA" });
    await expect(dialog).toBeVisible();
    await expect(page).toHaveURL(/\?stock=ALPHA$/);
    await expect(dialog.getByRole("region", { name: "Why it's here" })).toBeVisible();
    await expect(dialog.getByText("Data as of 10:05 IST", { exact: false })).toBeVisible();

    await page.keyboard.press("Escape");
    await expect(dialog).toBeHidden();
    await expect(page).not.toHaveURL(/stock=/);
    expect(await horizontalOverflow(page)).toBeLessThanOrEqual(0);
  });

  test("lays the boards out for the viewport", async ({ page }, testInfo) => {
    await page.goto("/board");
    const bull = await page.getByRole("list", { name: "Bullish board" }).boundingBox();
    const bear = await page.getByRole("list", { name: "Bearish board" }).boundingBox();
    expect(bull).not.toBeNull();
    expect(bear).not.toBeNull();
    if (!bull || !bear) return;
    if (testInfo.project.name === "phone") {
      expect(bear.y).toBeGreaterThanOrEqual(bull.y + bull.height - 1); // stacked
    } else {
      expect(bear.x).toBeGreaterThan(bull.x + bull.width - 1); // side by side
    }
    expect(await horizontalOverflow(page)).toBeLessThanOrEqual(0);
  });

  test("opens the detail as a full-width sheet on phones", async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "phone", "phone-only layout check");
    await page.goto("/board?stock=ALPHA");
    const dialog = page.getByRole("dialog", { name: "ALPHA" });
    await expect(dialog).toBeVisible();
    const box = await dialog.boundingBox();
    expect(box?.width ?? 0).toBeGreaterThanOrEqual(389);
    expect(await horizontalOverflow(page)).toBeLessThanOrEqual(0);
  });
});

test.describe("waiting state", () => {
  test("explains when the first board will appear", async ({ page }) => {
    await mockApi(page, { snapshot: false });
    await page.goto("/dashboard");
    await expect(page.getByText(/Waiting for the first board/)).toBeVisible();
    expect(await horizontalOverflow(page)).toBeLessThanOrEqual(0);
  });
});

for (const [path, heading] of [
  ["/replay", "Replay"],
  ["/methodology", "Methodology"],
  ["/settings", "Settings"],
  ["/journal", "Journal"],
] as const) {
  test(`${path} renders without horizontal scroll`, async ({ page }) => {
    await mockApi(page);
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1, name: heading })).toBeVisible();
    expect(await horizontalOverflow(page)).toBeLessThanOrEqual(0);
  });
}

test("unknown paths show the not-found page", async ({ page }) => {
  await mockApi(page);
  await page.goto("/does-not-exist");
  await expect(page.getByRole("heading", { level: 1, name: "Page not found" })).toBeVisible();
});

test.describe("flow board", () => {
  test.beforeEach(async ({ page }) => {
    await mockApi(page);
  });

  test("shows the boards and opens a stock with previous/next", async ({ page }, testInfo) => {
    await page.goto("/flow");
    await expect(page.getByRole("status", { name: /Data freshness: LIVE/ })).toBeVisible();
    await expect(page.getByRole("region", { name: "Indices and market mood" }).getByRole("group", { name: "NIFTY 50" })).toContainText("22,777.85");
    if (testInfo.project.name === "phone") {
      const list = page.getByRole("list", { name: "Bullish stocks" });
      await expect(list.getByRole("listitem")).toHaveCount(3);
      await list.getByRole("button", { name: /^ALPHA/ }).click();
    } else {
      await page.getByRole("button", { name: /^ALPHA .*bullish rank 1$/ }).first().click();
    }
    const dialog = page.getByRole("dialog", { name: "ALPHA detail" });
    await expect(dialog).toBeVisible();
    await expect(dialog.getByText("1 / 3")).toBeVisible();
    await dialog.getByRole("button", { name: "Next →" }).click();
    await expect(page.getByRole("dialog", { name: "BRAVO detail" })).toBeVisible();
    await page.keyboard.press("Escape");
    expect(await horizontalOverflow(page)).toBeLessThanOrEqual(0);
  });
});

test.describe("home", () => {
  test("summarises the market and opens a top stock", async ({ page }) => {
    await mockApi(page);
    await page.goto("/dashboard");
    await expect(page.getByRole("heading", { level: 1, name: "Market today" })).toBeVisible();
    const bull = page.getByRole("region", { name: "Strongest bullish" });
    await expect(bull.getByRole("button")).toHaveCount(3);
    await bull.getByRole("button", { name: /^ALPHA/ }).click();
    await expect(page.getByRole("dialog", { name: "ALPHA detail" })).toBeVisible();
    await page.keyboard.press("Escape");
    await page.getByRole("navigation", { name: "Sections" }).getByRole("link", { name: /Classic board/ }).click();
    await expect(page).toHaveURL(/\/board$/);
    expect(await horizontalOverflow(page)).toBeLessThanOrEqual(0);
  });
});

test.describe("landing", () => {
  test("explains the product and leads into the flow board", async ({ page }) => {
    await mockApi(page);
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toContainText("F&O market");
    await page.getByRole("region", { name: "FAQ" }).getByText("Is it free?").click();
    await expect(page.getByText(/open source, and Upstox offers/)).toBeVisible();
    expect(await horizontalOverflow(page)).toBeLessThanOrEqual(0);
    await page.getByRole("region", { name: "Introduction" }).getByRole("link", { name: /Open the flow board/ }).click();
    await expect(page).toHaveURL(/\/flow$/);
  });
});
