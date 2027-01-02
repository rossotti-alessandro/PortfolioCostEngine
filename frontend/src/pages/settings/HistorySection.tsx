import { SECTIONS } from "@/components/ReportSections";
import { Button, Card, ErrorBox, Spinner } from "@/components/ui";
import { activity } from "@/lib/api";
import { chf, dateTime } from "@/lib/format";
import { t } from "@/lib/i18n";
import type { FirmSettings, Tariff } from "@/lib/types";
import { useQuery } from "@tanstack/react-query";
import { changes, restore, same } from "./changes";

const LABEL: Record<string, string> = {
  review_policy: "Review policy",
  review_above_chf: "A person confirms every figure above (CHF)",
  possible_costs: "Show possible further fees",
  client_access: "Assigned clients only",
  four_eyes: "Four-eyes approval",
  "report.firm_name": "Firm name on the report",
  "report.contact": "Contact",
  "report.legal_note": "Your legal notice",
  "report.color": "Heading colour",
  ...Object.fromEntries(SECTIONS.map((s) => [`report.sections.${s.key}`, s.label])),
  "tariff.custodian": "Custodian",
  "tariff.eam_tiers": "Management fee bands",
  "tariff.eam_tier_method": "Band method",
  "tariff.vat_pct": "VAT (%)",
  "tariff.custody_bps": "Custody fee (bps p.a.)",
  "tariff.custody_min": "Custody minimum (CHF p.a.)",
  "tariff.brokerage_bps": "Brokerage (bps of turnover)",
  "tariff.fx_bps": "FX margin (bps of FX volume)",
};
const VALUE: Record<string, string> = {
  strict: "Strict",
  balanced: "Balanced",
  light: "Light",
  marginal: "Marginal (each band at its rate)",
  whole_base: "Whole base (one rate for all)",
};

function text(key: string, v: unknown): string {
  if (v === true) return t("On");
  if (v === false || (v === null && key === "review_above_chf")) return t("Off");
  if (v === null || v === undefined || v === "") return t("not set");
  if (key.endsWith("_chf") || key.endsWith("_min")) return chf(String(v), 2);
  if (key === "tariff.eam_tiers")
    return (v as Tariff["eam_tiers"])
      .map(([up, rate]) => `${rate} bps ${up === null ? t("above") : t("up to {amount}", { amount: chf(up) })}`)
      .join(", ");
  return typeof v === "string" ? t(VALUE[v] ?? v) : JSON.stringify(v);
}

/** Every saved change, from the sealed activity log, with a way back to an earlier version (SC-11.27). */
export default function HistorySection({
  current,
  onRestore,
}: { current: FirmSettings; onRestore: (v: FirmSettings) => void }) {
  const { data, error, isLoading } = useQuery({
    queryKey: ["settings", "history"],
    queryFn: () => activity({ action: "settings.changed" }),
  });
  if (isLoading) return <Spinner />;
  if (error || !data) return <ErrorBox error={error} />;
  const saves = data.events
    .map((e) => ({ ...e, diff: changes(e.detail.before, e.detail.after) }))
    .filter((e) => e.diff.length);
  if (!saves.length)
    return (
      <Card className="px-5 py-4 text-[13.5px] text-muted">
        {t("No change yet. The settings are the ones FeeLens starts with.")}
      </Card>
    );
  return (
    <Card>
      <ul aria-label={t("Change history")}>
        {saves.map((e) => {
          const earlier = restore(current, e.detail.before);
          return (
            <li
              key={e.id}
              className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 border-b border-line px-5 py-3 last:border-0"
            >
              <div className="min-w-0">
                <div className="text-[12.5px] text-muted">
                  {dateTime(e.at)}, {e.user}
                </div>
                {e.diff.map((d) => (
                  <div key={d.key} className="mt-0.5 text-[13.5px] text-ink">
                    {t(LABEL[d.key] ?? d.key)}:{" "}
                    <span className="text-muted">
                      {t("from {before} to {after}", { before: text(d.key, d.before), after: text(d.key, d.after) })}
                    </span>
                  </div>
                ))}
              </div>
              {!same(earlier, current) && (
                <Button variant="outline" size="sm" onClick={() => onRestore(earlier)}>
                  {t("Go back to before this change")}
                </Button>
              )}
            </li>
          );
        })}
      </ul>
    </Card>
  );
}
