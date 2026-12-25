import { Card, Field, inputCls } from "@/components/ui";
import { cn } from "@/lib/format";
import { t } from "@/lib/i18n";
import type { FirmSettings } from "@/lib/types";

const POLICIES: { key: FirmSettings["review_policy"]; label: string; help: string }[] = [
  {
    key: "strict",
    label: "Strict",
    help: "A person confirms every figure in the cost before the result is ready. Recommended for the pilot.",
  },
  {
    key: "balanced",
    label: "Balanced",
    help: "Ready once every important point is cleared: flagged readings, large unchecked figures, unusual rates and fees found but not used.",
  },
  {
    key: "light",
    label: "Light",
    help: "Ready once the most serious points are cleared: uncertain readings and failed checks.",
  },
];

/** An amount in CHF as the server accepts it, or empty for "off". */
export const amountOk = (v: string | null) => !v || /^\d+(\.\d{1,2})?$/.test(v);

/** How strict FeeLens is before a result counts as ready (SC-11.17). */
export default function RulesSection({
  value,
  onChange,
  disabled,
}: { value: FirmSettings; onChange: (v: FirmSettings) => void; disabled: boolean }) {
  const limitOk = amountOk(value.review_above_chf);
  return (
    <>
      <Card className="px-5 py-4">
        <fieldset disabled={disabled}>
          <legend className="text-[14px] font-semibold text-navy-900">{t("Review policy")}</legend>
          <p className="mt-0.5 text-[13px] text-muted">
            {t("Which open points keep a result from being ready. Nothing is ever counted as zero.")}
          </p>
          <div className="mt-3 space-y-2">
            {POLICIES.map((p) => (
              <label
                key={p.key}
                className={cn(
                  "flex cursor-pointer gap-3 rounded-[var(--radius-control)] border px-3 py-2.5",
                  value.review_policy === p.key ? "border-teal-600 bg-teal-50" : "border-line",
                )}
              >
                <input
                  type="radio"
                  name="policy"
                  className="mt-1 accent-teal-600"
                  checked={value.review_policy === p.key}
                  onChange={() => onChange({ ...value, review_policy: p.key })}
                />
                <span>
                  <span className="block text-[13.5px] font-medium text-navy-900">{t(p.label)}</span>
                  <span className="block text-[12.5px] text-muted">{t(p.help)}</span>
                </span>
              </label>
            ))}
          </div>
        </fieldset>
      </Card>
      <Card className="space-y-4 px-5 py-4">
        <fieldset disabled={disabled} className="max-w-xs">
          <Field
            label={t("A person confirms every figure above (CHF)")}
            hint={limitOk ? t("Leave empty to switch off.") : t("Enter an amount like 5000 or 5000.50.")}
          >
            <input
              className={cn(inputCls, !limitOk && "border-red-700")}
              inputMode="decimal"
              value={value.review_above_chf ?? ""}
              placeholder={t("off")}
              onChange={(e) => onChange({ ...value, review_above_chf: e.target.value.trim() || null })}
            />
          </Field>
        </fieldset>
        <fieldset disabled={disabled}>
          <label className="flex cursor-pointer items-start gap-3">
            <input
              type="checkbox"
              className="mt-1 accent-teal-600"
              checked={value.possible_costs}
              onChange={(e) => onChange({ ...value, possible_costs: e.target.checked })}
            />
            <span>
              <span className="block text-[13.5px] font-medium text-navy-900">{t("Show possible further fees")}</span>
              <span className="block text-[12.5px] text-muted">
                {t(
                  "Fees read with high confidence but not yet checked appear as a range beside the total, never in it.",
                )}
              </span>
            </span>
          </label>
        </fieldset>
        <fieldset disabled={disabled}>
          <label className="flex cursor-pointer items-start gap-3">
            <input
              type="checkbox"
              className="mt-1 accent-teal-600"
              checked={value.client_access === "assigned"}
              onChange={(e) => onChange({ ...value, client_access: e.target.checked ? "assigned" : "firm" })}
            />
            <span>
              <span className="block text-[13.5px] font-medium text-navy-900">{t("Assigned clients only")}</span>
              <span className="block text-[12.5px] text-muted">
                {t(
                  "Analysts and relationship managers open only the clients assigned to them. A senior reviewer assigns people on the client's Documents page.",
                )}
              </span>
            </span>
          </label>
        </fieldset>
        <fieldset disabled={disabled}>
          <label className="flex cursor-pointer items-start gap-3">
            <input
              type="checkbox"
              className="mt-1 accent-teal-600"
              checked={value.four_eyes}
              onChange={(e) => onChange({ ...value, four_eyes: e.target.checked })}
            />
            <span>
              <span className="block text-[13.5px] font-medium text-navy-900">{t("Four-eyes approval")}</span>
              <span className="block text-[12.5px] text-muted">
                {t("Whoever uploaded documents or corrected values cannot approve that client report.")}
              </span>
            </span>
          </label>
        </fieldset>
      </Card>
    </>
  );
}
