import { readdirSync } from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

/** Background reading (SC-5.15): files keep being read after the analyst leaves the page. SYNTHETIC data. */

const P2077 = join(resolve(fileURLToPath(new URL("../../..", import.meta.url))), "data/synthetic/prospect_p2077");

test("leave the page while files are read, come back to them finished", async ({ page }) => {
  await page.goto("/prospects");
  await page.getByRole("button", { name: "New prospect" }).click();
  await page.getByLabel("Prospect code").fill("P-JOBS");
  await page.getByLabel("Display name").fill("Background read (synthetic)");
  await page.getByRole("button", { name: "Create and upload documents" }).click();
  await expect(page).toHaveURL(/\/p\/\d+\/documents/);
  const pid = page.url().match(/\/p\/(\d+)/)?.[1];
  const files = readdirSync(P2077).map((f) => join(P2077, f));
  await page.getByLabel("Choose files to upload").setInputFiles(files);
  // once the bytes are on the server the page may close; reading goes on
  await expect(
    page.getByText(`${files.length} files`, { exact: false }).or(page.getByText("Upload finished")),
  ).toBeVisible();
  await expect(page.getByText("Uploading", { exact: true })).toHaveCount(0, { timeout: 30_000 });
  await page.goto("/prospects"); // the analyst walks away mid-read
  await page.goto(`/p/${pid}/documents`);
  // the list shows a plain name with the file name as tooltip
  for (const f of files) await expect(page.getByTitle(f.split("/").pop() as string)).toBeVisible({ timeout: 90_000 });
  await expect
    .poll(
      async () =>
        (await (await page.request.get(`/api/prospects/${pid}/jobs`)).json()).map((j: { status: string }) => j.status),
      { timeout: 90_000 },
    )
    .toEqual(files.map(() => "done"));
});
