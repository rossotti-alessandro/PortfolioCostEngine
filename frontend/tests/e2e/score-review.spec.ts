import { expect, test } from "@playwright/test";

/** A senior sends a client's score back with a reason; everyone sees it until someone works on it (SC-8.58). SYNTHETIC. */
test("a score sent back stays visible until someone works on it", async ({ page }) => {
  await page.goto("/crm");
  await page.evaluate(() => localStorage.setItem("pce.role", "senior"));
  const csrf = (await (await page.request.get("/api/auth/me")).json()).csrf_token;
  const headers = { "X-CSRF-Token": csrf, "X-Role": "senior" };
  const label = `SYNTHETIC Review ${Date.now() % 100000}`;
  const created = await page.request.post("/api/prospects", {
    data: { code: `REV-${Date.now() % 100000}`, label, domicile: "CH" },
    headers,
  });
  const pid = (await created.json()).id;
  const add = (kind: string, name: string, amount: string) =>
    page.request.post(`/api/prospects/${pid}/manual`, {
      data: { kind, institution: "Bank A", label: name, amount, source: "SYNTHETIC statement, page 1" },
      headers,
    });
  expect((await add("position", "SYNTHETIC Fund", "250000")).status()).toBe(201);

  await page.goto(`/p/${pid}/report`);
  const approve = page.getByRole("button", { name: "Approve for client use" });
  const back = page.getByRole("button", { name: "Send back to the analyst" });
  await expect(approve).toBeDisabled(); // open points: approving needs a reason
  await expect(back).toBeDisabled();
  await page.getByLabel(/^Reason/).fill("SYNTHETIC: ask for the fee schedule");
  await expect(approve).toBeEnabled();
  await back.click();

  const banner = page.locator("output", { hasText: "Sent back by" });
  await expect(banner).toContainText("ask for the fee schedule");
  await page.goto(`/p/${pid}/costs`);
  await expect(banner).toBeVisible();
  await page.goto("/prospects?status=returned");
  await expect(page.getByText(label).first()).toBeVisible();

  expect((await add("position", "SYNTHETIC Bond", "1000")).status()).toBe(201);
  await page.goto(`/p/${pid}/report`);
  await expect(page.getByText("Worked on since it was sent back")).toBeVisible();
  await expect(banner).toHaveCount(0);
});
