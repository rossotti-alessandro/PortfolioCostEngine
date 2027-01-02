import { expect, test } from "@playwright/test";

/** Team & access (SC-11.12): an admin adds a read-only person who chooses a password and cannot write. SYNTHETIC. */

test("admin adds a viewer; the viewer sets a password, reads, cannot write, and sign-out ends the session", async ({
  page,
  browser,
}) => {
  const username = `e2e.viewer${Date.now() % 100000}`;
  await page.goto("/crm");
  await page.goto("/admin");
  await expect(page.getByRole("heading", { name: "Team & access" })).toBeVisible();
  await page.getByRole("button", { name: "Add a person" }).click();
  const add = page.getByRole("dialog");
  await add.getByLabel("Username").fill(username);
  await add.getByLabel("Full name").fill("SYNTHETIC Viewer");
  await add.getByLabel(/^Analyst/).uncheck();
  await add.getByLabel(/^Viewer \(read-only\)/).check();
  await add.getByRole("button", { name: "Add person" }).click();
  const otp = (await page.getByTestId("one-time-password").textContent())?.trim() as string;
  expect(otp.length).toBeGreaterThanOrEqual(12);
  await page.getByRole("button", { name: "Done" }).click();
  await expect(page.getByRole("list", { name: "People" }).getByText(username)).toBeVisible();
  await page.evaluate(() => localStorage.removeItem("pce.role"));

  const ctx = await browser.newContext({ storageState: { cookies: [], origins: [] } });
  const p = await ctx.newPage();
  await p.goto("/crm");
  await p.getByLabel("Username").fill(username);
  await p.getByLabel("Password").fill(otp);
  await p.getByRole("button", { name: "Sign in" }).click();
  await expect(p.getByRole("heading", { name: "Choose your password" })).toBeVisible();
  const pw = "SYNTHETIC viewer passphrase 1";
  await p.getByLabel("One-time password").fill(otp);
  await p.getByLabel("New password (12+ characters)").fill(pw);
  await p.getByLabel("New password again").fill(pw);
  await p.getByRole("button", { name: "Save password" }).click();
  await p.getByRole("button", { name: "Not now" }).click(); // the guided tour offered to a new person
  await expect(p.getByRole("heading", { name: "Clients", exact: true })).toBeVisible();
  await expect(p.getByRole("link", { name: "Team" })).toHaveCount(0);

  const csrf = await p.evaluate(async () => (await (await fetch("/api/auth/me")).json()).csrf_token);
  const write = await p.request.post("/api/crm/contacts", {
    data: { name: "SYNTHETIC should fail" },
    headers: { "X-CSRF-Token": csrf },
  });
  expect(write.status()).toBe(403);
  // the screens follow the role: no button that would answer 403 (SC-11.25)
  await expect(p.getByRole("button", { name: "New client" })).toHaveCount(0);
  await p.goto("/prospects");
  await expect(p.getByRole("heading", { name: "Clients", exact: true })).toBeVisible();
  await expect(p.getByRole("button", { name: /New client|Load synthetic demo/ })).toHaveCount(0);

  const cookies = await ctx.cookies();
  await p.getByLabel("Account menu").click();
  await p.getByRole("button", { name: "Sign out" }).click();
  await expect(p.getByRole("heading", { name: "Sign in" })).toBeVisible();
  // The copied cookie is dead on the server too.
  const thief = await browser.newContext({ storageState: { cookies, origins: [] } });
  expect((await thief.request.get("http://127.0.0.1:5173/api/prospects")).status()).toBe(401);
  await thief.close();
  await ctx.close();
});

test("an administrator sees people, not clients; a senior sees what waits for a decision", async ({
  page,
  browser,
}) => {
  await page.goto("/crm");
  const csrf = (await (await page.request.get("/api/auth/me")).json()).csrf_token;
  const username = `e2e.it${Date.now() % 100000}`;
  const made = await page.request.post("/api/admin/users", {
    data: { username, display_name: "SYNTHETIC IT", roles: ["admin"] },
    headers: { "X-CSRF-Token": csrf, "X-Role": "admin" },
  });
  const current = (await made.json()).one_time_password;
  const ctx = await browser.newContext({
    storageState: { cookies: [], origins: [] },
    viewport: { width: 390, height: 844 },
  });
  const p = await ctx.newPage();
  await p.addInitScript((u) => localStorage.setItem(`feelens.tour.${u}`, "seen"), username);
  const at = "http://127.0.0.1:5173/api/auth";
  const password = "SYNTHETIC admin passphrase 1";
  const first = await p.request.post(`${at}/login`, { data: { username, password: current } });
  await p.request.post(`${at}/password`, {
    data: { current, new: password },
    headers: { "X-CSRF-Token": (await first.json()).csrf_token },
  });
  await p.request.post(`${at}/login`, { data: { username, password } });
  const refused: string[] = [];
  p.on("response", (r) => r.status() === 403 && refused.push(r.url()));
  await p.goto("/");
  await expect(p.getByRole("heading", { name: "Team & access" })).toBeVisible();
  const tabs = p.getByRole("navigation", { name: "Phone tabs" });
  await expect(tabs.getByRole("link")).toHaveText(["Team", "Activity", "Library"]);
  await p.goto("/prospects");
  await expect(p.getByText("Your role does not include this page")).toBeVisible();
  await p.getByRole("link", { name: "Go to Team & access" }).click();
  await expect(p.getByRole("heading", { name: "Team & access" })).toBeVisible();
  expect(refused).toEqual([]);
  await ctx.close();

  await page.request.post("/api/crm/contacts", {
    data: { name: "SYNTHETIC Contact" }, // without a contact the page shows how to start instead
    headers: { "X-CSRF-Token": csrf },
  });
  // one review ready to approve: only a role that decides is told
  await page.route("**/api/prospects", async (route) => {
    const res = await route.fetch();
    const rows = await res.json();
    const summary = { ...rows.find((r: { summary: unknown }) => r.summary)?.summary };
    const ready = { ...summary, verdict: "ready", approved: false, returned: false };
    await route.fulfill({ response: res, json: [{ ...rows[0], id: 999, summary: ready }] });
  });
  await page.evaluate(() => localStorage.setItem("pce.role", "senior"));
  await page.goto("/crm");
  await expect(page.getByRole("link", { name: "1 review to approve" })).toHaveAttribute(
    "href",
    "/prospects?status=ready",
  );
  await page.evaluate(() => localStorage.setItem("pce.role", "analyst"));
  await page.goto("/crm");
  await expect(page.getByText("Needs you today").first()).toBeVisible();
  await expect(page.getByRole("link", { name: "1 review to approve" })).toHaveCount(0);
  await page.evaluate(() => localStorage.removeItem("pce.role"));
});

test("the menu holds three places; team and activity log are inside Settings", async ({ page }) => {
  await page.goto("/crm");
  const menu = page.getByRole("navigation", { name: "Main" });
  await expect(menu.getByRole("link")).toHaveText(["Clients", "Library", "Settings"]);
  await menu.getByRole("link", { name: "Settings" }).click();
  const sections = page.getByRole("navigation", { name: "Settings sections" });
  for (const [tab, title] of [
    ["Team", "Team & access"],
    ["Activity", "Activity log"],
    ["Rules", "Review rules"],
  ]) {
    await sections.getByRole("link", { name: tab }).click();
    await expect(page.getByRole("heading", { name: title })).toBeVisible();
    await expect(sections.getByRole("link", { name: tab })).toHaveAttribute("aria-current", "page");
  }
});
