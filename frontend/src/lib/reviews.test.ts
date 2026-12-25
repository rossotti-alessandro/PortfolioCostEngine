import type { ProspectRow } from "@/lib/types";
import { expect, test } from "vitest";
import { shownReviews, statusOf } from "./reviews";

const row = (code: string, summary: Partial<NonNullable<ProspectRow["summary"]>> | null) =>
  ({
    code,
    label: `Client ${code}`,
    summary: summary && { aum: "100", current_known: "10", complete: true, verdict: "check", saving: null, ...summary },
  }) as ProspectRow;

const rows = [
  row("P-2", { current_known: "0", complete: false, verdict: "incomplete" }),
  row("P-10", { current_known: "30", saving: "5" }),
  row("P-1", null),
  row("P-3", { current_known: "0", approved: true }),
];
const codes = (q = "", status = "", sort = "") => shownReviews(rows, q, status, sort).map((p) => p.code);

test("every review has one status", () => {
  expect(rows.map(statusOf)).toEqual(["incomplete", "check", "waiting", "approved"]);
  expect(statusOf(row("P-4", { returned: true, verdict: "ready" }))).toBe("returned");
});

test("search and status work together, unknown sort keeps the order", () => {
  expect(codes("p-1")).toEqual(["P-10", "P-1"]);
  expect(codes("P-1", "waiting")).toEqual(["P-1"]);
  expect(codes("", "", "nonsense")).toEqual(["P-2", "P-10", "P-1", "P-3"]);
});

test("a cost that is not determined is last both ways, a real zero is not", () => {
  expect(codes("", "", "cost")).toEqual(["P-3", "P-10", "P-2", "P-1"]);
  expect(codes("", "", "-cost")).toEqual(["P-10", "P-3", "P-2", "P-1"]);
  expect(codes("", "", "name")).toEqual(["P-1", "P-2", "P-3", "P-10"]);
});
