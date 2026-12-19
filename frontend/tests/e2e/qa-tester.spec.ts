import { existsSync, mkdirSync, readdirSync, writeFileSync } from "node:fs";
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
 */
const ROOT = resolve(fileURLToPath(new URL("../../..", import.meta.url)));
const PACK = join(ROOT, "var/fullrun");
const OUT = join(ROOT, "artifacts/qa/run");
const asked = process.env.PCE_QA === "1" && existsSync(join(PACK, "expected.json"));

test.skip(!asked, "QA run not asked: PCE_QA=1 and a built pack in var/fullrun");
test.setTimeout(600_000);
// A control the tester cannot find is a finding after 20 s, not a 10-minute hang.
test.use({ actionTimeout: 20_000 });

type Lang = "en" | "it";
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

for (const cfg of CONFIGS) {
  const name = `${cfg.lang}-${cfg.device}`;
  test(`analyst run ${name}`, async ({ page, request }) => {
    const dir = join(OUT, name);
    mkdirSync(dir, { recursive: true });
    const t = (s: string) => (cfg.lang === "it" ? (IT[s] ?? s) : s);
    const steps: Step[] = [];
    let errors: string[] = [];
    let failed: string[] = [];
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
      const shotFile = `${id}.png`;
      await page.screenshot({ path: join(dir, shotFile), fullPage }).catch(() => undefined);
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
      await page.getByLabel(t("Display name")).fill(`QA two-bank family (synthetic) ${name}`);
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
      await page.locator(`a[href*="/p/${pid}/documents/"]`).first().click();
      await page.waitForLoadState("networkidle");
    });
    await step("04-review", go("review"));
    await step("05-costs", go("costs"));
    await step(
      "06-trace-total",
      async () => {
        await go("costs")();
        await page.getByTitle(t("How is this calculated?")).first().click();
        await expect(page.getByRole("dialog")).toBeVisible();
      },
      false,
    );
    await step(
      "07-trace-fund-line",
      async () => {
        const dlg = page.getByRole("dialog");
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
    writeFileSync(join(dir, "steps.json"), JSON.stringify({ config: cfg, prospect: pid, steps }, null, 1));
    expect(steps.filter((s) => !s.ok).map((s) => `${s.id}: ${s.note}`)).toEqual([]);
  });
}
