import { Button, Field, inputCls } from "@/components/ui";
import { cn } from "@/lib/format";
import { t } from "@/lib/i18n";
import type { Tariff } from "@/lib/types";
import { Plus, Trash2 } from "lucide-react";

interface Props {
  value: Tariff;
  onChange: (patch: Partial<Tariff>) => void;
}

const RATE = /^\d+(\.\d{1,4})?$/;
const AMOUNT = /^\d+(\.\d{1,2})?$/;

export const EMPTY_TARIFF: Tariff = {
  custodian: "",
  eam_tiers: [[null, ""]],
  eam_tier_method: "marginal",
  vat_pct: "",
  custody_bps: "",
  custody_min: "",
  brokerage_bps: "",
  fx_bps: "",
};

/** Complete and in order, as pce.settings.Tariff checks it. An empty price is not a price of zero. */
export function tariffOk(v: Tariff): boolean {
  const limits = v.eam_tiers.slice(0, -1).map(([up]) => up ?? "");
  return (
    v.custodian.trim() !== "" &&
    v.eam_tiers.at(-1)?.[0] === null &&
    limits.every((l, i) => AMOUNT.test(l) && Number(l) > Number(limits[i - 1] ?? 0)) &&
    v.eam_tiers.every(([, rate]) => RATE.test(rate)) &&
    [v.custody_bps, v.brokerage_bps, v.fx_bps].every((x) => RATE.test(x)) &&
    AMOUNT.test(v.custody_min) &&
    AMOUNT.test(v.vat_pct)
  );
}

const RATES: {
  k: "custody_bps" | "custody_min" | "brokerage_bps" | "fx_bps" | "vat_pct";
  label: string;
  hint?: string;
}[] = [
  { k: "custody_bps", label: "Custody fee (bps p.a.)", hint: "Partner custodian, on securities" },
  { k: "custody_min", label: "Custody minimum (CHF p.a.)" },
  { k: "brokerage_bps", label: "Brokerage (bps of turnover)" },
  { k: "fx_bps", label: "FX margin (bps of FX volume)" },
  { k: "vat_pct", label: "VAT (%)", hint: "Applied only when the client is domiciled in CH" },
];

/** Custody, trading and VAT rates. Shared by the firm's prices and one review's proposal (SC-11.28). */
export function RateFields({ value, onChange }: Props) {
  return (
    <>
      {RATES.map((f) => (
        <Field key={f.k} label={t(f.label)} hint={f.hint && t(f.hint)}>
          <input
            className={inputCls}
            inputMode="decimal"
            value={value[f.k]}
            onChange={(e) => onChange({ [f.k]: e.target.value.trim() })}
          />
        </Field>
      ))}
    </>
  );
}

/** Partner custodian and the management fee bands. The last band never has an upper limit. */
export function BandFields({ value, onChange }: Props) {
  const tiers = value.eam_tiers;
  const setTier = (i: number, tier: Tariff["eam_tiers"][number]) =>
    onChange({ eam_tiers: tiers.map((x, j) => (j === i ? tier : x)) });
  return (
    <>
      <Field label={t("Custodian")}>
        <input className={inputCls} value={value.custodian} onChange={(e) => onChange({ custodian: e.target.value })} />
      </Field>
      <div>
        <div className="flex flex-wrap items-center justify-between gap-1">
          <span className="text-[12.5px] font-medium">{t("Management fee tiers")}</span>
          <select
            className="h-8 rounded border border-line-strong bg-surface px-1.5 text-[12px]"
            value={value.eam_tier_method}
            onChange={(e) => onChange({ eam_tier_method: e.target.value as Tariff["eam_tier_method"] })}
            aria-label={t("Tier method")}
          >
            <option value="marginal">{t("Marginal (each band at its rate)")}</option>
            <option value="whole_base">{t("Whole base (one rate for all)")}</option>
          </select>
        </div>
        <div className="mt-1.5 space-y-1.5">
          {tiers.map(([up, rate], i) => {
            const last = i === tiers.length - 1;
            return (
              // keyed by position: keyed by value, the field lost focus on each keystroke
              <div key={i} className="flex items-center gap-2 text-[12.5px]">
                <span className="w-12 shrink-0 text-muted">{t(last ? "Above" : "Up to")}</span>
                {last ? (
                  <span className="num min-w-0 flex-1 px-3 text-muted">
                    {i ? tiers[i - 1][0] || "–" : t("all assets")}
                  </span>
                ) : (
                  <input
                    className={cn(inputCls, "min-w-0 flex-1")}
                    inputMode="decimal"
                    value={up ?? ""}
                    aria-label={t("Band upper limit CHF")}
                    onChange={(e) => setTier(i, [e.target.value.trim(), rate])}
                  />
                )}
                <input
                  className={cn(inputCls, "w-20 shrink-0")}
                  inputMode="decimal"
                  value={rate}
                  aria-label={t("Rate bps")}
                  onChange={(e) => setTier(i, [up, e.target.value.trim()])}
                />
                <span className="shrink-0 text-muted">bps</span>
                <button
                  type="button"
                  aria-label={t("Remove band")}
                  className={cn(
                    "flex h-8 w-8 shrink-0 items-center justify-center text-subtle hover:text-red-700",
                    last && "invisible",
                  )}
                  onClick={() => onChange({ eam_tiers: tiers.filter((_, j) => j !== i) })}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            );
          })}
          <Button
            variant="ghost"
            size="sm"
            onClick={() => onChange({ eam_tiers: [...tiers.slice(0, -1), ["", ""], tiers[tiers.length - 1]] })}
          >
            <Plus className="h-3.5 w-3.5" /> {t("Add band")}
          </Button>
        </div>
      </div>
    </>
  );
}
