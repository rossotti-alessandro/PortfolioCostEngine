import { readdirSync } from "node:fs";
import { join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

/** Ask the documents (SC-16.5): a question gets the printed line with file and page, or "not found". SYNTHETIC. */

const P2077 = join(resolve(fileURLToPath(new URL("../../..", import.meta.url))), "data/synthetic/prospect_p2077");

test("ask a cost question in English about Italian documents, then one they cannot answer", async ({ page }) => {
  await page.goto("/prospects");
  await page.getByRole("button", { name: "New prospect" }).click();
  await page.getByLabel("Prospect code").fill("P-ASK");
  await page.getByLabel("Display name").fill("Question test (synthetic)");
  await page.getByRole("button", { name: "Create and upload documents" }).click();
  await expect(page).toHaveURL(/\/p\/\d+\/documents/);
  const pid = page.url().match(/\/p\/(\d+)/)?.[1];
  const files = readdirSync(P2077).map((f) => join(P2077, f));
  await page.getByLabel("Choose files to upload").setInputFiles(files);
  await expect
    .poll(
      async () =>
        (await (await page.request.get(`/api/prospects/${pid}/jobs`)).json()).map((j: { status: string }) => j.status),
      { timeout: 90_000 },
    )
    .toEqual(files.map(() => "done"));
  await page.reload();
  const box = page.getByLabel("Question");
  await box.fill("What is the custody fee?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByText("Diritti di custodia titoli 1.200,00")).toBeVisible();
  await expect(
    page.getByText("Document currency: EUR · document period: 01.10.2025 → 30.09.2026").first(),
  ).toBeVisible();
  await page
    .getByRole("button", { name: /: (Annual cost report|Cost report), page 1/ })
    .first()
    .click();
  await expect(page.getByText("Locating source…")).toHaveCount(0);
  await page.getByRole("heading", { name: "Ask the documents" }).scrollIntoViewIfNeeded();
  await page.screenshot({ path: "../artifacts/e2e/ask-documents.png", fullPage: true });
  await box.fill("What is the hurdle rate?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByText("Not found in these documents.")).toBeVisible();
});
