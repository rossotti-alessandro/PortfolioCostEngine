import type { FirmSettings } from "@/lib/types";
import { describe, expect, it } from "vitest";
import { changes, restore, same } from "./changes";

const now = {
  review_policy: "balanced",
  review_above_chf: null,
  possible_costs: true,
  client_access: "firm",
  four_eyes: true,
} as FirmSettings;

describe("settings versions", () => {
  it("lists only the values that differ, also inside a group", () => {
    expect(changes({ a: 1, g: { x: 1, y: 2 } }, { a: 1, g: { x: 1, y: 3 } })).toEqual([
      { key: "g.y", before: 2, after: 3 },
    ]);
    expect(changes(now, { ...now })).toEqual([]);
  });
  it("lists every value of a group entered for the first time", () => {
    expect(changes({ tariff: null }, { tariff: { fx_bps: "20" } })).toEqual([
      { key: "tariff.fx_bps", before: undefined, after: "20" },
    ]);
    expect(restore({ tariff: { fx_bps: "20" } }, { tariff: null })).toEqual({ tariff: null });
  });
  it("brings an earlier version back and keeps what that version did not know", () => {
    const today = { ...now, group: { kept: "today", old: "today" } };
    const back = restore(today, { review_policy: "strict", removed_field: 1, group: { old: "before" } });
    expect(back).toEqual({ ...now, review_policy: "strict", group: { kept: "today", old: "before" } });
    expect(same(back, today)).toBe(false);
  });
  it("restores an empty amount as empty, not as today's amount", () => {
    expect(restore({ ...now, review_above_chf: "5000" }, now).review_above_chf).toBeNull();
  });
});
