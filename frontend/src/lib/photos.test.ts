import { describe, expect, it } from "vitest";
import { type Corners, fitWithin, isPhoto, jpegName, moveCorner } from "./photos";

describe("photos", () => {
  it("shrinks the long side to the limit and never enlarges", () => {
    expect(fitWithin(4032, 3024)).toEqual({ w: 2400, h: 1800 });
    expect(fitWithin(3024, 4032)).toEqual({ w: 1800, h: 2400 });
    expect(fitWithin(800, 600)).toEqual({ w: 800, h: 600 });
  });
  it("names the re-encoded file as a JPEG", () => {
    expect(jpegName("IMG_1234.HEIC")).toBe("IMG_1234.jpg");
    expect(jpegName("scan.page.png")).toBe("scan.page.jpg");
  });
  it("recognises photos by type or extension, not PDFs", () => {
    expect(isPhoto(new File([""], "a.heic"))).toBe(true);
    expect(isPhoto(new File([""], "a", { type: "image/jpeg" }))).toBe(true);
    expect(isPhoto(new File([""], "a.pdf", { type: "application/pdf" }))).toBe(false);
  });
  it("moves one page corner, inside the photo and never past its neighbours", () => {
    const c: Corners = [
      [0.1, 0.1],
      [0.9, 0.1],
      [0.9, 0.9],
      [0.1, 0.9],
    ];
    expect(moveCorner(c, 0, 0.2, 0.3)).toEqual([[0.2, 0.3], c[1], c[2], c[3]]);
    expect(moveCorner(c, 2, 1.4, -1)[2]).toEqual([1, 0.1 + 0.05]);
    expect(moveCorner(c, 3, 2, 2)[3]).toEqual([0.9 - 0.05, 1]);
  });
});
