import { type Me, allowedRoleList, api, can } from "@/lib/api";
import { t, useLang } from "@/lib/i18n";
import { type Box, type TourStep, placeCard, tourSteps } from "@/lib/tour";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useLocation, useNavigate } from "react-router-dom";
import { LangSwitch } from "./Shell";
import { Button, Dialog, ErrorBox, Spinner } from "./ui";

const PAD = 6; // space between the element and its box
const HEADER = 60; // the sticky phone header

const seenKey = (username: string) => `feelens.tour.${username}`;

// shortcut: "seen" is kept in this browser, so a second device offers the tour once more; store it on the
// account if people ask for that
function wasSeen(username: string): boolean {
  try {
    return localStorage.getItem(seenKey(username)) !== null;
  } catch {
    return true; // storage unavailable: offering it on every page load would be worse than never
  }
}

function markSeen(username: string) {
  try {
    localStorage.setItem(seenKey(username), "seen");
  } catch {
    // nothing to remember
  }
}

/** The guided tour (SC-8.49): offered once at the first sign-in, and again when `start` changes. */
export function Tour({ start }: { start: number }) {
  const me = useQueryClient().getQueryData<Me>(["me"]);
  const username = me?.username ?? "";
  const [welcome, setWelcome] = useState(() => !!username && !wasSeen(username));
  const [steps, setSteps] = useState<TourStep[] | null>(null);
  const qc = useQueryClient();
  const reads = can("data.read");
  const prospects = useQuery({
    queryKey: ["prospects"],
    queryFn: api.prospects,
    enabled: reads && (welcome || !!steps),
  });
  const demos = prospects.data?.filter((p) => p.synthetic && p.summary) ?? [];
  const demo = (demos.find((p) => p.code === "P-1042") ?? demos[0])?.id; // P-1042 is the one that shows a saving
  const seed = useMutation({ mutationFn: api.seed, onSuccess: () => qc.invalidateQueries() });
  useEffect(() => {
    if (start) setWelcome(true);
  }, [start]);

  function leave() {
    markSeen(username);
    setWelcome(false);
    setSteps(null);
  }
  function begin() {
    markSeen(username);
    setWelcome(false);
    const loads = demo === undefined && can("data.write");
    if (loads) seed.mutate();
    setSteps(tourSteps({ can, admin: allowedRoleList().includes("admin"), demo: loads || demo !== undefined }));
  }

  if (steps) return <Steps steps={steps} demo={seed.isPending ? undefined : demo} error={seed.error} onEnd={leave} />;
  return (
    <Dialog
      open={welcome}
      onOpenChange={(o) => !o && leave()}
      title={t("Welcome to FeeLens")}
      description={t("See in two minutes how a client's bank documents become a full cost review.")}
    >
      {can("data.write") && (
        <p className="text-[13.5px] text-muted">
          {t("The tour uses a demo client with invented data, marked SYNTHETIC. You can keep trying things on it.")}
        </p>
      )}
      <div className="mt-4 max-w-[220px]">
        <LangSwitch />
      </div>
      <div className="mt-5 flex flex-wrap justify-end gap-2">
        <Button variant="outline" className="max-sm:h-11" onClick={leave}>
          {t("Not now")}
        </Button>
        <Button className="max-sm:h-11" onClick={begin} disabled={reads && prospects.isLoading}>
          {t("Start the tour")}
        </Button>
      </div>
    </Dialog>
  );
}

/** The first target on the screen; a closed drawer and hidden menus do not count. */
function find(target: string[]): HTMLElement | null {
  for (const name of target)
    for (const el of document.querySelectorAll<HTMLElement>(`[data-tour="${name}"]`)) {
      const r = el.getBoundingClientRect();
      if (r.width && r.right > 0 && r.left < window.innerWidth) return el;
    }
  return null;
}

