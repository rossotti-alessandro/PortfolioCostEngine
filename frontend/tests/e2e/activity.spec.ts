import { expect, test } from "@playwright/test";

/** Activity log (SC-11.8): the admin sees sign-ins with a passed tamper check, also on a phone. SYNTHETIC. */
test("activity log lists sign-ins and shows the tamper check", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/activity");
  await expect(page.getByRole("heading", { name: "Activity log" })).toBeVisible();
  await expect(page.getByText(/Tamper check passed\. Entries checked: \d+/)).toBeVisible();
  await page.getByLabel("Show").selectOption({ label: "Sign-ins" });
  await expect(page.getByRole("list", { name: "Activity" }).getByText("Signed in").first()).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(0);
});

/** Team (SC-8.47): an access action names its effect and waits for a yes; the log then says it in words. SYNTHETIC. */
test("resetting a password asks first and is logged in words", async ({ page }) => {
  const username = `synthetic.team${Date.now() % 100000}`;
  await page.goto("/crm");
  const csrf = await page.evaluate(async () => (await (await fetch("/api/auth/me")).json()).csrf_token);
  const made = await page.request.post("/api/admin/users", {
    data: { username, display_name: "SYNTHETIC Person", roles: ["analyst"] },
    headers: { "X-CSRF-Token": csrf, "X-Role": "admin" },
  });
  expect(made.status()).toBe(201);

  await page.goto("/admin");
  await page.getByRole("button", { name: `Manage ${username}` }).click();
  await page.getByRole("button", { name: "Reset password" }).click();
  await expect(page.getByRole("dialog")).toContainText("authenticator app is removed");
  await expect(page.getByTestId("one-time-password")).toHaveCount(0);
  await page.getByRole("dialog").getByRole("button", { name: "Reset password" }).click();
  await expect(page.getByTestId("one-time-password")).toBeVisible();

  await page.goto("/activity");
  await expect(page.getByText(`Reset a password · ${username}`)).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download CSV" }).click();
  expect((await download).suggestedFilename()).toBe("activity-log.csv");
});
