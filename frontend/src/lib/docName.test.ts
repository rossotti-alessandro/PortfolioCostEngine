import { describe, expect, it } from "vitest";
import { docName, placeName } from "./docName";
import { setLang } from "./i18n";

const name = { who: "Bank Alpha", type: "tariff", date: "2026-01-01", n: 1 };

describe("docName", () => {
  it("says who and what, numbers a repeat, and translates the type", () => {
    setLang("en");
    expect(docName({ filename: "x.pdf", name })).toBe("Bank Alpha: Price schedule");
    expect(docName({ filename: "x.pdf", name: { ...name, n: 2 } })).toBe("Bank Alpha: Price schedule (2)");
    setLang("it");
    expect(docName({ filename: "x.pdf", name })).not.toContain("Price schedule");
    setLang("en");
  });
  it("falls back to the file name when nothing was recognised", () => {
    expect(docName({ filename: "scan_01.pdf", name: { ...name, who: null } })).toBe("scan_01.pdf");
    expect(docName({ filename: "scan_01.pdf" })).toBe("scan_01.pdf");
  });
  it("names the page or the cell", () => {
    const e = { filename: "x.pdf", document_name: name, page: 2, sheet: null, cell: null };
    expect(placeName(e)).toBe("Bank Alpha: Price schedule, page 2");
    expect(placeName({ ...e, page: null, sheet: "Holdings", cell: "D4" })).toBe(
      "Bank Alpha: Price schedule, Holdings D4",
    );
  });
});
