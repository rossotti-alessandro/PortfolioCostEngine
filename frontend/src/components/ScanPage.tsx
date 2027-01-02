import { Button, DialogActions } from "@/components/ui";
import { t } from "@/lib/i18n";
import { type Corners, moveCorner } from "@/lib/photos";
import type { ScanProblem } from "@/lib/types";
import { AlertTriangle, Camera, Crop, RotateCw, Trash2 } from "lucide-react";
import { type PointerEvent, useRef, useState } from "react";

export type Page = {
  id: number;
  photo: File;
  photoUrl: string;
  /** Edges a person set; undefined lets the server find them. */
  edges?: Corners;
  turn: number;
  /** Undefined while the page is being straightened and checked. */
  result?: { file: File; url: string; corners: Corners | null; problems: ScanProblem[] };
  error?: string;
};

export const PROBLEM: Record<ScanProblem, string> = {
  cut_off: "A side of the page is outside the photo.",
  unreadable: "No text could be read. Retake the photo, or remove a blank page.",
  dark: "Too dark to read safely. Use more light.",
  far: "Too far away: the text is too small. Move closer.",
  blurred: "Blurred: some figures may be read wrong. Hold still.",
};

const INSET: Corners = [
  [0.05, 0.05],
  [0.95, 0.05],
  [0.95, 0.95],
  [0.05, 0.95],
];
const CORNER_NAMES = ["Top left corner", "Top right corner", "Bottom right corner", "Bottom left corner"];
const STEP = 0.01;
const ARROWS: Record<string, [number, number]> = {
  ArrowLeft: [-STEP, 0],
  ArrowRight: [STEP, 0],
  ArrowUp: [0, -STEP],
  ArrowDown: [0, STEP],
};

/** One scanned page in full: what is wrong with it, and how to put it right (SC-8.59). */
export function ScanPage({
  page,
  busy,
  onCheck,
  onRetake,
  onRemove,
  onBack,
}: {
  page: Page;
  /** A new photo is being prepared: what is on screen is about to be replaced. */
  busy: boolean;
  onCheck: (p: Page) => void;
  onRetake: () => void;
  onRemove: () => void;
  onBack: () => void;
}) {
  const [corners, setCorners] = useState<Corners | null>(null);
  const waiting = busy || (!page.result && !page.error);

  if (corners) {
    const use = (edges: Corners) => {
      setCorners(null);
      onCheck({ ...page, edges });
    };
    return (
      <>
        <p className="mb-3 text-[13px] text-muted">{t("Drag the four corners onto the corners of the page.")}</p>
        <EdgeEditor src={page.photoUrl} corners={corners} onChange={setCorners} />
        <DialogActions>
          <Button variant="ghost" onClick={() => setCorners(null)}>
            {t("Cancel")}
          </Button>
          <Button variant="outline" onClick={() => use([])}>
            {t("Keep the whole photo")}
          </Button>
          <Button onClick={() => use(corners)}>{t("Use these edges")}</Button>
        </DialogActions>
      </>
    );
  }

  return (
    <>
      {page.error && (
        <div role="alert" className="mb-3 flex flex-wrap items-center gap-3 text-[13px] text-red-700">
          {t("The page could not be checked: {error}", { error: page.error })}
          <Button size="sm" variant="outline" onClick={() => onCheck(page)}>
            {t("Try again")}
          </Button>
        </div>
      )}
      {page.result?.problems.map((p) => (
        <p key={p} className="mb-2 flex gap-2 text-[14px] text-amber-700">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" /> {t(PROBLEM[p])}
        </p>
      ))}
      <img
        src={page.result?.url ?? page.photoUrl}
        alt={t("The page as it will be saved")}
        className="mx-auto max-h-[56vh] max-w-full rounded-[2px] border border-line object-contain"
      />
      {waiting && (
        <p className="mt-2 text-center text-[13px] text-muted" aria-live="polite">
          {t("Straightening and checking the page…")}
        </p>
      )}
      <div className="mt-3 flex flex-wrap justify-center gap-2">
        <Button variant="outline" className="h-11 sm:h-9" disabled={waiting} onClick={onRetake}>
          <Camera className="h-4 w-4" /> {t("Retake")}
        </Button>
        <Button
          variant="outline"
          className="h-11 sm:h-9"
          disabled={waiting}
          onClick={() => setCorners(page.result?.corners ?? INSET)}
        >
          <Crop className="h-4 w-4" /> {t("Adjust edges")}
        </Button>
        <Button
          variant="outline"
          className="h-11 sm:h-9"
          disabled={waiting}
          onClick={() => onCheck({ ...page, turn: (page.turn + 90) % 360 })}
        >
          <RotateCw className="h-4 w-4" /> {t("Turn")}
        </Button>
        <Button variant="ghost" className="h-11 text-red-700 sm:h-9" onClick={onRemove}>
          <Trash2 className="h-4 w-4" /> {t("Remove")}
        </Button>
      </div>
      <DialogActions>
        <Button size="lg" onClick={onBack}>
          {t("Back to all pages")}
        </Button>
      </DialogActions>
    </>
  );
}

function EdgeEditor({ src, corners, onChange }: { src: string; corners: Corners; onChange: (c: Corners) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const [shown, setShown] = useState(false); // before the photo has its size, a small drag crosses the page
  const drag = (i: number) => (e: PointerEvent) => {
    if (!e.currentTarget.hasPointerCapture(e.pointerId) || !box.current) return;
    const r = box.current.getBoundingClientRect();
    onChange(moveCorner(corners, i, (e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height));
  };
  return (
    <div className="px-5 py-2 text-center">
      <div ref={box} className="relative inline-block touch-none select-none">
        <img
          src={src}
          alt={t("The photo as taken")}
          className="block max-h-[56vh] max-w-full"
          draggable={false}
          onLoad={() => setShown(true)}
        />
        <svg className="absolute inset-0 h-full w-full" viewBox="0 0 1 1" preserveAspectRatio="none" aria-hidden>
          <polygon
            points={corners.map((c) => c.join(",")).join(" ")}
            className="fill-teal-600/15 stroke-teal-600"
            strokeWidth={2}
            vectorEffect="non-scaling-stroke"
          />
        </svg>
        {(shown ? corners : []).map(([x, y], i) => (
          <button
            key={CORNER_NAMES[i]}
            type="button"
            aria-label={t(CORNER_NAMES[i])}
            className="absolute -ml-[22px] -mt-[22px] flex h-11 w-11 cursor-grab touch-none items-center justify-center"
            style={{ left: `${x * 100}%`, top: `${y * 100}%` }}
            onPointerDown={(e) => e.currentTarget.setPointerCapture(e.pointerId)}
            onPointerMove={drag(i)}
            onKeyDown={(e) => {
              const d = ARROWS[e.key];
              if (!d) return;
              e.preventDefault();
              onChange(moveCorner(corners, i, x + d[0], y + d[1]));
            }}
          >
            <span className="h-5 w-5 rounded-full border-2 border-white bg-teal-600 shadow" />
          </button>
        ))}
      </div>
    </div>
  );
}
