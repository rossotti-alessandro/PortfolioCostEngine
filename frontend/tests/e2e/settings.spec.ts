/** Settings area (SC-11.27): one draft across sections, a question before losing it, history with a way back. */
import { expect, test } from "@playwright/test";

test("change a rule, keep it on leaving by mistake, save, go back to the earlier version", async ({ page }) => {
  await page.goto("/settings");
  await expect(page).toHaveURL(/\/settings\/rules$/);
  const save = page.getByRole("button", { name: "Save settings" });
  await expect(page.getByRole("radio", { name: /Balanced/ })).toBeChecked();
  await expect(save).toHaveCount(0);

  await page.getByRole("radio", { name: /Strict/ }).check();
  await page.getByLabel("A person confirms every figure above (CHF)").fill("abc");
  await expect(save).toBeDisabled();
  await page.getByLabel("A person confirms every figure above (CHF)").fill("5000");

  // another section keeps the draft; leaving the area asks first
  await page.getByRole("link", { name: "Server status" }).click();
  await expect(page.getByText("Virus scan of uploads")).toBeVisible();
  await page.getByRole("link", { name: "Cost reviews" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Keep editing" }).click();
  await save.click();
  await expect(page.getByText("Saved", { exact: true })).toBeVisible();

  await page.getByRole("link", { name: "Change history" }).click();
  const first = page.getByRole("list", { name: "Change history" }).getByRole("listitem").first();
  await expect(first).toContainText("from Balanced to Strict");
  await expect(first).toContainText("from Off to CHF 5'000.00");
  await first.getByRole("button", { name: "Go back to before this" }).click();
  await save.click();
  await expect(first).toContainText("from Strict to Balanced");
  await page.getByRole("link", { name: "Review rules" }).click();
  await expect(page.getByRole("radio", { name: /Balanced/ })).toBeChecked();
});
