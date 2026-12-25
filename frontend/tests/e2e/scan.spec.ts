import { type Page, expect, test } from "@playwright/test";

/** Phone scan (SC-8.28): photos of paper pages become one PDF document. Images are drawn in the page: SYNTHETIC. */

test.use({ viewport: { width: 390, height: 844 } });

async function newProspect(page: Page): Promise<string> {
  const csrf = await page.evaluate(async () => (await (await fetch("/api/auth/me")).json()).csrf_token);
  const r = await page.request.post("/api/prospects", {
    data: { code: `SCAN-${Date.now()}`, label: "SYNTHETIC scan", domicile: "CH" },
    headers: { "X-CSRF-Token": csrf },
  });
  return String((await r.json()).id);
}

/** A JPEG "photo" of a printed page lying tilted on a dark table, drawn on a canvas in the browser. */
async function pagePhoto(page: Page, text: string, blur = 0): Promise<Buffer> {
  const b64 = await page.evaluate(
    ([txt, px]) => {
      const c = document.createElement("canvas");
      c.width = 1500;
      c.height = 2000;
      const g = c.getContext("2d") as CanvasRenderingContext2D;
      g.fillStyle = "#4a4038";
      g.fillRect(0, 0, c.width, c.height);
      g.filter = `blur(${px}px)`;
      g.translate(160, 130);
      g.rotate(0.05);
      g.fillStyle = "white";
      g.fillRect(0, 0, 1200, 1697);
      g.fillStyle = "black";
      g.font = "44px sans-serif";
      g.fillText("SYNTHETIC DEMO STATEMENT", 80, 160);
      for (let i = 0; i < 14; i++) g.fillText(`${txt}, line ${i}: CHF 1'2${i + 10}.50`, 80, 280 + i * 90);
      return c.toDataURL("image/jpeg", 0.9).split(",")[1];
    },
    [text, blur] as const,
  );
  return Buffer.from(b64, "base64");
}
const jpeg = (name: string, buffer: Buffer) => ({ name, mimeType: "image/jpeg", buffer });
const SHOTS = "../artifacts/e2e/scan";

test("scan two pages, retake the blurred one, move its edges, save them as one document", async ({ page }) => {
  await page.goto("/crm");
  const pid = await newProspect(page);
  await page.goto(`/p/${pid}/documents`);
  await page.getByRole("button", { name: "Scan with camera" }).click();
  const dialog = page.getByRole("dialog");
  const camera = dialog.getByLabel("Take a photo of a page");
  await expect(camera.first()).toHaveAttribute("capture", "environment");
  const shoot = async (name: string, photo: Buffer) => camera.first().setInputFiles(jpeg(name, photo));

  await shoot("IMG_0001.jpg", await pagePhoto(page, "Page one"));
  await shoot("IMG_0002.jpg", await pagePhoto(page, "Page two", 14));
  await expect(dialog.getByText(/^(Blurred|No text could be read)/)).toBeVisible({ timeout: 60_000 });
  await expect(dialog.getByText(/Open the marked pages first/)).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/01-pages.png` });

  await dialog.getByRole("button", { name: "Open page 2" }).click();
  await page.screenshot({ path: `${SHOTS}/02-blurred.png` });
  await shoot("IMG_0003.jpg", await pagePhoto(page, "Page two again")); // "Retake" opens the same camera input
  await dialog.getByRole("button", { name: "Back to all pages" }).click();
  await expect(dialog.getByRole("listitem")).toHaveCount(3); // the plain camera adds; Retake replaces, below
  await expect(dialog.getByText(/Open the marked pages first/)).toBeVisible({ timeout: 60_000 });
  await dialog.getByRole("button", { name: "Open page 3" }).click();
  await dialog.getByRole("button", { name: "Remove", exact: true }).click();

  await dialog.getByRole("button", { name: "Open page 2" }).click();
  const [chooser] = await Promise.all([
    page.waitForEvent("filechooser"),
    dialog.getByRole("button", { name: "Retake" }).click(),
  ]);
  await chooser.setFiles(jpeg("IMG_0004.jpg", await pagePhoto(page, "Page two sharp")));
  await expect(dialog.getByRole("button", { name: "Adjust edges" })).toBeEnabled({ timeout: 60_000 });
  await expect(dialog.getByText(/^Blurred/)).toHaveCount(0);

  await dialog.getByRole("button", { name: "Adjust edges" }).click();
  const corner = dialog.getByRole("button", { name: "Bottom right corner" });
  const from = await corner.boundingBox();
  if (!from) throw new Error("no corner");
  await page.mouse.move(from.x + 22, from.y + 22);
  await page.mouse.down();
  await page.mouse.move(from.x + 2, from.y - 40, { steps: 4 });
  await page.mouse.up();
  const to = await corner.boundingBox();
  expect(to?.y).toBeLessThan(from.y - 30);
  await corner.press("ArrowUp");
  await page.screenshot({ path: `${SHOTS}/03-edges.png` });
  await dialog.getByRole("button", { name: "Use these edges" }).click();
  await expect(dialog.getByRole("button", { name: "Turn" })).toBeEnabled({ timeout: 60_000 });
  await dialog.getByRole("button", { name: "Back to all pages" }).click();
  await expect(dialog.getByText("All pages are readable.")).toBeVisible();

  // closing by mistake keeps the pages; so does a failed save
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await page.getByRole("button", { name: "Scan with camera" }).click();
  await expect(dialog.getByRole("listitem")).toHaveCount(2);
  await dialog.getByRole("button", { name: "Move page 2 earlier" }).click();
  await dialog.getByLabel("Document name (optional)").fill("Paper statement SYNTHETIC");
  const save = dialog.getByRole("button", { name: "Save as one document (2 pages)" });
  await page.route("**/documents", (r) => (r.request().method() === "POST" ? r.abort() : r.continue()));
  await save.click();
  await expect(dialog.getByRole("alert")).toBeVisible();
  await expect(dialog.getByRole("listitem")).toHaveCount(2);
  await page.unroute("**/documents");
  await save.click();
  await expect(dialog).toHaveCount(0, { timeout: 30_000 });
  await expect(page.getByText("Upload finished")).toBeVisible({ timeout: 90_000 });
  await expect(page.getByText("Paper statement SYNTHETIC.pdf").first()).toBeVisible();
  const docs = await (await page.request.get(`/api/prospects/${pid}/documents`)).json();
  expect(docs).toHaveLength(1);
  expect(docs[0].pages).toHaveLength(2);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});
