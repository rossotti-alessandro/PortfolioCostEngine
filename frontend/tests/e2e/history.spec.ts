import { expect, test } from "@playwright/test";

/** Who opened and changed what (SC-11.44). SYNTHETIC. */
test("a contact change shows old and new value, and the log says who opened the client", async ({ page }) => {
  await page.goto("/crm");
  const csrf = (await (await page.request.get("/api/auth/me")).json()).csrf_token;
  const as = (role: string) => ({ "X-CSRF-Token": csrf, "X-Role": role });
  const name = `SYNTHETIC History ${Date.now() % 100000}`;
  const made = await page.request.post("/api/crm/contacts", {
    data: { name, email: "old@example.com" },
    headers: as("analyst"),
  });
  const cid = (await made.json()).id;
  await page.request.patch(`/api/crm/contacts/${cid}`, {
    data: { email: "new@example.com", source: "referral" },
    headers: as("analyst"),
  });
  await page.goto(`/crm/c/${cid}`);
  await expect(page.getByText("Email: old@example.com → new@example.com")).toBeVisible();
  await expect(page.getByText("Source: Other → Client referral")).toBeVisible();

  await page.goto("/activity");
  await expect(page.getByText(/Tamper check passed/)).toBeVisible();
  await page.getByLabel("Show").selectOption("crm.");
  await expect(page.getByText("Edited a contact · Email, Source").first()).toBeVisible();
  await expect(page.getByText("Opened a contact").first()).toBeVisible();
});
