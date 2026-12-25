import { existsSync, readdirSync } from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { type Page, expect, test } from "@playwright/test";
import { E2E_ADMIN } from "../../playwright.config";

/**
 * End-to-end: a real browser drives the real API on an empty database.
 * Data: SYNTHETIC prospects from data/synthetic, plus the real public iShares KID when fetched
 * (python -m pce.demo.public_corpus). No client data.
 */
const ROOT = resolve(fileURLToPath(new URL("../../..", import.meta.url)));
const P2077 = join(ROOT, "data/synthetic/prospect_p2077");
const REAL_KID = join(ROOT, "var/public_corpus/kid_IE00B4L5Y983.pdf");
const SHOTS = join(ROOT, "artifacts/e2e/screens");

test.use({ deviceScaleFactor: 2 });
test.describe.configure({ mode: "serial" });

const shot = (page: Page, name: string) => page.screenshot({ path: join(SHOTS, `${name}.png`), fullPage: true });
let pid = 0;

test("01 prospects: load the synthetic demo", async ({ page }) => {
  await page.goto("/prospects");
  await expect(page.getByRole("heading", { name: "Cost reviews" })).toBeVisible();
  await page.getByRole("button", { name: "Load synthetic demo" }).first().click();
  // seeding reads 15 documents, scans included: allow for a slow machine
  await expect(page).toHaveURL(/\/p\/\d+/, { timeout: 90_000 }); // seeding opens the first demo prospect
  await page.goto("/prospects");
  await expect(page.getByRole("row", { name: /P-1042/ })).toBeVisible();
  await expect(page.getByRole("row", { name: /P-2077/ })).toBeVisible();
  await shot(page, "01-prospects");
});

