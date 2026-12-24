/** Search, status filter and sort of the cost review list, on rows the API already returned (SC-8.46). */
import type { ProspectRow } from "@/lib/types";

export const STATUSES = ["check", "incomplete", "ready", "waiting", "approved"] as const;
export type Status = (typeof STATUSES)[number];
export const SORTS = ["name", "assets", "cost", "saving"] as const;
export type Sort = (typeof SORTS)[number];

/** One status per review, so the counts add up to the total. */
export function statusOf(p: ProspectRow): Status {
  if (!p.summary) return "waiting";
  return p.summary.approved ? "approved" : p.summary.verdict;
}

/** The known cost as a number, or null when nothing is determined yet: missing is never zero. */
export function knownCost(p: ProspectRow): number | null {
  const s = p.summary;
  return !s || (Number(s.current_known) === 0 && !s.complete) ? null : Number(s.current_known);
}

const number = (v: string | null | undefined) => (v == null ? null : Number(v));
const VALUE: Record<Exclude<Sort, "name">, (p: ProspectRow) => number | null> = {
  assets: (p) => number(p.summary?.aum),
  cost: knownCost,
  saving: (p) => number(p.summary?.saving),
};

/** Rows that match, sorted. Without a sort the API's order (newest first) stays; an absent figure is always last. */
export function shownReviews(rows: ProspectRow[], q: string, status: string, sort: string): ProspectRow[] {
  const needle = q.trim().toLowerCase();
  const found = rows.filter(
    (p) => (!status || statusOf(p) === status) && `${p.code} ${p.label}`.toLowerCase().includes(needle),
  );
  const down = sort.startsWith("-");
  const key = sort.replace("-", "") as Sort;
  if (!SORTS.includes(key)) return found;
  if (key === "name")
    return found.sort((a, b) => (down ? -1 : 1) * a.label.localeCompare(b.label, undefined, { numeric: true }));
  return found.sort((a, b) => {
    const [x, y] = [VALUE[key](a), VALUE[key](b)];
    if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1;
    return down ? y - x : x - y;
  });
}
