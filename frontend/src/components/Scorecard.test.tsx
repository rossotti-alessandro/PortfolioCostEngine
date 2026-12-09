import { setLang } from "@/lib/i18n";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { VerdictLine, confidenceLine } from "./Scorecard";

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

describe("VerdictLine", () => {
  it("says why the result is incomplete, counted, in both languages", () => {
    const v = {
      status: "incomplete" as const,
      reasons: [
        { code: "unknown_costs" as const, n: 2 },
        { code: "open_requests" as const, n: 1 },
      ],
    };
    setLang("en");
    const en = renderToStaticMarkup(<VerdictLine v={v} />);
    expect(en).toContain("Incomplete: the cost shown is a lower bound");
    expect(en).toContain("2 costs are not determined. 1 document to ask for.");
    setLang("it");
    expect(renderToStaticMarkup(<VerdictLine v={v} />)).toContain("2 costi non determinati.");
    setLang("en");
  });
  it("counts the points to check", () => {
    const out = renderToStaticMarkup(
      <VerdictLine v={{ status: "check", reasons: [{ code: "review_points", n: 3 }] }} />,
    );
    expect(out).toContain("Check 3 points before using these figures");
  });
});
