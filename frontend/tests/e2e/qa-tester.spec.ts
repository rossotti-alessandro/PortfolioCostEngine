import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { type Page, expect, test } from "@playwright/test";
import { IT } from "../../src/lib/it";

/**
 * SC-9.13: the QA tester. Does what an analyst does, in English and Italian, on a desktop and a phone, and
 * records every screen for the judge (`uv run python -m pce.evaluation.qa_judge`): screenshot, visible text,
 * console errors, failed requests, sideways scroll, timing. It asserts only that the app can be driven; the
 * quality verdicts come from the judge, which scores each screen against docs/research/QA_JUDGE.md.
 *
 * Pack: the SC-16.3 SYNTHETIC two-bank prospect plus public KIDs (cd backend && uv run python -m
 * pce.evaluation.realistic.pack ../var/fullrun). Runs only when asked: PCE_QA=1 pnpm exec playwright test
 * tests/e2e/qa-tester.spec.ts. Output: artifacts/qa/run/.
 *
 * SC-9.14: PCE_QA_PACK=<dir> runs a bundle of real public documents instead (`<dir>/documents/*` plus
 * `bundle.json`, no expected totals); PCE_QA_OUT=<dir> moves the output; PCE_QA_CONFIGS=en-desktop,it-phone
 * picks configurations. Every document gets its own detail screen, and `api.json` keeps what the app read.
 *
 * SC-9.15: PCE_QA_PLANT=<plants.json> writes known errors into the recorded screens just before the
 * screenshot, to measure how many the judge finds (`qa_judge.calibrate`). The app itself is untouched.
 */
const ROOT = resolve(fileURLToPath(new URL("../../..", import.meta.url)));
const PACK = process.env.PCE_QA_PACK ? resolve(process.env.PCE_QA_PACK) : join(ROOT, "var/fullrun");
const OUT = process.env.PCE_QA_OUT ? resolve(process.env.PCE_QA_OUT) : join(ROOT, "artifacts/qa/run");
const REAL = existsSync(join(PACK, "bundle.json"));
const asked = process.env.PCE_QA === "1" && (REAL || existsSync(join(PACK, "expected.json")));
const PICK = (process.env.PCE_QA_CONFIGS ?? "").split(",").filter(Boolean);
interface Plant {
  id: string;
  config: string;
  step: string;
  find: string; // regular expression on one text node
  replace?: string;
  style?: string; // or: CSS put on the element that holds the text
}
const PLANTS: Plant[] = process.env.PCE_QA_PLANT ? JSON.parse(readFileSync(process.env.PCE_QA_PLANT, "utf-8")) : [];
const DOC_SCREENS = 30; // a bundle larger than this gets detail screens for its first 30 documents

test.skip(!asked, "QA run not asked: PCE_QA=1 and a built pack in var/fullrun");
test.setTimeout(600_000);
// A control the tester cannot find is a finding after 20 s, not a 10-minute hang.
test.use({ actionTimeout: 20_000 });

type Lang = "en" | "it";
const QUESTION = { en: "What is the custody fee?", it: "Quanto sono i diritti di custodia?" };
const CONFIGS: { lang: Lang; device: "desktop" | "phone"; width: number; height: number }[] = [
  { lang: "en", device: "desktop", width: 1440, height: 900 },
  { lang: "it", device: "desktop", width: 1440, height: 900 },
  { lang: "en", device: "phone", width: 390, height: 844 },
  { lang: "it", device: "phone", width: 390, height: 844 },
];

interface Step {
  id: string;
  config: string;
  lang: Lang;
  device: string;
  url: string;
  ok: boolean;
  note: string;
  seconds: number;
  screenshot: string;
  text: string;
  console_errors: string[];
  failed_requests: string[];
  side_scroll_px: number;
}

/** Changes every visible text node that matches; false when the screen no longer holds that text. */
const plant = (page: Page, p: Plant) =>
  page.evaluate(({ find, replace, style }) => {
    const re = new RegExp(find);
    const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    let hits = 0;
    while (walk.nextNode()) {
      const node = walk.currentNode;
      if (!node.parentElement?.offsetParent || !re.test(node.nodeValue ?? "")) continue;
      if (replace !== undefined) node.nodeValue = (node.nodeValue ?? "").replace(re, replace);
      if (style) node.parentElement.style.cssText += style;
      hits++;
    }
    return hits > 0;
  }, p);

