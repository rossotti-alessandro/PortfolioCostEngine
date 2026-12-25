import { expect, test } from "@playwright/test";
import { statement } from "./statement";

/** A table the app cannot read by itself: no price is printed, so no row proves itself. SYNTHETIC. */
const ROWS = [
  ["Holding", "Units held", "Rating", "Market Value CHF"],
  ["Alpha Synthetic Fund", "120", "A1", "18,450.00"],
  ["Beta Synthetic Fund", "75", "B2", "9,310.50"],
  ["Gamma Synthetic Fund", "310", "A3", "41,077.25"],
  ["Delta Synthetic Fund", "42", "C1", "3,905.10"],
];

test("a person names the columns of a table once, on a phone, and can take it back", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/prospects");
  await page.getByRole("button", { name: "New prospect" }).click();
  await page.getByLabel("Prospect code").fill("P-COLUMNS");
  await page.getByLabel("Display name").fill("Columns (synthetic)");
  await page.getByRole("button", { name: "Create and upload documents" }).click();
  await expect(page).toHaveURL(/\/p\/\d+\/documents/);
  const id = page.url().match(/\/p\/(\d+)/)?.[1];
  const values = async () =>
    (await (await page.request.get(`/api/prospects/${id}/analysis`)).json()).holdings.map((h: { value: string }) =>
      Number(h.value),
    );
  await page.getByLabel("Choose files to upload").setInputFiles({
    name: "columns_synthetic.pdf",
    mimeType: "application/pdf",
    buffer: statement(ROWS),
  });
  await page
    .getByRole("button", { name: /statement/i })
    .first()
    .click({ timeout: 60_000 });
  expect(await values()).toEqual([]);
  await page.getByRole("button", { name: "Show the columns" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByRole("img", { name: "The table on page 1" })).toBeVisible();
  const read = dialog.getByRole("button", { name: "Read the table" });

  await dialog.getByLabel(/Market Value/).selectOption("ignore");
  await expect(read).toBeDisabled();
  await dialog.getByLabel(/Holding/).selectOption("name");
  await dialog.getByLabel(/Units held/).selectOption("quantity");
  await dialog.getByLabel(/Market Value/).selectOption("value");
  expect(await dialog.evaluate((d) => d.scrollWidth <= d.clientWidth)).toBe(true);
  await read.click();
  await expect(dialog.getByText("Holdings read in this document: 4 (before: 0). To check: 4.")).toBeVisible();
  expect((await values()).sort()).toEqual([18450, 3905.1, 41077.25, 9310.5]);
  await dialog.getByRole("button", { name: "Done" }).click();

  await page.getByRole("button", { name: "Change the columns" }).click();
  await dialog.getByRole("button", { name: "Forget these columns" }).click();
  await expect(page.getByRole("button", { name: "Show the columns" })).toBeVisible();
  expect(await values()).toEqual([]);
});
