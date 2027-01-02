import { type Page, expect, test } from "@playwright/test";
import { pagePhoto } from "./photo";

/** Phone scan (SC-8.28): photos of paper pages become one PDF document. Images are drawn in the page: SYNTHETIC. */

test.use({ viewport: { width: 390, height: 844 } });

/** A slow phone: every picture shows half a second late. React sets `src` both ways. */
const slowPictures = () => {
  const set = Element.prototype.setAttribute;
  Element.prototype.setAttribute = function (k, v) {
    if (this instanceof HTMLImageElement && k === "src") setTimeout(() => set.call(this, k, v), 500);
    else set.call(this, k, v);
  };
  const src = Object.getOwnPropertyDescriptor(HTMLImageElement.prototype, "src");
  Object.defineProperty(HTMLImageElement.prototype, "src", {
    ...src,
    set(v) {
      setTimeout(() => src?.set?.call(this, v), 500);
    },
  });
};

/** The first photo takes longest to prepare, so a later one could overtake it. */
const slowFirstPhoto = () => {
  const decode = window.createImageBitmap.bind(window) as (...a: unknown[]) => Promise<ImageBitmap>;
  let wait = 1500;
  window.createImageBitmap = async (...a: unknown[]) => {
    const ms = wait;
    wait = 0;
    await new Promise((ok) => setTimeout(ok, ms));
    return decode(...a);
  };
};

async function newProspect(page: Page): Promise<string> {
  const csrf = await page.evaluate(async () => (await (await fetch("/api/auth/me")).json()).csrf_token);
  const r = await page.request.post("/api/prospects", {
    data: { code: `SCAN-${Date.now()}`, label: "SYNTHETIC scan", domicile: "CH" },
    headers: { "X-CSRF-Token": csrf },
  });
  return String((await r.json()).id);
}

const jpeg = (name: string, buffer: Buffer) => ({ name, mimeType: "image/jpeg", buffer });
const SHOTS = "../artifacts/e2e/scan";

test("scan two pages, retake the blurred one, move its edges, save them as one document", async ({ page }) => {
  await page.addInitScript(slowPictures);
  await page.addInitScript(slowFirstPhoto);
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
  // pages stay in the order they were taken: the blurred one is the second
  const second = dialog.getByRole("listitem").nth(1);
  await expect(second.getByText(/^(Blurred|No text could be read)/)).toBeVisible({ timeout: 60_000 });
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
