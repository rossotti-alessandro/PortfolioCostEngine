import { BAND_LABEL } from "@/components/Scorecard";
import { Kpi, StatGrid } from "@/components/ui";
import { api } from "@/lib/api";
import { bps, chf } from "@/lib/format";
import { t, tn } from "@/lib/i18n";
import { useQuery } from "@tanstack/react-query";

const BANDS = ["strong", "supported", "indicative", "weak"];

/** Firm overview above the client list: the firm's own reviews side by side, never a market benchmark (SC-8.32). */
export function FirmOverview() {
  const { data: f } = useQuery({ queryKey: ["prospects", "firm-stats"], queryFn: api.firmStats });
  if (!f?.reviews.analysed) return null;
  const c = f.cost_bps;
  const bands = BANDS.filter((b) => f.confidence.bands[b])
    .map((b) => `${f.confidence.bands[b]} ${t(BAND_LABEL[b]).toLowerCase()}`)
    .join(" · ");
  return (
    <section aria-label={t("Firm overview")} className="mb-4">
      <StatGrid className="grid-cols-2 lg:grid-cols-4">
        <Kpi
          label={t("Typical cost")}
          value={c.median != null ? bps(c.median) : t("Not determined")}
          sub={
            c.median != null && (
              <>
                {tn("Median of {n} review", "Median of {n} reviews", c.count)}
                {c.count > 1 && ` · ${t("from {low} to {high}", { low: bps(c.low), high: bps(c.high) })}`}
                {c.at_least > 0 && ` · ${t("{n} at least (costs missing)", { n: c.at_least })}`}
              </>
            )
          }
        />
        <Kpi
          label={t("Data confidence")}
          value={f.confidence.average != null ? `${f.confidence.average} / 100` : t("Not determined")}
          sub={bands}
        />
        <Kpi
          label={t("Saving pipeline")}
          tone={f.saving.total ? "teal" : undefined}
          value={f.saving.total ? chf(f.saving.total) : t("None yet")}
          sub={
            f.saving.total ? (
              <>
                {tn(
                  "Per year, {n} review where the proposal is cheaper",
                  "Per year, {n} reviews where the proposal is cheaper",
                  f.saving.count,
                )}
                {f.saving.not_exact > 0 && ` · ${t("{n} not exact (costs missing)", { n: f.saving.not_exact })}`}
              </>
            ) : (
              t("No review shows a cheaper proposal on known costs yet.")
            )
          }
        />
        <Kpi
          label={t("Cost reviews")}
          value={f.reviews.total}
          sub={[
            f.reviews.waiting_documents > 0 && t("{n} waiting for documents", { n: f.reviews.waiting_documents }),
            f.reviews.approved > 0 && t("{n} approved", { n: f.reviews.approved }),
            f.reviews.awaiting_upload > 0 && t("{n} without documents", { n: f.reviews.awaiting_upload }),
          ]
            .filter(Boolean)
            .join(" · ")}
        />
      </StatGrid>
      <p className="mt-2 text-[12px] text-subtle">
        {t("Compared with your firm's own reviews only, not with a market benchmark.")}
      </p>
    </section>
  );
}
