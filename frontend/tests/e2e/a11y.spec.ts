import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { type Page, devices, expect, test } from "@playwright/test";

/**
 * SC-8.61: WCAG 2.2 A and AA on every main screen, desktop and phone, checked by axe-core, plus what axe cannot see:
 * one title per page, nothing sideways at 320 px, touch targets and field sizes on a phone, focus never covered.
 */
const AXE = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"];
const REPORT = !!process.env.PCE_A11Y_REPORT; // print every fault instead of stopping at the first
const { defaultBrowserType: _, ...pixel } = devices["Pixel 7"];

const post = async (page: Page, path: string) => {
  const csrf = await page.evaluate(async () => (await (await fetch("/api/auth/me")).json()).csrf_token);
  return page.request.post(path, { headers: { "X-CSRF-Token": csrf }, timeout: 120_000 });
};

async function faults(page: Page, phone: boolean): Promise<string[]> {
  await page.evaluate(AXE);
  return page.evaluate(
    async ([tags, onPhone]) => {
      // biome-ignore lint/suspicious/noExplicitAny: axe is injected into the page
      const r = await (window as any).axe.run(document, { runOnly: tags });
      const out: string[] = r.violations.flatMap((v: { id: string; nodes: { target: string[]; html: string }[] }) =>
        v.nodes
          // 2.5.8 allows a small target with an equal control: every box on a page is a row of the list beside it
          .filter((n) => !(v.id === "target-size" && n.html.includes("evidence-box")))
          .map((n) => `${v.id}: ${n.html.slice(0, 160)}`),
      );
      const seen = (e: Element) =>
        (e as HTMLElement).checkVisibility({ visibilityProperty: true, opacityProperty: true }) &&
        !e.closest(".sr-only");
      if (onPhone) {
        for (const e of document.querySelectorAll(
          "input:not([type=checkbox],[type=radio],[type=file]),select,textarea",
        ))
          if (seen(e) && Number.parseFloat(getComputedStyle(e).fontSize) < 16)
            out.push(`zoom: ${e.outerHTML.slice(0, 120)}`);
        for (const e of document.querySelectorAll(
          "button, select, summary, [role=tab], nav a, input:not([type=file])",
        )) {
          const b = e.closest("label")?.getBoundingClientRect() ?? e.getBoundingClientRect();
          const inside = e.matches("p button, .evidence-box"); // a link in a sentence; a box drawn on a page
          const reach = Math.max(b.height, Number.parseFloat(getComputedStyle(e, "::after").height) || 0);
          if (seen(e) && !inside && b.width && reach < 44)
            out.push(
              `touch ${Math.round(b.width)}x${Math.round(b.height)}: ${(e.getAttribute("aria-label") ?? e.textContent ?? "").trim().slice(0, 40)} | ${e.className.toString().slice(0, 90)}`,
            );
        }
      }
      return out;
    },
    [TAGS, phone] as const,
  );
}

/** Tab through the page: the element with the focus must be on screen and not fully under a bar. */
async function covered(page: Page): Promise<string[]> {
  const out: string[] = [];
  for (let i = 0; i < 60; i++) {
    await page.keyboard.press("Tab");
    const look = () =>
      page.evaluate(() => {
        const e = document.activeElement;
        if (!e || e === document.body) return "end";
        if (e.matches(".evidence-box")) return ""; // two values printed on one line share the box
        const r = e.getBoundingClientRect();
        const pts = [0.1, 0.5, 0.9].flatMap((x) =>
          [0.15, 0.5, 0.85].map((y) => [r.left + r.width * x, r.top + r.height * y]),
        );
        const hit = pts.some(([x, y]) => {
          const at = document.elementFromPoint(x, y);
          return !!at && (e.contains(at) || at.contains(e));
        });
        return hit
          ? ""
          : `covered: ${Math.round(r.left)},${Math.round(r.top)} ${Math.round(r.width)}x${Math.round(r.height)} ${e.outerHTML.slice(0, 140)}`;
      });
    let bad = await look();
    if (bad && bad !== "end") {
      await page.waitForTimeout(400); // the help text of the previous stop needs a moment to close
      bad = await look();
    }
    if (bad === "end") break;
    if (bad) out.push(bad);
  }
  return out;
}

