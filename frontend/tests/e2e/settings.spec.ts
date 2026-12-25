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
  await page.getByRole("link", { name: "Server", exact: true }).click();
  await expect(page.getByRole("listitem").filter({ hasText: "Uploaded files are not scanned" })).toBeVisible();
  await page.getByRole("link", { name: "Cost reviews" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Keep editing" }).click();
  await save.click();
  await expect(page.getByText("Saved", { exact: true })).toBeVisible();

  await page.getByRole("link", { name: "History", exact: true }).click();
  const first = page.getByRole("list", { name: "Change history" }).getByRole("listitem").first();
  await expect(first).toContainText("from Balanced to Strict");
  await expect(first).toContainText("from Off to CHF 5'000.00");
  await first.getByRole("button", { name: "Go back to before this change" }).click();
  await save.click();
  await expect(first).toContainText("from Strict to Balanced");
  await page.getByRole("link", { name: "Rules", exact: true }).click();
  await expect(page.getByRole("radio", { name: /Balanced/ })).toBeChecked();
});

test("the firm's prices are entered once and a new cost review starts from them (SC-11.28)", async ({ page }) => {
  await page.goto("/settings/prices");
  await page.getByRole("button", { name: "Enter your prices" }).click();
  const save = page.getByRole("button", { name: "Save settings" });
  await expect(save).toBeDisabled(); // nothing filled in: missing is not zero
  await page.getByRole("textbox", { name: "Custodian", exact: true }).fill("SYNTHETIC Custodian");
  await page.getByRole("button", { name: "Add band" }).click();
  await page.getByLabel("Band upper limit CHF").pressSequentially("1000000"); // keeps focus while typing
  await page.getByLabel("Rate bps").nth(0).fill("90");
  await page.getByLabel("Rate bps").nth(1).fill("45");
  for (const [label, v] of [
    ["Custody fee", "12"],
    ["Custody minimum", "0"],
    ["Brokerage", "15"],
    ["FX margin", "20"],
    ["VAT", "8.1"],
  ])
    await page.getByLabel(label).fill(v);
  await save.click();
  await expect(page.getByText("Saved", { exact: true })).toBeVisible();

  const me = await (await page.request.get("/api/auth/me")).json();
  const headers = { "x-csrf-token": me.csrf_token };
  const made = await page.request.post("/api/prospects", {
    headers,
    data: { code: `E2E-${Date.now()}`, label: "SYNTHETIC prices", domicile: "CH" },
  });
  const { id } = await made.json();
  const proposal = await (await page.request.get(`/api/prospects/${id}/proposal`)).json();
  expect(proposal.config.custodian).toBe("SYNTHETIC Custodian");
  expect(proposal.config.eam_tiers).toEqual([
    ["1000000", "90"],
    [null, "45"],
  ]);
  expect(proposal.example_inputs).toEqual(["turnover", "fx_volume"]);

  // back to no prices, so the other specs start from the usual example
  await page.getByRole("link", { name: "History", exact: true }).click();
  await page.getByRole("button", { name: "Go back to before this change" }).first().click();
  await save.click();
  await expect(page.getByText("Saved", { exact: true })).toBeVisible();
});
