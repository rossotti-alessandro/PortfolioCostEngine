/** Phone photos, shrunk in the browser before upload (SC-8.28).
 *
 * A phone shot is 3-12 MB; OCR needs about 300 dpi on an A4 page, which is ~2500 px on the long side.
 * Re-encoding as JPEG also turns an iPhone HEIC into a JPEG where the browser can decode it (Safari),
 * and drops EXIF location data before the file leaves the phone. */

const PHOTO_EXT = [".jpg", ".jpeg", ".png", ".heic", ".heif"];
const MAX_SIDE = 2400;
const QUALITY = 0.85;

export const isPhoto = (f: File) =>
  f.type.startsWith("image/") || PHOTO_EXT.some((e) => f.name.toLowerCase().endsWith(e));

/** Target size that keeps the aspect ratio and never enlarges. */
export function fitWithin(w: number, h: number, max = MAX_SIDE): { w: number; h: number } {
  const k = Math.min(1, max / Math.max(w, h));
  return { w: Math.round(w * k), h: Math.round(h * k) };
}

/** `IMG_1234.HEIC` → `IMG_1234.jpg`. */
export const jpegName = (name: string) => `${name.replace(/\.[^.]+$/, "") || "page"}.jpg`;

/** Decode (EXIF rotation applied by the browser), shrink, re-encode as JPEG. Throws when the browser cannot read it. */
export async function shrinkPhoto(f: File): Promise<File> {
  const bmp = await createImageBitmap(f, { imageOrientation: "from-image" });
  const { w, h } = fitWithin(bmp.width, bmp.height);
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("no canvas");
  ctx.drawImage(bmp, 0, 0, w, h);
  bmp.close();
  const blob = await new Promise<Blob | null>((ok) => canvas.toBlob(ok, "image/jpeg", QUALITY));
  if (!blob) throw new Error("could not encode the photo");
  return new File([blob], jpegName(f.name), { type: "image/jpeg" });
}

/** Page edges as fractions of the photo: top left, top right, bottom right, bottom left (SC-8.59). */
export type Corners = [number, number][];
const GAP = 0.05;

/** Move one corner, kept inside the photo and on its own side of the page, so the page never folds over. */
export function moveCorner(c: Corners, i: number, x: number, y: number): Corners {
  const left = i === 0 || i === 3;
  const top = i < 2;
  const across = c[[1, 0, 3, 2][i]];
  const along = c[[3, 2, 1, 0][i]];
  const nx = left ? Math.min(x, across[0] - GAP) : Math.max(x, across[0] + GAP);
  const ny = top ? Math.min(y, along[1] - GAP) : Math.max(y, along[1] + GAP);
  const at: [number, number] = [Math.min(1, Math.max(0, nx)), Math.min(1, Math.max(0, ny))];
  return c.map((p, j) => (j === i ? at : p));
}

/** The cleaned page the server returned, as a file to upload. */
export const pageFile = (base64: string, name: string) =>
  new File([Uint8Array.from(atob(base64), (c) => c.charCodeAt(0))], jpegName(name), { type: "image/jpeg" });
