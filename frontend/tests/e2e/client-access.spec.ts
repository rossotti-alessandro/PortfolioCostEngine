import { expect, test } from "@playwright/test";

/** Assigned clients only (SC-11.42): a senior assigns an analyst, who then opens that client and no other. SYNTHETIC. */
test("an analyst sees a client only after a senior assigns them", async ({ page, browser }) => {
  const username = `e2e.anna${Date.now() % 100000}`;
  await page.goto("/crm");
  await page.evaluate(() => localStorage.setItem("pce.role", "senior"));
  // page.request shares the signed-in cookie
  const csrf = (await (await page.request.get("/api/auth/me")).json()).csrf_token;
  const as = (role: string) => ({ "X-CSRF-Token": csrf, "X-Role": role });
  const made = await page.request.post("/api/admin/users", {
    data: { username, display_name: "SYNTHETIC Anna", roles: ["analyst"] },
    headers: as("admin"),
  });
  const otp = (await made.json()).one_time_password;
  const code = `ACC-${Date.now() % 100000}`;
  const created = await page.request.post("/api/prospects", {
    data: { code, label: "SYNTHETIC Client", domicile: "CH" },
    headers: as("senior"),
  });
  const pid = (await created.json()).id;

  await page.goto("/settings");
  const box = page.getByLabel(/^Assigned clients only/);
  await box.check();
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect
    .poll(async () => (await (await page.request.get("/api/settings")).json()).client_access)
    .toBe("assigned");

  const ctx = await browser.newContext({ storageState: { cookies: [], origins: [] } });
  try {
    const pw = "SYNTHETIC anna passphrase 1";
    const login = await ctx.request.post("http://127.0.0.1:5173/api/auth/login", { data: { username, password: otp } });
    await ctx.request.post("http://127.0.0.1:5173/api/auth/password", {
      data: { current: otp, new: pw },
      headers: { "X-CSRF-Token": (await login.json()).csrf_token },
    });
    await ctx.request.post("http://127.0.0.1:5173/api/auth/login", { data: { username, password: pw } });
    const codes = async () =>
      (await (await ctx.request.get("http://127.0.0.1:5173/api/prospects")).json()).map(
        (p: { code: string }) => p.code,
      );
    expect(await codes()).toEqual([]);

    await page.goto(`/p/${pid}/documents`);
    await page.getByLabel(/SYNTHETIC Anna/).check();
    await page.getByRole("button", { name: "Save access" }).click();
    await expect(page.getByRole("button", { name: "Save access" })).toHaveCount(0);
    expect(await codes()).toEqual([code]);
  } finally {
    await ctx.close();
    const settings = await (await page.request.get("/api/settings")).json();
    await page.request.put("/api/settings", { data: { ...settings, client_access: "firm" }, headers: as("senior") });
  }
});
