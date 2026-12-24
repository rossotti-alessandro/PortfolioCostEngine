import { IT } from "@/lib/it";
import { expect, test } from "vitest";
import { ATTENTION, TEXT } from "./ServerSection";

/** A protection that is off, or a check that fails, must never read as if it worked (SC-11.40). */
test("every item that can need attention says so in both languages", () => {
  const [source] = Object.values(
    import.meta.glob<string>("../../../../backend/src/pce/system_status.py", {
      eager: true,
      query: "?raw",
      import: "default",
    }),
  );
  const wanted = [...source.matchAll(/_wanted\(\s*"(\w+)"/g)].map((m) => m[1]);
  expect(wanted.length).toBeGreaterThan(3);
  for (const key of [...wanted, "external_ai", "database", "reading_queue", "disk", "ocr"]) {
    expect(ATTENTION[key], key).toBeTruthy();
    expect(ATTENTION[key]).not.toBe(TEXT[key][1]);
    expect(IT[ATTENTION[key]], key).toBeTruthy();
  }
});
