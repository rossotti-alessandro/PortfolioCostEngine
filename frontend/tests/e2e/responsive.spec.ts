import { type Page, expect, test } from "@playwright/test";

/** Phone and tablet widths (SC-8.24): content first, navigation behind a menu, nothing scrolls sideways. SYNTHETIC data. */

/** The demo review in the list: a table row, or a card on a phone (SC-8.39). */
const demoReview = (page: Page) =>
  page.getByRole("row", { name: /P-1042/ }).or(page.getByRole("button", { name: /^Prospect P-1042/ }));

async function demoProspect(page: Page): Promise<string> {
  await page.goto("/prospects");
  await expect(page.getByRole("heading", { name: "Clients", exact: true })).toBeVisible();
  const row = demoReview(page);
  await page.waitForLoadState("networkidle");
  if (!(await row.count())) {
    await page.getByRole("button", { name: "Load synthetic demo" }).first().click();
    await expect(page).toHaveURL(/\/p\/\d+/, { timeout: 60_000 });
    await page.goto("/prospects");
  }
  await row.click();
  await expect(page).toHaveURL(/\/p\/\d+/);
  return page.url().match(/\/p\/(\d+)/)?.[1] as string;
}

const noSideScroll = async (page: Page) =>
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(
    page.viewportSize()?.width ?? 0,
  );

test.describe("phone", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("content first, menu opens and navigates, steps scroll, no sideways page", async ({ page }) => {
    const pid = await demoProspect(page);
    await page.goto(`/p/${pid}/costs`);
    await expect(page.getByRole("heading", { level: 1 })).toBeInViewport();
    await expect(page.getByRole("navigation", { name: "Main" })).not.toBeInViewport();
    await expect(
      page.getByRole("navigation", { name: "Review workflow" }).getByRole("link", { name: /Costs/ }),
    ).toBeInViewport();
    for (const r of ["documents", "review", "costs", "compare", "report", "internal"]) {
      await page.goto(`/p/${pid}/${r}`);
      await noSideScroll(page);
    }
    await page.getByRole("button", { name: "Open menu", exact: true }).click();
    await expect(page.getByRole("navigation", { name: "Main" })).toBeInViewport();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("navigation", { name: "Main" })).not.toBeInViewport();
    await page.getByRole("button", { name: "Open menu", exact: true }).click();
    await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Library" }).click();
    await expect(page.getByRole("heading", { name: "Library", level: 1 })).toBeVisible();
    await expect(page.getByRole("navigation", { name: "Main" })).not.toBeInViewport();
    await noSideScroll(page);
  });
});

test("phone: a source row too small to read starts enlarged and can be fitted to the card", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const pid = await demoProspect(page);
  await page.goto(`/p/${pid}/costs`);
  await page.getByTitle("How is this calculated?").first().click();
  const panel = page.getByRole("dialog");
  await panel.getByRole("row", { name: /Global Equity Leaders Fund A CHF Fund ongoing/ }).click();
  const crop = panel.getByTestId("source-crop");
  const width = async () => (await crop.boundingBox())?.width ?? 0;
  await expect.poll(width).toBeGreaterThan(390);
  await panel.getByRole("button", { name: "Zoom out" }).first().click();
  await expect.poll(width).toBeLessThan(390);
  await panel.getByRole("button", { name: "Zoom in" }).first().click();
  await expect.poll(width).toBeGreaterThan(390);
  await noSideScroll(page);
});

for (const width of [390, 820, 1280, 1440])
  test(`${width} px: cost and comparison tables show whole amounts (SC-8.43, SC-8.54)`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const pid = await demoProspect(page);
    for (const r of ["costs", "compare"]) {
      await page.goto(`/p/${pid}/${r}`);
      await expect(page.locator("main table").filter({ visible: true }).first()).toBeVisible();
      if (r === "compare") await page.getByRole("button", { name: /every line of the proposal/ }).click();
      const folded = page.locator('main table button[aria-expanded="false"]').filter({ visible: true });
      while (await folded.count()) await folded.first().click();
      const tooWide = await page.evaluate(() =>
        [...document.querySelectorAll("main table")]
          .filter((x) => x.scrollWidth > (x.parentElement as HTMLElement).clientWidth)
          .map((x) => `${x.textContent?.slice(0, 40)} ${x.scrollWidth} > ${x.parentElement?.clientWidth}`),
      );
      expect(tooWide).toEqual([]);
      await noSideScroll(page);
    }
  });

test.describe("phone tab bar", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test("tabs reach the main places and Scan opens the camera for the open review", async ({ page }) => {
    const pid = await demoProspect(page);
    const tabs = page.getByRole("navigation", { name: "Phone tabs" });
    await expect(tabs).toBeInViewport();
    await tabs.getByRole("link", { name: "Scan a document" }).click();
    await expect(page.getByRole("dialog", { name: "Scan with camera" })).toBeVisible();
    await expect(page).toHaveURL(new RegExp(`/p/${pid}/documents$`)); // the ?scan=1 hand-off is consumed
    await page.keyboard.press("Escape");
    await tabs.getByRole("link", { name: "Clients" }).click();
    await expect(page.getByRole("heading", { name: "Clients", exact: true })).toBeVisible();
    // outside a review, Scan first asks which review the pages belong to
    await tabs.getByRole("link", { name: "Scan a document" }).click();
    await expect(page.getByText("Choose the cost review for this scan.")).toBeVisible();
    await demoReview(page).click();
    await expect(page.getByRole("dialog", { name: "Scan with camera" })).toBeVisible();
    await noSideScroll(page);
  });
});

