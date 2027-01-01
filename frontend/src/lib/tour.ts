/** Steps of the guided tour (SC-8.49). Each points at the element that carries `data-tour="<target>"`. */
import type { Permission } from "./api";

export interface TourStep {
  /** First visible one wins (an empty client list has no "today"; the phone hides the account menu behind Menu). */
  target: string[];
  /** Screen to open. ":demo" is the synthetic demo review. */
  path: string;
  title: string;
  text: string;
  /** Leaves the boxed element usable, so the person can try it. */
  tryIt?: boolean;
  needs?: Permission;
  /** Shown to anyone who holds the admin role, whatever role they act in. */
  admin?: boolean;
}

export const STEPS: TourStep[] = [
  {
    target: ["today", "clients"],
    path: "/crm",
    title: "Your clients",
    text: "Follow every relationship from first contact to signed mandate. Once you have clients, this page starts with what is due today.",
    needs: "data.read",
  },
  {
    target: ["new-review"],
    path: "/prospects",
    title: "Add a client",
    text: "A name or a code and the tax domicile are enough. You go straight to the documents.",
    needs: "data.write",
  },
  {
    target: ["upload"],
    path: "/p/:demo/documents",
    title: "Add the documents",
    text: "Choose bank statements, cost reports and fund documents, or scan paper with the phone camera. FeeLens reads the holdings and the fees.",
    needs: "data.write",
  },
  {
    target: ["checks"],
    path: "/p/:demo/review",
    title: "Check only what needs you",
    text: "Figures that passed the automatic checks are done. The others wait here, each next to its page.",
    needs: "data.read",
  },
  {
    target: ["total"],
    path: "/p/:demo/costs",
    title: "See the known annual cost",
    text: "Try it: press the amount to see how it is calculated and the page it comes from. A missing cost is listed as not determined, never as zero.",
    tryIt: true,
    needs: "data.read",
  },
  {
    target: ["score"],
    path: "/p/:demo/costs",
    title: "Know how far to trust it",
    text: "One line says whether the result is ready to use and what is still missing.",
    needs: "data.read",
  },
  {
    target: ["comparison"],
    path: "/p/:demo/compare",
    title: "Compare with your proposal",
    text: "Same assets, today's cost next to yours, with the switching cost and the payback time.",
    needs: "data.read",
  },
  {
    target: ["ready"],
    path: "/p/:demo/report",
    title: "Send the client report",
    text: "This list says what to finish before the report goes out. Then download the PDF in English or Italian.",
    needs: "data.read",
  },
  {
    target: ["people"],
    path: "/admin",
    title: "Add your colleagues",
    text: "Give each person their own account and role. They get a one-time password and choose their own at the first sign-in.",
    admin: true,
  },
];

const LAST: Omit<TourStep, "path"> = {
  target: ["account", "menu"],
  title: "You are ready",
  text: "Open this menu to change the language or take the tour again.",
};

/** The steps this person can use. Without a demo review (a read-only person may not load it) its steps are left out. */
export function tourSteps(o: { can: (p: Permission) => boolean; admin: boolean; demo: boolean }): TourStep[] {
  const steps = STEPS.filter(
    (s) => (s.admin ? o.admin : !s.needs || o.can(s.needs)) && (o.demo || !s.path.includes(":demo")),
  );
  const end = steps.some((s) => s.path.includes(":demo")) ? "/p/:demo/costs" : (steps.at(-1)?.path ?? "/");
  return [...steps, { ...LAST, path: end }];
}

export interface Box {
  top: number;
  left: number;
  width: number;
  height: number;
}

const GAP = 14;
const EDGE = 12;

/** Where the card goes: under the box, else above it, else at the bottom edge; centred when there is no box. */
export function placeCard(
  box: Box | null,
  card: { width: number; height: number },
  view: { width: number; height: number },
): { top: number; left: number } {
  if (!box) return { top: (view.height - card.height) / 2, left: (view.width - card.width) / 2 };
  const below = box.top + box.height + GAP;
  const above = box.top - GAP - card.height;
  const lowest = view.height - EDGE - card.height;
  return {
    top: below <= lowest ? below : above >= EDGE ? above : lowest,
    left: Math.max(EDGE, Math.min(box.left, view.width - EDGE - card.width)),
  };
}
