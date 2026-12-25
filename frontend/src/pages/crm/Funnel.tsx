import { Button, Card, CardHeader, DateInput, Empty, ErrorBox, Field, Kpi, Spinner, inputCls } from "@/components/ui";
import { cn, moneyOr } from "@/lib/format";
import { t } from "@/lib/i18n";
import { useQuery } from "@tanstack/react-query";
import { ArrowDown, BarChart3, Info } from "lucide-react";
import { useState } from "react";
import { type Funnel, type StageId, crm, ratioPct } from "./api";
import { CrmHeader, NewContactButton, useMeta } from "./common";

const th = "px-3 py-2.5 font-medium";
const thr = `${th} text-right`;

/** Assets open in a stage, with the contacts that have no estimate (never counted as zero). */
const openAssets = (s: Funnel["stages"][number]) => (
  <>
    {moneyOr(s.aum.CHF, s.aum_unknown > 0 ? t("Not estimated") : "–")}
    {s.aum_unknown > 0 && (
      <div className="text-[11.5px] text-subtle">+{t("{n} not estimated", { n: s.aum_unknown })}</div>
    )}
  </>
);

/** Funnel bars: width is the API's share_of_total; the step conversion sits between bars. */
function FunnelBars({ f }: { f: Funnel }) {
  // only lost contacts are red: the others that did not go on are still open in that stage
  const lostAt = (stage: string) => f.lost_reasons.reduce((n, r) => n + (r.lost_after[stage as StageId] ?? 0), 0);
  return (
    <ol className="space-y-1 px-5 py-5" aria-label={t("Conversion funnel chart")}>
      {f.stages.map((s, i) => (
        <li key={s.stage}>
          {i > 0 && (
            <div className="flex items-center justify-center gap-2 py-1 text-[12px] text-muted">
              <ArrowDown className="h-3.5 w-3.5" aria-hidden />
              <span className="num font-medium text-ink">{ratioPct(s.conversion_from_previous)}</span>
              <span>{t("continue")}</span>
              {lostAt(f.stages[i - 1].stage) > 0 && (
                <span className="num text-red-700">· {t("{n} lost", { n: lostAt(f.stages[i - 1].stage) })}</span>
              )}
            </div>
          )}
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <div className="w-full shrink-0 sm:w-36 sm:text-right text-[13px] font-medium text-ink">{t(s.label)}</div>
            <div className="relative h-9 flex-1">
              <div
                data-testid={`bar-${s.stage}`}
                className={cn(
                  "mx-auto flex h-full min-w-[2.5rem] items-center justify-center rounded-md text-[13px] font-semibold text-white",
                  s.stage === "won" ? "bg-teal-700" : "bg-navy-900",
                )}
                style={{
                  width: `${Number(s.share_of_total ?? 0) * 100}%`,
                  opacity: s.stage === "won" ? 1 : 1 - i * 0.08,
                }}
              >
                <span className="num">{s.reached}</span>
              </div>
            </div>
            <div className="num w-10 shrink-0 text-right sm:w-16 sm:text-left text-[12px] text-subtle">
              {ratioPct(s.share_of_total, 0)}
            </div>
          </div>
        </li>
      ))}
    </ol>
  );
}

