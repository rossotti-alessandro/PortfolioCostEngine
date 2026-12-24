import { describe, expect, it } from "vitest";
import type { Permission } from "./api";
import { IT } from "./it";
import { STEPS, placeCard, tourSteps } from "./tour";

const role = (...p: Permission[]) => ({ can: (x: Permission) => p.includes(x) });
const targets = (o: Parameters<typeof tourSteps>[0]) => tourSteps(o).map((s) => s.target[0]);

describe("tourSteps", () => {
  it("shows an analyst the whole flow, without the team page", () => {
    const all = targets({ ...role("data.read", "data.write"), admin: false, demo: true });
    expect(all[0]).toBe("clients");
    expect(all).toContain("ready");
    expect(all).not.toContain("people");
    expect(all.at(-1)).toBe("account");
  });

  it("never sends a read-only person to an upload, or to a demo that is not there", () => {
    expect(targets({ ...role("data.read"), admin: false, demo: true })).not.toContain("upload");
    expect(targets({ ...role("data.read"), admin: false, demo: false })).toEqual(["clients", "account"]);
  });

  it("shows an admin without client data only the team page", () => {
    const s = tourSteps({ ...role("users.manage"), admin: true, demo: false });
    expect(s.map((x) => x.path)).toEqual(["/admin", "/admin"]);
  });

  it("has every sentence in Italian", () => {
    const all = [...STEPS, ...tourSteps({ can: () => true, admin: true, demo: true })];
    expect(all.flatMap((s) => [s.title, s.text]).filter((x) => !IT[x])).toEqual([]);
  });
});

describe("placeCard", () => {
  const card = { width: 340, height: 200 };
  const phone = { width: 390, height: 844 };

  it("goes under the box, above it near the bottom, and stays on the screen", () => {
    expect(placeCard({ top: 80, left: 200, width: 180, height: 40 }, card, phone)).toEqual({ top: 134, left: 38 });
    expect(placeCard({ top: 790, left: 310, width: 78, height: 52 }, card, phone).top).toBe(576);
    expect(placeCard({ top: 60, left: 12, width: 366, height: 760 }, card, phone).top).toBe(632);
    expect(placeCard(null, card, phone)).toEqual({ top: 322, left: 25 });
  });
});
