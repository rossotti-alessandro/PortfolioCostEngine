import { type Page, expect, test } from "@playwright/test";

/** Client report options (SC-8.45) on the SYNTHETIC demo: a section switches off, the note prints, both undo. */

const HEAD = { "X-Role": "analyst" };

async function demo(page: Page): Promise<number> {
  const find = async () =>
    (
      (await (await page.request.get("/api/prospects", { headers: HEAD })).json()) as { id: number; code: string }[]
    ).find((p) => p.code === "P-1042")?.id;
  const id = await find();
  if (id) return id;
  await page.goto("/prospects");
  await page.getByRole("button", { name: "Load synthetic demo" }).first().click();
  await expect(page).toHaveURL(/\/p\/\d+/, { timeout: 90_000 });
  return (await find()) as number;
}

for (const width of [390, 1280]) {
  test(`report options change the page and the PDF at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const pid = await demo(page);
    await page.goto(`/p/${pid}/report`);
    const table = page.getByRole("table");
    await expect(table.getByRole("row", { name: /Structured products/ })).toContainText("Not determined");
    await expect(table.getByRole("columnheader")).toHaveCount(3);
    // the saving is the difference of the two amounts printed under it
    const sum = (await page.getByText(/minus .*, like for like$/).textContent()) ?? "";
    const [more, less] = [...sum.matchAll(/CHF ([\d']+)/g)].map((m) => Number(m[1].replaceAll("'", "")));
    const saving = page.getByText(/^(Annual saving|Proposal costs more per year)$/).locator("..");
    await expect(saving).toContainText(`${more - less}`.replace(/\B(?=(\d{3})+$)/g, "'"));
    // two "Not determined" cells keep apart
    const text = await table.getByRole("row", { name: /Structured products/ }).evaluate((row) =>
      [...row.querySelectorAll("td.num")].map((td) => {
        const range = document.createRange();
        range.selectNodeContents(td);
        const { left, right } = range.getBoundingClientRect();
        return { left, right };
      }),
    );
    expect(text[1].left - text[0].right).toBeGreaterThanOrEqual(12);
    await page.getByRole("button", { name: /^Decision log/ }).click(); // both folded by default
    await page.getByRole("button", { name: /^What the PDF contains/ }).click();
    await expect(page.getByText(/^(Documents? opened|Internal economics viewed)/)).toHaveCount(0);
    const save = page.getByRole("button", { name: "Save report" });
    await expect(save).toBeDisabled();
    await page.getByLabel("Comparison with your proposal").uncheck();
    await expect(page.getByLabel(/Saving with other funds/)).toBeDisabled();
    await page.getByLabel(/Note to the client/).fill("SYNTHETIC note");
    await save.click();
    await expect(table.getByRole("columnheader")).toHaveCount(2); // today only
    await page.getByRole("button", { name: "PDF preview" }).click();
    await expect(page.getByRole("img", { name: /^PDF page 1 of \d$/ })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    if (process.env.SHOT_DIR) {
      await page.waitForTimeout(1500); // the canvas has no "drawn" signal
      await page.screenshot({ path: `${process.env.SHOT_DIR}/report-pdf-${width}.png`, fullPage: true });
    }
    await page.getByLabel(/Note to the client/).fill("");
    await save.click();
    await page.getByRole("button", { name: "Use the firm's sections" }).click();
    await page.getByRole("button", { name: "Key figures" }).click();
    await expect(table.getByRole("columnheader")).toHaveCount(3);
    if (process.env.SHOT_DIR)
      await page.screenshot({ path: `${process.env.SHOT_DIR}/report-${width}.png`, fullPage: true });
  });
}

test("firm branding and default sections reach the client PDF", async ({ page }) => {
  const pid = await demo(page);
  const pdf = async () =>
    (await (await page.request.get(`/api/prospects/${pid}/report.pdf?preview=true`, { headers: HEAD })).body()).length;
  const before = await pdf();
  await page.goto("/settings/report");
  const png = await page.evaluate(() => {
    const c = document.createElement("canvas");
    c.width = 200;
    c.height = 60;
    const g = c.getContext("2d")!;
    g.fillStyle = "#7a1f2b";
    g.fillRect(0, 0, 60, 60);
    return c.toDataURL("image/png").split(",")[1];
  });
  await page
    .getByLabel("Choose a logo")
    .setInputFiles({ name: "logo.png", mimeType: "image/png", buffer: Buffer.from(png, "base64") });
  await expect(page.getByRole("img", { name: "Logo" })).toBeVisible();
  await page.getByLabel("Firm name on the report").fill("SYNTHETIC Firm");
  if (process.env.SHOT_DIR)
    for (const width of [390, 1280]) {
      await page.setViewportSize({ width, height: 900 });
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      await page.screenshot({ path: `${process.env.SHOT_DIR}/settings-report-${width}.png`, fullPage: true });
    }
  const save = page.getByRole("button", { name: "Save settings" });
  await save.click();
  await expect(page.getByText("Saved", { exact: true })).toBeVisible();
  expect(await pdf()).not.toBe(before);
  await page.goto(`/p/${pid}/report`);
  await expect(page.getByText("SYNTHETIC Firm").first()).toBeVisible();
  await page.goto("/settings/report");
  await page.getByRole("button", { name: "Remove logo" }).click();
  await page.getByLabel("Firm name on the report").fill("");
  await save.click();
  await expect(page.getByText("Saved", { exact: true })).toBeVisible();
});