test("02 new prospect: upload statements, cost report and KIDs through the UI", async ({ page }) => {
  await page.goto("/prospects");
  await page.getByRole("button", { name: "New prospect" }).click();
  await page.getByLabel("Prospect code").fill("P-E2E");
  await page.getByLabel("Display name").fill("E2E multi-bank (synthetic)");
  await page.getByRole("button", { name: "Create and upload documents" }).click();
  await expect(page).toHaveURL(/\/p\/\d+\/documents/);
  pid = Number(page.url().match(/\/p\/(\d+)/)?.[1]);
  // Before any statement: no CHF 0 total and no green "all evidenced" badge, a clear first step instead.
  await page.goto(`/p/${pid}/costs`);
  await expect(page.getByText("Costs are not calculated yet")).toBeVisible();
  await expect(page.getByText("No statement of assets yet")).toBeVisible();
  await expect(page.getByText("All cost categories evidenced")).toHaveCount(0);
  await page.getByRole("button", { name: "Upload documents" }).click();
  await expect(page).toHaveURL(/\/documents$/);
  const files = readdirSync(P2077).map((f) => join(P2077, f));
  if (existsSync(REAL_KID)) files.push(REAL_KID);
  await page.getByLabel("Choose files to upload").setInputFiles(files);
  // Each file gets its own row with its result and the values read.
  await expect(page.getByText("Upload finished")).toBeVisible({ timeout: 90_000 });
  await expect(page.getByText(`${files.length} of ${files.length} files processed`)).toBeVisible();
  for (const f of files) await expect(page.getByText(f.split("/").pop() as string).first()).toBeVisible();
  await expect(page.getByText(/^\d+ values read$/).first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Check values" }).first()).toBeVisible();
  await expect(page.getByText("unknown", { exact: true })).toHaveCount(0);
  await shot(page, "02-documents");
});

test("02b documents: readable names, table and cards show the same, the choice is remembered", async ({ page }) => {
  await page.goto(`/p/${pid}/documents`);
  const names = page.locator("button[aria-expanded][title]");
  await expect(names.first()).toBeVisible();
  const files = () => names.evaluateAll((xs) => xs.map((x) => x.getAttribute("title")));
  const table = await files();
  expect((await names.allTextContents()).join()).not.toMatch(/\.(pdf|xlsx)/); // who and what, not the uploaded file name
  await page.getByRole("button", { name: "Card view" }).click();
  await page.reload();
  await expect(page.getByRole("button", { name: "Card view" })).toHaveAttribute("aria-pressed", "true");
  await expect(names.first()).toBeVisible();
  expect(await files()).toEqual(table);
  await names.first().click();
  await expect(page.getByText(/\.(pdf|xlsx)$/).first()).toBeVisible(); // the file name is in the details
  await page.getByRole("button", { name: "Table view" }).click();
});

test("03 review: every extracted value has a highlighted box on the page", async ({ page }) => {
  await page.goto(`/p/${pid}/review`);
  await page.getByRole("button", { name: "All values by document" }).click();
  await expect(page.getByText("Extracted values")).toBeVisible();
  const boxes = page.locator(".evidence-box");
  await expect(boxes.first()).toBeVisible();
  await expect.poll(() => boxes.count()).toBeGreaterThan(2); // the crop's box shows before the page's
  await boxes.first().click();
  await expect(boxes.first()).toHaveAttribute("data-active", "true");
  await shot(page, "03-review-evidence");
});

test("03b check values: only what needs a person, one click to accept, logged", async ({ page }) => {
  await page.goto(`/p/${pid}/review`);
  const left = page.getByRole("heading", { name: /figures? to check$/ });
  await expect(left).toBeVisible();
  const before = Number((await left.textContent())?.match(/\d+/)?.[0]);
  const values = (await (await page.request.get(`/api/prospects/${pid}/analysis`)).json()).review.facts;
  expect(before).toBeLessThan(values / 2); // a short list, not every value read
  await expect(page.getByText(/Expected accuracy/)).toHaveCount(0); // no percentage before it is measured
  await expect(page.getByTestId("source-crop").first()).toBeVisible(); // the figure next to its printed line
  await shot(page, "03b-check-values");
  await page.getByRole("button", { name: "Accept", exact: true }).first().click();
  await expect(left).toHaveText(new RegExp(`^${before - 1} figures? to check$`));
  await page.goto(`/p/${pid}/report`);
  await expect(page.getByText(/^(Figure accepted|\d+ figures accepted)$/).first()).toBeVisible();
});

test("04 costs: totals in CHF, unknowns are not zero, checks reconcile", async ({ page }) => {
  await page.goto(`/p/${pid}/costs`);
  await expect(page.getByRole("heading", { name: "Current costs" })).toBeVisible();
  await expect(page.getByText("Not determined").first()).toBeVisible();
  await page.getByRole("button", { name: /Validation and reconciliation/ }).click(); // folded by default
  await expect(page.getByText(/converted at the printed rate/).first()).toBeVisible();
  await shot(page, "04-costs");
});

test("05 compare: proposal vs today, like for like", async ({ page }) => {
  await page.goto(`/p/${pid}/compare`);
  await expect(page.getByRole("heading", { name: "Compare with the proposal" })).toBeVisible();
  await expect(page.getByText("Cost by layer, today vs proposal")).toBeVisible();
  await shot(page, "05-compare");
});

test("06 demo prospect P-1042: costs, compare, report PDF", async ({ page }) => {
  const r = await page.request.get("/api/prospects", { headers: { "X-Role": "analyst" } });
  const rows: { id: number; code: string }[] = await r.json();
  const demo = rows.find((x) => x.code === "P-1042");
  expect(demo).toBeTruthy();
  await page.goto(`/p/${demo?.id}/costs`);
  await expect(page.getByRole("heading", { name: "Cost ledger" })).toBeVisible();
  await shot(page, "06-demo-costs");
  await page.goto(`/p/${demo?.id}/compare`);
  await expect(page.getByText("Cost by layer, today vs proposal")).toBeVisible();
  await shot(page, "07-demo-compare");
  await page.goto(`/p/${demo?.id}/report`);
  await expect(page.getByRole("heading", { name: "Client report" })).toBeVisible();
  const [dl] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Draft PDF in Italian" }).click(),
  ]);
  const path = await dl.path();
  expect(path).toBeTruthy();
  expect(dl.suggestedFilename()).toMatch(/-it\.pdf$/);
  await expect(page.getByTestId("read-summary")).toContainText("values read from");
  await shot(page, "08-demo-report");
});

test("07 roles: analysts cannot see internal margin, seniors can", async ({ page }) => {
  const rows: { id: number; code: string }[] = await (
    await page.request.get("/api/prospects", { headers: { "X-Role": "analyst" } })
  ).json();
  const id = rows.find((x) => x.code === "P-1042")?.id;
  await page.goto(`/p/${id}/internal`);
  await expect(page.getByText("Restricted to senior reviewers")).toBeVisible();
  await page.getByLabel("Account menu").click();
  await page.getByLabel("Acting as").selectOption("senior");
  await expect(page.getByRole("heading", { name: "Internal economics" })).toBeVisible();
  await shot(page, "09-internal-senior");
  const client = await (
    await page.request.get(`/api/prospects/${id}/analysis`, { headers: { "X-Role": "analyst" } })
  ).text();
  expect(client).not.toMatch(/min_margin_pct|servicing_cost|annual_contribution/);
});

