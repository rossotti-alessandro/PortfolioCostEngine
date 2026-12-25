import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { Button, isoDate } from "./ui";

it("cannot be pressed again while its action runs", () => {
  expect(renderToStaticMarkup(<Button loading>Save</Button>)).toContain('disabled=""');
  expect(renderToStaticMarkup(<Button disabled>Save</Button>)).toContain('disabled=""');
  expect(renderToStaticMarkup(<Button>Save</Button>)).not.toContain('disabled=""');
});

it("reads a Swiss date the same way in every browser (SC-8.57)", () => {
  expect(isoDate("8.11.2026")).toBe("2026-11-08");
  expect(isoDate("2026-11-08")).toBe("2026-11-08");
  expect(isoDate("")).toBe("");
  for (const bad of ["31.02.2026", "11/2026", "8.11.26"]) expect(isoDate(bad)).toBeNull();
});