test.describe("phone in Italian", () => {
  test.use({ viewport: { width: 390, height: 844 } });

  // SC-8.36: longer Italian labels pushed the request buttons and the trace amounts past the edge.
  test("costs and the trace panel stay within the screen", async ({ page }) => {
    const pid = await demoProspect(page);
    await page.evaluate(() => localStorage.setItem("feelens.lang", "it"));
    await page.goto(`/p/${pid}/costs`);
    await expect(page.getByRole("heading", { name: "Costi attuali" })).toBeVisible();
    await noSideScroll(page);
    await page.getByTitle("Come è calcolato?").first().click();
    const dlg = page.getByRole("dialog");
    await expect(dlg.getByRole("row").first()).toBeVisible();
    expect(await dlg.evaluate((d) => d.scrollWidth - d.clientWidth)).toBeLessThanOrEqual(0);
    await noSideScroll(page);
    await page.evaluate(() => localStorage.setItem("feelens.lang", "en"));
  });
});

test.describe("wide window", () => {
  test("has no phone tab bar", async ({ page }) => {
    await page.goto("/crm");
    await expect(page.getByRole("navigation", { name: "Phone tabs" })).toBeHidden();
  });
});

test("wide window collapses the sidebar and keeps it closed", async ({ page }) => {
  await page.addInitScript(() => localStorage.removeItem("feelens.nav"));
  await page.goto("/catalogue");
  const nav = page.getByRole("navigation", { name: "Main" });
  await expect(nav).toBeVisible();
  const main = page.locator("main#main");
  const openWidth = (await main.boundingBox())?.width ?? 0;
  await page.getByRole("button", { name: "Close menu", exact: true }).click();
  await expect(nav).toBeHidden();
  const closedWidth = (await main.boundingBox())?.width ?? 0;
  expect(closedWidth).toBeGreaterThan(openWidth);
  await page.getByRole("button", { name: "Open menu", exact: true }).click();
  await expect(nav).toBeVisible();
  const restored = (await main.boundingBox())?.width ?? 0;
  expect(restored).toBeLessThan(closedWidth);
  await page.getByRole("button", { name: "Close menu", exact: true }).click();
  // The link is in the collapsed column. A DOM click is a client-side route change, which must not open it again.
  await page.evaluate(() => document.querySelector<HTMLAnchorElement>('#app-nav a[href="/crm"]')?.click());
  await expect(page.getByRole("heading", { name: "Clients", exact: true })).toBeVisible();
  await expect(nav).toBeHidden();
});

test("skip link is the first tab stop and moves focus to the content", async ({ page }) => {
  await page.goto("/prospects");
  await expect(page.getByRole("heading", { name: "Clients", exact: true })).toBeVisible();
  await page.keyboard.press("Tab");
  const skip = page.getByRole("link", { name: "Skip to content" });
  await expect(skip).toBeFocused();
  await skip.press("Enter");
  await expect(page.locator("main#main")).toBeFocused();
});

test.describe("tablet", () => {
  test.use({ viewport: { width: 820, height: 1180 }, hasTouch: true });

  test("no sideways page, and (i) opens on a tap", async ({ page }) => {
    const pid = await demoProspect(page);
    for (const r of ["documents", "review", "costs", "compare", "report", "internal"]) {
      await page.goto(`/p/${pid}/${r}`);
      await noSideScroll(page);
    }
    await page.goto(`/p/${pid}/documents`);
    await page.getByRole("button", { name: "More information" }).first().tap();
    await expect(page.getByRole("tooltip")).toBeVisible();
  });
});

test.describe("phone CRM", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });

  test("home shows what is due today and a stage list, no sideways page; a tap opens the contact", async ({ page }) => {
    const me = await (await page.request.get("/api/auth/me")).json();
    await page.request.post("/api/crm/demo/seed", { headers: { "X-CSRF-Token": me.csrf_token } });
    await page.goto("/crm");
    await expect(page.getByRole("heading", { name: "Needs you today" })).toBeVisible();
    await expect(page.getByRole("region", { name: "Lead" })).toHaveCount(0); // no kanban on a phone
    await noSideScroll(page);
    await page.getByRole("tablist", { name: "Stages" }).getByRole("tab", { name: /^Lead/ }).tap();
    const rows = page.getByRole("list", { name: "Clients" }).getByRole("listitem");
    await expect(rows.first()).toBeVisible();
    await expect(rows.first().getByLabel(/^Move .* to$/)).toBeAttached();
    await page.screenshot({ path: "../artifacts/e2e/crm-phone.png", fullPage: true });
    await rows.first().getByRole("link").tap();
    await expect(page).toHaveURL(/\/crm\/c\/\d+$/);
    await noSideScroll(page);
  });
});