test("08 access: signed-out requests are refused, a firm header cannot switch firm", async ({
  request,
  playwright,
}) => {
  const anon = await playwright.request.newContext({ storageState: { cookies: [], origins: [] } });
  expect((await anon.get(`/api/prospects/${pid}/analysis`)).status()).toBe(401);
  await anon.dispose();
  const spoofed = await request.get("/api/prospects", { headers: { "X-Tenant-Id": "other-firm" } });
  expect((await spoofed.json()).some((p: { id: number }) => p.id === pid)).toBeTruthy(); // still the session's firm
});

test("09 Italian interface", async ({ page }) => {
  await page.goto(`/p/${pid}/costs`);
  await page.getByLabel("Account menu").click();
  await page.getByRole("button", { name: "Italiano" }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "it");
  await shot(page, "10-costs-italiano");
  await page.getByLabel("Menu account").click(); // the menu closes when the language changes
  await page.getByRole("button", { name: "English" }).click();
});

test("10 pipeline: every processing step of a document, with details on demand", async ({ page }) => {
  await page.goto(`/p/${pid}/documents`);
  await page.getByTitle(/delta_situazione_patrimoniale/).click(); // the row shows a plain name; the file name is its tooltip
  await page.getByRole("link", { name: /How it was processed/ }).click();
  await expect(page.getByRole("heading", { name: "How this document was processed" })).toBeVisible();
  // steps that need a look come first; the finished ones open with one button (none on a clean read)
  const showFinished = async () => {
    await expect(page.locator("[id^=stage-]").first()).toBeVisible();
    const more = page.getByRole("button", { name: /^Show \d+ finished step/ });
    if (await more.count()) await more.click();
  };
  await showFinished();
  for (const title of [
    "Upload and fingerprint",
    "Reading the text",
    "Recognising the document",
    "Finding the values",
    "Human review",
    "Cross-checks",
    "Cost layers",
    "Effect on the total",
  ])
    await expect(page.getByRole("heading", { name: title })).toBeVisible();
  const values = page.locator("#stage-extract");
  await expect(values.getByText(/values found, \d+ with their exact place/)).toBeVisible();
  await values.getByRole("button", { name: "Show details" }).click();
  await expect(values.getByText(/^p\.\d+$/).first()).toBeVisible(); // every value names its page
  await expect(values.getByText("Looked for")).toBeVisible();
  await expect(values.getByText("Found on the page")).toBeVisible();
  await expect(values.locator(".evidence-box").first()).toBeVisible(); // boxes drawn on the real page
  await values
    .getByRole("row", { name: /Totale patrimonio/ })
    .getByRole("button")
    .click();
  await expect(values.locator('.evidence-box[data-active="true"]')).toHaveCount(1);
  await expect(page.locator("#stage-validate").getByText(/checks passed/)).toBeVisible();
  await shot(page, "11-pipeline-statement");

  await page.goto(`/p/${pid}/documents`);
  await page.getByTitle(/kid_ZZFBILIT0018_it/).click(); // the row shows a plain name; the file name is its tooltip
  await page.getByRole("link", { name: /How it was processed/ }).click();
  await showFinished();
  const layers = page.locator("#stage-categorize");
  await layers.getByRole("button", { name: "Show details" }).click();
  await expect(layers.getByText("Counted in the total").first()).toBeVisible();
  await page.getByLabel("Account menu").click();
  await page.getByRole("button", { name: "Italiano" }).click();
  await expect(page.getByRole("heading", { name: "Come è stato elaborato questo documento" })).toBeVisible();
  await page.getByLabel("Menu account").click(); // the menu closes when the language changes
  await page.getByRole("button", { name: "English" }).click();
});

