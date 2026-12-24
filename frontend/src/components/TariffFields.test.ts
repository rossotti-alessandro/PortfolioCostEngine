import type { Tariff } from "@/lib/types";
import { describe, expect, it } from "vitest";
import { EMPTY_TARIFF, tariffOk } from "./TariffFields";

const ok: Tariff = {
  custodian: "SYNTHETIC Custodian",
  eam_tiers: [
    ["1000000", "90"],
    [null, "45.5"],
  ],
  eam_tier_method: "marginal",
  vat_pct: "8.1",
  custody_bps: "12",
  custody_min: "0",
  brokerage_bps: "15",
  fx_bps: "20",
};

describe("tariffOk", () => {
  it("accepts complete prices, also a price typed as zero", () => expect(tariffOk(ok)).toBe(true));
  it("refuses an empty price: missing is not zero", () => {
    expect(tariffOk(EMPTY_TARIFF)).toBe(false);
    expect(tariffOk({ ...ok, fx_bps: "" })).toBe(false);
  });
  it("refuses bands out of order or without an open last band", () => {
    const tiers = (x: Tariff["eam_tiers"]) => tariffOk({ ...ok, eam_tiers: x });
    expect(
      tiers([
        ["2000000", "9"],
        ["1000000", "8"],
        [null, "7"],
      ]),
    ).toBe(false);
    expect(
      tiers([
        ["", "9"],
        [null, "7"],
      ]),
    ).toBe(false);
    expect(tiers([["1000000", "9"]])).toBe(false);
  });
});
