import type { ColumnRole, DocumentRow } from "./types";

/** Pages whose holdings table was not read and whose columns nobody named yet. */
export const unreadPages = (d: DocumentRow): number[] =>
  (d.profile.unread_tables ?? []).filter((n) => !d.profile.named_tables?.includes(n));

/** Give column `i` a role; a role belongs to one column, so the one that had it is no longer needed. */
export const giveRole = (roles: ColumnRole[], i: number, role: ColumnRole): ColumnRole[] =>
  roles.map((r, j) => (j === i ? role : r === role ? "ignore" : r));

/** True until one role of each needed group is chosen. */
export const missingRoles = (roles: ColumnRole[], needed: ColumnRole[][]): boolean =>
  !needed.every((group) => group.some((r) => roles.includes(r)));
