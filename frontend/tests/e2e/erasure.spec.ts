import { expect, test } from "@playwright/test";

/** Erasure on request (SC-11.11): a senior erases a cost review; the activity log still passes its check. SYNTHETIC. */
test("a senior erases a cost review and the tamper check still passes", async ({ page }) => {
  const code = `ERASE-${Date.now() % 100000}`;
  await page.goto("/crm");
  await page.evaluate(() => localStorage.setItem("pce.role", "senior"));
  const csrf = await page.evaluate(async () => (await (await fetch("/api/auth/me")).json()).csrf_token);
  const made = await page.request.post("/api/prospects", {
    data: { code, label: "SYNTHETIC erase", domicile: "CH" },
    headers: { "X-CSRF-Token": csrf, "X-Role": "senior" },
  });
  expect(made.status()).toBe(201);

  await page.goto("/prospects");
  await page.getByRole("button", { name: `Delete ${code}` }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel(`Type ${code} to confirm`).fill(code);
  await dialog.getByRole("button", { name: "Delete for good" }).click();
  await expect(page.getByRole("button", { name: `Delete ${code}` })).toHaveCount(0);

  await page.goto("/activity");
  await expect(page.getByText(/Tamper check passed/)).toBeVisible();
  await expect(page.getByText("Deleted a cost review").first()).toBeVisible();
  await page.evaluate(() => localStorage.removeItem("pce.role"));
});

test("a senior exports a client's data and deletes one document", async ({ page }) => {
  await page.goto("/crm");
  await page.evaluate(() => localStorage.setItem("pce.role", "senior"));
  await page.goto("/prospects");
  await page.getByRole("button", { name: "Load synthetic demo" }).first().click();
  await expect(page).toHaveURL(/\/p\/\d+/, { timeout: 90_000 });
  const pid = page.url().match(/\/p\/(\d+)/)?.[1];
  await page.goto(`/p/${pid}/documents`);
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export client data" }).click();
  expect((await download).suggestedFilename()).toBe(`client-data-${pid}.zip`);

  await page.getByRole("button", { name: "Show all 11 documents" }).click();
  const doc = page.getByTitle(/termsheet_ZZBRCSMI0010/);
  await doc.click();
  await page.getByRole("button", { name: "Delete document" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Delete for good" }).click();
  await expect(doc).toHaveCount(0);
  await page.goto("/activity");
  await expect(page.getByText(/Tamper check passed/)).toBeVisible();
  await expect(page.getByText("Deleted a document").first()).toBeVisible();

  // put the demo back for the specs that follow: seeding adds only what is missing
  await page.goto("/prospects");
  await page.getByRole("button", { name: "Load synthetic demo" }).first().click();
  await expect(page).toHaveURL(/\/p\/\d+/, { timeout: 90_000 });
  await page.evaluate(() => localStorage.removeItem("pce.role"));
});
