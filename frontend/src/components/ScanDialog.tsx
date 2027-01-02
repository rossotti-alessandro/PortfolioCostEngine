import { PROBLEM, type Page, ScanPage } from "@/components/ScanPage";
import { Button, Dialog, DialogActions, inputCls } from "@/components/ui";
import { api } from "@/lib/api";
import { cn } from "@/lib/format";
import { t } from "@/lib/i18n";
import { pageFile, shrinkPhoto } from "@/lib/photos";
import { AlertTriangle, ArrowLeft, ArrowRight, Camera, ImagePlus, Loader2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";

const today = () => new Date().toISOString().slice(0, 10);

/** Scan a paper document with the phone: one photo per page, each straightened and checked at once, saved
 * as one PDF exactly as shown (SC-8.28, SC-8.59). Uses the phone's own camera app (`capture`), so the site
 * never asks for camera permission. Closing the dialog keeps the pages until they are saved. */
export function ScanDialog({
  open,
  onOpenChange,
  onSave,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  onSave: (pages: File[], name: string) => Promise<void>;
}) {
  const [pages, setPages] = useState<Page[]>([]);
  const [name, setName] = useState("");
  const [viewing, setViewing] = useState<number | null>(null);
  const [adding, setAdding] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const camera = useRef<HTMLInputElement>(null);
  const gallery = useRef<HTMLInputElement>(null);
  const retaking = useRef<number | null>(null);
  const urls = useRef<string[]>([]);
  const nextId = useRef(1);
  const queue = useRef<Promise<void>>(Promise.resolve());
  const adds = useRef<Promise<void>>(Promise.resolve());

  const urlOf = (f: File) => {
    const u = URL.createObjectURL(f);
    urls.current.push(u);
    return u;
  };
  const revoke = () => {
    for (const u of urls.current) URL.revokeObjectURL(u);
    urls.current = [];
  };
  // biome-ignore lint/correctness/useExhaustiveDependencies: revoke reads a ref; run on unmount only
  useEffect(() => revoke, []);

  /** Straighten and check a page; one at a time, because the server reads one page at a time. */
  const check = (page: Page) => {
    const p = { ...page, result: undefined, error: undefined };
    setPages((ps) => ps.map((q) => (q.id === p.id ? p : q)));
    // an answer for a photo or edges replaced meanwhile is dropped: the page object is no longer the same
    const answer = (patch: Partial<Page>) => setPages((ps) => ps.map((q) => (q === p ? { ...p, ...patch } : q)));
    queue.current = queue.current.then(async () => {
      try {
        const r = await api.scanPage(p.photo, p.edges, p.turn);
        const file = pageFile(r.image, p.photo.name);
        answer({ result: { file, url: urlOf(file), corners: r.corners, problems: r.problems } });
      } catch (e) {
        answer({ error: e instanceof Error ? e.message : String(e) });
      }
    });
  };

  /** Photos become pages in the order they were taken, however long each takes to prepare (SC-8.65). */
  const add = (files: File[]) => {
    let retake = retaking.current;
    retaking.current = null;
    adds.current = adds.current.then(async () => {
      setError(null);
      setAdding(true);
      for (const f of files) {
        try {
          const photo = await shrinkPhoto(f);
          const id = retake ?? nextId.current++;
          const page: Page = { id, photo, photoUrl: urlOf(photo), turn: 0 };
          if (retake === null) setPages((ps) => [...ps, page]);
          check(page);
        } catch {
          setError(t("A photo could not be read. Use the camera, JPEG or PNG."));
        }
        retake = null;
      }
      setAdding(false);
    });
  };
  const shoot = (retake: number | null = null) => {
    retaking.current = retake;
    camera.current?.click();
  };
  const move = (i: number, d: -1 | 1) =>
    setPages((p) => {
      const q = [...p];
      [q[i], q[i + d]] = [q[i + d], q[i]];
      return q;
    });

  const save = async () => {
    setSaving(true);
    setError(null);
    try {
      await onSave(
        pages.flatMap((p) => p.result?.file ?? []),
        name.trim() || t("Scan {date}", { date: today() }),
      );
      revoke();
      setPages([]);
      setName("");
      onOpenChange(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  const at = pages.findIndex((p) => p.id === viewing);
  const flagged = pages.filter((p) => p.result?.problems.length).length;
  const ready = pages.length > 0 && pages.every((p) => p.result);

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={at >= 0 ? t("Page {n}", { n: at + 1 }) : t("Scan with camera")}
      description={
        pages.length
          ? undefined
          : t("Take one photo per page. Each page is straightened and checked, then all are saved as one PDF.")
      }
      wide
    >
      <input
        ref={camera}
        type="file"
        accept="image/*"
        capture="environment"
        className="sr-only"
        tabIndex={-1}
        aria-label={t("Take a photo of a page")}
        onChange={(e) => {
          const files = Array.from(e.target.files ?? []);
          e.target.value = "";
          if (files.length) add(files);
        }}
      />
      <input
        ref={gallery}
        type="file"
        accept="image/*"
        multiple
        className="sr-only"
        tabIndex={-1}
        aria-label={t("Add photos from the gallery")}
        onChange={(e) => {
          const files = Array.from(e.target.files ?? []);
          e.target.value = "";
          retaking.current = null;
          if (files.length) add(files);
        }}
      />
      {at >= 0 ? (
        <ScanPage
          key={pages[at].id}
          page={pages[at]}
          busy={adding}
          onCheck={check}
          onRetake={() => shoot(pages[at].id)}
          onRemove={() => {
            setPages((ps) => ps.filter((p) => p.id !== viewing));
            setViewing(null);
          }}
          onBack={() => setViewing(null)}
        />
      ) : (
        <>
          {pages.length > 0 && (
            <ol className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-4" aria-label={t("Scanned pages")}>
              {pages.map((p, i) => (
                <PageTile
                  key={p.id}
                  page={p}
                  n={i + 1}
                  last={i === pages.length - 1}
                  onOpen={() => setViewing(p.id)}
                  onMove={(d) => move(i, d)}
                />
              ))}
            </ol>
          )}
          <div className={cn("flex flex-wrap gap-2", !pages.length && "justify-center py-6")}>
            <Button
              size="lg"
              variant={pages.length ? "outline" : "primary"}
              onClick={() => shoot()}
              loading={adding}
              disabled={saving}
            >
              <Camera className="h-5 w-5" /> {pages.length ? t("Add a page") : t("Take a photo of a page")}
            </Button>
            <Button size="lg" variant="ghost" onClick={() => gallery.current?.click()} disabled={adding || saving}>
              <ImagePlus className="h-5 w-5" /> {t("From gallery")}
            </Button>
          </div>
          {error && (
            <p role="alert" className="mt-3 text-[13px] text-red-700">
              {error}
            </p>
          )}
          {pages.length > 0 && (
            <>
              <label className="mt-4 block text-[13px] text-muted">
                {t("Document name (optional)")}
                <input
                  className={cn(inputCls, "mt-1 w-full")}
                  value={name}
                  maxLength={120}
                  placeholder={t("Scan {date}", { date: today() })}
                  onChange={(e) => setName(e.target.value)}
                />
              </label>
              <DialogActions>
                <span className="self-center text-[13px] text-muted sm:mr-auto" aria-live="polite">
                  {!ready
                    ? t("Checking the pages…")
                    : flagged
                      ? t("Open the marked pages first: retake them, or keep them as they are.")
                      : t("All pages are readable.")}
                </span>
                <Button
                  size="lg"
                  variant={flagged ? "outline" : "primary"}
                  onClick={save}
                  loading={saving}
                  disabled={!ready}
                >
                  {pages.length === 1
                    ? t("Save as one document (1 page)")
                    : t("Save as one document ({n} pages)", { n: pages.length })}
                </Button>
              </DialogActions>
            </>
          )}
        </>
      )}
    </Dialog>
  );
}

function PageTile({
  page,
  n,
  last,
  onOpen,
  onMove,
}: { page: Page; n: number; last: boolean; onOpen: () => void; onMove: (d: -1 | 1) => void }) {
  const problem = page.result?.problems[0];
  return (
    <li
      className={cn(
        "flex flex-col rounded-[var(--radius-control)] border bg-paper p-1.5",
        problem || page.error ? "border-amber-700" : "border-line",
      )}
    >
      <button type="button" onClick={onOpen} className="relative block w-full" aria-label={t("Open page {n}", { n })}>
        <img
          src={page.result?.url ?? page.photoUrl}
          alt={t("Page {n}", { n })}
          className={cn(
            "aspect-[3/4] w-full rounded-[2px] bg-surface object-contain",
            !page.result && !page.error && "opacity-50",
          )}
        />
        {!page.result && !page.error && (
          <Loader2 className="absolute left-1/2 top-1/2 -ml-3 -mt-3 h-6 w-6 animate-spin text-teal-700" />
        )}
      </button>
      {(problem || page.error) && (
        <p className="mt-1 flex gap-1 text-[12px] leading-snug text-amber-700">
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          {problem ? t(PROBLEM[problem]) : t("Not checked. Open the page to try again.")}
        </p>
      )}
      <div className="mt-auto flex items-center justify-between gap-1 pt-1">
        <Button
          size="icon"
          variant="ghost"
          className="h-11 w-11 sm:h-8 sm:w-8"
          disabled={n === 1}
          onClick={() => onMove(-1)}
          aria-label={t("Move page {n} earlier", { n })}
        >
          <ArrowLeft className="h-4 w-4" />
        </Button>
        <span className="num whitespace-nowrap text-[12px] text-muted" aria-label={t("Page {n}", { n })}>
          {n}
        </span>
        <Button
          size="icon"
          variant="ghost"
          className="h-11 w-11 sm:h-8 sm:w-8"
          disabled={last}
          onClick={() => onMove(1)}
          aria-label={t("Move page {n} later", { n })}
        >
          <ArrowRight className="h-4 w-4" />
        </Button>
      </div>
    </li>
  );
}
