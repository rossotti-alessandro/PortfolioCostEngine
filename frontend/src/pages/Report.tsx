import { NotStarted, ReadSummary, UnknownCosts } from "@/components/ReadSummary";
import { ReportOptionsCard, ReportPreview } from "@/components/ReportOptions";
import { PageTitle } from "@/components/Shell";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  ErrorBox,
  Money,
  Spinner,
  StatGrid,
  inputCls,
  scrollable,
} from "@/components/ui";
import { api, can } from "@/lib/api";
import { LAYER, LAYER_ORDER, chf, cn, dateTime, day, knownCost, layerCell, savingParts } from "@/lib/format";
import { getLang, t, tm, tn } from "@/lib/i18n";
import type { Analysis } from "@/lib/types";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, CircleDashed, Download, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";

/** Client-safe preview. Uses only /analysis (internal economics are stripped server-side). */
export default function ReportPage() {
  const pid = Number(useParams().id);
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["analysis", pid], queryFn: () => api.analysis(pid) });
  const audit = useQuery({ queryKey: ["audit", pid], queryFn: () => api.audit(pid) });
  const proposal = useQuery({ queryKey: ["proposal", pid], queryFn: () => api.proposal(pid) });
  const [note, setNote] = useState("");
  const [view, setView] = useState<"figures" | "pdf">("figures");
  const [dl, setDl] = useState<"en" | "it" | null>(null);
  const approve = useMutation({ mutationFn: () => api.approve(pid, note), onSuccess: () => qc.invalidateQueries() });
  if (q.isLoading) return <Spinner />;
  if (q.error || !q.data) return <ErrorBox error={q.error ?? "no data"} />;
  const a = q.data;
  const s = a.scenarios.same_holdings;
  const cur = a.scenarios.current_comparable;
  const claimed = s.comparison.saving_claimed !== false;
  // Without the comparison the report shows today's all-in cost alone, as the PDF does.
  const compare = a.report.sections.comparison;
  const today = compare ? cur : a.current;
  // The same all-in total as Costs and the PDF; the saving compares like-for-like costs only.
  const known = knownCost(a.current.total_known, a.current.is_complete);
  const leftOut = Number(a.current.total_known) - Number(cur.total_known);
  const sv = savingParts(s.comparison.annual_saving, s.comparison.bound);
  const firm = a.report.firm_name || a.proposal_inputs.firm_name;
  const approved = !!a.approval?.valid;
  const senior = can("report.approve");
  // One filled button: Approve while a senior still owes a decision; otherwise the PDF in the current language.
  const pdfIsPrimary = !senior || approved;
  const gap = (l: Analysis["current"], k: string) => l.atoms.some((x) => x.role === "unknown" && x.layer === k);
  const cell = (l: Analysis["current"], k: string) =>
    layerCell(Number(l.by_layer[k] ?? 0), gap(l, k), t("Not determined"));
  // Amounts never break; the words may, so two columns fit a phone.
  const cellCls = (l: Analysis["current"], k: string) =>
    cn("num py-1.5 pl-4 text-right", gap(l, k) && !Number(l.by_layer[k] ?? 0) && "whitespace-normal!");
  const layers = LAYER_ORDER.filter(
    (k) =>
      Number(today.by_layer[k] ?? 0) ||
      gap(today, k) ||
      (compare && (Number(s.ledger.by_layer[k] ?? 0) || gap(s.ledger, k))),
  );
  return (
    <div className="space-y-4">
      <PageTitle
        title={t("Client report")}
        subtitle={t(
          "What the client receives: computed figures only, each with its evidence status. Internal margin and analyst notes are never included.",
        )}
        actions={
          a.holdings.length > 0 && (
            <span className="flex gap-2">
              {(["en", "it"] as const).map((l) => (
                <Button
                  key={l}
                  variant={pdfIsPrimary && l === getLang() ? "primary" : "outline"}
                  loading={dl === l}
                  onClick={async () => {
                    setDl(l);
                    try {
                      await api.downloadReport(pid, a.prospect.code, l);
                    } finally {
                      setDl(null);
                    }
                  }}
                >
                  <Download className="h-4 w-4" /> {l === "en" ? t("PDF in English") : t("PDF in Italian")}
                </Button>
              ))}
            </span>
          )
        }
      />
      {a.holdings.length === 0 ? (
        <NotStarted pid={pid} docs={a.documents} />
      ) : (
        <div className="grid gap-4 xl:grid-cols-[1fr_320px]">
          <Card className="overflow-hidden">
            <div className="border-b border-line bg-navy-900 px-6 py-4 text-white">
              <div className="text-[11.5px] text-white/60">{firm}</div>
              <div className="mt-0.5 text-lg font-semibold">
                {t("Portfolio cost review · {label}", { label: a.prospect.label })}
              </div>
              <div className="mt-1 text-[12.5px] text-white/70">
                {approved
                  ? t("Approved by {user} on {date}", {
                      user: a.approval?.user ?? "",
                      date: day(a.approval?.at ?? ""),
                    })
                  : t("Draft, not approved for client use")}
              </div>
            </div>
            <fieldset className="flex border-b border-line px-6 py-2 text-[12.5px]">
              <legend className="sr-only">{t("View")}</legend>
              {(["figures", "pdf"] as const).map((v) => (
                <button
                  key={v}
                  type="button"
                  aria-pressed={view === v}
                  onClick={() => setView(v)}
                  className={cn(
                    "min-h-11 rounded-[3px] px-3 font-medium sm:min-h-8",
                    view === v ? "bg-navy-900 text-white" : "text-muted hover:text-ink",
                  )}
                >
                  {t(v === "figures" ? "Key figures" : "PDF preview")}
                </button>
              ))}
            </fieldset>
            {view === "pdf" && <ReportPreview a={a} />}
            <div className={cn("space-y-5 p-6", view === "pdf" && "hidden")}>
              <ReadSummary a={a} />
              {!claimed && (
                <div className="rounded-[var(--radius-card)] border border-amber-700/25 bg-amber-50 px-4 py-3 text-[13.5px] leading-relaxed text-ink">
                  <div className="font-semibold text-amber-700">{t("No saving is claimed")}</div>
                  {s.comparison.caveats.map((c) => (
                    <p key={c} className="mt-1">
                      {tm(c)}
                    </p>
                  ))}
                  {a.aum.valued === false && (
                    <p className="mt-1">
                      {t(
                        "{n} positions were read. Their market values stay in the statement currency; none is published as CHF assets.",
                        { n: a.holdings.length },
                      )}
                    </p>
                  )}
                </div>
              )}
              <StatGrid className="grid-cols-[repeat(auto-fit,minmax(180px,1fr))]">
                <Fig
                  label={t("Today, known annual cost")}
                  value={known == null ? t("Not determined") : chf(known)}
                  sub={known != null && !cur.is_complete ? t("at least; some costs unknown") : undefined}
                />
                {claimed && compare && (
                  <Fig
                    label={t("With {firm}", { firm })}
                    value={chf(s.ledger.total_known)}
                    sub={s.ledger.is_complete ? undefined : t("at least; some costs unknown")}
                  />
                )}
                {claimed && compare && (
                  <Fig
                    label={t(sv.label)}
                    prefix={t(sv.prefix)}
                    value={chf(sv.value)}
                    accent={sv.saves}
                    sub={
                      leftOut
                        ? t("{more} minus {less}, like for like. {amount} is due either way.", {
                            more: chf(sv.saves ? cur.total_known : s.ledger.total_known),
                            less: chf(sv.saves ? s.ledger.total_known : cur.total_known),
                            amount: chf(leftOut),
                          })
                        : undefined
                    }
                  />
                )}
              </StatGrid>
              {claimed && (
                <table className="w-full text-[13px]">
                  <thead className="text-left text-[12.5px] font-medium text-muted">
                    <tr className="border-b border-line">
                      <th className="py-1.5 font-medium">{t("Cost layer")}</th>
                      <th className="py-1.5 text-right font-medium">{t("Today")}</th>
                      {compare && <th className="py-1.5 text-right font-medium">{firm}</th>}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {layers.map((k) => (
                      <tr key={k}>
                        <td className="py-1.5">
                          {t(LAYER[k].name)}
                          {gap(today, k) && Number(today.by_layer[k] ?? 0) > 0 && (
                            <div className="text-[11.5px] text-red-700">{t("today: part not determined")}</div>
                          )}
                        </td>
                        <td className={cellCls(today, k)}>{cell(today, k)}</td>
                        {compare && <td className={cellCls(s.ledger, k)}>{cell(s.ledger, k)}</td>}
                      </tr>
                    ))}
                    <tr className="font-semibold text-navy-900">
                      <td className="py-1.5">{compare && leftOut ? t("Total, like for like") : t("Total")}</td>
                      <td className="num py-1.5 text-right">{chf(today.total_known)}</td>
                      {compare && <td className="num py-1.5 text-right">{chf(s.ledger.total_known)}</td>}
                    </tr>
                  </tbody>
                </table>
              )}
              {cur.atoms.some((x) => x.role === "unknown") && (
                <div>
                  <div className="text-[13px] font-semibold text-navy-900">{t("Not yet verified")}</div>
                  <div className="mt-1">
                    <UnknownCosts atoms={cur.atoms} />
                  </div>
                </div>
              )}
              {claimed && compare && (
                <ul className="space-y-0.5 text-[12.5px] text-subtle">
                  {s.comparison.caveats.map((c) => (
                    <li key={c}>{tm(c)}</li>
                  ))}
                  {/* why "today" here is lower than on Costs: only what both sides can be compared on */}
                  {a.comparison_exclusions.map((e) => (
                    <li key={`${e.fee_code}-${e.label}`}>
                      {t("{label} ({amount}) is left out of both sides: {reason}", {
                        label: tm(e.label),
                        amount: chf(e.amount),
                        reason: tm(e.reason),
                      })}
                    </li>
                  ))}
                  <li>
                    {s.comparison.payback_months
                      ? t("Switching costs {amount}, paid back in {months} months.", {
                          amount: chf(s.comparison.migration_one_off),
                          months: s.comparison.payback_months,
                        })
                      : t("Switching costs {amount}.", { amount: chf(s.comparison.migration_one_off) })}
                  </li>
                </ul>
              )}
            </div>
          </Card>
          <div className="space-y-4">
            <div data-tour="ready">
              <Card>
                <CardHeader title={t("Ready to send?")} />
                {a.check_plan.covered_pct != null && (
                  <div className="border-b border-line px-4 py-3 text-[13px]">
                    <div className="flex items-baseline justify-between gap-2">
                      <span className="text-muted">{t("Cost that needs no further check")}</span>
                      <span className="num text-[17px] font-semibold text-navy-900">{a.check_plan.covered_pct}%</span>
                    </div>
                    {a.check_plan.confirmed < a.check_plan.figures && (
                      <div className="mt-1 flex items-baseline justify-between gap-2">
                        <span className="text-muted">{t("Expected accuracy of the figures")}</span>
                        <span className="num font-semibold text-navy-900">
                          {a.check_plan.accuracy == null
                            ? t("not measured")
                            : t("about {pct}%", { pct: a.check_plan.accuracy })}
                        </span>
                      </div>
                    )}
                    {a.check_plan.accuracy != null && (
                      <p className="mt-1 text-[12px] text-subtle">
                        {t("Only for figures that were read. A fee the app missed is not counted.")}
                      </p>
                    )}
                  </div>
                )}
                <ul className="space-y-2.5 p-4 text-[13px]">
                  {ready(a, compare && !!proposal.data?.example_inputs.length).map((x) => (
                    <li key={x.text} className="flex items-start gap-2">
                      {x.ok ? (
                        <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-green-700" aria-label={t("done")} />
                      ) : (
                        <CircleDashed className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" aria-label={t("open")} />
                      )}
                      <span className={x.ok ? "text-ink" : "text-amber-700"}>
                        {x.text}
                        {x.to && (
                          <>
                            {" · "}
                            <Link to={`/p/${pid}/${x.to}`} className="font-medium text-teal-700 hover:underline">
                              {x.cta}
                            </Link>
                          </>
                        )}
                      </span>
                    </li>
                  ))}
                </ul>
                <p className="border-t border-line px-4 py-2.5 text-[12px] text-subtle">
                  {t("Internal margin and analyst notes are never in the PDF.")}
                </p>
              </Card>
            </div>
            <Card>
              <CardHeader title={t("Approval")} />
              <div className="space-y-3 p-4 text-[13px]">
                {approved ? (
                  <div className="flex items-start gap-2 text-green-700">
                    <CheckCircle2 className="mt-0.5 h-4 w-4" />
                    <div>
                      {t(
                        "Approved by {user}. Any later change to documents, reviews or inputs invalidates the approval.",
                        { user: a.approval?.user ?? "" },
                      )}
                      <div className="num mt-1 text-[12px] text-subtle">{dateTime(a.approval?.at ?? "")}</div>
                    </div>
                  </div>
                ) : a.approval ? (
                  <Badge tone="amber">{t("Earlier approval no longer valid: figures changed")}</Badge>
                ) : (
                  <p className="text-muted">{t("A senior reviewer approves the exact figures shown.")}</p>
                )}
                {can("report.approve") ? (
                  <>
                    <input
                      className={inputCls}
                      placeholder={t("Approval note (optional)")}
                      value={note}
                      onChange={(e) => setNote(e.target.value)}
                    />
                    <Button
                      className="w-full"
                      onClick={() => approve.mutate()}
                      loading={approve.isPending}
                      disabled={approved}
                    >
                      <ShieldCheck className="h-4 w-4" /> {t("Approve for client use")}
                    </Button>
                    {approve.error && <ErrorBox error={approve.error} />}
                  </>
                ) : (
                  <p className="text-[12.5px] text-subtle">{t("Ask a senior reviewer to approve.")}</p>
                )}
              </div>
            </Card>
            <ReportOptionsCard a={a} />
            <Card>
              <CardHeader title={t("Decision log")} />
              <ol className="space-y-2 overflow-auto sm:max-h-[360px] p-4 text-[12.5px]" {...scrollable}>
                {group((audit.data ?? []).filter((e) => !VIEWS.has(e.action))).map((g) => (
                  <li key={`${g.at}-${g.action}`} className="border-l-2 border-line pl-3">
                    <div className="font-medium text-ink">{actionText(g.action, g.n)}</div>
                    <div className="text-subtle">
                      {g.user} · {dateTime(g.at)}
                    </div>
                  </li>
                ))}
              </ol>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}

type Ready = { ok: boolean; text: string; to?: string; cta?: string };

/** What must be true before the PDF goes to a client; each open item links to where it is fixed. */
function ready(a: Analysis, examples: boolean): Ready[] {
  const plan = a.check_plan;
  const toCheck = plan.to_check.length;
  const ask = a.requests.filter((r) => r.status === "open").length;
  const unknown = a.current.unknown.length;
  const unread = a.documents.reduce((n, d) => n + d.unread_pages.length, 0);
  return [
    toCheck > 0
      ? {
          ok: false,
          text: tn("{n} figure to check", "{n} figures to check", toCheck),
          to: "review",
          cta: t("Check now"),
        }
      : { ok: true, text: t("Every figure passed the checks or was accepted") },
    ...(unread
      ? [
          {
            ok: false,
            text: tn("{n} page to read by eye", "{n} pages to read by eye", unread),
            to: "review",
            cta: t("Check now"),
          },
        ]
      : []),
    ...(examples
      ? [
          {
            ok: false,
            text: t("The proposal still uses example figures"),
            to: "compare",
            cta: t("Enter your figures"),
          },
        ]
      : []),
    ask > 0
      ? {
          ok: false,
          text: tn("{n} document to ask for", "{n} documents to ask for", ask),
          to: "costs",
          cta: t("See the list"),
        }
      : { ok: true, text: t("No document requests open") },
    {
      ok: true,
      text: unknown
        ? t("{n} unknown costs listed, not counted as zero", { n: unknown })
        : t("Every cost category is evidenced."),
    },
    a.approval?.valid
      ? { ok: true, text: t("Approved by {user}", { user: a.approval.user }) }
      : { ok: false, text: t("Not approved by a senior reviewer") },
  ];
}

/** Looking is not deciding; the activity log keeps these. */
const VIEWS = new Set(["document.viewed", "internal.viewed", "report.previewed", "documents.asked"]);

type AuditRow = { at: string; user: string; action: string };

/** Consecutive events of the same kind by the same person read as one line ("11 documents uploaded"). */
function group(rows: AuditRow[]) {
  const out: (AuditRow & { n: number })[] = [];
  for (const e of rows) {
    const last = out.at(-1);
    if (last && last.action === e.action && last.user === e.user) last.n++;
    else out.push({ ...e, n: 1 });
  }
  return out;
}

const ACTION: Record<string, [string, string]> = {
  "document.uploaded": ["Document uploaded", "{n} documents uploaded"],
  "prospect.created": ["Cost review created", "Cost review created"],
  "prospect.updated": ["Prospect details changed", "Prospect details changed {n} times"],
  "proposal.saved": ["Proposal saved", "Proposal saved {n} times"],
  "request.status": ["Document request updated", "{n} document requests updated"],
  "report.approved": ["Approved for client use", "Approved for client use"],
  "fact.accept": ["Figure accepted", "{n} figures accepted"],
  "fact.correct": ["Figure corrected", "{n} figures corrected"],
  "fact.reject": ["Figure rejected", "{n} figures rejected"],
  "report.options": ["Report contents changed", "Report contents changed {n} times"],
  "report.downloaded": ["Report downloaded", "Report downloaded {n} times"],
  "document.erased": ["Document deleted", "{n} documents deleted"],
  "client.assigned": ["Access to this client changed", "Access to this client changed {n} times"],
  "client.exported": ["Client data exported", "Client data exported {n} times"],
  "document.expert_requested": ["Expert reading requested", "Expert reading requested {n} times"],
  "fact.added_by_hand": ["Value added by hand", "{n} values added by hand"],
  "request.letter": ["Request letter prepared", "{n} request letters prepared"],
  "crm.cost_review.linked": ["Linked to the client record", "Linked to the client record"],
};

function actionText(action: string, n: number) {
  const w = ACTION[action];
  return w ? t(w[n > 1 ? 1 : 0], { n }) : action.replaceAll(".", " ");
}

function Fig({
  label,
  value,
  prefix,
  sub,
  accent,
}: { label: string; value: string; prefix?: string; sub?: string; accent?: boolean }) {
  return (
    <div className="rounded-[var(--radius-card)] border border-line px-4 py-3">
      <div className="truncate text-[12px] text-muted" title={label}>
        {label}
      </div>
      <div className={`mt-1.5 text-[22px] font-semibold leading-none ${accent ? "text-teal-700" : "text-navy-900"}`}>
        {prefix && <span className="mr-1.5 text-[13px] font-medium">{prefix}</span>}
        <Money value={value} />
      </div>
      {sub && <div className="mt-1.5 text-[11.5px] text-amber-700">{sub}</div>}
    </div>
  );
}