function Steps({
  steps,
  demo,
  error,
  onEnd,
}: { steps: TourStep[]; demo: number | undefined; error: unknown; onEnd: () => void }) {
  useLang();
  const nav = useNavigate();
  const here = useLocation().pathname;
  const [i, setI] = useState(0);
  const step = steps[i];
  const waiting = step.path.includes(":demo") && demo === undefined;
  const path = waiting ? null : step.path.replace(":demo", String(demo));
  const shade = useRef<HTMLDivElement>(null);
  const ring = useRef<HTMLDivElement>(null);
  const card = useRef<HTMLDialogElement>(null);
  const end = useRef(onEnd);
  end.current = onEnd;

  // biome-ignore lint/correctness/useExhaustiveDependencies: open the step's screen once, not on every navigation
  useEffect(() => {
    if (path && path !== here) nav(path);
  }, [i, path]);

  // The page behind stays visible but out of reach, except where the step says "try it".
  useEffect(() => {
    const root = document.getElementById("root");
    if (!root) return;
    root.inert = !step.tryIt;
    return () => {
      root.inert = false;
    };
  }, [step]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: every step moves the focus to its text
  useEffect(() => card.current?.focus({ preventScroll: true }), [i]);

  useEffect(() => {
    const key = (e: KeyboardEvent) => e.key === "Escape" && !e.defaultPrevented && end.current();
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, []);

  // Follow the element every frame: it moves while the page loads, scrolls or turns.
  useEffect(() => {
    let frame = 0;
    let found = 0;
    const follow = () => {
      frame = requestAnimationFrame(follow);
      if (!shade.current || !ring.current || !card.current) return;
      const view = { width: window.innerWidth, height: window.innerHeight };
      const size = { width: card.current.offsetWidth, height: card.current.offsetHeight };
      const el = window.location.pathname === path ? find(step.target) : null;
      let box: Box | null = null;
      if (el) {
        found ||= performance.now();
        const r = el.getBoundingClientRect();
        const fits = r.top >= HEADER && r.bottom + size.height + 40 <= view.height;
        // bring it into view while the page settles, then leave the scroll position to the person
        if (!fits && !el.closest("#app-nav") && performance.now() - found < 1500) el.scrollIntoView({ block: "start" });
        const top = Math.max(2, r.top - PAD);
        const left = Math.max(2, r.left - PAD);
        box = {
          top,
          left,
          width: Math.min(view.width - 2, r.right + PAD) - left,
          height: Math.max(0, Math.min(view.height - 2, r.bottom + PAD) - top),
        };
      }
      const hole = box ? `M${box.left} ${box.top}h${box.width}v${box.height}h${-box.width}Z` : "";
      shade.current.style.clipPath = `path(evenodd, "M0 0H${view.width}V${view.height}H0Z${hole}")`;
      ring.current.style.display = box ? "block" : "none";
      for (const k of ["top", "left", "width", "height"] as const) ring.current.style[k] = `${box?.[k] ?? 0}px`;
      const at = placeCard(box, size, view);
      card.current.style.top = `${at.top}px`;
      card.current.style.left = `${at.left}px`;
    };
    follow();
    return () => cancelAnimationFrame(frame);
  }, [step, path]);

  const last = i === steps.length - 1;
  // under the side panel and dialogs (z-40 and up), so a panel opened from a "try it" step covers the tour
  return createPortal(
    <div className="no-print">
      <div ref={shade} className="fixed inset-0 z-[39] bg-navy-950/50" />
      <div
        ref={ring}
        data-testid="tour-box"
        className="pointer-events-none fixed z-[39] rounded-[var(--radius-card)] border-2 border-teal-600 shadow-[0_0_0_3px_rgb(255_255_255/0.85)]"
      />
      <dialog
        ref={card}
        open
        aria-labelledby="tour-title"
        aria-describedby="tour-text"
        tabIndex={-1}
        className="fixed z-[39] m-0 w-[calc(100vw-24px)] max-w-[360px] rounded-[var(--radius-card)] border border-line bg-surface p-4 text-ink shadow-2xl focus:outline-none"
      >
        <div className="flex items-center justify-between gap-3">
          <span className="num text-[12.5px] text-muted">{t("Step {i} of {n}", { i: i + 1, n: steps.length })}</span>
          <button
            type="button"
            aria-label={t("End the tour")}
            onClick={onEnd}
            className="-mr-2 -mt-2 flex h-9 w-9 items-center justify-center rounded-[var(--radius-control)] text-muted hover:bg-paper max-sm:h-11 max-sm:w-11"
          >
            <X className="h-4 w-4" aria-hidden />
          </button>
        </div>
        <h2 id="tour-title" className="text-[16px] font-semibold text-navy-900">
          {t(step.title)}
        </h2>
        <p id="tour-text" className="mt-1 text-[13.5px] leading-relaxed text-ink">
          {t(step.text)}
        </p>
        {waiting && (error ? <ErrorBox error={error} /> : <Spinner label={t("Preparing the demo client")} />)}
        <div className="mt-4 flex justify-end gap-2">
          {i > 0 && (
            <Button variant="outline" className="max-sm:h-11" onClick={() => setI(i - 1)}>
              {t("Back")}
            </Button>
          )}
          <Button className="max-sm:h-11" disabled={waiting} onClick={() => (last ? onEnd() : setI(i + 1))}>
            {t(last ? "Finish the tour" : "Next")}
          </Button>
        </div>
      </dialog>
    </div>,
    document.body,
  );
}
