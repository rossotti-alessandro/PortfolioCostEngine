/** Search, status filter and sort of the cost review list, on rows the API already returned (SC-8.46). */
import { knownCost } from "@/lib/format";
import type { ProspectRow } from "@/lib/types";

export const STATUSES = ["check", "incomplete", "ready", "waiting", "returned", "approved"] as const;
export type Status = (typeof STATUSES)[number];
export const SORTS = ["name", "assets", "cost", "saving"] as const;
export type Sort = (typeof SORTS)[number];

/** The one status that decides what to do next. */
export function statusOf(p: ProspectRow): Status {
  if (!p.summary) return "waiting";
  if (p.summary.returned) return "returned";
  return p.summary.approved ? "approved" : p.summary.verdict;
}

/** The filter: a review sent back also keeps the state its own tag shows. */
export const hasStatus = (p: ProspectRow, s: string) =>
  statusOf(p) === s || (!!p.summary?.returned && p.summary.verdict === s);

const number = (v: string | null | undefined) => (v == null ? null : Number(v));
const VALUE: Record<Exclude<Sort, "name">, (p: ProspectRow) => number | null> = {
  assets: (p) => number(p.summary?.aum),
  cost: (p) => number(p.summary && knownCost(p.summary.current_known, p.summary.complete)),
  saving: (p) => number(p.summary?.saving),
};

/** Rows that match, sorted. Without a sort the API's order (newest first) stays; an absent figure is always last. */
export function shownReviews(rows: ProspectRow[], q: string, status: string, sort: string): ProspectRow[] {
  const needle = q.trim().toLowerCase();
  const found = rows.filter(
    (p) => (!status || hasStatus(p, status)) && `${p.code} ${p.label}`.toLowerCase().includes(needle),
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
