import { setLang } from "@/lib/i18n";
import { afterEach, expect, it } from "vitest";
import { basis } from "./AskDocuments";

afterEach(() => setLang("en"));

it("says the document's currency and period, and nothing that was not read", () => {
  const nineMonths = { currency: "CHF", period_start: "2026-01-01", period_end: "2026-09-30" };
  setLang("en");
  expect(basis(nineMonths)).toBe("Document currency: CHF · document period: 2026-01-01 → 2026-09-30");
  expect(basis({ currency: "EUR", period_start: null, period_end: null })).toBe("Document currency: EUR");
  expect(basis({ currency: null, period_start: "2026-01-01", period_end: null })).toBe("");
  expect(basis(undefined)).toBe("");
  setLang("it");
  expect(basis(nineMonths)).toBe("Valuta del documento: CHF · periodo del documento: 2026-01-01 → 2026-09-30");
});
