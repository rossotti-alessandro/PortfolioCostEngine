/** SYNTHETIC one-page statements for tests that upload a table. */

/** One A4 page of text; readers rebuild the missing cross-reference table. */
export function statement(rows: string[][]): Buffer {
  const text = [[40, 780, "SYNTHETIC portfolio statement, account valuation, statement of assets"]];
  rows.forEach((row, i) => {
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