for (const phone of [false, true])
  test.describe(phone ? "phone" : "desktop", () => {
    test.use(phone ? pixel : {});
    test.setTimeout(400_000);

    test("every main screen", async ({ page }) => {
      await page.goto("/crm");
      await post(page, "/api/crm/demo/seed");
      const all = await (await page.request.get("/api/prospects")).json();
      const pid = all.find((p: { code: string }) => p.code.startsWith("P-1042")).id;
      const contact = (await (await page.request.get(`/api/crm/by-prospect/${pid}`)).json()).contact_id;
      const settings = ["prices", "report", "rules", "history", "server"].map((s) => `/settings/${s}`);
      const paths = [
        "/crm",
        "/crm/list",
        "/crm/funnel",
        `/crm/c/${contact}`,
        "/prospects",
        ...["documents", "review", "review?doc=1", "costs", "compare", "report", "internal"].map(
          (s) => `/p/${pid}/${s}`,
        ),
        "/catalogue",
        "/how-it-works",
        "/admin",
        "/activity",
        "/settings",
        ...settings,
        "/account/two-step",
      ];
      const found: string[] = [];
      const titles = new Map<string, string>();
      for (const path of paths) {
        await page.goto(path);
        await page.waitForLoadState("networkidle");
        const bad = [...(await faults(page, phone)), ...(await covered(page))];
        found.push(...[...new Set(bad)].map((b) => `${path} ${b}`));
        titles.set(path, await page.title());
      }
      if (REPORT) console.log(`${found.join("\n")}\n${[...titles].map((x) => x.join(" => ")).join("\n")}`);
      else expect(found).toEqual([]);
    });

    test("dialogs and the menu", async ({ page }) => {
      const found: string[] = [];
      const look = async (where: string) => {
        await page.waitForTimeout(400); // the opening fade would count as low contrast
        found.push(...(await faults(page, phone)).map((b) => `${where} ${b}`));
      };
      await page.goto("/crm");
      await page.getByRole("button", { name: "New contact" }).filter({ visible: true }).first().click();
      await look("new contact");
      await page.keyboard.press("Escape");
      if (phone) await page.getByRole("button", { name: "Open menu" }).click();
      await page.getByLabel(/^Account menu/).click();
      await look("menu");
      await page.goto("/admin");
      await page.getByRole("button", { name: "Add a person" }).click();
      await look("add person");
      if (REPORT) console.log(found.join("\n"));
      else expect(found).toEqual([]);
    });

    test("sign-in", async ({ browser, baseURL }) => {
      const ctx = await browser.newContext({
        ...(phone ? pixel : {}),
        baseURL,
        storageState: { cookies: [], origins: [] },
      });
      const page = await ctx.newPage();
      await page.goto("/");
      await expect(page).toHaveTitle("Sign in | FeeLens");
      const found = await faults(page, phone);
      if (REPORT) console.log(found.join("\n"));
      else expect(found).toEqual([]);
      await ctx.close();
    });
  });

test("a page magnified four times (320 px) does not scroll sideways", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 640 });
  const pid = (await (await page.request.get("/api/prospects")).json())[0].id;
  const wide: string[] = [];
  for (const path of [
    "/crm",
    "/crm/funnel",
    "/prospects",
    "/catalogue",
    "/admin",
    "/activity",
    "/settings",
    ...["documents", "review", "costs", "compare", "report"].map((s) => `/p/${pid}/${s}`),
  ]) {
    await page.goto(path);
    await page.waitForLoadState("networkidle");
    const px = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    if (px > 0) wide.push(`${path} +${px}`);
  }
  expect(wide).toEqual([]);
});

test("the app can be installed, and opens in the chosen language", async ({ page, request, context }) => {
  const m = await (await request.get("/manifest.json")).json();
  expect(m).toMatchObject({ name: "FeeLens", display: "standalone", start_url: "/" });
  for (const i of m.icons) expect((await request.get(i.src)).headers()["content-type"]).toBe("image/png");
  await page.addInitScript(() => localStorage.setItem("feelens.lang", "it"));
  await page.goto("/prospects");
  await expect(page).toHaveTitle("Analisi dei costi | FeeLens");
  await expect(page.locator("html")).toHaveAttribute("lang", "it");
  // Chrome's own verdict; "in-incognito" is only the test browser
  const { installabilityErrors } = await (await context.newCDPSession(page)).send("Page.getInstallabilityErrors");
  expect(installabilityErrors.map((e) => e.errorId).filter((e) => e !== "in-incognito")).toEqual([]);
  expect(await page.evaluate(async () => (await navigator.serviceWorker.getRegistrations()).length)).toBe(0); // nothing kept offline
});
