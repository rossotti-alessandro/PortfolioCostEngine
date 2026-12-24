import { type Page, expect, test } from "@playwright/test";

/** Document requests (SC-8.33) on the SYNTHETIC demo: one letter per bank, and it marks that bank's requests. */

async function demoProspect(page: Page): Promise<string> {
  await page.goto("/prospects");
  const row = page.getByRole("row", { name: /P-1042/ });
  await page.waitForLoadState("networkidle");
  if (!(await row.count())) {
    await page.getByRole("button", { name: "Load synthetic demo" }).first().click();
    await expect(page).toHaveURL(/\/p\/\d+/);
    await page.goto("/prospects");
  }
  await row.click();
  await expect(page).toHaveURL(/\/p\/\d+/);
  return page.url().match(/\/p\/(\d+)/)?.[1] as string;
}

test("letter to one bank downloads a PDF and marks only its requests", async ({ page }) => {
  const pid = await demoProspect(page);
  await page.goto(`/p/${pid}/costs`);
  await page.getByRole("button", { name: /^Documents to ask for/ }).click(); // folded by default
  const letter = page.getByRole("button", { name: "Download request letter for Bank Beta (Synthetic)" });
  await expect(letter).toBeVisible();
  const download = page.waitForEvent("download");
  await letter.click();
  expect((await download).suggestedFilename()).toMatch(/^request-letter-Bank-Beta-Synthetic-.*\.pdf$/);
  await expect(page.getByText("Requested today").first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Download request letter for Bank Beta (Synthetic)" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Download request letter for Bank Alpha (Synthetic)" })).toBeVisible();
  await expect(page.getByText("Received, but the gap is still open. Check:")).toBeVisible();
  await expect(page.getByRole("link", { name: /: Termsheet$/ })).toBeVisible();
  if (process.env.SHOT_DIR)
    await page
      .getByRole("heading", { name: "Documents to ask for" })
      .locator("xpath=ancestor::*[contains(@class,'rounded')][1]")
      .screenshot({ path: `${process.env.SHOT_DIR}/requests-1280.png` });
});
