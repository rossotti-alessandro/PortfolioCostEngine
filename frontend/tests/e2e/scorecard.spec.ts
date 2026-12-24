import { type Page, expect, test } from "@playwright/test";

/** Client scorecard (SC-7.25) on the SYNTHETIC demo: folded under the answer, opens to its parts, on the client list too. */

async function demoProspect(page: Page): Promise<string> {
  await page.goto("/prospects");
  // a table row, or a card without the confidence line on a phone (SC-8.39)
  const row = page.getByRole("row", { name: /P-1042/ }).or(page.getByRole("button", { name: /^Prospect P-1042/ }));
  await page.waitForLoadState("networkidle");
  if (!(await row.count())) {
    await page.getByRole("button", { name: "Load synthetic demo" }).first().click();
    await expect(page).toHaveURL(/\/p\/\d+/);
    await page.goto("/prospects");
  }
  if ((page.viewportSize()?.width ?? 0) >= 640) await expect(row).toContainText(/Confidence \d+ of 100/);
  await row.click();
  await expect(page).toHaveURL(/\/p\/\d+/);
  return page.url().match(/\/p\/(\d+)/)?.[1] as string;
}

for (const width of [390, 1280]) {
  test(`data confidence opens to its four parts at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const pid = await demoProspect(page);
    await page.goto(`/p/${pid}/costs`);
    const fold = page.getByRole("button", { name: /Data confidence/ });
    await expect(fold).toContainText(/Confidence \d+ of 100 · (Strong|Supported|Indicative|Weak)/);
    await fold.click();
    for (const part of ["Cost categories evidenced", "Cost charged or contractual", "Values checked by a person"])
      await expect(page.getByText(part)).toBeVisible();
    await expect(page.getByText("What would raise it")).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    if (process.env.SHOT_DIR)
      await fold.locator("xpath=..").screenshot({ path: `${process.env.SHOT_DIR}/scorecard-${width}.png` });
  });
}
