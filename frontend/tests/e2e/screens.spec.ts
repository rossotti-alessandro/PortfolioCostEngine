import { mkdirSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { type Page, expect, test } from "@playwright/test";
import { IT } from "../../src/lib/it";
import { pagePhoto } from "./photo";

/**
 * SC-9.16: photographs every screen, menu and dialog, EN/IT on a desktop and a phone, for the UI review.
 * First the empty app a new firm sees, then the SYNTHETIC demo. Runs only when asked:
 * PCE_SCREENS=1 pnpm exec playwright test tests/e2e/screens.spec.ts. Output: artifacts/screens/ (PCE_SCREENS_OUT).
 * index.json holds what a script can prove per screen: sideways scroll, small targets, cut text, console errors.
 */
const ROOT = resolve(fileURLToPath(new URL("../../..", import.meta.url)));
const OUT = resolve(process.env.PCE_SCREENS_OUT ?? join(ROOT, "artifacts/screens"));

test.skip(process.env.PCE_SCREENS !== "1", "screens not asked: PCE_SCREENS=1");
test.setTimeout(600_000);
test.use({ actionTimeout: 10_000 });

const CONFIGS = [
  { lang: "en", device: "desktop", viewport: { width: 1440, height: 900 }, scale: 1, tile: 1500 },
  { lang: "it", device: "desktop", viewport: { width: 1440, height: 900 }, scale: 1, tile: 1500 },
  { lang: "en", device: "phone", viewport: { width: 390, height: 844 }, scale: 2, tile: 1000 },
  { lang: "it", device: "phone", viewport: { width: 390, height: 844 }, scale: 2, tile: 1000 },
] as const;
type Config = (typeof CONFIGS)[number];

const proof = () => {
  const seen = (e: Element) => {
    const r = e.getBoundingClientRect();
    return r.width > 1 && r.height > 1 && getComputedStyle(e).visibility !== "hidden";
  };
  const name = (e: Element) => (e.getAttribute("aria-label") ?? e.textContent ?? "").trim().slice(0, 50);
  return {
    side_scroll_px: Math.max(0, document.documentElement.scrollWidth - window.innerWidth),
    // WCAG 2.2 AA, 2.5.8: 24 px, except links inside a sentence.
    small_targets: [...document.querySelectorAll("button, select, [role=tab], input:not([type=hidden])")]
      .filter((e) => seen(e) && Math.min(e.getBoundingClientRect().width, e.getBoundingClientRect().height) < 24)
      .map(name),
    cut_text: [...document.querySelectorAll("main *, [role=dialog] *")]
      .filter((e) => !e.children.length && seen(e) && e.scrollWidth > e.clientWidth + 1 && e.clientWidth > 0)
      .filter((e) => getComputedStyle(e).overflow !== "visible")
      .map(name),
  };
};

function recorder(page: Page, cfg: Config) {
  const dir = join(OUT, `${cfg.lang}-${cfg.device}`);
  mkdirSync(dir, { recursive: true });
  const t = (s: string) => (cfg.lang === "it" ? (IT[s] ?? s) : s);
  const index: Record<string, unknown>[] = [];
  let errors: string[] = [];
  page.on("console", (m) => m.type() === "error" && errors.push(m.text().slice(0, 200)));
  page.on("pageerror", (e) => errors.push(e.message.slice(0, 200)));
  /** A screen that cannot be reached is recorded, not a crash. */
  const shot = async (id: string, act: () => Promise<unknown>) => {
    let note = "";
    try {
      await act();
      await page.waitForLoadState("networkidle");
      await page.waitForTimeout(300);
    } catch (e) {
      note = String(e).split("\n")[0].slice(0, 300);
    }
    const height = await page.evaluate(() => document.documentElement.scrollHeight);
    const dialog = await page.getByRole("dialog").count();
    const tiles: string[] = [];
    // Dialogs and menus: what the person sees. Pages: everything, in readable tiles, without the phone's tab bar.
    if (dialog || /menu|tour/.test(id)) {
      await page.screenshot({ path: join(dir, `${id}.png`) });
      tiles.push(`${id}.png`);
    } else
      for (let y = 0, n = 1; y < height && n <= 8; y += cfg.tile, n++) {
        const style =
          n === 1 && height <= cfg.viewport.height
            ? ""
            : `nav[aria-label="${t("Phone tabs")}"]{display:none!important}`;
        const now = await page.evaluate(() => document.documentElement.scrollHeight); // late data may shorten it
        if (y >= now) break;
        const clip = { x: 0, y, width: cfg.viewport.width, height: Math.min(cfg.tile, now - y) };
        await page.screenshot({ path: join(dir, `${id}-${n}.png`), fullPage: true, clip, style });
        tiles.push(`${id}-${n}.png`);
      }
    index.push({ id, url: new URL(page.url()).pathname, note, height, tiles, errors, ...(await page.evaluate(proof)) });
    errors = [];
  };
  const save = (part: string) => writeFileSync(join(dir, `index-${part}.json`), JSON.stringify(index, null, 1));
  return { t, shot, save };
}

const post = async (page: Page, path: string) => {
  const csrf = await page.evaluate(async () => (await (await fetch("/api/auth/me")).json()).csrf_token);
  return page.request.post(path, { headers: { "X-CSRF-Token": csrf }, timeout: 120_000 });
};

for (const part of ["empty", "demo"] as const)
  for (const cfg of CONFIGS)
    test.describe(`${part} ${cfg.lang}-${cfg.device}`, () => {
      const touch = cfg.device === "phone";
      test.use({ viewport: cfg.viewport, deviceScaleFactor: cfg.scale, isMobile: touch, hasTouch: touch });
      test.beforeEach(({ page }) => page.addInitScript((l) => localStorage.setItem("feelens.lang", l), cfg.lang));

      if (part === "empty")
        test("the app a new firm sees", async ({ page, browser }) => {
          const { t, shot, save } = recorder(page, cfg);
          for (const [id, path] of [
            ["02-empty-pipeline", "/crm"],
            ["02-empty-contacts", "/crm/list"],
            ["02-empty-funnel", "/crm/funnel"],
            ["02-empty-reviews", "/prospects"],
          ])
            await shot(id, () => page.goto(path));
          await shot("03-new-prospect", () =>
            page
              .getByRole("button", { name: t("New client") })
              .first()
              .click(),
          );
          save("empty");
          const out = await browser.newContext({
            storageState: { cookies: [], origins: [] },
            viewport: cfg.viewport,
            deviceScaleFactor: cfg.scale,
            isMobile: cfg.device === "phone",
            hasTouch: cfg.device === "phone",
            baseURL: new URL(page.url()).origin,
          });
          const p = await out.newPage();
          await p.addInitScript((l) => localStorage.setItem("feelens.lang", l), cfg.lang);
          const login = recorder(p, cfg);
          await login.shot("01-sign-in", () => p.goto("/"));
          await login.shot("01-sign-in-wrong", async () => {
            await p.getByLabel(t("Username")).fill("nobody");
            await p.getByLabel(t("Password")).fill("wrong-password");
            await p.getByRole("button", { name: t("Sign in") }).click();
            await p.waitForResponse((r) => r.url().includes("/login")).catch(() => undefined);
          });
          login.save("login");
          await out.close();
        });
      else
        test("the SYNTHETIC demo", async ({ page }) => {
          const { t, shot, save } = recorder(page, cfg);
          await page.goto("/crm");
          await post(page, "/api/crm/demo/seed");
          const click = (name: string | RegExp) =>
            page.getByRole("button", { name }).filter({ visible: true }).first().click();
          const close = () => page.keyboard.press("Escape");
          await shot("10-pipeline", () => page.goto("/crm"));
          if (cfg.device === "phone") {
            await shot("10-menu", () => click(t("Open menu")));
            await page.getByLabel(new RegExp(`^${t("Account menu")}`)).click();
          } else await page.getByLabel(new RegExp(`^${t("Account menu")}`)).click();
          await shot("10-menu-account", async () => undefined);
          await page.goto("/crm");
          await shot("10-new-contact", () => click(t("New client")));
          await shot("11-contacts", () => page.goto("/crm/list"));
          await shot("12-funnel", () => page.goto("/crm/funnel"));
          await shot("12-funnel-details", () => click(t("Show details")));
          await page.goto("/crm");
          await page.waitForLoadState("networkidle");
          await shot("13-contact", () =>
            page
              .getByRole("link", { name: /P-1042/ })
              .first()
              .click(),
          );
          await shot("13-contact-lost", () => page.getByLabel(t("Stage")).selectOption("lost"));
          await shot("14-reviews", () => page.goto("/prospects"));
          await page.evaluate(() => localStorage.setItem("pce.role", "senior")); // only a senior may erase
          await page.reload();
          await shot("14-erase", () => click(new RegExp(t("Delete {code}").replace("{code}", "P-1042"))));
          await page.evaluate(() => localStorage.removeItem("pce.role"));
          const all = await (await page.request.get("/api/prospects")).json();
          const pid = all.find((p: { code: string }) => p.code.startsWith("P-1042")).id;
          const open = (path: string) => () => page.goto(`/p/${pid}/${path}`);
          await shot("20-documents", open("documents"));
          await shot("21-scan", () => click(t("Scan with camera")));
          await shot("21-scan-pages", async () => {
            const camera = page.getByRole("dialog").getByLabel(t("Take a photo of a page")).first();
            for (const blur of [0, 14])
              await camera.setInputFiles({
                name: `page-${blur}.jpg`,
                mimeType: "image/jpeg",
                buffer: await pagePhoto(page, blur ? "Page two" : "Page one", blur),
              });
            await expect(page.getByRole("dialog").locator(".animate-spin")).toHaveCount(0, { timeout: 60_000 });
          });
          await shot("21-scan-page", () => click(t("Open page {n}").replace("{n}", "1")));
          await shot("21-scan-edges", () => click(t("Adjust edges")));
          await close();
          await shot("21-by-hand", () => click(t("Add by hand")));
          await open("documents")();
          await shot("22-document", async () => {
            await page.locator("main table button[aria-expanded], main li button[aria-expanded]").first().click();
            await page.locator(`main a[href*="/p/${pid}/documents/"]`).first().click();
          });
          await shot("23-check-values", open("review"));
          await shot("23-all-values", async () => {
            await page.getByRole("link", { name: t("All values by document") }).click();
            await expect(page.getByText(t("Locating source"))).toHaveCount(0, { timeout: 30_000 });
          });
          await open("documents")();
          await shot("24-ask", async () => {
            await page
              .getByPlaceholder(t("e.g. Custody fee?"))
              .fill(cfg.lang === "it" ? "Qual è la commissione di custodia?" : "What is the custody fee?");
            await click(t("Ask"));
            await page.waitForResponse((r) => r.url().includes("/ask"), { timeout: 60_000 });
          });
          await shot("30-costs", open("costs"));
          await shot("30-costs-open", async () => {
            const folded = page.locator('main button[aria-expanded="false"]:not([aria-label])');
            for (let i = 0; i < 40 && (await folded.count()); i++) await folded.first().click();
          });
          await open("costs")();
          await shot("31-trace", () => page.getByTitle(t("How is this calculated?")).first().click());
          await shot("31-trace-source", () =>
            page
              .getByRole("dialog")
              .getByRole("row", { name: /TER|Global Equity Leaders/ })
              .first()
              .click(),
          );
          await shot("40-compare", open("compare"));
          await shot("50-report", open("report"));
          await shot("60-internal-analyst", open("internal"));
          await page.evaluate(() => localStorage.setItem("pce.role", "senior"));
          await shot("60-internal-senior", open("internal"));
          await page.evaluate(() => localStorage.removeItem("pce.role"));
          await shot("52-score-sent-back", async () => {
            await page.evaluate(() => localStorage.setItem("pce.role", "senior"));
            await open("report")();
            const back = page.getByRole("button", { name: t("Send back to the analyst") });
            await back.locator("xpath=preceding::textarea[1]").fill("SYNTHETIC: chiedere il tariffario");
            await click(t("Send back to the analyst"));
            await page.locator("output").first().waitFor();
          });
          await shot("53-reviews-senior", () => page.goto("/prospects"));
          await page.evaluate(() => localStorage.setItem("pce.role", "viewer"));
          await shot("54-viewer-costs", open("costs"));
          await page.evaluate(() => localStorage.setItem("pce.role", "admin"));
          await shot("55-admin-home", () => page.goto("/"));
          await shot("55-not-your-role", open("costs"));
          await page.evaluate(() => localStorage.removeItem("pce.role"));
          await shot("70-library", () => page.goto("/catalogue"));
          await shot("71-how-it-works", () => page.goto("/how-it-works"));
          await shot("80-team", () => page.goto("/admin"));
          await shot("80-add-person", () => click(t("Add a person")));
          await shot("81-activity", () => page.goto("/activity"));
          for (const s of await page.goto("/settings").then(async () => {
            await page.waitForLoadState("networkidle");
            return page
              .locator('main a[href^="/settings/"]')
              .evaluateAll((as) => as.map((a) => a.getAttribute("href")));
          }))
            await shot(`82-settings-${s?.split("/").pop()}`, () => page.goto(String(s)));
          await shot("83-two-step", () => page.goto("/account/two-step"));
          // The guided tour a new person sees, step by step.
          await page.evaluate(() => {
            for (const k of Object.keys(localStorage)) if (k.startsWith("feelens.tour.")) localStorage.removeItem(k);
          });
          await shot("90-tour-00", () => page.goto("/"));
          await click(t("Start the tour"));
          const card = page.locator('[aria-labelledby="tour-title"]');
          for (let i = 1; i < 20 && (await card.count()); i++) {
            await shot(`90-tour-${String(i).padStart(2, "0")}`, () =>
              expect(page.getByTestId("tour-box")).toBeVisible({ timeout: 30_000 }),
            );
            const next = card.getByRole("button", { name: t("Next"), exact: true });
            if (!(await next.count())) break;
            await next.click();
          }
          save("demo");
        });
    });