for (const cfg of CONFIGS.filter((c) => !PICK.length || PICK.includes(`${c.lang}-${c.device}`))) {
  const name = `${cfg.lang}-${cfg.device}`;
  test(`analyst run ${name}`, async ({ page, request }) => {
    const dir = join(OUT, name);
    mkdirSync(dir, { recursive: true });
    const t = (s: string) => (cfg.lang === "it" ? (IT[s] ?? s) : s);
    const steps: Step[] = [];
    let errors: string[] = [];
    let failed: string[] = [];
    const planted: string[] = [];
    // React logs "%s" templates: fill them from the arguments so the finding names the duplicate key or prop.
    page.on("console", async (m) => {
      if (m.type() !== "error") return;
      const args = await Promise.all(m.args().map((x) => x.jsonValue().catch(() => "?")));
      const [head, ...rest] = args.length ? args : [m.text()];
      errors.push(
        String(head)
          .replace(/%s/g, () => String(rest.shift() ?? ""))
          .slice(0, 300),
      );
    });
    page.on("pageerror", (e) => errors.push(`pageerror: ${e.message.slice(0, 300)}`));
    page.on("response", (r) => r.status() >= 400 && failed.push(`${r.status()} ${r.url()}`));
    await page.setViewportSize({ width: cfg.width, height: cfg.height });
    await page.addInitScript((l) => localStorage.setItem("feelens.lang", l), cfg.lang);

    /** Runs one tester action; a failure is recorded as a finding, not a crash, so later screens still get judged. */
    const step = async (id: string, act: () => Promise<void>, fullPage = true) => {
      const t0 = Date.now();
      let ok = true;
      let note = "";
      try {
        await act();
      } catch (e) {
        ok = false;
        note = String(e).split("\n")[0].slice(0, 400);
      }
      await page.waitForTimeout(300);
      for (const p of PLANTS.filter((x) => x.config === name && x.step === id))
        if (await plant(page, p)) planted.push(p.id);
      const shotFile = `${id}.png`;
      // Show what a person reaches by scrolling: a side panel in full, and no tab bar printed over a long page.
      const size = page.viewportSize() ?? { width: cfg.width, height: 900 };
      if (!fullPage) await page.setViewportSize({ width: size.width, height: 2600 });
      const style = id === "01-home" ? "" : `nav[aria-label="${t("Phone tabs")}"] { display: none !important }`;
      await page.screenshot({ path: join(dir, shotFile), fullPage, style }).catch(() => undefined);
      await page.setViewportSize(size);
      const text = await page.evaluate(() => document.body.innerText).catch(() => "");
      const side = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth).catch(() => 0);
      steps.push({
        id,
        config: name,
        lang: cfg.lang,
        device: cfg.device,
        url: page.url().replace(/^https?:\/\/[^/]+/, ""),
        ok,
        note,
        seconds: (Date.now() - t0) / 1000,
        screenshot: shotFile,
        text,
        console_errors: errors,
        failed_requests: failed,
        side_scroll_px: Math.max(0, side),
      });
      errors = [];
      failed = [];
    };

    let pid = "";
    const files = readdirSync(join(PACK, "documents")).map((f) => join(PACK, "documents", f));

    await step("01-home", async () => {
      await page.goto("/");
      await page.waitForLoadState("networkidle");
    });
    await step("02-new-prospect-upload", async () => {
      await page.goto("/prospects");
      await page.waitForLoadState("networkidle");
      await page
        .getByRole("button", { name: t("New prospect") })
        .first()
        .click();
      await page.getByLabel(t("Prospect code")).fill(`QA-${name.toUpperCase()}`);
      await page
        .getByLabel(t("Display name"))
        .fill(REAL ? `QA public documents ${name}` : `QA two-bank family (synthetic) ${name}`);
      await page.getByRole("button", { name: t("Create and upload documents") }).click();
      await expect(page).toHaveURL(/\/p\/\d+\/documents/);
      pid = page.url().match(/\/p\/(\d+)/)?.[1] ?? "";
      await page.locator('input[type="file"]').first().setInputFiles(files);
      await expect(page.getByText(t("Upload finished"))).toBeVisible({ timeout: 300_000 });
      await page.waitForLoadState("networkidle");
    });
    const go = (path: string) => async () => {
      if (!pid) throw new Error("no prospect: the upload step failed");
      await page.goto(`/p/${pid}/${path}`);
      await page.waitForLoadState("networkidle");
    };
    await step("03-document-detail", async () => {
      await go("documents")();
      // Table view on a desktop, cards on a phone: open the first document, then its page.
      await page.locator("main table button[aria-expanded], main li button[aria-expanded]").first().click();
      await page.locator(`main a[href*="/p/${pid}/documents/"]`).first().click();
      await page.waitForLoadState("networkidle");
    });
    await step("03-ask", async () => {
      await go("documents")();
      await page.getByLabel(t("Question"), { exact: true }).fill(QUESTION[cfg.lang]);
      const answer = page.waitForResponse((r) => r.request().method() === "POST" && r.url().includes("/ask"), {
        timeout: 180_000, // the first question reads every document again
      });
      await page.getByRole("button", { name: t("Ask"), exact: true }).click();
      await answer;
      await page.waitForLoadState("networkidle");
    });
    // What the app read, per document: the checks compare it with the manifest type and the gold labels.
    const api = async (path: string) => {
      const r = await request.get(path);
      return r.ok() ? r.json() : { error: r.status() };
    };
    const docs: { id: number }[] = pid ? await api(`/api/prospects/${pid}/documents`) : [];
    const analysis = pid ? await api(`/api/prospects/${pid}/analysis`) : {};
    const holdings = Array.isArray(analysis?.holdings) ? analysis.holdings.length : 0;
    if (pid) {
      const read = [];
      for (const d of Array.isArray(docs) ? docs : [])
        read.push({ ...d, facts: await api(`/api/documents/${d.id}/facts`) });
      writeFileSync(
        join(dir, "api.json"),
        JSON.stringify({ documents: read, holdings, total_known: analysis?.current?.total_known ?? null }, null, 1),
      );
    }
    if (REAL) {
      for (const [i, d] of (Array.isArray(docs) ? docs : []).slice(0, DOC_SCREENS).entries()) {
        await step(`03-doc-${String(i + 1).padStart(2, "0")}`, go(`documents/${d.id}`));
      }
    }
    await step("04-review", go("review"));
    await step("04-review-all", async () => {
      const all = page.getByRole("link", { name: t("All values by document") });
      if (!(await all.count())) return; // nothing was read: the review page already says so
      await all.click();
      await page.waitForLoadState("networkidle");
      await expect(page.getByText(t("Locating source"))).toHaveCount(0, { timeout: 30_000 });
    });
    await step("05-costs", go("costs"));
    // A bundle without a statement has no positions: there is no total to trace and nothing to compare.
    const priced = !REAL || holdings > 0;
    if (priced)
      await step(
        "06-trace-total",
        async () => {
          await go("costs")();
          await page.getByTitle(t("How is this calculated?")).first().click();
          await expect(page.getByRole("dialog")).toBeVisible();
        },
        false,
      );
    if (priced)
      await step(
        "07-trace-fund-line",
        async () => {
          const dlg = page.getByRole("dialog");
          // A real bundle may hold no fund with a KID: no fund line to trace is not a failure.
          if (REAL && !(await dlg.getByRole("row", { name: /TER/ }).count())) return;
          // a fund line (KID rate x holding value): its label names TER in both languages
          await dlg
            .getByRole("row", { name: /TER/ })
            .filter({ hasNotText: t("Not determined") })
            .first()
            .click();
          await expect(dlg.locator('.evidence-box[data-active="true"]')).toBeVisible();
        },
        false,
      );
    await page.keyboard.press("Escape").catch(() => undefined);
    await step("08-compare", go("compare"));
    await step("09-report", go("report"));
    await step("10-internal", go("internal"));
    await page.evaluate(() => localStorage.setItem("pce.role", "senior"));
    await step("10-internal-senior", go("internal"));
    await page.evaluate(() => localStorage.removeItem("pce.role"));
    await step("11-settings", async () => {
      await page.goto("/settings");
      await page.waitForLoadState("networkidle");
    });

    // The PDF the client receives: its text goes to the judge (IBAN hidden, no internal economics, numbers).
    if (pid) {
      const r = await request.get(`/api/prospects/${pid}/report.pdf?lang=${cfg.lang}`);
      if (r.ok()) writeFileSync(join(dir, "report.pdf"), await r.body());
      else steps.push({ ...steps[steps.length - 1], id: "12-report-pdf", ok: false, note: `HTTP ${r.status()}` });
    }
    writeFileSync(join(dir, "steps.json"), JSON.stringify({ config: cfg, prospect: pid, steps, planted }, null, 1));
    // A real bundle records failures for the judge; only the SYNTHETIC pack must be driven end to end.
    const must = REAL ? steps.filter((s) => s.id.startsWith("02")) : steps;
    expect(must.filter((s) => !s.ok).map((s) => `${s.id}: ${s.note}`)).toEqual([]);
  });
}
