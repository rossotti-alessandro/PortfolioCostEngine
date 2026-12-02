import { setLang } from "@/lib/i18n";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { confidenceLine } from "./Scorecard";

describe("confidenceLine", () => {
  it("shows the score with its band in both languages", () => {
    setLang("en");
    expect(confidenceLine(55, "indicative")).toBe("Confidence 55 of 100 · Indicative");
    setLang("it");
    expect(confidenceLine(55, "indicative")).toBe("Affidabilità 55 su 100 · Indicativa");
    setLang("en");
  });
  it("never shows 0 when there is nothing to score", () => {
    const out = renderToStaticMarkup(<span>{confidenceLine(null, null)}</span>);
    expect(out).toContain("Confidence not available yet");
    expect(out).not.toContain("0 of 100");
  });
});