test("11 trace: result → computation → line → highlighted source page", async ({ page }) => {
  const rows: { id: number; code: string }[] = await (
    await page.request.get("/api/prospects", { headers: { "X-Role": "analyst" } })
  ).json();
  const demo = rows.find((x) => x.code === "P-1042");
  await page.goto(`/p/${demo?.id}/costs`);
  await page.getByRole("button", { name: /Points to review/ }).click(); // folded by default
  await expect(page.getByRole("heading", { name: "Points to review" })).toBeVisible();
  await shot(page, "11-costs-review-points");

  // headline number → the lines that make it up
  await page.getByTitle("How is this calculated?").first().click();
  const dlg = page.getByRole("dialog");
  await expect(dlg.getByText(/Sum of 14 counted lines/)).toBeVisible();
  await expect(dlg.getByText(/not determined and are not counted as zero/)).toBeVisible();
  await shot(page, "12-trace-total");

  // a fund line → formula, both inputs (KID rate and holding value), page with the box
  await dlg.getByRole("row", { name: /Global Equity Leaders Fund A CHF Fund ongoing/ }).click();
  await expect(dlg.getByText("900'000.00 × 1.08%", { exact: false })).toBeVisible();
  // source tier and score of the figure (SC-7.13): a KID rate is an issuer disclosure, 80 of 100
  await expect(dlg.getByText("Confidence 80 of 100 · Supported")).toBeVisible();
  await expect(dlg.getByText("Issuer disclosure for the exact share class: 80")).toBeVisible();
  await expect(dlg.getByRole("button", { name: /Read from the document/ })).toBeVisible();
  await expect(dlg.locator('.evidence-box[data-active="true"]')).toBeVisible();
  // the panel is not modal: the cost page behind it stays usable
  await expect(page.getByRole("heading", { name: "Current costs" })).toBeVisible();
  // decision trail: how it was read, what the checks said, what a person did, where it is used
  const trail = dlg.getByRole("region", { name: "Decision trail" });
  await expect(trail.getByText("Read from digital text")).toBeVisible();
  await expect(trail.getByText("Not yet checked by a person")).toBeVisible();
  await expect(trail.getByText(/Known annual cost CHF/)).toBeVisible();
  await shot(page, "13-trace-line-kid");
  // full page: only the cited box is drawn until the analyst asks for all values
  await dlg.getByRole("button", { name: "Show full page" }).click();
  await expect(dlg.locator(".evidence-box")).toHaveCount(1);
  await dlg.getByLabel("Show all values on this page").check();
  await expect.poll(() => dlg.locator(".evidence-box").count()).toBeGreaterThan(1);
  await dlg.getByRole("button", { name: "Show the row only" }).click();
  // a person decision lands in the trail with who did it
  await trail.getByRole("button", { name: "Accept this value" }).click();
  await expect(trail.getByText(`Accepted by ${E2E_ADMIN}`)).toBeVisible();
  await dlg.getByRole("button", { name: /Holding value used as basis/ }).click();
  await expect(dlg.getByText(/Bank Alpha \(Synthetic\): Statement of assets/).first()).toBeVisible();
  await expect(dlg.locator('.evidence-box[data-active="true"]')).toBeVisible();
  await shot(page, "14-trace-line-statement");

  // breadcrumb back to the total
  await dlg.getByRole("navigation").getByRole("button", { name: "Known annual cost" }).click();
  await expect(dlg.getByText(/Sum of 14 counted lines/)).toBeVisible();
  await page.keyboard.press("Escape");

  // a review point opens its number
  await page.getByRole("button", { name: /Show all \d+ points/ }).click();
  // extraction flags read in plain words, not codes
  await expect(page.getByText(/Reasons: the readers disagree/).first()).toBeVisible();
  await page.getByRole("button", { name: /Bank Alpha \(Synthetic\) · Advisory mandate fee\s*Not yet checked/ }).click();
  await expect(page.getByRole("dialog").getByText("Calculation")).toBeVisible();
  await page.keyboard.press("Escape");

  // the analyst can hide a section and it stays hidden
  await page.getByText("Customise view").click();
  await page.getByRole("checkbox", { name: "Positions" }).uncheck();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Current costs" })).toBeVisible();
  await expect(page.getByRole("button", { name: /^Positions/ })).toHaveCount(0);
  await page.getByText("Customise view").click();
  await page.getByRole("checkbox", { name: "Positions" }).check();

  // compare: the saving opens today − proposal, each side opens its lines
  await page.goto(`/p/${demo?.id}/compare`);
  await page.getByTitle("How is this calculated?").nth(2).click();
  await expect(page.getByRole("dialog").getByText("= Annual saving")).toBeVisible();
  await shot(page, "15-trace-saving");
  await page
    .getByRole("dialog")
    .getByRole("button", { name: /Today \(comparable\)/ })
    .click();
  await expect(page.getByRole("dialog").getByText(/counted lines/)).toBeVisible();
});