export default function FunnelPage() {
  const { data: meta } = useMeta();
  const [filters, setFilters] = useState({ since: "", until: "", owner: "", source: "" });
  const [details, setDetails] = useState(false);
  const q = Object.fromEntries(Object.entries(filters).map(([k, v]) => [k, v || undefined]));
  const { data: f, isLoading, error } = useQuery({ queryKey: ["crm", "funnel", q], queryFn: () => crm.funnel(q) });
  const set = (k: keyof typeof filters) => (e: { target: { value: string } }) =>
    setFilters({ ...filters, [k]: e.target.value });
  const filtered = Object.values(filters).some(Boolean);
  const stageLabel = (id: string) => meta?.stages.find((s) => s.id === id)?.label ?? id;

  return (
    <div>
      <CrmHeader synthetic={f?.synthetic} actions={<NewContactButton />} />
      <div className="mx-auto max-w-[1440px] space-y-5 px-4 py-6 sm:px-8">
        <Card className="grid grid-cols-2 gap-3 p-4 lg:grid-cols-4">
          <Field label={t("Created from")}>
            <DateInput value={filters.since} onChange={(since) => setFilters({ ...filters, since })} />
          </Field>
          <Field label={t("Created until")}>
            <DateInput value={filters.until} onChange={(until) => setFilters({ ...filters, until })} />
          </Field>
          <Field label={t("Owner")}>
            <select className={inputCls} value={filters.owner} onChange={set("owner")}>
              <option value="">{t("Everyone")}</option>
              {f?.owners.map((o) => (
                <option key={o}>{o}</option>
              ))}
            </select>
          </Field>
          <Field label={t("Source")}>
            <select className={inputCls} value={filters.source} onChange={set("source")}>
              <option value="">{t("All sources")}</option>
              {meta?.sources.map((s) => (
                <option key={s.id} value={s.id}>
                  {t(s.label)}
                </option>
              ))}
            </select>
          </Field>
        </Card>

        {isLoading ? (
          <Spinner />
        ) : error ? (
          <ErrorBox error={error} />
        ) : !f || f.total === 0 ? (
          <Card>
            <Empty
              icon={<BarChart3 className="h-8 w-8" />}
              title={filtered ? t("No contacts match") : t("No contacts yet")}
            >
              {filtered ? t("Change the filters.") : t("Add your first lead with New contact.")}
            </Empty>
          </Card>
        ) : (
          <>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Kpi
                label={t("Contacts counted")}
                value={f.total}
                sub={t("{open} open · {won} won · {lost} lost", { open: f.open, won: f.won, lost: f.lost })}
              />
              <Kpi
                label={t("Lead to client")}
                value={ratioPct(f.overall_conversion)}
                tone="teal"
                sub={t("Won ÷ all contacts")}
              />
              <Kpi label={t("Win rate")} value={ratioPct(f.win_rate)} sub={t("Won ÷ (won + lost), closed only")} />
              <Kpi
                label={t("Median time")}
                value={f.median_days_to_win ? t("{n} days", { n: f.median_days_to_win }) : t("Not determined")}
                sub={t("From first contact to won")}
              />
            </div>

            <div className="flex justify-end">
              <Button variant="ghost" size="sm" aria-expanded={details} onClick={() => setDetails(!details)}>
                <Info className="h-4 w-4" /> {details ? t("Hide details") : t("Show details")}
              </Button>
            </div>
            <div className="grid gap-5">
              <Card>
                <CardHeader
                  title={t("Conversion funnel")}
                  subtitle={t(
                    "Contacts that reached each stage at least once. Lost contacts count up to where they dropped out.",
                  )}
                />
                <FunnelBars f={f} />
              </Card>
              {details && (
                <Card>
                  <CardHeader
                    title={t("By stage")}
                    subtitle={t("The same figures as the chart, with time spent and open assets.")}
                  />
                  <div className="overflow-x-auto">
                    <table className="w-full text-[13px]" aria-label={t("Funnel by stage")}>
                      <thead>
                        <tr className="border-b border-line text-left text-[12.5px] font-medium text-muted">
                          <th className={`${th} pl-5`}>{t("Stage")}</th>
                          <th className={thr}>{t("Reached")}</th>
                          <th className={`${thr} hidden sm:table-cell`}>{t("Step conversion")}</th>
                          <th className={thr}>{t("Now in stage")}</th>
                          <th className={`${thr} hidden sm:table-cell`}>{t("Median days")}</th>
                          <th className={`${thr} hidden pr-5 sm:table-cell`}>{t("Open assets")}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {f.stages.map((s) => (
                          <tr key={s.stage} className="border-b border-line last:border-0" data-stage={s.stage}>
                            <td className="px-3 py-2.5 pl-5 font-medium text-ink">
                              {t(s.label)}
                              {s.stage !== "won" && s.stage !== "lost" && (
                                <div className="num text-[12px] font-normal text-muted sm:hidden">{openAssets(s)}</div>
                              )}
                            </td>
                            <td className="num px-3 py-2.5 text-right">{s.reached}</td>
                            <td className="num hidden px-3 py-2.5 text-right sm:table-cell">
                              {s.conversion_from_previous === null && s.stage === "lead"
                                ? "–"
                                : ratioPct(s.conversion_from_previous)}
                            </td>
                            <td className="num px-3 py-2.5 text-right">{s.current}</td>
                            <td className="num hidden px-3 py-2.5 text-right sm:table-cell">
                              {s.median_days_in_stage ?? "–"}
                            </td>
                            <td className="num hidden whitespace-nowrap px-3 py-2.5 pr-5 text-right sm:table-cell">
                              {s.stage === "won" || s.stage === "lost" ? "–" : openAssets(s)}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Card>
              )}
            </div>

            {details && (
              <div className="grid gap-5 xl:grid-cols-2 [&>*]:min-w-0">
                <Card>
                  <CardHeader
                    title={t("Why prospects are lost")}
                    subtitle={t("Reason and the furthest stage they reached.")}
                  />
                  {f.lost_reasons.length === 0 ? (
                    <Empty title={t("No lost contacts")} />
                  ) : (
                    <table className="w-full text-[13px]" aria-label={t("Lost reasons")}>
                      <thead>
                        <tr className="border-b border-line text-left text-[12.5px] font-medium text-muted">
                          <th className={`${th} pl-5`}>{t("Reason")}</th>
                          <th className={thr}>{t("Lost contacts")}</th>
                          <th className={`${th} pr-5`}>{t("Lost after")}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {f.lost_reasons.map((r) => (
                          <tr key={r.reason} className="border-b border-line last:border-0">
                            <td className="px-3 py-2.5 pl-5 text-ink">{t(r.label)}</td>
                            <td className="num px-3 py-2.5 text-right">{r.count}</td>
                            <td className="px-3 py-2.5 pr-5 text-[12.5px] text-muted">
                              {Object.entries(r.lost_after)
                                .map(([s, n]) => `${t(stageLabel(s))} ${n}`)
                                .join(" · ")}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </Card>
                <Card>
                  <CardHeader
                    title={t("By source")}
                    subtitle={t("Where contacts come from and how well each source converts.")}
                  />
                  <table className="w-full text-[13px]" aria-label={t("Conversion by source")}>
                    <thead>
                      <tr className="border-b border-line text-left text-[12.5px] font-medium text-muted">
                        <th className={`${th} pl-5`}>{t("Source")}</th>
                        <th className={thr}>{t("Contacts")}</th>
                        <th className={`${thr} hidden sm:table-cell`}>{t("Open")}</th>
                        <th className={thr}>{t("Won")}</th>
                        <th className={`${thr} hidden sm:table-cell`}>{t("Lost contacts")}</th>
                        <th className={`${thr} pr-5`}>{t("Win rate")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {f.by_source.map((s) => (
                        <tr key={s.source} className="border-b border-line last:border-0">
                          <td className="px-3 py-2.5 pl-5 text-ink">{t(s.label)}</td>
                          <td className="num px-3 py-2.5 text-right">{s.contacts}</td>
                          <td className="num hidden px-3 py-2.5 text-right sm:table-cell">{s.open}</td>
                          <td className="num px-3 py-2.5 text-right">{s.won}</td>
                          <td className="num hidden px-3 py-2.5 text-right sm:table-cell">{s.lost}</td>
                          <td className="num whitespace-nowrap px-3 py-2.5 pr-5 text-right">{ratioPct(s.win_rate)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </Card>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
