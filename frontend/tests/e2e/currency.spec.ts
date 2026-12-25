import { expect, test } from "@playwright/test";

/** A statement that prints no currency (SC-5.82): its amounts count only once a person says it. SYNTHETIC. */

const ROWS = [
  ["Security", "Quantity", "Price", "Market Value"],
  ["Alpha Synthetic Fund", "100", "125.50", "12,550.00"],
  ["Beta Synthetic Fund", "40", "210.25", "8,410.00"],
  ["Gamma Synthetic Fund", "300", "18.20", "5,460.00"],
];

/** One A4 page of text; readers rebuild the missing cross-reference table. */
function statement(): Buffer {
  const text = [[40, 780, "SYNTHETIC portfolio statement, account valuation, statement of assets"]];
  ROWS.forEach((row, i) => {
    row.forEach((cell, j) => {
      text.push([40 + 150 * j, 700 - 20 * i, cell]);
    });
  });
  const body = text.map(([x, y, s]) => `BT /F1 10 Tf ${x} ${y} Td (${s}) Tj ET`).join("\n");
  return Buffer.from(
    `%PDF-1.4
1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj
2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj
3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj
4 0 obj << /Length ${body.length} >> stream
${body}
endstream endobj
5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj
trailer << /Size 6 /Root 1 0 R >>
%%EOF
`,
    "latin1",
  );
}

test("the currency of a statement is asked once, then its amounts count", async ({ page }) => {
  await page.goto("/prospects");
  await page.getByRole("button", { name: "New prospect" }).click();
  await page.getByLabel("Prospect code").fill("P-CURRENCY");
  await page.getByLabel("Display name").fill("No currency (synthetic)");
  await page.getByRole("button", { name: "Create and upload documents" }).click();
  await expect(page).toHaveURL(/\/p\/\d+\/documents/);
  const pid = page.url().match(/\/p\/(\d+)/)?.[1];
  const assets = async () =>
    (await (await page.request.get(`/api/prospects/${pid}/analysis`)).json()).holdings.map(
      (h: { value: string | null }) => h.value,
    );
  await page.getByLabel("Choose files to upload").setInputFiles({
    name: "statement_synthetic.pdf",
    mimeType: "application/pdf",
    buffer: statement(),
  });
  await page
    .getByRole("button", { name: /statement/i })
    .first()
    .click({ timeout: 60_000 });
  const ask = page.getByLabel(/The currency of \d+ amounts is not known/);
  await expect(ask).toBeVisible();
  expect(await assets()).toEqual([null, null, null]);
  await ask.selectOption("CHF");
  await expect(ask).toHaveCount(0);
  expect(await assets()).toEqual(["12550.00", "8410.00", "5460.00"]);
});
