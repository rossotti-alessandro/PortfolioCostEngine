import type { FirmSettings } from "@/lib/types";

export interface Change {
  /** Dotted path, for example "review_policy" or "report.language". */
  key: string;
  before: unknown;
  after: unknown;
}

type Obj = Record<string, unknown>;
const isObj = (v: unknown): v is Obj => typeof v === "object" && v !== null && !Array.isArray(v);

/** What differs between two versions, one entry per single value. A group that was not there counts as empty. */
export function changes(before: unknown, after: unknown, path = ""): Change[] {
  if (isObj(before) && after == null) return changes(before, {}, path);
  if (isObj(after) && before == null) return changes({}, after, path);
  if (isObj(before) && isObj(after))
    return [...new Set([...Object.keys(before), ...Object.keys(after)])].flatMap((k) =>
      changes(before[k], after[k], path ? `${path}.${k}` : k),
    );
  return JSON.stringify(before) === JSON.stringify(after) ? [] : [{ key: path, before, after }];
}

/** Today's settings with the values of an earlier version. A field that version did not know, or that no
 *  longer exists, stays as it is today. */
export function restore<T>(current: T, earlier: unknown): T {
  if (!isObj(current) || !isObj(earlier)) return (earlier === undefined ? current : earlier) as T;
  return Object.fromEntries(
    Object.entries(current).map(([k, v]) => [k, k in earlier ? restore(v, earlier[k]) : v]),
  ) as T;
}

export const same = (a: FirmSettings, b: FirmSettings) => changes(a, b).length === 0;
