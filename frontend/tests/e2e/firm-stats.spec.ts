import { expect, test } from "@playwright/test";

/** Firm overview (SC-8.32) above the client list, on the SYNTHETIC demo: four figures, no sideways scroll. */

for (const width of [390, 1280]) {
  test(`firm overview shows cost, confidence, saving and reviews at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/prospects");
    await page.waitForLoadState("networkidle");
    if (!(await page.getByRole("row", { name: /P-1042/ }).count())) {
      await page.getByRole("button", { name: "Load synthetic demo" }).first().click();
      await expect(page).toHaveURL(/\/p\/\d+/, { timeout: 90_000 });
      await page.goto("/prospects");
    }
    const firm = page.getByRole("region", { name: "Firm overview" });
    await expect(firm).toContainText(/Typical cost\s*at least\s*\d+ bps/);
    // a phone shows two of the four, so the list starts on the first screen
    if (width > 640) await expect(firm).toContainText(/Data confidence\s*\d+ \/ 100/);
    else await expect(firm.getByText("Data confidence")).toBeHidden();
    await expect(firm).toContainText("Saving pipeline");
    await expect(firm).toContainText("not with a market benchmark");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    if (process.env.SHOT_DIR) await firm.screenshot({ path: `${process.env.SHOT_DIR}/firm-${width}.png` });
  });
}
