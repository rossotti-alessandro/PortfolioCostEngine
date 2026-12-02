import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { type Page, expect, test } from "@playwright/test";

/**
 * SC-16.3: one automated run from upload to the cost dashboard and the trace of its numbers.
 *
 * Pack: two SYNTHETIC statements of one fictitious family (a Ticino bank statement photographed with a
 * phone, a Lugano private bank statement as a digital PDF) plus the issuers' real public KIDs for their
 * funds. Build it first (needs the specimen corpus in var/specimens):
 *   cd backend && uv run python -m pce.evaluation.realistic.pack ../var/fullrun
 * The run asserts that the dashboard shows exactly what the engine computed offline (expected.json).
 * Skipped when the pack has not been built (CI has no specimen corpus).
 */
const ROOT = resolve(fileURLToPath(new URL("../../..", import.meta.url)));
const PACK = join(ROOT, "var/fullrun");
const SHOTS = join(ROOT, "artifacts/e2e/fullrun");
const built = existsSync(join(PACK, "expected.json"));

test.use({ deviceScaleFactor: 2 });
test.describe.configure({ mode: "serial" });
test.skip(!built, "pack not built: cd backend && uv run python -m pce.evaluation.realistic.pack ../var/fullrun");

// The trace panel is fixed to the viewport: its shots are taken without fullPage so the panel shows whole.
const shot = (page: Page, name: string, fullPage = true) =>
  page.screenshot({ path: join(SHOTS, `${name}.png`), fullPage });
/** "20947.72" → "20'948", as the dashboard rounds the headline to whole francs. */
const chf0 = (v: string) =>
  Math.round(Number(v))
    .toString()
    .replace(/\B(?=(\d{3})+(?!\d))/g, "'");
const timings: Record<string, number> = {};
let pid = 0;

test("01 upload the whole pack and wait for every file", async ({ page }) => {
  mkdirSync(SHOTS, { recursive: true });
  const expected = JSON.parse(readFileSync(join(PACK, "expected.json"), "utf8"));
  const files = readdirSync(join(PACK, "documents")).map((f) => join(PACK, "documents", f));
  expect(files.length).toBe(expected.files.length);
  await page.goto("/prospects");
  await page.getByRole("button", { name: "New prospect" }).click();
  await page.getByLabel("Prospect code").fill("R-5001");
  await page.getByLabel("Display name").fill("Two-bank family (synthetic)");
  await page.getByRole("button", { name: "Create and upload documents" }).click();
  await expect(page).toHaveURL(/\/p\/\d+\/documents/);
  pid = Number(page.url().match(/\/p\/(\d+)/)?.[1]);
  const t0 = Date.now();
  await page.getByLabel("Choose files to upload").setInputFiles(files);
  await expect(page.getByText("Upload finished")).toBeVisible({ timeout: 300_000 });
  timings.upload_and_extract_s = (Date.now() - t0) / 1000;
  await expect(page.getByText(`${files.length} of ${files.length} files processed`)).toBeVisible();
  await shot(page, "01-documents");
});

test("02 dashboard: the engine's total, split, gaps and hidden-cost range", async ({ page }) => {
  const expected = JSON.parse(readFileSync(join(PACK, "expected.json"), "utf8"));
  const t0 = Date.now();
  await page.goto(`/p/${pid}/costs`);
  await expect(page.getByRole("heading", { name: "Current costs" })).toBeVisible();
  timings.dashboard_s = (Date.now() - t0) / 1000;
  const headline = page.getByTitle("How is this calculated?").first();
  await expect(headline).toContainText(chf0(expected.engine.total_known));
  await expect(page.getByText(/values read from \d+ documents/)).toBeVisible();
  // the hidden-cost box says what it left out (no transaction list: spreads are not estimated)
  await expect(page.getByText(/\+ \d+ not estimated/)).toBeVisible();
  await expect(page.getByRole("heading", { name: "Cost by layer" })).toBeVisible();
  await shot(page, "02-dashboard");
});

test("03 trace: headline → lines → a fund's KID page and the statement holding", async ({ page }) => {
  await page.goto(`/p/${pid}/costs`);
  await page.getByTitle("How is this calculated?").first().click();
  const dlg = page.getByRole("dialog");
  await expect(dlg.getByText(/Sum of \d+ counted lines/)).toBeVisible();
  await shot(page, "03-trace-total", false);
  // a fund line: KID rate × holding value, each opening its page with the box drawn
  await dlg
    .getByRole("row", { name: /Fund ongoing/ })
    .filter({ hasNotText: "Not determined" }) // a fund whose KID is in the pack
    .first()
    .click();
  await expect(dlg.getByText(/ × \d+(\.\d+)?%/).first()).toBeVisible();
  await expect(dlg.locator('.evidence-box[data-active="true"]')).toBeVisible();
  await shot(page, "04-trace-fund-kid", false);
  await dlg.getByRole("button", { name: /Holding value used as basis/ }).click();
  await expect(dlg.locator('.evidence-box[data-active="true"]')).toBeVisible();
  await shot(page, "05-trace-fund-holding", false);
  await dlg.getByRole("navigation").getByRole("button", { name: "Known annual cost" }).click();
  // a bank fee read from the phone photo
  await dlg
    .getByRole("row", { name: /Custod/ })
    .first()
    .click();
  await expect(dlg.locator('.evidence-box[data-active="true"]')).toBeVisible();
  await shot(page, "06-trace-bank-fee", false);
  await page.keyboard.press("Escape");
});

test("04 compare and report", async ({ page }) => {
  await page.goto(`/p/${pid}/compare`);
  await expect(page.getByRole("heading", { name: "Compare with the proposal" })).toBeVisible();
  await shot(page, "07-compare");
  await page.goto(`/p/${pid}/report`);
  await expect(page.getByRole("heading", { name: "Client report" })).toBeVisible();
  await shot(page, "08-report");
  writeFileSync(join(SHOTS, "timings.json"), JSON.stringify(timings, null, 1));
});
