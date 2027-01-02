import { type Page, expect, test } from "@playwright/test";

/** Guided tour at the first sign-in (SC-8.49), on the SYNTHETIC demo. Every step must find and box its element. */

const card = (page: Page) => page.locator('[aria-labelledby="tour-title"]');

async function firstSignIn(page: Page, lang: "en" | "it") {
  await page.addInitScript((l) => {
    if (sessionStorage.getItem("fresh")) return;
    sessionStorage.setItem("fresh", "1"); // once: a later reload must keep what the app stored
    for (const k of Object.keys(localStorage)) if (k.startsWith("feelens.tour.")) localStorage.removeItem(k);
    localStorage.setItem("feelens.lang", l);
  }, lang);
  await page.goto("/");
}

/** The box sits on the screen, and the card does not leave it. */
async function boxed(page: Page) {
  const view = page.viewportSize() as { width: number; height: number };
  const ring = page.getByTestId("tour-box");
  await expect(ring).toBeVisible();
  // wait until the page and the box stop moving
  let last = "";
  await expect
    .poll(async () => {
      const now = JSON.stringify(await ring.boundingBox());
      const still = now === last;
      last = now;
      return still;
    })
    .toBe(true);
  for (const b of [await ring.boundingBox(), await card(page).boundingBox()]) {
    expect(b?.x).toBeGreaterThanOrEqual(0);
    expect(b?.y).toBeGreaterThanOrEqual(0);
    expect((b?.x ?? 0) + (b?.width ?? 0)).toBeLessThanOrEqual(view.width);
    expect((b?.y ?? 0) + (b?.height ?? 0)).toBeLessThanOrEqual(view.height);
    expect(b?.height).toBeGreaterThan(20);
  }
}

for (const { name, lang, size, next, start } of [
  { name: "desktop", lang: "en", size: { width: 1440, height: 900 }, start: "Start the tour", next: "Next" },
  { name: "phone", lang: "it", size: { width: 390, height: 844 }, start: "Inizia il tour", next: "Avanti" },
] as const) {
  test(`a new person takes the whole tour on a ${name} (${lang})`, async ({ page }) => {
    await page.setViewportSize(size);
    await firstSignIn(page, lang);
    if (process.env.SHOT_DIR) await page.screenshot({ path: `${process.env.SHOT_DIR}/tour-${name}-0.png` });
    await page.getByRole("button", { name: start }).click();
    const steps = 10;
    for (let i = 1; i <= steps; i++) {
      await expect(card(page)).toContainText(new RegExp(`${i} (of|di) ${steps}`));
      await expect(page.getByTestId("tour-box")).toBeVisible({ timeout: 90_000 }); // the demo is read on step 3
      await boxed(page);
      if (process.env.SHOT_DIR) await page.screenshot({ path: `${process.env.SHOT_DIR}/tour-${name}-${i}.png` });
      if (i < steps) await card(page).getByRole("button", { name: next }).click();
    }
    await card(page).getByRole("button").last().click();
    await expect(card(page)).toHaveCount(0);
    await expect(page).toHaveURL(/\/p\/\d+\/costs$/);
    // offered once: a reload does not bring it back
    await page.reload();
    await expect(page.locator('[data-tour="total"]')).toBeVisible();
    await expect(page.getByRole("dialog")).toHaveCount(0);
  });
}

test("the cost step lets the person open the calculation, then goes on; Escape ends the tour", async ({ page }) => {
  await firstSignIn(page, "en");
  await page.getByRole("button", { name: "Start the tour" }).click();
  for (let i = 1; i < 5; i++) await card(page).getByRole("button", { name: "Next" }).click();
  await expect(card(page)).toContainText("See the known annual cost");
  await boxed(page);
  await page.locator('[data-tour="total"] button').first().click();
  const panel = page.locator('[role="dialog"]').filter({ hasText: "Known annual cost" }); // not the tour card;
  await expect(panel).toBeVisible();
  await page.keyboard.press("Escape"); // closes the panel only
  await expect(panel).toHaveCount(0);
  await expect(card(page)).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(card(page)).toHaveCount(0);
});

test("the account menu starts the tour again; Not now closes it", async ({ page }) => {
  await page.goto("/crm");
  await expect(page.getByRole("heading", { name: "Clients", exact: true })).toBeVisible();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.getByLabel("Account menu").click();
  await page.getByRole("button", { name: "Take the tour" }).click();
  await expect(page.getByRole("dialog", { name: "Welcome to FeeLens" })).toBeVisible();
  await page.getByRole("button", { name: "Not now" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

for (const width of [1440, 390]) {
  test(`with clients, step 1 boxes what is due today (${width} px)`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    const me = await (await page.request.get("/api/auth/me")).json();
    const seed = await page.request.post("/api/crm/demo/seed", { headers: { "X-CSRF-Token": me.csrf_token } });
    expect(seed.ok()).toBe(true);
    await firstSignIn(page, "en");
    await page.getByRole("button", { name: "Start the tour" }).click();
    await expect(page.locator('[data-tour="today"]')).toContainText("Needs you today");
    await boxed(page);
    const ring = await page.getByTestId("tour-box").boundingBox();
    const list = await page.locator('[data-tour="today"]').boundingBox();
    expect(Math.abs((ring?.y ?? 0) - (list?.y ?? 0))).toBeLessThan(12);
    if (process.env.SHOT_DIR) await page.screenshot({ path: `${process.env.SHOT_DIR}/tour-today-${width}.png` });
  });
}
