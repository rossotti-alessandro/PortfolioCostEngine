import type { Page } from "@playwright/test";

/** A JPEG "photo" of a printed page lying tilted on a dark table, drawn on a canvas in the browser. */
export async function pagePhoto(page: Page, text: string, blur = 0): Promise<Buffer> {
  const b64 = await page.evaluate(
    ([txt, px]) => {
      const c = document.createElement("canvas");
      c.width = 1500;
      c.height = 2000;
      const g = c.getContext("2d") as CanvasRenderingContext2D;
      g.fillStyle = "#4a4038";
      g.fillRect(0, 0, c.width, c.height);
      g.filter = `blur(${px}px)`;
      g.translate(160, 130);
      g.rotate(0.05);
      g.fillStyle = "white";
      g.fillRect(0, 0, 1200, 1697);
      g.fillStyle = "black";
      g.font = "44px sans-serif";
      g.fillText("SYNTHETIC DEMO STATEMENT", 80, 160);
      for (let i = 0; i < 14; i++) g.fillText(`${txt}, line ${i}: CHF 1'2${i + 10}.50`, 80, 280 + i * 90);
      return c.toDataURL("image/jpeg", 0.9).split(",")[1];
    },
    [text, blur] as const,
  );
  return Buffer.from(b64, "base64");
}
