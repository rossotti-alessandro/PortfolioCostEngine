/** The optional sections of the client PDF, as a list to tick: on the Report page and in Settings (SC-8.45). */
import { t } from "@/lib/i18n";
import type { ReportSections } from "@/lib/types";

export const SECTIONS: { key: keyof ReportSections; label: string; help?: string }[] = [
  { key: "comparison", label: "Comparison with your proposal" },
  { key: "chart", label: "Chart of the costs" },
  { key: "banks", label: "Cost at each bank", help: "Printed when the client has more than one bank." },
  { key: "products", label: "Cost of each fund and product" },
  { key: "hidden_costs", label: "Hidden costs, item by item" },
  {
    key: "other_funds",
    label: "Saving with other funds",
    help: "Needs the comparison. Printed apart from the like-for-like saving.",
  },
  { key: "documents_needed", label: "Documents to ask for" },
  { key: "glossary", label: "Words explained" },
  { key: "sources", label: "Source of every figure" },
];

export function SectionChecks({
  value,
  onChange,
  disabled,
}: { value: ReportSections; onChange: (v: ReportSections) => void; disabled?: boolean }) {
  return (
    <fieldset disabled={disabled}>
      <legend className="sr-only">{t("Sections in the PDF")}</legend>
      {SECTIONS.map((s) => {
        const off = s.key === "other_funds" && !value.comparison;
        return (
          <label key={s.key} className="flex min-h-11 cursor-pointer items-start gap-2.5 py-1.5 sm:min-h-8">
            <input
              type="checkbox"
              className="mt-0.5 h-4 w-4 shrink-0 accent-teal-600"
              checked={value[s.key] && !off}
              disabled={off}
              onChange={(e) => onChange({ ...value, [s.key]: e.target.checked })}
            />
            <span>
              <span className="block text-[13px] text-ink">{t(s.label)}</span>
              {s.help && <span className="block text-[12px] text-subtle">{t(s.help)}</span>}
            </span>
          </label>
        );
      })}
    </fieldset>
  );
}
