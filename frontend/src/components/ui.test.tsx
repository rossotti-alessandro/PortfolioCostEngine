import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { Button } from "./ui";

it("cannot be pressed again while its action runs", () => {
  expect(renderToStaticMarkup(<Button loading>Save</Button>)).toContain('disabled=""');
  expect(renderToStaticMarkup(<Button disabled>Save</Button>)).toContain('disabled=""');
  expect(renderToStaticMarkup(<Button>Save</Button>)).not.toContain('disabled=""');
});
