import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { type Page, expect, test } from "@playwright/test";
import { IT } from "../../src/lib/it";

/** Deck screenshots (slides/source/build_walkthrough.js): the SC-16.3 SYNTHETIC pack uploaded once, every screen shot in EN and IT.
 * Build the pack first (cd backend && uv run python -m pce.evaluation.realistic.pack ../var/fullrun); skipped without it. */
const ROOT = resolve(fileURLToPath(new URL("../../..", import.meta.url)));
const PACK = join(ROOT, "var/fullrun");
const OUT = join(ROOT, "artifacts/walkthrough");
test.skip(!existsSync(join(PACK, "expected.json")), "pack not built");
test.use({ deviceScaleFactor: 2 });
test.describe.configure({ mode: "serial" });
test.setTimeout(600_000);

const state: { pid: number; cid: number; did: number } = { pid: 0, cid: 0, did: 0 };

async function hdr(page: Page) {
  const me = await (await page.request.get("/api/auth/me")).json();
  return { "X-Role": "analyst", "X-CSRF-Token": me.csrf_token as string };
}

test("setup: CRM book, prospect, upload the pack", async ({ page }) => {
  await page.goto("/crm");
  const h = await hdr(page);
  expect((await page.request.post("/api/crm/demo/seed", { headers: h })).ok()).toBeTruthy();
  const c = await page.request.post("/api/crm/contacts", {
    headers: h,
    data: {
      name: "Famiglia Bernasconi (SYNTHETIC)",
      kind: "family",
      domicile: "CH",
      source: "referral",
      estimated_aum: "3400000",
      current_banks: ["Banca Verbano (Synthetic)", "Banca Lemano (Synthetic)"],
      stage: "documents_received",
      next_action: "Cost review with all-in figure",
    },
  });
  expect(c.ok()).toBeTruthy();
  state.cid = (await c.json()).id;
  const l = await page.request.post(`/api/crm/contacts/${state.cid}/cost-review`, { headers: h, data: {} });
  expect(l.ok()).toBeTruthy();
  const lj = await l.json();
  state.pid = lj.prospect.id;
  const files = readdirSync(join(PACK, "documents")).map((f) => join(PACK, "documents", f));
  await page.goto(`/p/${state.pid}/documents`);
  const t0 = Date.now();
  await page.locator('input[type="file"]').first().setInputFiles(files);
  await expect(page.getByText(`${files.length} of ${files.length} files processed`)).toBeVisible({ timeout: 400_000 });
  writeFileSync(
    join(ROOT, "artifacts/walkthrough-timing.json"),
    JSON.stringify({ upload_s: (Date.now() - t0) / 1000, files: files.length, ...state }),
  );
});

for (const lang of ["en", "it"] as const) {
  const T = (s: string) => (lang === "it" ? ((IT as Record<string, string>)[s] ?? s) : s);
  test(`screens ${lang}`, async ({ page }) => {
    const dir = join(OUT, lang);
    mkdirSync(dir, { recursive: true });
    await page.addInitScript((l) => localStorage.setItem("feelens.lang", l), lang);
    const shot = async (name: string, full = true) => {
      await page.waitForLoadState("networkidle");
      await page.waitForTimeout(600);
      await page.screenshot({ path: join(dir, `${name}.png`), fullPage: full });
    };
    const go = async (url: string, name: string) => {
      await page.goto(url);
      await shot(name);
    };
    const { pid, cid } = JSON.parse(readFileSync(join(ROOT, "artifacts/walkthrough-timing.json"), "utf8"));
    await go("/crm", "01-crm-board");
    await go(`/crm/c/${cid}`, "02-crm-contact");
    await go("/crm/funnel", "03-crm-funnel");
    await go("/prospects", "04-prospects");
    await go(`/p/${pid}/documents`, "05-documents");
    await page.locator("button[aria-expanded][title]").first().click(); // the link sits in the row details
    const docLink = page.locator(`a[href^="/p/${pid}/documents/"]`).first();
    if (await docLink.count()) {
      await docLink.click();
      await shot("06-reading-pipeline");
    }
    await go(`/p/${pid}/review`, "07-review");
    await go(
      `/p/${pid}/review?doc=${(await (await page.request.get(`/api/prospects/${pid}/documents`)).json())[0].id}`,
      "07b-review-document",
    );
    await go(`/p/${pid}/costs`, "08-costs");
    // trace: headline -> counted lines -> one fund line -> its KID page
    await page.getByTitle(T("How is this calculated?")).first().click();
    const dlg = page.getByRole("dialog");
    await expect(dlg).toBeVisible();
    await shot("09-trace-total", false);
    const fundRow = dlg.getByRole("row").filter({ hasText: /×|%/ }).nth(1);
    if (await fundRow.count()) {
      await fundRow.click().catch(() => {});
      await page.waitForTimeout(800);
      await shot("10-trace-line-evidence", false);
    }
    await page.keyboard.press("Escape");
    // scorecard fold open
    const fold = page.getByRole("button", { name: new RegExp(T("Data confidence")) }).first();
    if (await fold.count()) {
      await fold.click();
      await page.waitForTimeout(400);
      await fold.locator("xpath=..").screenshot({ path: join(dir, "11-scorecard.png") });
    }
    await go(`/p/${pid}/compare`, "12-compare");
    await go(`/p/${pid}/internal`, "13-internal");
    await go(`/p/${pid}/report`, "14-report");
    await go("/settings", "15-settings");
    await go("/admin", "16-admin");
    await go("/activity", "17-activity");
    await go("/catalogue", "18-catalogue");
    await go("/how-it-works", "19-how-it-works");
    await page.setViewportSize({ width: 390, height: 844 });
    await go(`/p/${pid}/costs`, "20-phone-costs");
    await go("/crm", "21-phone-crm");
  });
}
