import { expect, test } from "@playwright/test";

/** SC-8.60: from the checks to the report on a phone, in Italian. SYNTHETIC demo client P-1042. */
test.use({ viewport: { width: 390, height: 844 } });
const SHOTS = "../artifacts/e2e/phone-report";

test("a phone shows the amount to accept, the saving first and what is left to do", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("feelens.lang", "it"));
  await page.goto("/crm");
  const csrf = await page.evaluate(async () => (await (await fetch("/api/auth/me")).json()).csrf_token);
  await page.request.post("/api/demo/seed", { headers: { "X-CSRF-Token": csrf }, timeout: 110_000 });
  const rows: { id: number; code: string }[] = await (await page.request.get("/api/prospects")).json();
  const pid = rows.find((x) => x.code === "P-1042")?.id;

  const noSideScroll = async () =>
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);

  await page.goto(`/p/${pid}/report`);
  const top = async (text: string | RegExp) => (await page.getByText(text).first().boundingBox())?.y ?? -1;
  await expect(page.getByText("Pronto per l'invio?")).toBeVisible();
  expect(await top("Pronto per l'invio?")).toBeLessThan(await top("Oggi, costo annuo noto"));
  await expect(page.getByRole("button", { name: "Bozza PDF in italiano" })).toBeVisible(); // nobody approved it
  await noSideScroll();
  await page.screenshot({ path: `${SHOTS}/report.png`, fullPage: true });
  await page.getByRole("button", { name: /^Verifica \d+ cifre$/ }).click();

  const crop = page.getByTestId("source-crop").first();
  // enlarged, and scrolled to the amount at the right end of the row
  await expect.poll(async () => (await crop.boundingBox())?.width).toBeGreaterThan(500);
  const box = await crop.boundingBox();
  expect((box?.x ?? 0) + (box?.width ?? 0)).toBeLessThan(390);
  await page.screenshot({ path: `${SHOTS}/check.png` });

  await page.goto(`/p/${pid}/compare`);
  await expect(page.getByText("in 5 anni, dopo i costi di trasferimento")).toBeVisible();
  expect(await top("Risparmio annuo")).toBeLessThan(await top("Oggi (comparabile)"));
  await page.screenshot({ path: `${SHOTS}/compare.png` });
  await noSideScroll();
});
