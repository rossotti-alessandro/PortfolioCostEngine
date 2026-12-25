import { expect, test } from "@playwright/test";
import { statement } from "./statement";

/** A statement that prints no currency (SC-5.82): its amounts count only once a person says it. SYNTHETIC. */

const ROWS = [
  ["Security", "Quantity", "Price", "Market Value"],
  ["Alpha Synthetic Fund", "100", "125.50", "12,550.00"],
  ["Beta Synthetic Fund", "40", "210.25", "8,410.00"],
  ["Gamma Synthetic Fund", "300", "18.20", "5,460.00"],
];

test("the currency of a statement is asked once, then its amounts count", async ({ page }) => {
  await page.goto("/prospects");
  await page.getByRole("button", { name: "New prospect" }).click();
  await page.getByLabel("Prospect code").fill("P-CURRENCY");
  await page.getByLabel("Display name").fill("No currency (synthetic)");
  await page.getByRole("button", { name: "Create and upload documents" }).click();
  await expect(page).toHaveURL(/\/p\/\d+\/documents/);
  const pid = page.url().match(/\/p\/(\d+)/)?.[1];
  const assets = async () =>
    (await (await page.request.get(`/api/prospects/${pid}/analysis`)).json()).holdings.map(
      (h: { value: string | null }) => h.value,
    );
  await page.getByLabel("Choose files to upload").setInputFiles({
    name: "statement_synthetic.pdf",
    mimeType: "application/pdf",
    buffer: statement(ROWS),
  });
  await page
    .getByRole("button", { name: /statement/i })
    .first()
    .click({ timeout: 60_000 });
  const ask = page.getByLabel(/The currency of \d+ amounts is not known/);
  await expect(ask).toBeVisible();
  expect(await assets()).toEqual([null, null, null]);
  await ask.selectOption("CHF");
  await expect(ask).toHaveCount(0);
  expect(await assets()).toEqual(["12550.00", "8410.00", "5460.00"]);
});
