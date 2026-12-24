import { expect, test } from "@playwright/test";

/** Cost review list (SC-8.46): search, status and sort live in the address. SYNTHETIC data. */
test("the review list searches, filters and sorts, and keeps the choice on reload", async ({ page }) => {
  const tag = `LIST-${Date.now() % 100000}`;
  await page.goto("/crm");
  const csrf = await page.evaluate(async () => (await (await fetch("/api/auth/me")).json()).csrf_token);
  for (const n of [1, 2])
    expect(
      (
        await page.request.post("/api/prospects", {
          data: { code: `${tag}-${n}`, label: `SYNTHETIC ${tag} ${n}`, domicile: "CH" },
          headers: { "X-CSRF-Token": csrf },
        })
      ).status(),
    ).toBe(201);

  await page.goto("/prospects");
  await page.getByLabel("Search by name or code").fill(tag);
  await page.getByRole("button", { name: /^Awaiting documents \d+/ }).click();
  await page.getByRole("columnheader", { name: "Prospect" }).getByRole("button").click();
  const rows = page.getByRole("row", { name: new RegExp(tag) });
  await expect(rows).toHaveCount(2);
  await page.reload();
  await expect(rows).toHaveCount(2);
  await expect(rows.first()).toContainText(`${tag} 1`);
  await page.getByRole("columnheader", { name: "Prospect" }).getByRole("button").click();
  await expect(rows.first()).toContainText(`${tag} 2`);

  await page.getByLabel("Search by name or code").fill("nobody-has-this-code");
  await page.getByRole("button", { name: "Clear search and filter" }).click();
  await expect(page).toHaveURL(/\/prospects$/);
});
